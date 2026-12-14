"""PostgreSQL repository for Phase 30.4 skill matching (zero N+1 queries)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.repositories.base import BaseRepository


class SkillMatchRepository(BaseRepository):
    """Batched read queries over `user_skills`, `job_postings`, `job_skills`, and `skills`."""

    def __init__(self, conn: Any) -> None:
        super().__init__(conn)

    async def get_confirmed_user_skills(self, user_id: str) -> list[dict[str, Any]]:
        return await self.fetch_all(
            """
            SELECT s.skill_id, s.name, s.category
            FROM public.user_skills us
            JOIN public.skills s ON s.skill_id = us.skill_id
            WHERE us.user_id = %s
              AND us.status = 'confirmed'
              AND s.is_active = TRUE
            GROUP BY s.skill_id, s.name, s.category
            ORDER BY LOWER(s.name) ASC
            """,
            (user_id,),
        )

    async def get_pending_review_count(self, user_id: str) -> int:
        row = await self.fetch_one(
            """
            SELECT COUNT(*)::int AS cnt
            FROM public.user_skills us
            JOIN public.skills s ON s.skill_id = us.skill_id
            WHERE us.user_id = %s
              AND us.status = 'pending_review'
              AND s.is_active = TRUE
            """,
            (user_id,),
        )
        return int(row["cnt"]) if row else 0

    async def get_summary_metrics(
        self, *, user_id: str, confirmed_skill_ids: list[int]
    ) -> dict[str, Any]:
        counts_row = await self.fetch_one(
            """
            WITH active_req AS (
                SELECT jp.job_id,
                       COUNT(DISTINCT js.skill_id)::int AS total_req,
                       COUNT(DISTINCT js.skill_id) FILTER (
                           WHERE js.skill_id = ANY(%s)
                       )::int AS matched_req
                FROM public.job_postings jp
                LEFT JOIN public.job_skills js ON js.job_id = jp.job_id
                LEFT JOIN public.skills s ON s.skill_id = js.skill_id AND s.is_active = TRUE
                WHERE jp.is_active = TRUE
                GROUP BY jp.job_id
            )
            SELECT COUNT(*)::int AS total_active_jobs,
                   COUNT(*) FILTER (WHERE total_req > 0)::int AS jobs_with_skills_count,
                   COUNT(*) FILTER (WHERE matched_req > 0)::int AS matching_jobs_count,
                   COUNT(*) FILTER (
                       WHERE total_req > 0
                         AND (matched_req::float / total_req::float) * 100.0 >= 70.0
                   )::int AS strong_matches_count,
                   COALESCE(
                       ROUND(
                           AVG(
                               CASE
                                   WHEN total_req > 0
                                       THEN (matched_req::numeric / total_req::numeric) * 100.0
                                   ELSE NULL
                               END
                           ),
                           1
                       ),
                       0.0
                   )::float AS average_match_percentage
            FROM active_req
            """,
            (confirmed_skill_ids,),
        )

        top_missing = await self.fetch_all(
            """
            SELECT s.skill_id,
                   s.name,
                   s.category,
                   COUNT(DISTINCT js.job_id)::int AS missing_in_jobs_count
            FROM public.job_skills js
            JOIN public.job_postings jp ON jp.job_id = js.job_id
            JOIN public.skills s ON s.skill_id = js.skill_id
            WHERE jp.is_active = TRUE
              AND s.is_active = TRUE
              AND NOT (s.skill_id = ANY(%s))
            GROUP BY s.skill_id, s.name, s.category
            ORDER BY missing_in_jobs_count DESC, LOWER(s.name) ASC
            LIMIT 10
            """,
            (confirmed_skill_ids,),
        )

        return {
            "total_active_jobs": int(counts_row["total_active_jobs"]) if counts_row else 0,
            "jobs_with_skills_count": int(counts_row["jobs_with_skills_count"]) if counts_row else 0,
            "matching_jobs_count": int(counts_row["matching_jobs_count"]) if counts_row else 0,
            "strong_matches_count": int(counts_row["strong_matches_count"]) if counts_row else 0,
            "average_match_percentage": (
                float(counts_row["average_match_percentage"]) if counts_row else 0.0
            ),
            "top_missing_skills": top_missing,
        }

    async def list_matched_jobs(
        self,
        *,
        confirmed_skill_ids: list[int],
        country: str | None = None,
        experience_level: str | None = None,
        min_match: float = 0.0,
        sort: str = "match_desc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int, dict[int, list[dict[str, Any]]]]:
        clauses = ["jp.is_active = TRUE"]
        params: list[Any] = [confirmed_skill_ids]

        if country:
            clauses.append("UPPER(COALESCE(loc.country_code, '')) = %s")
            params.append(country.strip().upper())
        if experience_level:
            clauses.append("jp.experience_level = %s")
            params.append(experience_level.strip().lower())

        where_sql = " AND ".join(clauses)
        order_sql = (
            "match_percentage DESC, COALESCE(jp.posted_date, (jp.first_seen_at AT TIME ZONE 'UTC')::date) DESC, jp.job_id DESC"
            if sort == "match_desc"
            else "COALESCE(jp.posted_date, (jp.first_seen_at AT TIME ZONE 'UTC')::date) DESC, match_percentage DESC, jp.job_id DESC"
        )

        cte_sql = f"""
            WITH scored_jobs AS (
                SELECT jp.job_id,
                       jp.title,
                       comp.name AS company_name,
                       COALESCE(
                           NULLIF(TRIM(BOTH ', ' FROM CONCAT_WS(', ', loc.city, loc.region)), ''),
                           NULLIF(loc.raw_location, ''),
                           NULLIF(loc.country_name, ''),
                           'Unspecified'
                       ) AS location_label,
                       COALESCE(loc.country_code, 'XX') AS country_code,
                       jp.work_mode,
                       jp.employment_type,
                       jp.experience_level,
                       jp.posted_date,
                       jp.first_seen_at,
                       jp.job_url,
                       COUNT(DISTINCT s.skill_id)::int AS total_required_skills,
                       COUNT(DISTINCT s.skill_id) FILTER (
                           WHERE s.skill_id = ANY(%s)
                       )::int AS matched_count,
                       CASE
                           WHEN COUNT(DISTINCT s.skill_id) > 0 THEN
                               ROUND(
                                   (
                                       COUNT(DISTINCT s.skill_id) FILTER (WHERE s.skill_id = ANY(%s))::numeric
                                       / COUNT(DISTINCT s.skill_id)::numeric
                                   ) * 100.0,
                                   1
                               )::float
                           ELSE 0.0
                       END AS match_percentage
                FROM public.job_postings jp
                JOIN public.companies comp ON comp.company_id = jp.company_id
                LEFT JOIN public.locations loc ON loc.location_id = jp.location_id
                LEFT JOIN public.job_skills js ON js.job_id = jp.job_id
                LEFT JOIN public.skills s ON s.skill_id = js.skill_id AND s.is_active = TRUE
                WHERE {where_sql}
                GROUP BY jp.job_id,
                         comp.name,
                         loc.city,
                         loc.region,
                         loc.raw_location,
                         loc.country_name,
                         loc.country_code
            )
        """

        # Note: %s appears twice for confirmed_skill_ids in SELECT + once in WHERE params
        # Let's pass confirmed_skill_ids cleanly in exact placeholder order:
        cte_params = [confirmed_skill_ids, confirmed_skill_ids, *params[1:]]

        count_row = await self.fetch_one(
            f"""
            {cte_sql}
            SELECT COUNT(*)::int AS total
            FROM scored_jobs
            WHERE match_percentage >= %s
            """,
            tuple([*cte_params, min_match]),
        )
        total = int(count_row["total"]) if count_row else 0

        offset = (page - 1) * page_size
        rows = await self.fetch_all(
            f"""
            {cte_sql}
            SELECT job_id,
                   title,
                   company_name,
                   location_label,
                   country_code,
                   work_mode,
                   employment_type,
                   experience_level,
                   posted_date,
                   job_url,
                   total_required_skills,
                   matched_count,
                   match_percentage
            FROM scored_jobs jp
            WHERE match_percentage >= %s
            ORDER BY {order_sql}
            LIMIT %s OFFSET %s
            """,
            tuple([*cte_params, min_match, page_size, offset]),
        )

        job_ids = [int(r["job_id"]) for r in rows]
        skills_by_job = await self.get_skills_for_jobs(job_ids)
        return rows, total, skills_by_job

    async def get_skills_for_jobs(self, job_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
        if not job_ids:
            return {}
        rows = await self.fetch_all(
            """
            SELECT js.job_id, s.skill_id, s.name, s.category
            FROM public.job_skills js
            JOIN public.skills s ON s.skill_id = js.skill_id
            WHERE js.job_id = ANY(%s) AND s.is_active = TRUE
            GROUP BY js.job_id, s.skill_id, s.name, s.category
            ORDER BY js.job_id ASC, LOWER(s.name) ASC
            """,
            (job_ids,),
        )
        grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            grouped[int(row["job_id"])].append(
                {
                    "skill_id": int(row["skill_id"]),
                    "name": row["name"],
                    "category": row.get("category"),
                }
            )
        return grouped

    async def get_active_job_detail(self, job_id: int) -> dict[str, Any] | None:
        return await self.fetch_one(
            """
            SELECT jp.job_id,
                   jp.title,
                   comp.name AS company_name,
                   COALESCE(
                       NULLIF(TRIM(BOTH ', ' FROM CONCAT_WS(', ', loc.city, loc.region)), ''),
                       NULLIF(loc.raw_location, ''),
                       NULLIF(loc.country_name, ''),
                       'Unspecified'
                   ) AS location_label,
                   COALESCE(loc.country_code, 'XX') AS country_code,
                   jp.work_mode,
                   jp.employment_type,
                   jp.experience_level,
                   jp.posted_date,
                   jp.job_url,
                   jp.description
            FROM public.job_postings jp
            JOIN public.companies comp ON comp.company_id = jp.company_id
            LEFT JOIN public.locations loc ON loc.location_id = jp.location_id
            WHERE jp.job_id = %s AND jp.is_active = TRUE
            """,
            (job_id,),
        )

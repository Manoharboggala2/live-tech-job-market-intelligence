"""PostgreSQL repository for Phase 30.6 personalized job recommendations."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from psycopg.rows import dict_row

from app.repositories.base import BaseRepository


class RecommendationsRepository(BaseRepository):
    """Batched queries for user signals, active candidate jobs, and feedback."""

    def __init__(self, conn: Any) -> None:
        super().__init__(conn)

    async def get_user_signals(self, user_id: str) -> dict[str, Any]:
        profile = await self.fetch_one(
            """
            SELECT u.user_id,
                   u.full_name,
                   p.location,
                   p.country,
                   p.preferred_country,
                   p.preferred_city,
                   p.preferred_role,
                   p.current_job_title,
                   p.years_of_experience,
                   COALESCE(p.experience_level, 'not_specified') AS experience_level,
                   COALESCE(p.preferred_work_mode, 'unknown') AS preferred_work_mode
            FROM public.users u
            LEFT JOIN public.user_profiles p ON p.user_id = u.user_id
            WHERE u.user_id = %s AND u.is_active = TRUE
            """,
            (user_id,),
        )
        confirmed_skills = await self.fetch_all(
            """
            SELECT s.skill_id, s.name, s.category
            FROM public.user_skills us
            JOIN public.skills s ON s.skill_id = us.skill_id
            WHERE us.user_id = %s AND us.status = 'confirmed' AND s.is_active = TRUE
            GROUP BY s.skill_id, s.name, s.category
            ORDER BY LOWER(s.name) ASC
            """,
            (user_id,),
        )
        applied_rows = await self.fetch_all(
            "SELECT job_id FROM public.job_applications WHERE user_id = %s",
            (user_id,),
        )
        saved_rows = await self.fetch_all(
            """
            SELECT sj.job_id, jp.technology_role
            FROM public.saved_jobs sj
            JOIN public.job_postings jp ON jp.job_id = sj.job_id
            WHERE sj.user_id = %s
            """,
            (user_id,),
        )
        feedback_rows = await self.fetch_all(
            "SELECT job_id, feedback FROM public.job_recommendation_feedback WHERE user_id = %s",
            (user_id,),
        )
        return {
            "profile": profile or {},
            "confirmed_skills": confirmed_skills,
            "applied_job_ids": {int(r["job_id"]) for r in applied_rows},
            "saved_job_ids": {int(r["job_id"]) for r in saved_rows},
            "saved_roles": {
                str(r["technology_role"]).lower()
                for r in saved_rows
                if r.get("technology_role")
            },
            "feedback_by_job": {int(r["job_id"]): r["feedback"] for r in feedback_rows},
        }

    async def list_candidate_jobs(
        self,
        *,
        country: str | None = None,
        experience_level: str | None = None,
        excluded_job_ids: set[int] | None = None,
    ) -> tuple[list[dict[str, Any]], dict[int, list[dict[str, Any]]]]:
        clauses = ["jp.is_active = TRUE"]
        params: list[Any] = []
        if country:
            clauses.append("UPPER(COALESCE(loc.country_code, '')) = %s")
            params.append(country.strip().upper())
        if experience_level:
            clauses.append("jp.experience_level = %s")
            params.append(experience_level.strip().lower())
        if excluded_job_ids:
            clauses.append("NOT (jp.job_id = ANY(%s))")
            params.append(list(excluded_job_ids))

        where_sql = " AND ".join(clauses)
        jobs = await self.fetch_all(
            f"""
            SELECT jp.job_id,
                   jp.title,
                   jp.technology_role,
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
                   jp.job_url
            FROM public.job_postings jp
            JOIN public.companies comp ON comp.company_id = jp.company_id
            LEFT JOIN public.locations loc ON loc.location_id = jp.location_id
            WHERE {where_sql}
            ORDER BY COALESCE(jp.posted_date, (jp.first_seen_at AT TIME ZONE 'UTC')::date) DESC,
                     jp.job_id DESC
            """,
            tuple(params),
        )
        job_ids = [int(j["job_id"]) for j in jobs]
        skills_map = await self.get_skills_for_jobs(job_ids)
        return jobs, skills_map

    async def get_active_job(self, job_id: int) -> dict[str, Any] | None:
        return await self.fetch_one(
            """
            SELECT jp.job_id,
                   jp.title,
                   jp.technology_role,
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
                   jp.description
            FROM public.job_postings jp
            JOIN public.companies comp ON comp.company_id = jp.company_id
            LEFT JOIN public.locations loc ON loc.location_id = jp.location_id
            WHERE jp.job_id = %s AND jp.is_active = TRUE
            """,
            (job_id,),
        )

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

    async def upsert_feedback(
        self, *, user_id: str, job_id: int, feedback: str
    ) -> dict[str, Any] | None:
        exists = await self.fetch_one(
            "SELECT 1 AS ok FROM public.job_postings WHERE job_id = %s",
            (job_id,),
        )
        if exists is None:
            return None
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    INSERT INTO public.job_recommendation_feedback (user_id, job_id, feedback)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (user_id, job_id) DO UPDATE SET
                        feedback = EXCLUDED.feedback,
                        updated_at = CURRENT_TIMESTAMP
                    RETURNING job_id, feedback, updated_at
                    """,
                    (user_id, job_id, feedback),
                )
                row = await cur.fetchone()
                return dict(row) if row else None

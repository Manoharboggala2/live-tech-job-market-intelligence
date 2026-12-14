"""PostgreSQL repository for Phase 30.6 personalized job recommendations."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from psycopg.rows import dict_row

from app.repositories.base import BaseRepository

_STOP_TOKENS = {"and", "or", "the", "a", "an", "in", "of", "for", "with", "at"}
_EXP_CASE_SQL = """
    CASE LOWER(COALESCE({expr}, 'not_specified'))
        WHEN 'fresher' THEN 0
        WHEN 'internship' THEN 0
        WHEN 'junior' THEN 1
        WHEN 'mid' THEN 2
        WHEN 'senior' THEN 3
        ELSE NULL
    END
"""


def _sql_round_half_to_even_1(col_expr: str) -> str:
    """Round a non-negative numeric expression to 1 decimal using Python's half-to-even rule."""
    return (
        f"(CASE "
        f"WHEN (({col_expr}) * 10.0) - FLOOR(({col_expr}) * 10.0) = 0.5 "
        f"AND (FLOOR(({col_expr}) * 10.0)::bigint %% 2) = 0 "
        f"THEN FLOOR(({col_expr}) * 10.0) / 10.0 "
        f"ELSE ROUND(({col_expr})::numeric, 1) "
        f"END)"
    )


def _tokenize_title_terms(preferred_role: str | None, current_title: str | None) -> list[str]:
    tokens: set[str] = set()
    for raw in (preferred_role, current_title):
        if not raw:
            continue
        for tok in re.findall(r"[a-z0-9]+", raw.lower()):
            if len(tok) > 1 and tok not in _STOP_TOKENS:
                tokens.add(tok)
    return sorted(tokens)


class RecommendationsRepository(BaseRepository):
    """SQL-pushed queries for user signals, ranked candidate jobs, and feedback."""

    def __init__(self, conn: Any) -> None:
        super().__init__(conn)

    async def get_user_signals(self, user_id: str) -> dict[str, Any]:
        """Fetch profile, confirmed skills, applied/saved jobs, and feedback in 1 query."""
        row = await self.fetch_one(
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
                   COALESCE(p.preferred_work_mode, 'unknown') AS preferred_work_mode,
                   COALESCE(
                       (
                           SELECT json_agg(sub ORDER BY LOWER(sub.name) ASC)
                           FROM (
                               SELECT s.skill_id, s.name, s.category
                               FROM public.user_skills us
                               JOIN public.skills s ON s.skill_id = us.skill_id
                               WHERE us.user_id = u.user_id
                                 AND us.status = 'confirmed'
                                 AND s.is_active = TRUE
                               GROUP BY s.skill_id, s.name, s.category
                           ) sub
                       ),
                       '[]'::json
                   ) AS confirmed_skills,
                   COALESCE(
                       (
                           SELECT array_agg(ja.job_id)
                           FROM public.job_applications ja
                           WHERE ja.user_id = u.user_id
                       ),
                       ARRAY[]::bigint[]
                   ) AS applied_job_ids,
                   COALESCE(
                       (
                           SELECT json_agg(
                               json_build_object(
                                   'job_id', sj.job_id,
                                   'technology_role', jp.technology_role
                               )
                           )
                           FROM public.saved_jobs sj
                           JOIN public.job_postings jp ON jp.job_id = sj.job_id
                           WHERE sj.user_id = u.user_id
                       ),
                       '[]'::json
                   ) AS saved_rows,
                   COALESCE(
                       (
                           SELECT json_agg(
                               json_build_object(
                                   'job_id', fb.job_id,
                                   'feedback', fb.feedback
                               )
                           )
                           FROM public.job_recommendation_feedback fb
                           WHERE fb.user_id = u.user_id
                       ),
                       '[]'::json
                   ) AS feedback_rows
            FROM public.users u
            LEFT JOIN public.user_profiles p ON p.user_id = u.user_id
            WHERE u.user_id = %s AND u.is_active = TRUE
            """,
            (user_id,),
        )
        if row is None:
            return {
                "profile": {},
                "confirmed_skills": [],
                "applied_job_ids": set(),
                "saved_job_ids": set(),
                "saved_roles": set(),
                "feedback_by_job": {},
            }

        profile = {
            "user_id": row["user_id"],
            "full_name": row.get("full_name"),
            "location": row.get("location"),
            "country": row.get("country"),
            "preferred_country": row.get("preferred_country"),
            "preferred_city": row.get("preferred_city"),
            "preferred_role": row.get("preferred_role"),
            "current_job_title": row.get("current_job_title"),
            "years_of_experience": row.get("years_of_experience"),
            "experience_level": row.get("experience_level", "not_specified"),
            "preferred_work_mode": row.get("preferred_work_mode", "unknown"),
        }
        confirmed_skills = list(row.get("confirmed_skills") or [])
        applied_ids = {int(jid) for jid in (row.get("applied_job_ids") or [])}
        saved_rows = list(row.get("saved_rows") or [])
        feedback_rows = list(row.get("feedback_rows") or [])
        return {
            "profile": profile,
            "confirmed_skills": confirmed_skills,
            "applied_job_ids": applied_ids,
            "saved_job_ids": {int(r["job_id"]) for r in saved_rows},
            "saved_roles": {
                str(r["technology_role"]).lower()
                for r in saved_rows
                if r.get("technology_role")
            },
            "feedback_by_job": {int(r["job_id"]): r["feedback"] for r in feedback_rows},
        }

    def _build_ranked_cte(
        self,
        *,
        signals: dict[str, Any],
        country: str | None = None,
        experience_level: str | None = None,
        excluded_job_ids: set[int] | None = None,
        min_score: float = 0.0,
    ) -> tuple[str, list[Any]]:
        profile = signals.get("profile") or {}
        confirmed_skill_ids = [int(s["skill_id"]) for s in (signals.get("confirmed_skills") or [])]
        saved_roles = sorted(str(r).lower() for r in (signals.get("saved_roles") or set()) if r)

        pref_role = (profile.get("preferred_role") or "").strip().lower()
        curr_title = (profile.get("current_job_title") or "").strip().lower()
        user_tokens = _tokenize_title_terms(pref_role, curr_title)
        user_exp = (profile.get("experience_level") or "not_specified").strip().lower()
        user_country = (
            (profile.get("preferred_country") or profile.get("country") or "").strip().lower()
        )
        user_city = (profile.get("preferred_city") or profile.get("location") or "").strip().lower()

        where_clauses = ["jp.is_active = TRUE"]
        where_params: list[Any] = []
        if country:
            where_clauses.append("UPPER(COALESCE(loc.country_code, '')) = %s")
            where_params.append(country.strip().upper())
        if experience_level:
            where_clauses.append("jp.experience_level = %s")
            where_params.append(experience_level.strip().lower())
        if excluded_job_ids:
            where_clauses.append("NOT (jp.job_id = ANY(%s::bigint[]))")
            where_params.append(sorted(excluded_job_ids))

        where_sql = " AND ".join(where_clauses)
        user_exp_sql = _EXP_CASE_SQL.format(expr="%s")
        job_exp_sql = _EXP_CASE_SQL.format(expr="bj.experience_level")

        cte_sql = f"""
            WITH base_jobs AS (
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
            ),
            job_skill_counts AS (
                SELECT js.job_id,
                       COUNT(DISTINCT s.skill_id)::int AS total_skills,
                       COUNT(DISTINCT s.skill_id) FILTER (
                           WHERE s.skill_id = ANY(%s::bigint[])
                       )::int AS matched_skills
                FROM public.job_skills js
                JOIN public.skills s ON s.skill_id = js.skill_id AND s.is_active = TRUE
                GROUP BY js.job_id
            ),
            raw_components AS (
                SELECT bj.*,
                       CASE
                           WHEN COALESCE(jsc.total_skills, 0) > 0 THEN
                               (jsc.matched_skills::numeric / jsc.total_skills::numeric) * 100.0
                           ELSE 0.0
                       END AS match_pct_raw,
                       CASE
                           WHEN %s <> '' AND (
                               POSITION(%s IN LOWER(bj.title)) > 0
                               OR POSITION(%s IN LOWER(COALESCE(bj.technology_role, ''))) > 0
                           ) THEN 20.0
                           WHEN cardinality(%s::text[]) > 0 THEN
                               (
                                   (
                                       SELECT COUNT(*)::numeric
                                       FROM unnest(%s::text[]) AS ut(tok)
                                       WHERE LOWER(bj.title || ' ' || COALESCE(bj.technology_role, ''))
                                             ~ ('\\m' || ut.tok || '\\M')
                                   ) / cardinality(%s::text[])::numeric
                               ) * 20.0
                           ELSE 0.0
                       END AS title_pts_raw,
                       (
                           CASE
                               WHEN {user_exp_sql} IS NULL OR {job_exp_sql} IS NULL THEN 7.5
                               WHEN {user_exp_sql} = {job_exp_sql} THEN 15.0
                               WHEN ABS({user_exp_sql} - {job_exp_sql}) = 1 THEN 10.0
                               ELSE 0.0
                           END
                           + CASE
                               WHEN LOWER(COALESCE(bj.work_mode, '')) = 'remote' THEN 10.0
                               WHEN %s <> '' AND POSITION(%s IN LOWER(bj.location_label)) > 0 THEN 10.0
                               WHEN %s <> '' AND (
                                   %s = LOWER(bj.country_code)
                                   OR POSITION(%s IN LOWER(bj.location_label)) > 0
                               ) THEN 8.0
                               WHEN %s = '' AND %s = '' THEN 5.0
                               ELSE 0.0
                           END
                           + LEAST(
                               5.0,
                               CASE
                                   WHEN cardinality(%s::text[]) > 0
                                        AND LOWER(COALESCE(bj.technology_role, '')) = ANY(%s::text[])
                                   THEN 3.0
                                   ELSE 0.0
                               END
                               + CASE
                                   WHEN bj.posted_date IS NOT NULL
                                        AND ((CURRENT_TIMESTAMP AT TIME ZONE 'UTC')::date - bj.posted_date) <= 7
                                   THEN 2.0
                                   WHEN bj.posted_date IS NOT NULL
                                        AND ((CURRENT_TIMESTAMP AT TIME ZONE 'UTC')::date - bj.posted_date) <= 14
                                   THEN 1.0
                                   ELSE 0.0
                               END
                           )
                       ) AS other_pts
                FROM base_jobs bj
                LEFT JOIN job_skill_counts jsc ON jsc.job_id = bj.job_id
            ),
            scored_parts AS (
                SELECT rc.*,
                       CASE
                           WHEN rc.match_pct_raw > 0 THEN
                               {_sql_round_half_to_even_1(f"({_sql_round_half_to_even_1('rc.match_pct_raw')} / 100.0) * 50.0")}
                           ELSE 0.0
                       END AS skill_pts,
                       LEAST(20.0, {_sql_round_half_to_even_1('rc.title_pts_raw')}) AS title_pts
                FROM raw_components rc
            ),
            scored AS (
                SELECT sp.job_id,
                       sp.title,
                       sp.technology_role,
                       sp.company_name,
                       sp.location_label,
                       sp.country_code,
                       sp.work_mode,
                       sp.employment_type,
                       sp.experience_level,
                       sp.posted_date,
                       sp.first_seen_at,
                       sp.job_url,
                       LEAST(
                           100.0,
                           {_sql_round_half_to_even_1('sp.skill_pts + sp.title_pts + sp.other_pts')}
                       )::float AS recommendation_score
                FROM scored_parts sp
            ),
            filtered AS (
                SELECT *
                FROM scored
                WHERE recommendation_score >= %s
            )
        """
        params: list[Any] = [
            *where_params,
            confirmed_skill_ids,
            pref_role,
            pref_role,
            pref_role,
            user_tokens,
            user_tokens,
            user_tokens,
            user_exp,
            user_exp,
            user_exp,
            user_city,
            user_city,
            user_country,
            user_country,
            user_country,
            user_country,
            user_city,
            saved_roles,
            saved_roles,
            float(min_score),
        ]
        return cte_sql, params

    async def list_ranked_recommendations(
        self,
        *,
        signals: dict[str, Any],
        country: str | None = None,
        experience_level: str | None = None,
        excluded_job_ids: set[int] | None = None,
        min_score: float = 0.0,
        sort: str = "score_desc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int, dict[int, list[dict[str, Any]]]]:
        """Filter, score, sort, and paginate recommendations inside PostgreSQL."""
        cte_sql, cte_params = self._build_ranked_cte(
            signals=signals,
            country=country,
            experience_level=experience_level,
            excluded_job_ids=excluded_job_ids,
            min_score=min_score,
        )
        order_sql = (
            "posted_date DESC NULLS LAST, recommendation_score DESC, job_id DESC"
            if sort == "newest"
            else "recommendation_score DESC, posted_date DESC NULLS LAST, job_id DESC"
        )
        outer_order_sql = (
            "p.posted_date DESC NULLS LAST, p.recommendation_score DESC, p.job_id DESC"
            if sort == "newest"
            else "p.recommendation_score DESC, p.posted_date DESC NULLS LAST, p.job_id DESC"
        )
        offset = (page - 1) * page_size
        rows = await self.fetch_all(
            f"""
            {cte_sql},
            paged AS (
                SELECT *
                FROM filtered
                ORDER BY {order_sql}
                LIMIT %s OFFSET %s
            )
            SELECT p.*,
                   tc.total_count
            FROM (SELECT COUNT(*)::int AS total_count FROM filtered) tc
            LEFT JOIN paged p ON TRUE
            ORDER BY {outer_order_sql}
            """,
            tuple([*cte_params, page_size, offset]),
        )
        total = int(rows[0]["total_count"]) if rows else 0
        item_rows = [r for r in rows if r.get("job_id") is not None]
        job_ids = [int(r["job_id"]) for r in item_rows]
        skills_map = await self.get_skills_for_jobs(job_ids)
        return item_rows, total, skills_map

    async def get_summary_recommendations(
        self,
        *,
        signals: dict[str, Any],
        excluded_job_ids: set[int] | None = None,
        top_limit: int = 5,
    ) -> tuple[list[dict[str, Any]], int, int, float, dict[int, list[dict[str, Any]]]]:
        """Compute summary counts and top-N recommendations inside PostgreSQL."""
        cte_sql, cte_params = self._build_ranked_cte(
            signals=signals,
            excluded_job_ids=excluded_job_ids,
            min_score=0.0,
        )
        rows = await self.fetch_all(
            f"""
            {cte_sql}
            SELECT *,
                   COUNT(*) OVER()::int AS total_count,
                   COUNT(*) FILTER (WHERE recommendation_score >= 70.0) OVER()::int AS high_fit_count,
                   COALESCE(ROUND(AVG(recommendation_score) OVER()::numeric, 1), 0.0)::float AS avg_score
            FROM filtered
            ORDER BY recommendation_score DESC, posted_date DESC NULLS LAST, job_id DESC
            LIMIT %s
            """,
            tuple([*cte_params, top_limit]),
        )
        if not rows:
            return [], 0, 0, 0.0, {}
        total = int(rows[0]["total_count"])
        high_fit = int(rows[0]["high_fit_count"])
        avg_score = float(rows[0]["avg_score"])
        job_ids = [int(r["job_id"]) for r in rows]
        skills_map = await self.get_skills_for_jobs(job_ids)
        return rows, total, high_fit, avg_score, skills_map

    async def list_candidate_jobs(
        self,
        *,
        country: str | None = None,
        experience_level: str | None = None,
        excluded_job_ids: set[int] | None = None,
        limit: int = 200,
    ) -> tuple[list[dict[str, Any]], dict[int, list[dict[str, Any]]]]:
        """Bounded candidate-job query retained for backward compatibility."""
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
        params.append(limit)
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
            LIMIT %s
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
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    "SELECT 1 FROM public.job_postings WHERE job_id = %s",
                    (job_id,),
                )
                if await cur.fetchone() is None:
                    return None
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
                return await cur.fetchone()

"""PostgreSQL repository for Career Intelligence modules."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from psycopg.rows import dict_row

from app.repositories.base import BaseRepository


class CareerIntelligenceRepository(BaseRepository):
    """Parameterized, bounded SQL access for Career Intelligence."""

    def __init__(self, conn: Any) -> None:
        super().__init__(conn)

    async def get_readiness_inputs(self, user_id: str) -> dict[str, Any]:
        """Fetch user profile, skill counts, resume status, and recent activity in 1 query."""
        row = await self.fetch_one(
            """
            SELECT u.user_id,
                   p.profile_id IS NOT NULL AS has_profile,
                   p.preferred_role,
                   p.headline,
                   p.bio,
                   p.country,
                   p.preferred_country,
                   COALESCE(p.experience_level, 'not_specified') AS experience_level,
                   COALESCE(
                       (
                           SELECT array_agg(us.skill_id ORDER BY us.skill_id)
                           FROM public.user_skills us
                           JOIN public.skills s ON s.skill_id = us.skill_id AND s.is_active = TRUE
                           WHERE us.user_id = u.user_id AND us.status = 'confirmed'
                       ),
                       ARRAY[]::bigint[]
                   ) AS confirmed_skill_ids,
                   (
                       SELECT COUNT(*)::int
                       FROM public.user_skills us
                       JOIN public.skills s ON s.skill_id = us.skill_id AND s.is_active = TRUE
                       WHERE us.user_id = u.user_id AND us.status = 'pending_review'
                   ) AS pending_skills_count,
                   EXISTS (
                       SELECT 1
                       FROM public.user_resumes ur
                       WHERE ur.user_id = u.user_id
                         AND ur.deleted_at IS NULL
                         AND ur.processing_status = 'completed'
                   ) AS has_completed_resume,
                   (
                       SELECT COUNT(*)::int
                       FROM public.job_applications ja
                       WHERE ja.user_id = u.user_id
                         AND ja.updated_at >= CURRENT_TIMESTAMP - INTERVAL '14 days'
                   ) AS recent_applications_count,
                   (
                       SELECT COUNT(*)::int
                       FROM public.saved_jobs sj
                       WHERE sj.user_id = u.user_id
                         AND sj.saved_at >= CURRENT_TIMESTAMP - INTERVAL '14 days'
                   ) AS recent_saved_count,
                   (
                       SELECT MAX(f.date_key) FROM public.fact_job_postings f
                   ) AS latest_snapshot_date
            FROM public.users u
            LEFT JOIN public.user_profiles p ON p.user_id = u.user_id
            WHERE u.user_id = %s AND u.is_active = TRUE
            """,
            (user_id,),
        )
        return row or {}

    async def get_market_alignment_summary(
        self,
        *,
        confirmed_skill_ids: list[int],
        preferred_role: str | None = None,
        experience_level: str | None = None,
        country: str | None = None,
        sample_limit: int = 50,
    ) -> tuple[float | None, int]:
        """Compute average skill-match % across a bounded sample of relevant active jobs in SQL."""
        if not confirmed_skill_ids:
            return None, 0

        clauses = ["jp.is_active = TRUE"]
        params: list[Any] = []
        if country and len(country.strip()) == 2:
            clauses.append("UPPER(COALESCE(loc.country_code, '')) = %s")
            params.append(country.strip().upper())
        if experience_level and experience_level != "not_specified":
            clauses.append("jp.experience_level = %s")
            params.append(experience_level.strip().lower())
        if preferred_role and preferred_role.strip():
            role_pattern = f"%{preferred_role.strip()}%"
            clauses.append("(jp.title ILIKE %s OR COALESCE(jp.technology_role, '') ILIKE %s)")
            params.extend([role_pattern, role_pattern])

        where_sql = " AND ".join(clauses)
        row = await self.fetch_one(
            f"""
            WITH candidate_jobs AS (
                SELECT jp.job_id
                FROM public.job_postings jp
                LEFT JOIN public.locations loc ON loc.location_id = jp.location_id
                WHERE {where_sql}
                ORDER BY COALESCE(jp.posted_date, (jp.first_seen_at AT TIME ZONE 'UTC')::date) DESC,
                         jp.job_id DESC
                LIMIT %s
            ),
            per_job AS (
                SELECT cj.job_id,
                       (
                           COUNT(DISTINCT s.skill_id) FILTER (
                               WHERE s.skill_id = ANY(%s::bigint[])
                           )::numeric
                           / COUNT(DISTINCT s.skill_id)::numeric
                       ) * 100.0 AS match_pct
                FROM candidate_jobs cj
                JOIN public.job_skills js ON js.job_id = cj.job_id
                JOIN public.skills s ON s.skill_id = js.skill_id AND s.is_active = TRUE
                GROUP BY cj.job_id
                HAVING COUNT(DISTINCT s.skill_id) > 0
            )
            SELECT ROUND(AVG(match_pct)::numeric, 1)::float AS avg_match_pct,
                   COUNT(*)::int AS matched_jobs_count
            FROM per_job
            """,
            tuple([*params, sample_limit, confirmed_skill_ids]),
        )
        if not row or not row.get("matched_jobs_count"):
            return None, 0
        return float(row["avg_match_pct"]), int(row["matched_jobs_count"])

    async def list_week_missions(self, user_id: str, week_start: date) -> list[dict[str, Any]]:
        return await self.fetch_all(
            """
            SELECT mission_id::text AS mission_id,
                   week_start,
                   mission_code,
                   title,
                   description,
                   target_value,
                   status,
                   completed_at
            FROM public.career_missions
            WHERE user_id = %s AND week_start = %s
            ORDER BY created_at ASC, mission_code ASC
            """,
            (user_id, week_start),
        )

    async def provision_missions(
        self,
        *,
        user_id: str,
        week_start: date,
        specs: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Idempotently provision weekly missions using ON CONFLICT DO NOTHING."""
        if specs:
            async with self._conn.transaction():
                async with self._conn.cursor() as cur:
                    for spec in specs:
                        await cur.execute(
                            """
                            INSERT INTO public.career_missions (
                                user_id,
                                week_start,
                                mission_code,
                                title,
                                description,
                                target_value,
                                status
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, 'active')
                            ON CONFLICT (user_id, week_start, mission_code) DO NOTHING
                            """,
                            (
                                user_id,
                                week_start,
                                spec["mission_code"],
                                spec["title"],
                                spec.get("description"),
                                int(spec["target_value"]),
                            ),
                        )
        return await self.list_week_missions(user_id, week_start)

    async def update_mission_completions(
        self, *, user_id: str, mission_ids: list[str]
    ) -> None:
        if not mission_ids:
            return
        async with self._conn.transaction():
            async with self._conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.career_missions
                    SET status = 'completed',
                        completed_at = COALESCE(completed_at, CURRENT_TIMESTAMP),
                        updated_at = CURRENT_TIMESTAMP
                    WHERE user_id = %s
                      AND mission_id = ANY(%s::uuid[])
                      AND status = 'active'
                    """,
                    (user_id, mission_ids),
                )

    async def dismiss_mission(
        self, *, user_id: str, mission_id: str
    ) -> dict[str, Any] | None:
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    UPDATE public.career_missions
                    SET status = 'dismissed',
                        updated_at = CURRENT_TIMESTAMP
                    WHERE mission_id = %s::uuid
                      AND user_id = %s
                      AND status = 'active'
                    RETURNING mission_id::text AS mission_id, status
                    """,
                    (mission_id, user_id),
                )
                return await cur.fetchone()

    async def get_mission_progress_facts(
        self, *, user_id: str, week_start: date, week_end: date
    ) -> dict[str, Any]:
        """Compute live DB progress counters for mission evaluation in 1 query."""
        row = await self.fetch_one(
            """
            SELECT (
                       CASE WHEN p.preferred_role IS NOT NULL AND TRIM(p.preferred_role) <> '' THEN 1 ELSE 0 END
                       + CASE WHEN COALESCE(p.experience_level, 'not_specified') <> 'not_specified' THEN 1 ELSE 0 END
                       + CASE WHEN COALESCE(p.preferred_country, p.country) IS NOT NULL
                                   AND TRIM(COALESCE(p.preferred_country, p.country)) <> '' THEN 1 ELSE 0 END
                       + CASE WHEN p.headline IS NOT NULL AND TRIM(p.headline) <> '' THEN 1 ELSE 0 END
                   )::int AS profile_fields_filled,
                   (
                       SELECT COUNT(*)::int
                       FROM public.user_skills us
                       JOIN public.skills s ON s.skill_id = us.skill_id AND s.is_active = TRUE
                       WHERE us.user_id = u.user_id AND us.status = 'confirmed'
                   ) AS confirmed_skills_count,
                   (
                       SELECT COUNT(*)::int
                       FROM public.user_skills us
                       JOIN public.skills s ON s.skill_id = us.skill_id AND s.is_active = TRUE
                       WHERE us.user_id = u.user_id AND us.status = 'pending_review'
                   ) AS pending_skills_count,
                   (
                       SELECT COUNT(*)::int
                       FROM public.user_resumes ur
                       WHERE ur.user_id = u.user_id
                         AND ur.deleted_at IS NULL
                         AND ur.processing_status = 'completed'
                   ) AS completed_resumes_count,
                   (
                       SELECT COUNT(*)::int
                       FROM public.job_applications ja
                       WHERE ja.user_id = u.user_id
                         AND (ja.created_at AT TIME ZONE 'UTC')::date BETWEEN %s AND %s
                   ) AS weekly_applications_count,
                   (
                       SELECT COUNT(*)::int
                       FROM public.saved_jobs sj
                       WHERE sj.user_id = u.user_id
                         AND (sj.saved_at AT TIME ZONE 'UTC')::date BETWEEN %s AND %s
                   ) AS weekly_saved_count
            FROM public.users u
            LEFT JOIN public.user_profiles p ON p.user_id = u.user_id
            WHERE u.user_id = %s AND u.is_active = TRUE
            """,
            (week_start, week_end, week_start, week_end, user_id),
        )
        return row or {}

    async def get_skill_demand_radar(
        self,
        *,
        user_id: str,
        country: str | None = None,
        role: str | None = None,
        limit: int = 15,
    ) -> dict[str, Any]:
        """Fetch top market skill demand from latest & prior snapshots with user skill status."""
        snap_rows = await self.fetch_all(
            """
            SELECT DISTINCT date_key
            FROM public.fact_job_postings
            ORDER BY date_key DESC
            LIMIT 2
            """
        )
        if not snap_rows:
            return {
                "snapshot_date": None,
                "comparison_snapshot_date": None,
                "population_jobs": 0,
                "items": [],
            }

        latest_date: date = snap_rows[0]["date_key"]
        prev_date: date | None = snap_rows[1]["date_key"] if len(snap_rows) > 1 else None

        shared_clauses: list[str] = []
        shared_params: list[Any] = []
        if country and len(country.strip()) == 2:
            shared_clauses.append("UPPER(TRIM(f.country_code)) = %s")
            shared_params.append(country.strip().upper())
        if role and role.strip():
            shared_clauses.append("LOWER(dr.role_name) LIKE %s")
            shared_params.append(f"%{role.strip().lower()}%")

        extra_where = (" AND " + " AND ".join(shared_clauses)) if shared_clauses else ""

        if prev_date is not None:
            items = await self.fetch_all(
                f"""
                WITH pop AS (
                    SELECT COUNT(DISTINCT f.job_id)::int AS population_jobs
                    FROM public.fact_job_postings f
                    JOIN public.dim_role dr ON dr.role_id = f.role_id
                    WHERE f.date_key = %s{extra_where}
                ),
                skill_agg AS (
                    SELECT ds.skill_id,
                           ds.skill_name,
                           ds.category,
                           COUNT(DISTINCT f.job_id) FILTER (WHERE f.date_key = %s)::int AS job_count,
                           COUNT(DISTINCT f.job_id) FILTER (WHERE f.date_key = %s)::int AS prev_job_count
                    FROM public.bridge_job_skill b
                    JOIN public.dim_skill ds ON ds.skill_id = b.skill_id
                    JOIN public.fact_job_postings f ON f.fact_id = b.fact_id
                    JOIN public.dim_role dr ON dr.role_id = f.role_id
                    WHERE f.date_key = ANY(%s::date[]){extra_where}
                    GROUP BY ds.skill_id, ds.skill_name, ds.category
                    HAVING COUNT(DISTINCT f.job_id) FILTER (WHERE f.date_key = %s) > 0
                    ORDER BY job_count DESC, ds.skill_name ASC
                    LIMIT %s
                )
                SELECT sa.skill_id,
                       sa.skill_name,
                       sa.category,
                       sa.job_count,
                       sa.prev_job_count,
                       COALESCE(us.status, 'missing') AS user_skill_status,
                       pop.population_jobs
                FROM skill_agg sa
                CROSS JOIN pop
                LEFT JOIN public.user_skills us
                       ON us.user_id = %s AND us.skill_id = sa.skill_id
                ORDER BY sa.job_count DESC, sa.skill_name ASC
                """,
                tuple(
                    [
                        latest_date,
                        *shared_params,
                        latest_date,
                        prev_date,
                        [latest_date, prev_date],
                        *shared_params,
                        latest_date,
                        limit,
                        user_id,
                    ]
                ),
            )
        else:
            items = await self.fetch_all(
                f"""
                WITH pop AS (
                    SELECT COUNT(DISTINCT f.job_id)::int AS population_jobs
                    FROM public.fact_job_postings f
                    JOIN public.dim_role dr ON dr.role_id = f.role_id
                    WHERE f.date_key = %s{extra_where}
                ),
                skill_agg AS (
                    SELECT ds.skill_id,
                           ds.skill_name,
                           ds.category,
                           COUNT(DISTINCT f.job_id)::int AS job_count
                    FROM public.bridge_job_skill b
                    JOIN public.dim_skill ds ON ds.skill_id = b.skill_id
                    JOIN public.fact_job_postings f ON f.fact_id = b.fact_id
                    JOIN public.dim_role dr ON dr.role_id = f.role_id
                    WHERE f.date_key = %s{extra_where}
                    GROUP BY ds.skill_id, ds.skill_name, ds.category
                    ORDER BY job_count DESC, ds.skill_name ASC
                    LIMIT %s
                )
                SELECT sa.skill_id,
                       sa.skill_name,
                       sa.category,
                       sa.job_count,
                       NULL::int AS prev_job_count,
                       COALESCE(us.status, 'missing') AS user_skill_status,
                       pop.population_jobs
                FROM skill_agg sa
                CROSS JOIN pop
                LEFT JOIN public.user_skills us
                       ON us.user_id = %s AND us.skill_id = sa.skill_id
                ORDER BY sa.job_count DESC, sa.skill_name ASC
                """,
                tuple([latest_date, *shared_params, latest_date, *shared_params, limit, user_id]),
            )

        population_jobs = int(items[0]["population_jobs"]) if items else 0
        return {
            "snapshot_date": latest_date,
            "comparison_snapshot_date": prev_date,
            "population_jobs": population_jobs,
            "items": items,
        }

    async def get_progress_timeline(
        self, *, user_id: str, days: int = 90
    ) -> dict[str, Any]:
        """Return recorded readiness snapshots and real user activity events within N days."""
        snapshots = await self.fetch_all(
            """
            SELECT snapshot_date,
                   overall_score::float AS overall_score,
                   confirmed_skills_count
            FROM public.career_readiness_snapshots
            WHERE user_id = %s
              AND snapshot_date >= ((CURRENT_TIMESTAMP AT TIME ZONE 'UTC')::date - %s::int)
            ORDER BY snapshot_date ASC
            LIMIT 365
            """,
            (user_id, days),
        )
        events = await self.fetch_all(
            """
            SELECT event_type, title, detail, occurred_at
            FROM (
                SELECT 'resume_uploaded' AS event_type,
                       'Resume uploaded' AS title,
                       original_filename AS detail,
                       created_at AS occurred_at
                FROM public.user_resumes
                WHERE user_id = %s AND deleted_at IS NULL

                UNION ALL

                SELECT 'skill_confirmed' AS event_type,
                       'Skill confirmed: ' || s.name AS title,
                       us.source AS detail,
                       us.updated_at AS occurred_at
                FROM public.user_skills us
                JOIN public.skills s ON s.skill_id = us.skill_id
                WHERE us.user_id = %s AND us.status = 'confirmed'

                UNION ALL

                SELECT 'application_updated' AS event_type,
                       'Application (' || ja.application_status || '): ' || jp.title AS title,
                       NULL::text AS detail,
                       ja.updated_at AS occurred_at
                FROM public.job_applications ja
                JOIN public.job_postings jp ON jp.job_id = ja.job_id
                WHERE ja.user_id = %s

                UNION ALL

                SELECT 'mission_completed' AS event_type,
                       'Mission completed: ' || title AS title,
                       mission_code AS detail,
                       completed_at AS occurred_at
                FROM public.career_missions
                WHERE user_id = %s AND status = 'completed' AND completed_at IS NOT NULL
            ) ev
            WHERE ev.occurred_at >= CURRENT_TIMESTAMP - (%s::int * INTERVAL '1 day')
            ORDER BY ev.occurred_at DESC
            LIMIT 100
            """,
            (user_id, user_id, user_id, user_id, days),
        )
        return {"snapshots": snapshots, "events": events}

    async def list_weekly_reports(
        self, *, user_id: str, page: int = 1, page_size: int = 12
    ) -> tuple[list[dict[str, Any]], int]:
        offset = (page - 1) * page_size
        rows = await self.fetch_all(
            """
            WITH user_reports AS (
                SELECT report_id::text AS report_id,
                       week_start,
                       week_end,
                       readiness_score::float AS readiness_score,
                       readiness_delta::float AS readiness_delta,
                       new_matching_jobs_count,
                       applications_count,
                       missions_completed_count,
                       created_at
                FROM public.weekly_career_reports
                WHERE user_id = %s
            ),
            paged AS (
                SELECT *
                FROM user_reports
                ORDER BY week_start DESC
                LIMIT %s OFFSET %s
            )
            SELECT p.*, tc.total_count
            FROM (SELECT COUNT(*)::int AS total_count FROM user_reports) tc
            LEFT JOIN paged p ON TRUE
            ORDER BY p.week_start DESC
            """,
            (user_id, page_size, offset),
        )
        total = int(rows[0]["total_count"]) if rows else 0
        items = [r for r in rows if r.get("report_id") is not None]
        return items, total

    async def get_weekly_report(
        self, *, user_id: str, week_start: date
    ) -> dict[str, Any] | None:
        return await self.fetch_one(
            """
            SELECT report_id::text AS report_id,
                   week_start,
                   week_end,
                   readiness_score::float AS readiness_score,
                   readiness_delta::float AS readiness_delta,
                   new_matching_jobs_count,
                   applications_count,
                   missions_completed_count,
                   report_payload,
                   created_at
            FROM public.weekly_career_reports
            WHERE user_id = %s AND week_start = %s
            """,
            (user_id, week_start),
        )

    async def rollback_quietly(self) -> None:
        """Roll back any aborted implicit transaction so batch processing can continue safely."""
        if hasattr(self._conn, "rollback"):
            try:
                await self._conn.rollback()
            except Exception:
                pass

    async def list_active_user_ids_batch(
        self, *, after_user_id: str | None = None, limit: int = 100
    ) -> list[str]:
        """Keyset-paginated active user IDs for bounded batch processing."""
        if after_user_id:
            rows = await self.fetch_all(
                """
                SELECT user_id::text AS user_id
                FROM public.users
                WHERE is_active = TRUE AND user_id > %s::uuid
                ORDER BY user_id ASC
                LIMIT %s
                """,
                (after_user_id, limit),
            )
        else:
            rows = await self.fetch_all(
                """
                SELECT user_id::text AS user_id
                FROM public.users
                WHERE is_active = TRUE
                ORDER BY user_id ASC
                LIMIT %s
                """,
                (limit,),
            )
        return [str(r["user_id"]) for r in rows]

    async def insert_readiness_snapshot_if_absent(
        self,
        *,
        user_id: str,
        snapshot_date: date,
        overall_score: float | None,
        component_scores: dict[str, float | None],
        confirmed_skills_count: int,
    ) -> bool:
        """Idempotently persist one readiness snapshot per user per UTC calendar day."""
        async with self._conn.transaction():
            async with self._conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.career_readiness_snapshots (
                        user_id,
                        snapshot_date,
                        overall_score,
                        profile_score,
                        skill_score,
                        resume_score,
                        market_score,
                        momentum_score,
                        confirmed_skills_count
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (user_id, snapshot_date) DO NOTHING
                    RETURNING snapshot_id
                    """,
                    (
                        user_id,
                        snapshot_date,
                        overall_score,
                        component_scores.get("profile_completeness"),
                        component_scores.get("skill_verification"),
                        component_scores.get("resume_readiness"),
                        component_scores.get("market_alignment"),
                        component_scores.get("application_momentum"),
                        confirmed_skills_count,
                    ),
                )
                return await cur.fetchone() is not None

    async def get_weekly_report_source_data(
        self,
        *,
        user_id: str,
        week_start: date,
        week_end: date,
        confirmed_skill_ids: list[int],
    ) -> dict[str, Any]:
        """Gather genuine weekly metrics and prior-week baseline in 1 bounded query."""
        row = await self.fetch_one(
            """
            SELECT (
                       SELECT COUNT(*)::int
                       FROM public.job_applications ja
                       WHERE ja.user_id = %s
                         AND (ja.created_at AT TIME ZONE 'UTC')::date BETWEEN %s AND %s
                   ) AS applications_count,
                   (
                       SELECT COUNT(*)::int
                       FROM public.career_missions cm
                       WHERE cm.user_id = %s
                         AND cm.week_start = %s
                         AND cm.status = 'completed'
                   ) AS missions_completed_count,
                   (
                       SELECT COUNT(DISTINCT jp.job_id)::int
                       FROM public.job_postings jp
                       JOIN public.job_skills js ON js.job_id = jp.job_id
                       WHERE jp.is_active = TRUE
                         AND (jp.first_seen_at AT TIME ZONE 'UTC')::date BETWEEN %s AND %s
                         AND cardinality(%s::bigint[]) > 0
                         AND js.skill_id = ANY(%s::bigint[])
                   ) AS new_matching_jobs_count,
                   (
                       SELECT COUNT(*)::int
                       FROM public.saved_jobs sj
                       WHERE sj.user_id = %s
                         AND (sj.saved_at AT TIME ZONE 'UTC')::date BETWEEN %s AND %s
                   ) AS jobs_saved_in_week,
                   (
                       SELECT COUNT(*)::int
                       FROM public.user_skills us
                       WHERE us.user_id = %s
                         AND us.status = 'confirmed'
                         AND (us.updated_at AT TIME ZONE 'UTC')::date BETWEEN %s AND %s
                   ) AS skills_confirmed_in_week,
                   (
                       SELECT r.readiness_score::float
                       FROM public.weekly_career_reports r
                       WHERE r.user_id = %s AND r.week_start < %s
                       ORDER BY r.week_start DESC
                       LIMIT 1
                   ) AS prior_report_score,
                   (
                       SELECT s.overall_score::float
                       FROM public.career_readiness_snapshots s
                       WHERE s.user_id = %s AND s.snapshot_date < %s AND s.overall_score IS NOT NULL
                       ORDER BY s.snapshot_date DESC
                       LIMIT 1
                   ) AS prior_snapshot_score,
                   EXISTS (
                       SELECT 1 FROM public.weekly_career_reports r
                       WHERE r.user_id = %s AND r.week_start = %s
                   ) AS report_exists
            """,
            (
                user_id,
                week_start,
                week_end,
                user_id,
                week_start,
                week_start,
                week_end,
                confirmed_skill_ids,
                confirmed_skill_ids,
                user_id,
                week_start,
                week_end,
                user_id,
                week_start,
                week_end,
                user_id,
                week_start,
                user_id,
                week_start,
                user_id,
                week_start,
            ),
        )
        return row or {}

    async def insert_weekly_report_if_absent(
        self,
        *,
        user_id: str,
        week_start: date,
        week_end: date,
        readiness_score: float | None,
        readiness_delta: float | None,
        new_matching_jobs_count: int,
        applications_count: int,
        missions_completed_count: int,
        report_payload: dict[str, Any],
    ) -> bool:
        """Idempotently persist one immutable weekly report per user per ISO week."""
        async with self._conn.transaction():
            async with self._conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.weekly_career_reports (
                        user_id,
                        week_start,
                        week_end,
                        readiness_score,
                        readiness_delta,
                        new_matching_jobs_count,
                        applications_count,
                        missions_completed_count,
                        report_payload
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                    ON CONFLICT (user_id, week_start) DO NOTHING
                    RETURNING report_id
                    """,
                    (
                        user_id,
                        week_start,
                        week_end,
                        readiness_score,
                        readiness_delta,
                        new_matching_jobs_count,
                        applications_count,
                        missions_completed_count,
                        json.dumps(report_payload),
                    ),
                )
                return await cur.fetchone() is not None

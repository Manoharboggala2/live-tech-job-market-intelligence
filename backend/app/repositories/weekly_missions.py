"""PostgreSQL repository for Weekly Learning Missions."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID

from psycopg.rows import dict_row

from app.repositories.base import BaseRepository
from app.services.career_pathway_engine import (
    MarketIntelligenceSnapshot,
    SkillMarketSignal,
)
from app.services.weekly_mission_planner import CandidateTemplate, PlannedWeek


class WeeklyMissionsRepository(BaseRepository):
    """Parameterized, transaction-safe SQL repository for Weekly Learning Missions."""

    def __init__(self, conn: Any) -> None:
        super().__init__(conn)

    async def list_categories(self) -> list[dict[str, Any]]:
        return await self.fetch_all(
            """
            SELECT category_id, slug, name, description, sort_order
            FROM public.learning_categories
            WHERE is_active = TRUE
            ORDER BY sort_order ASC, name ASC
            """
        )

    async def list_technologies(self, category_slug: str | None = None) -> list[dict[str, Any]]:
        clauses = ["lt.is_active = TRUE", "lc.is_active = TRUE"]
        params: list[Any] = []
        if category_slug:
            clauses.append("lc.slug = %s")
            params.append(category_slug.strip().lower())
        where_sql = " AND ".join(clauses)
        return await self.fetch_all(
            f"""
            SELECT lt.technology_id,
                   lt.category_id,
                   lc.slug AS category_slug,
                   lc.name AS category_name,
                   lt.canonical_skill_id,
                   lt.slug,
                   lt.name,
                   lt.description
            FROM public.learning_technologies lt
            JOIN public.learning_categories lc ON lc.category_id = lt.category_id
            WHERE {where_sql}
            ORDER BY lc.sort_order ASC, lt.name ASC
            """,
            tuple(params) if params else None,
        )

    async def get_user_preferences_and_technologies(
        self, user_id: str | UUID
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        pref = await self.fetch_one(
            """
            SELECT user_id, learning_mode, daily_minutes, difficulty_preference, updated_at
            FROM public.user_learning_preferences
            WHERE user_id = %s
            """,
            (str(user_id),),
        )
        techs = await self.fetch_all(
            """
            SELECT ult.technology_id,
                   lt.slug,
                   lt.name,
                   lc.slug AS category_slug,
                   ult.priority
            FROM public.user_learning_technologies ult
            JOIN public.learning_technologies lt ON lt.technology_id = ult.technology_id
            JOIN public.learning_categories lc ON lc.category_id = lt.category_id
            WHERE ult.user_id = %s
              AND lt.is_active = TRUE
            ORDER BY ult.priority DESC, lt.name ASC
            """,
            (str(user_id),),
        )
        return pref, techs

    async def validate_technology_ids(self, technology_ids: list[UUID]) -> set[UUID]:
        if not technology_ids:
            return set()
        rows = await self.fetch_all(
            """
            SELECT technology_id
            FROM public.learning_technologies
            WHERE technology_id = ANY(%s::uuid[])
              AND is_active = TRUE
            """,
            ([str(t) for t in technology_ids],),
        )
        return {UUID(str(r["technology_id"])) for r in rows}

    async def upsert_user_preferences_and_technologies(
        self,
        *,
        user_id: str | UUID,
        learning_mode: str,
        daily_minutes: int,
        difficulty_preference: str,
        selected_technologies: list[tuple[UUID, int]],
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        uid = str(user_id)
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await self._execute_timed(
                    cur,
                    """
                    INSERT INTO public.user_learning_preferences (
                        user_id, learning_mode, daily_minutes, difficulty_preference
                    )
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (user_id) DO UPDATE SET
                        learning_mode         = EXCLUDED.learning_mode,
                        daily_minutes         = EXCLUDED.daily_minutes,
                        difficulty_preference = EXCLUDED.difficulty_preference,
                        updated_at            = CURRENT_TIMESTAMP
                    RETURNING user_id, learning_mode, daily_minutes, difficulty_preference, updated_at
                    """,
                    (uid, learning_mode, daily_minutes, difficulty_preference),
                )
                pref_row = await cur.fetchone()

                await self._execute_timed(
                    cur,
                    "DELETE FROM public.user_learning_technologies WHERE user_id = %s",
                    (uid,),
                )
                for tech_id, priority in selected_technologies:
                    await self._execute_timed(
                        cur,
                        """
                        INSERT INTO public.user_learning_technologies (user_id, technology_id, priority)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (user_id, technology_id) DO UPDATE SET
                            priority = EXCLUDED.priority
                        """,
                        (uid, str(tech_id), priority),
                    )

        _, techs = await self.get_user_preferences_and_technologies(uid)
        return dict(pref_row or {}), techs

    async def list_catalogue(
        self,
        *,
        category_slug: str | None = None,
        technology_slug: str | None = None,
        difficulty: str | None = None,
        mission_type: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        clauses = ["mt.is_active = TRUE", "lc.is_active = TRUE", "lt.is_active = TRUE"]
        params: list[Any] = []

        if category_slug:
            clauses.append("lc.slug = %s")
            params.append(category_slug.strip().lower())
        if technology_slug:
            clauses.append("lt.slug = %s")
            params.append(technology_slug.strip().lower())
        if difficulty:
            clauses.append("mt.difficulty = %s")
            params.append(difficulty.strip().lower())
        if mission_type:
            clauses.append("mt.mission_type = %s")
            params.append(mission_type.strip().lower())
        if search and search.strip():
            escaped = (
                search.strip()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            pattern = f"%{escaped}%"
            clauses.append("(mt.title ILIKE %s ESCAPE '\\' OR mt.description ILIKE %s ESCAPE '\\')")
            params.extend([pattern, pattern])

        where_sql = " AND ".join(clauses)
        offset = (page - 1) * page_size

        rows = await self.fetch_all(
            f"""
            SELECT mt.template_id,
                   mt.slug,
                   lc.slug AS category_slug,
                   lc.name AS category_name,
                   lt.slug AS technology_slug,
                   lt.name AS technology_name,
                   lt.canonical_skill_id,
                   mt.title,
                   mt.description,
                   mt.mission_type,
                   mt.difficulty,
                   mt.estimated_minutes,
                   mt.evaluation_mode,
                   mt.is_weekly_project
            FROM public.mission_templates mt
            JOIN public.learning_categories lc ON lc.category_id = mt.category_id
            JOIN public.learning_technologies lt ON lt.technology_id = mt.technology_id
            WHERE {where_sql}
            ORDER BY lc.sort_order ASC,
                     CASE mt.difficulty WHEN 'beginner' THEN 1 WHEN 'intermediate' THEN 2 ELSE 3 END,
                     mt.estimated_minutes ASC,
                     mt.slug ASC
            LIMIT %s OFFSET %s
            """,
            tuple([*params, page_size, offset]),
        )
        total = await self.fetch_val(
            f"""
            SELECT COUNT(*)::int
            FROM public.mission_templates mt
            JOIN public.learning_categories lc ON lc.category_id = mt.category_id
            JOIN public.learning_technologies lt ON lt.technology_id = mt.technology_id
            WHERE {where_sql}
            """,
            tuple(params) if params else None,
        )
        return rows, int(total or 0)

    async def get_template_by_slug(self, slug: str) -> dict[str, Any] | None:
        return await self.fetch_one(
            """
            SELECT mt.template_id,
                   mt.slug,
                   lc.slug AS category_slug,
                   lc.name AS category_name,
                   lt.slug AS technology_slug,
                   lt.name AS technology_name,
                   lt.canonical_skill_id,
                   mt.title,
                   mt.description,
                   mt.mission_type,
                   mt.difficulty,
                   mt.estimated_minutes,
                   mt.learning_objectives,
                   mt.prerequisites,
                   mt.instructions_md,
                   mt.hints,
                   mt.resources,
                   mt.acceptance_criteria,
                   mt.evaluation_mode,
                   mt.evaluation_config,
                   mt.is_weekly_project
            FROM public.mission_templates mt
            JOIN public.learning_categories lc ON lc.category_id = mt.category_id
            JOIN public.learning_technologies lt ON lt.technology_id = mt.technology_id
            WHERE mt.slug = %s
              AND mt.is_active = TRUE
              AND lc.is_active = TRUE
              AND lt.is_active = TRUE
            """,
            (slug.strip().lower(),),
        )

    async def get_planner_context(self, user_id: str | UUID) -> dict[str, Any]:
        uid = str(user_id)
        profile = await self.fetch_one(
            """
            SELECT p.preferred_role,
                   COALESCE(p.experience_level, 'not_specified') AS experience_level,
                   COALESCE(
                       (
                           SELECT array_agg(us.skill_id ORDER BY us.skill_id)
                           FROM public.user_skills us
                           JOIN public.skills s ON s.skill_id = us.skill_id AND s.is_active = TRUE
                           WHERE us.user_id = %s AND us.status = 'confirmed'
                       ),
                       ARRAY[]::bigint[]
                   ) AS confirmed_skill_ids,
                   COALESCE(
                       (
                           SELECT array_agg(s.name ORDER BY s.name)
                           FROM public.user_skills us
                           JOIN public.skills s ON s.skill_id = us.skill_id AND s.is_active = TRUE
                           WHERE us.user_id = %s AND us.status = 'confirmed'
                       ),
                       ARRAY[]::text[]
                   ) AS confirmed_skill_names
            FROM public.users u
            LEFT JOIN public.user_profiles p ON p.user_id = u.user_id
            WHERE u.user_id = %s AND u.is_active = TRUE
            """,
            (uid, uid, uid),
        )
        demand_rows = await self.fetch_all(
            """
            SELECT js.skill_id, COUNT(*)::int AS demand_count
            FROM public.job_skills js
            JOIN public.job_postings jp ON jp.job_id = js.job_id AND jp.is_active = TRUE
            JOIN public.skills s ON s.skill_id = js.skill_id AND s.is_active = TRUE
            GROUP BY js.skill_id
            ORDER BY demand_count DESC, js.skill_id ASC
            LIMIT 25
            """
        )
        recent_completed = await self.fetch_all(
            """
            SELECT DISTINCT template_id
            FROM public.mission_assignments
            WHERE user_id = %s
              AND status IN ('verified', 'self_completed')
              AND scheduled_date >= CURRENT_DATE - INTERVAL '28 days'
            """,
            (uid,),
        )
        perf = await self.fetch_one(
            """
            SELECT COUNT(*) FILTER (WHERE evaluation_status = 'passed')::int AS verified_count,
                   AVG(score) FILTER (WHERE evaluation_status = 'passed')::float AS avg_verified_score,
                   COUNT(*) FILTER (WHERE evaluation_status = 'failed')::int AS failed_attempts_count
            FROM public.mission_submissions
            WHERE user_id = %s
            """,
            (uid,),
        )
        return {
            "profile": profile or {},
            "market_demand_skill_ids": [int(r["skill_id"]) for r in demand_rows],
            "recent_completed_template_ids": {
                UUID(str(r["template_id"])) for r in recent_completed
            },
            "performance": perf or {},
        }

    async def list_active_candidate_templates(self) -> list[CandidateTemplate]:
        rows = await self.fetch_all(
            """
            SELECT mt.template_id,
                   mt.slug,
                   lc.slug AS category_slug,
                   lc.name AS category_name,
                   mt.technology_id,
                   lt.slug AS technology_slug,
                   lt.name AS technology_name,
                   lt.canonical_skill_id,
                   mt.title,
                   mt.description,
                   mt.mission_type,
                   mt.difficulty,
                   mt.estimated_minutes,
                   mt.learning_objectives,
                   mt.prerequisites,
                   mt.is_weekly_project,
                   mt.evaluation_mode
            FROM public.mission_templates mt
            JOIN public.learning_categories lc ON lc.category_id = mt.category_id
            JOIN public.learning_technologies lt ON lt.technology_id = mt.technology_id
            WHERE mt.is_active = TRUE
              AND lc.is_active = TRUE
              AND lt.is_active = TRUE
            ORDER BY mt.slug ASC
            """
        )
        return [
            CandidateTemplate(
                template_id=UUID(str(r["template_id"])),
                slug=r["slug"],
                category_slug=r["category_slug"],
                category_name=r["category_name"],
                technology_id=UUID(str(r["technology_id"])),
                technology_slug=r["technology_slug"],
                technology_name=r["technology_name"],
                canonical_skill_id=r["canonical_skill_id"],
                title=r["title"],
                description=r["description"],
                mission_type=r["mission_type"],
                difficulty=r["difficulty"],
                estimated_minutes=int(r["estimated_minutes"]),
                learning_objectives=list(r.get("learning_objectives") or []),
                prerequisites=list(r.get("prerequisites") or []),
                is_weekly_project=bool(r["is_weekly_project"]),
                evaluation_mode=str(r.get("evaluation_mode") or "structured_rubric"),
            )
            for r in rows
        ]

    async def get_plan_with_assignments(
        self, user_id: str | UUID, week_start: date
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        uid = str(user_id)
        plan = await self.fetch_one(
            """
            SELECT plan_id, user_id, week_start, week_end, daily_minutes,
                   learning_mode, weekly_objectives, joined_midweek
            FROM public.weekly_learning_plans
            WHERE user_id = %s AND week_start = %s
            """,
            (uid, week_start),
        )
        if plan is None:
            return None, []
        assignments = await self.fetch_all(
            """
            SELECT ma.assignment_id,
                   ma.plan_id,
                   ma.template_id,
                   mt.slug,
                   mt.title,
                   mt.description,
                   lc.slug AS category_slug,
                   lt.slug AS technology_slug,
                   lt.name AS technology_name,
                   mt.mission_type,
                   mt.difficulty,
                   mt.estimated_minutes,
                   mt.evaluation_mode,
                   ma.scheduled_date,
                   ma.day_index,
                   ma.is_weekly_project,
                   ma.source_reason,
                   ma.status,
                   ma.attempts_count,
                   ma.completed_at,
                   mt.learning_objectives
            FROM public.mission_assignments ma
            JOIN public.mission_templates mt ON mt.template_id = ma.template_id
            JOIN public.learning_categories lc ON lc.category_id = mt.category_id
            JOIN public.learning_technologies lt ON lt.technology_id = mt.technology_id
            WHERE ma.plan_id = %s AND ma.user_id = %s
            ORDER BY ma.day_index ASC, ma.is_weekly_project ASC, ma.created_at ASC
            """,
            (str(plan["plan_id"]), uid),
        )
        return plan, assignments

    async def create_or_get_weekly_plan_atomic(
        self,
        *,
        user_id: str | UUID,
        planned: PlannedWeek,
        daily_minutes: int,
        learning_mode: str,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        uid = str(user_id)
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                # Expire incomplete assignments from prior weeks on rollover
                await self._execute_timed(
                    cur,
                    """
                    UPDATE public.mission_assignments
                    SET status = 'expired',
                        updated_at = CURRENT_TIMESTAMP
                    WHERE user_id = %s
                      AND scheduled_date < %s
                      AND status IN ('assigned', 'in_progress')
                    """,
                    (uid, planned.week_start),
                )

                await self._execute_timed(
                    cur,
                    """
                    INSERT INTO public.weekly_learning_plans (
                        user_id, week_start, week_end, daily_minutes,
                        learning_mode, weekly_objectives, joined_midweek
                    )
                    VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s)
                    ON CONFLICT (user_id, week_start) DO NOTHING
                    RETURNING plan_id
                    """,
                    (
                        uid,
                        planned.week_start,
                        planned.week_end,
                        daily_minutes,
                        learning_mode,
                        json.dumps(planned.weekly_objectives),
                        planned.joined_midweek,
                    ),
                )
                inserted = await cur.fetchone()
                if inserted is not None:
                    plan_id = str(inserted["plan_id"])
                    for item in planned.assignments:
                        await self._execute_timed(
                            cur,
                            """
                            INSERT INTO public.mission_assignments (
                                plan_id, user_id, template_id, scheduled_date,
                                day_index, is_weekly_project, source_reason, status
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, 'assigned')
                            ON CONFLICT (plan_id, template_id) DO NOTHING
                            """,
                            (
                                plan_id,
                                uid,
                                str(item.template.template_id),
                                item.scheduled_date,
                                item.day_index,
                                item.is_weekly_project,
                                item.source_reason,
                            ),
                        )

        plan, assignments = await self.get_plan_with_assignments(uid, planned.week_start)
        assert plan is not None
        return plan, assignments

    async def get_assignment_detail_for_user(
        self, user_id: str | UUID, assignment_id: str | UUID
    ) -> dict[str, Any] | None:
        return await self.fetch_one(
            """
            SELECT ma.assignment_id,
                   ma.plan_id,
                   ma.template_id,
                   mt.slug,
                   mt.title,
                   mt.description,
                   lc.slug AS category_slug,
                   lt.slug AS technology_slug,
                   lt.name AS technology_name,
                   lt.canonical_skill_id,
                   mt.mission_type,
                   mt.difficulty,
                   mt.estimated_minutes,
                   mt.evaluation_mode,
                   mt.evaluation_config,
                   ma.scheduled_date,
                   ma.day_index,
                   ma.is_weekly_project,
                   ma.source_reason,
                   ma.status,
                   ma.attempts_count,
                   ma.completed_at,
                   mt.learning_objectives,
                   mt.prerequisites,
                   mt.instructions_md,
                   mt.hints,
                   mt.resources,
                   mt.acceptance_criteria
            FROM public.mission_assignments ma
            JOIN public.mission_templates mt ON mt.template_id = ma.template_id
            JOIN public.learning_categories lc ON lc.category_id = mt.category_id
            JOIN public.learning_technologies lt ON lt.technology_id = mt.technology_id
            WHERE ma.assignment_id = %s AND ma.user_id = %s
            """,
            (str(assignment_id), str(user_id)),
        )

    async def skip_assignment(
        self, user_id: str | UUID, assignment_id: str | UUID
    ) -> dict[str, Any] | None:
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await self._execute_timed(
                    cur,
                    """
                    UPDATE public.mission_assignments
                    SET status = 'skipped',
                        updated_at = CURRENT_TIMESTAMP
                    WHERE assignment_id = %s
                      AND user_id = %s
                      AND status IN ('assigned', 'in_progress', 'expired')
                    RETURNING assignment_id, status
                    """,
                    (str(assignment_id), str(user_id)),
                )
                return await cur.fetchone()

    async def create_submission_and_apply_outcome(
        self,
        *,
        user_id: str | UUID,
        assignment_id: str | UUID,
        submission_type: str,
        payload: dict[str, Any],
        evaluation_status: str,
        assignment_status: str,
        score: float | None,
        feedback: dict[str, Any],
        is_evaluated_now: bool,
        evidence_level: str | None,
        canonical_skill_id: int | None,
        difficulty: str,
        execution_status: str | None = None,
        execution_job_id: str | None = None,
        execution_provider: str | None = None,
        idempotency_key: str | None = None,
    ) -> tuple[dict[str, Any], int, bool]:
        uid = str(user_id)
        aid = str(assignment_id)
        evidence_recorded = False

        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                # Lock assignment row to prevent concurrent attempt_number collisions
                await self._execute_timed(
                    cur,
                    """
                    SELECT assignment_id, status, attempts_count
                    FROM public.mission_assignments
                    WHERE assignment_id = %s AND user_id = %s
                    FOR UPDATE
                    """,
                    (aid, uid),
                )
                locked = await cur.fetchone()
                if locked is None:
                    raise LookupError("Assignment not found.")

                if idempotency_key:
                    await self._execute_timed(
                        cur,
                        """
                        SELECT submission_id, assignment_id, attempt_number, submission_type,
                               payload, evaluation_status, execution_status, execution_job_id,
                               execution_provider, score, feedback, evaluated_at, created_at
                        FROM public.mission_submissions
                        WHERE user_id = %s AND assignment_id = %s AND idempotency_key = %s
                        """,
                        (uid, aid, idempotency_key),
                    )
                    existing_idem = await cur.fetchone()
                    if existing_idem is not None:
                        return dict(existing_idem), int(locked["attempts_count"]), False

                if locked["status"] == "skipped":
                    raise ValueError("Skipped assignments cannot accept submissions.")

                if execution_status in {"queued", "running"}:
                    await self._execute_timed(
                        cur,
                        """
                        SELECT 1
                        FROM public.mission_submissions
                        WHERE assignment_id = %s
                          AND user_id = %s
                          AND execution_status IN ('queued', 'running')
                        LIMIT 1
                        """,
                        (aid, uid),
                    )
                    if await cur.fetchone() is not None:
                        raise ValueError("An execution is already in progress for this assignment.")

                await self._execute_timed(
                    cur,
                    """
                    SELECT COALESCE(MAX(attempt_number), 0)::int AS max_attempt
                    FROM public.mission_submissions
                    WHERE assignment_id = %s
                    """,
                    (aid,),
                )
                max_row = await cur.fetchone()
                next_attempt = int((max_row or {}).get("max_attempt") or 0) + 1

                await self._execute_timed(
                    cur,
                    """
                    INSERT INTO public.mission_submissions (
                        assignment_id, user_id, attempt_number, submission_type,
                        payload, evaluation_status, execution_status, execution_job_id,
                        execution_provider, idempotency_key, score, feedback, evaluated_at
                    )
                    VALUES (
                        %s, %s, %s, %s,
                        %s::jsonb, %s, %s, %s,
                        %s, %s, %s, %s::jsonb,
                        CASE WHEN %s THEN CURRENT_TIMESTAMP ELSE NULL END
                    )
                    RETURNING submission_id, assignment_id, attempt_number, submission_type,
                              payload, evaluation_status, execution_status, execution_job_id,
                              execution_provider, score, feedback, evaluated_at, created_at
                    """,
                    (
                        aid,
                        uid,
                        next_attempt,
                        submission_type,
                        json.dumps(payload),
                        evaluation_status,
                        execution_status,
                        execution_job_id,
                        execution_provider,
                        idempotency_key,
                        score,
                        json.dumps(feedback),
                        is_evaluated_now,
                    ),
                )
                sub_row = await cur.fetchone()
                assert sub_row is not None

                new_attempts = int(locked["attempts_count"]) + 1
                is_completed = assignment_status in {"verified", "self_completed"}
                await self._execute_timed(
                    cur,
                    """
                    UPDATE public.mission_assignments
                    SET status = %s,
                        attempts_count = %s,
                        completed_at = CASE
                            WHEN %s THEN COALESCE(completed_at, CURRENT_TIMESTAMP)
                            ELSE completed_at
                        END,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE assignment_id = %s AND user_id = %s
                    """,
                    (assignment_status, new_attempts, is_completed, aid, uid),
                )

                if evidence_level is not None and canonical_skill_id is not None:
                    await self._execute_timed(
                        cur,
                        """
                        INSERT INTO public.user_skill_evidence (
                            user_id, skill_id, assignment_id, submission_id,
                            evidence_level, difficulty
                        )
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (submission_id, skill_id) DO NOTHING
                        """,
                        (
                            uid,
                            canonical_skill_id,
                            aid,
                            str(sub_row["submission_id"]),
                            evidence_level,
                            difficulty,
                        ),
                    )
                    evidence_recorded = cur.rowcount > 0

        return dict(sub_row), new_attempts, evidence_recorded

    async def reserve_deferred_submission(
        self,
        *,
        user_id: str | UUID,
        assignment_id: str | UUID,
        submission_type: str,
        payload: dict[str, Any],
        feedback: dict[str, Any],
        execution_provider: str,
        idempotency_key: str | None = None,
    ) -> tuple[dict[str, Any], int, bool]:
        """Atomically reserve a deferred submission row before dispatching to the sandbox worker."""
        uid = str(user_id)
        aid = str(assignment_id)

        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await self._execute_timed(
                    cur,
                    """
                    SELECT assignment_id, status, attempts_count
                    FROM public.mission_assignments
                    WHERE assignment_id = %s AND user_id = %s
                    FOR UPDATE
                    """,
                    (aid, uid),
                )
                locked = await cur.fetchone()
                if locked is None:
                    raise LookupError("Assignment not found.")

                if idempotency_key:
                    await self._execute_timed(
                        cur,
                        """
                        SELECT submission_id, assignment_id, attempt_number, submission_type,
                               payload, evaluation_status, execution_status, execution_job_id,
                               execution_provider, score, feedback, evaluated_at, created_at
                        FROM public.mission_submissions
                        WHERE user_id = %s AND assignment_id = %s AND idempotency_key = %s
                        """,
                        (uid, aid, idempotency_key),
                    )
                    existing_idem = await cur.fetchone()
                    if existing_idem is not None:
                        return dict(existing_idem), int(locked["attempts_count"]), True

                if locked["status"] == "skipped":
                    raise ValueError("Skipped assignments cannot accept submissions.")
                if locked["status"] in {"verified", "self_completed"}:
                    raise ValueError(
                        f"Assignment is already '{locked['status']}' and does not accept further attempts."
                    )

                await self._execute_timed(
                    cur,
                    """
                    SELECT 1
                    FROM public.mission_submissions
                    WHERE assignment_id = %s
                      AND user_id = %s
                      AND execution_status IN ('queued', 'running')
                    LIMIT 1
                    """,
                    (aid, uid),
                )
                if await cur.fetchone() is not None:
                    raise ValueError("An execution is already in progress for this assignment.")

                await self._execute_timed(
                    cur,
                    """
                    SELECT COALESCE(MAX(attempt_number), 0)::int AS max_attempt
                    FROM public.mission_submissions
                    WHERE assignment_id = %s
                    """,
                    (aid,),
                )
                max_row = await cur.fetchone()
                next_attempt = int((max_row or {}).get("max_attempt") or 0) + 1

                await self._execute_timed(
                    cur,
                    """
                    INSERT INTO public.mission_submissions (
                        assignment_id, user_id, attempt_number, submission_type,
                        payload, evaluation_status, execution_status, execution_job_id,
                        execution_provider, idempotency_key, score, feedback, evaluated_at
                    )
                    VALUES (
                        %s, %s, %s, %s,
                        %s::jsonb, 'pending', 'queued', NULL,
                        %s, %s, NULL, %s::jsonb, NULL
                    )
                    RETURNING submission_id, assignment_id, attempt_number, submission_type,
                              payload, evaluation_status, execution_status, execution_job_id,
                              execution_provider, score, feedback, evaluated_at, created_at
                    """,
                    (
                        aid,
                        uid,
                        next_attempt,
                        submission_type,
                        json.dumps(payload),
                        execution_provider,
                        idempotency_key,
                        json.dumps(feedback),
                    ),
                )
                sub_row = await cur.fetchone()
                assert sub_row is not None

                new_attempts = int(locked["attempts_count"]) + 1
                await self._execute_timed(
                    cur,
                    """
                    UPDATE public.mission_assignments
                    SET status = 'submitted',
                        attempts_count = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE assignment_id = %s AND user_id = %s
                    """,
                    (new_attempts, aid, uid),
                )

        return dict(sub_row), new_attempts, False

    async def attach_deferred_submission_job(
        self,
        *,
        user_id: str | UUID,
        submission_id: str | UUID,
        execution_job_id: str,
        execution_status: str,
        execution_provider: str,
    ) -> dict[str, Any]:
        """Attach the worker job_id to a previously reserved deferred submission."""
        uid = str(user_id)
        sid = str(submission_id)
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await self._execute_timed(
                    cur,
                    """
                    UPDATE public.mission_submissions
                    SET execution_job_id = %s,
                        execution_status = %s,
                        execution_provider = %s
                    WHERE submission_id = %s AND user_id = %s
                    RETURNING submission_id, assignment_id, attempt_number, submission_type,
                              payload, evaluation_status, execution_status, execution_job_id,
                              execution_provider, score, feedback, evaluated_at, created_at
                    """,
                    (execution_job_id, execution_status, execution_provider, sid, uid),
                )
                row = await cur.fetchone()
                assert row is not None
        return dict(row)

    async def mark_deferred_submission_dispatch_failed(
        self,
        *,
        user_id: str | UUID,
        assignment_id: str | UUID,
        submission_id: str | UUID,
        error_summary: str,
    ) -> None:
        """Mark a reserved deferred submission as infrastructure_error and restore assignment retry state."""
        uid = str(user_id)
        aid = str(assignment_id)
        sid = str(submission_id)
        feedback = {
            "mode": "deferred_sandbox",
            "execution_status": "infrastructure_error",
            "summary": error_summary,
        }
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await self._execute_timed(
                    cur,
                    """
                    UPDATE public.mission_submissions
                    SET evaluation_status = 'error',
                        execution_status = 'infrastructure_error',
                        feedback = %s::jsonb,
                        evaluated_at = CURRENT_TIMESTAMP
                    WHERE submission_id = %s AND user_id = %s
                    """,
                    (json.dumps(feedback), sid, uid),
                )
                await self._execute_timed(
                    cur,
                    """
                    UPDATE public.mission_assignments
                    SET status = CASE WHEN status = 'submitted' THEN 'in_progress' ELSE status END,
                        attempts_count = GREATEST(attempts_count - 1, 0),
                        updated_at = CURRENT_TIMESTAMP
                    WHERE assignment_id = %s AND user_id = %s
                    """,
                    (aid, uid),
                )

    async def list_submissions_for_assignment(
        self, user_id: str | UUID, assignment_id: str | UUID
    ) -> list[dict[str, Any]]:
        return await self.fetch_all(
            """
            SELECT submission_id, assignment_id, attempt_number, submission_type,
                   payload, evaluation_status, execution_status, execution_job_id,
                   execution_provider, score, feedback, evaluated_at, created_at
            FROM public.mission_submissions
            WHERE assignment_id = %s AND user_id = %s
            ORDER BY attempt_number DESC
            """,
            (str(assignment_id), str(user_id)),
        )

    async def get_submission_for_user(
        self, user_id: str | UUID, submission_id: str | UUID
    ) -> dict[str, Any] | None:
        return await self.fetch_one(
            """
            SELECT submission_id, assignment_id, attempt_number, submission_type,
                   payload, evaluation_status, execution_status, execution_job_id,
                   execution_provider, score, feedback, evaluated_at, created_at
            FROM public.mission_submissions
            WHERE submission_id = %s AND user_id = %s
            """,
            (str(submission_id), str(user_id)),
        )

    async def get_submission_with_context(
        self, user_id: str | UUID, submission_id: str | UUID
    ) -> dict[str, Any] | None:
        return await self.fetch_one(
            """
            SELECT ms.submission_id, ms.assignment_id, ms.attempt_number, ms.submission_type,
                   ms.payload, ms.evaluation_status, ms.execution_status, ms.execution_job_id,
                   ms.execution_provider, ms.score, ms.feedback, ms.evaluated_at, ms.created_at,
                   ma.status AS assignment_status, ma.is_weekly_project,
                   mt.evaluation_mode, mt.evaluation_config, mt.difficulty,
                   lt.canonical_skill_id
            FROM public.mission_submissions ms
            JOIN public.mission_assignments ma
              ON ma.assignment_id = ms.assignment_id AND ma.user_id = ms.user_id
            JOIN public.mission_templates mt ON mt.template_id = ma.template_id
            JOIN public.learning_technologies lt ON lt.technology_id = mt.technology_id
            WHERE ms.submission_id = %s AND ms.user_id = %s
            """,
            (str(submission_id), str(user_id)),
        )

    async def update_submission_execution_outcome(
        self,
        *,
        user_id: str | UUID,
        submission_id: str | UUID,
        assignment_id: str | UUID,
        evaluation_status: str,
        execution_status: str,
        assignment_status: str,
        score: float | None,
        feedback: dict[str, Any],
        is_evaluated_now: bool,
        evidence_level: str | None,
        canonical_skill_id: int | None,
        difficulty: str,
    ) -> tuple[dict[str, Any], bool]:
        uid = str(user_id)
        sid = str(submission_id)
        aid = str(assignment_id)
        evidence_recorded = False

        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await self._execute_timed(
                    cur,
                    """
                    UPDATE public.mission_submissions
                    SET evaluation_status = %s,
                        execution_status = %s,
                        score = %s,
                        feedback = %s::jsonb,
                        evaluated_at = CASE WHEN %s THEN CURRENT_TIMESTAMP ELSE evaluated_at END
                    WHERE submission_id = %s AND user_id = %s
                    RETURNING submission_id, assignment_id, attempt_number, submission_type,
                              payload, evaluation_status, execution_status, execution_job_id,
                              execution_provider, score, feedback, evaluated_at, created_at
                    """,
                    (
                        evaluation_status,
                        execution_status,
                        score,
                        json.dumps(feedback),
                        is_evaluated_now,
                        sid,
                        uid,
                    ),
                )
                sub_row = await cur.fetchone()
                if sub_row is None:
                    raise LookupError("Submission not found.")

                is_completed = assignment_status in {"verified", "self_completed"}
                await self._execute_timed(
                    cur,
                    """
                    UPDATE public.mission_assignments
                    SET status = %s,
                        completed_at = CASE
                            WHEN %s THEN COALESCE(completed_at, CURRENT_TIMESTAMP)
                            ELSE completed_at
                        END,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE assignment_id = %s AND user_id = %s
                    """,
                    (assignment_status, is_completed, aid, uid),
                )

                if evidence_level is not None and canonical_skill_id is not None:
                    await self._execute_timed(
                        cur,
                        """
                        INSERT INTO public.user_skill_evidence (
                            user_id, skill_id, assignment_id, submission_id,
                            evidence_level, difficulty
                        )
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (submission_id, skill_id) DO NOTHING
                        """,
                        (uid, canonical_skill_id, aid, sid, evidence_level, difficulty),
                    )
                    evidence_recorded = cur.rowcount > 0

        return dict(sub_row), evidence_recorded

    async def get_skill_evidence(
        self, user_id: str | UUID, skill_id: int | None = None
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        uid = str(user_id)
        skill_filter = "AND usev.skill_id = %s" if skill_id is not None else ""
        params: tuple[Any, ...] = (uid, skill_id) if skill_id is not None else (uid,)

        summary_rows = await self.fetch_all(
            f"""
            SELECT usev.skill_id,
                   s.name AS skill_name,
                   COUNT(*) FILTER (
                       WHERE usev.evidence_level IN ('automated_verified', 'project_verified')
                   )::int AS verified_count,
                   COUNT(*) FILTER (
                       WHERE usev.evidence_level = 'self_reported'
                   )::int AS self_reported_count,
                   COUNT(DISTINCT ma.template_id)::int AS distinct_missions_count,
                   MAX(
                       CASE usev.difficulty
                           WHEN 'advanced' THEN 3
                           WHEN 'intermediate' THEN 2
                           ELSE 1
                       END
                   )::int AS max_diff_rank,
                   MAX(usev.verified_at) AS latest_verified_at,
                   BOOL_OR(
                       EXISTS (
                           SELECT 1
                           FROM public.user_skills us
                           WHERE us.user_id = usev.user_id
                             AND us.skill_id = usev.skill_id
                             AND us.status = 'confirmed'
                       )
                   ) AS is_profile_confirmed
            FROM public.user_skill_evidence usev
            JOIN public.skills s ON s.skill_id = usev.skill_id
            JOIN public.mission_assignments ma ON ma.assignment_id = usev.assignment_id
            WHERE usev.user_id = %s {skill_filter}
            GROUP BY usev.skill_id, s.name
            ORDER BY verified_count DESC, distinct_missions_count DESC, s.name ASC
            """,
            params,
        )
        recent_rows = await self.fetch_all(
            f"""
            SELECT usev.evidence_id,
                   usev.skill_id,
                   s.name AS skill_name,
                   usev.assignment_id,
                   usev.submission_id,
                   mt.slug AS mission_slug,
                   mt.title AS mission_title,
                   usev.evidence_level,
                   usev.difficulty,
                   usev.verified_at
            FROM public.user_skill_evidence usev
            JOIN public.skills s ON s.skill_id = usev.skill_id
            JOIN public.mission_assignments ma ON ma.assignment_id = usev.assignment_id
            JOIN public.mission_templates mt ON mt.template_id = ma.template_id
            WHERE usev.user_id = %s {skill_filter}
            ORDER BY usev.verified_at DESC
            LIMIT 50
            """,
            params,
        )
        return summary_rows, recent_rows

    async def get_summary_counts(self, user_id: str | UUID, week_start: date) -> dict[str, Any]:
        uid = str(user_id)
        row = await self.fetch_one(
            """
            SELECT COALESCE(
                       (SELECT COUNT(*)::int FROM public.mission_submissions ms
                        WHERE ms.user_id = %s AND ms.evaluation_status = 'passed'),
                       0
                   ) AS total_passed_submissions,
                   COALESCE(
                       (SELECT COUNT(*)::int FROM public.mission_submissions ms
                        WHERE ms.user_id = %s AND ms.evaluation_status IN ('passed', 'failed')),
                       0
                   ) AS total_graded_submissions,
                   COALESCE(
                       (SELECT COUNT(*)::int FROM public.user_skill_evidence usev
                        WHERE usev.user_id = %s),
                       0
                   ) AS total_skill_evidence_count
            """,
            (uid, uid, uid),
        )
        plan, assignments = await self.get_plan_with_assignments(uid, week_start)
        return {
            "plan": plan,
            "assignments": assignments,
            **(row or {}),
        }

    async def get_market_intelligence_snapshot(
        self,
        *,
        preferred_role: str | None = None,
        confirmed_skill_ids: set[int] | None = None,
    ) -> MarketIntelligenceSnapshot:
        """Query real snapshot & active job-skill demand without fabricating trends."""
        snap_rows = await self.fetch_all(
            """
            SELECT DISTINCT date_key
            FROM public.fact_job_postings
            ORDER BY date_key DESC
            LIMIT 2
            """
        )
        latest_date: date | None = snap_rows[0]["date_key"] if snap_rows else None
        prev_date: date | None = snap_rows[1]["date_key"] if len(snap_rows) > 1 else None
        stale = False
        if latest_date is not None:
            age_days = (datetime.now(timezone.utc).date() - latest_date).days
            stale = age_days > 7

        pop_val = await self.fetch_val(
            "SELECT COUNT(*)::int FROM public.job_postings WHERE is_active = TRUE"
        )
        population = int(pop_val or 0)

        role_filter = ""
        params: list[Any] = []
        if preferred_role and preferred_role.strip():
            role_filter = "AND (jp.title ILIKE %s OR COALESCE(jp.technology_role, '') ILIKE %s)"
            pat = f"%{preferred_role.strip()}%"
            params.extend([pat, pat])

        demand_rows = await self.fetch_all(
            f"""
            SELECT s.skill_id,
                   s.name AS skill_name,
                   COUNT(DISTINCT jp.job_id)::int AS active_job_count,
                   COUNT(DISTINCT jp.company_id)::int AS company_count
            FROM public.job_skills js
            JOIN public.job_postings jp ON jp.job_id = js.job_id AND jp.is_active = TRUE
            JOIN public.skills s ON s.skill_id = js.skill_id AND s.is_active = TRUE
            WHERE 1=1 {role_filter}
            GROUP BY s.skill_id, s.name
            ORDER BY active_job_count DESC, s.skill_id ASC
            LIMIT 40
            """,
            tuple(params) if params else None,
        )
        # If role filter yielded zero rows, fall back to overall active demand
        if not demand_rows and role_filter:
            demand_rows = await self.fetch_all(
                """
                SELECT s.skill_id,
                       s.name AS skill_name,
                       COUNT(DISTINCT jp.job_id)::int AS active_job_count,
                       COUNT(DISTINCT jp.company_id)::int AS company_count
                FROM public.job_skills js
                JOIN public.job_postings jp ON jp.job_id = js.job_id AND jp.is_active = TRUE
                JOIN public.skills s ON s.skill_id = js.skill_id AND s.is_active = TRUE
                GROUP BY s.skill_id, s.name
                ORDER BY active_job_count DESC, s.skill_id ASC
                LIMIT 40
                """
            )

        trend_by_skill: dict[int, tuple[int | None, int | None]] = {}
        if latest_date is not None:
            trend_rows = await self.fetch_all(
                """
                SELECT b.skill_id,
                       COUNT(DISTINCT CASE WHEN f.date_key = %s THEN f.job_id END)::int AS latest_cnt,
                       COUNT(DISTINCT CASE WHEN f.date_key = %s THEN f.job_id END)::int AS prev_cnt
                FROM public.bridge_job_skill b
                JOIN public.fact_job_postings f ON f.fact_id = b.fact_id
                WHERE f.date_key IN (%s, %s)
                GROUP BY b.skill_id
                """,
                (latest_date, prev_date or latest_date, latest_date, prev_date or latest_date),
            )
            for tr in trend_rows:
                trend_by_skill[int(tr["skill_id"])] = (
                    int(tr["latest_cnt"]) if tr.get("latest_cnt") is not None else None,
                    int(tr["prev_cnt"]) if prev_date is not None and tr.get("prev_cnt") is not None else None,
                )

        cooccurring: set[int] = set()
        if confirmed_skill_ids:
            co_rows = await self.fetch_all(
                """
                SELECT js2.skill_id, COUNT(DISTINCT js2.job_id)::int AS co_cnt
                FROM public.job_skills js1
                JOIN public.job_skills js2
                  ON js2.job_id = js1.job_id AND js2.skill_id <> js1.skill_id
                JOIN public.job_postings jp ON jp.job_id = js1.job_id AND jp.is_active = TRUE
                WHERE js1.skill_id = ANY(%s::bigint[])
                  AND NOT (js2.skill_id = ANY(%s::bigint[]))
                GROUP BY js2.skill_id
                ORDER BY co_cnt DESC
                LIMIT 15
                """,
                (list(confirmed_skill_ids), list(confirmed_skill_ids)),
            )
            cooccurring = {int(r["skill_id"]) for r in co_rows}

        signals: dict[int, SkillMarketSignal] = {}
        ordered_ids: list[int] = []
        for row in demand_rows:
            sid = int(row["skill_id"])
            ordered_ids.append(sid)
            latest_cnt, prev_cnt = trend_by_skill.get(sid, (None, None))
            delta: float | None = None
            if prev_date is not None and latest_cnt is not None and prev_cnt is not None and prev_cnt > 0:
                delta = round(((latest_cnt - prev_cnt) / prev_cnt) * 100.0, 1)
            signals[sid] = SkillMarketSignal(
                skill_id=sid,
                skill_name=row["skill_name"],
                active_job_count=int(row["active_job_count"]),
                company_count=int(row["company_count"]),
                latest_snapshot_count=latest_cnt,
                previous_snapshot_count=prev_cnt,
                demand_delta_pct=delta,
            )

        return MarketIntelligenceSnapshot(
            market_data_available=population > 0 and bool(signals),
            latest_snapshot_date=latest_date,
            comparison_snapshot_date=prev_date,
            market_data_stale=stale,
            active_jobs_population=population,
            skill_signals=signals,
            ordered_demand_skill_ids=ordered_ids,
            cooccurring_skill_ids=cooccurring,
        )

    async def get_user_assignment_template_statuses(
        self, user_id: str | UUID
    ) -> tuple[dict[UUID, str], set[int]]:
        uid = str(user_id)
        rows = await self.fetch_all(
            """
            SELECT ma.template_id, ma.status, lt.canonical_skill_id
            FROM public.mission_assignments ma
            JOIN public.mission_templates mt ON mt.template_id = ma.template_id
            JOIN public.learning_technologies lt ON lt.technology_id = mt.technology_id
            WHERE ma.user_id = %s
            ORDER BY ma.updated_at DESC
            """,
            (uid,),
        )
        by_template: dict[UUID, str] = {}
        verified_skills: set[int] = set()
        for r in rows:
            tid = UUID(str(r["template_id"]))
            if tid not in by_template:
                by_template[tid] = r["status"]
            if r["status"] == "verified" and r.get("canonical_skill_id") is not None:
                verified_skills.add(int(r["canonical_skill_id"]))
        return by_template, verified_skills

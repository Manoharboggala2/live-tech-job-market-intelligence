"""Application service for Weekly Learning Missions."""

from __future__ import annotations

import math
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID

from app.core.cache import analytics_cache
from app.core.config import Settings, get_settings
from app.core.security import SlidingWindowRateLimiter
from app.models.weekly_missions import (
    AssignmentDetailResponse,
    CreateSubmissionRequest,
    ExecutionCapabilitiesResponse,
    LearningCategoryItem,
    LearningPreferencesResponse,
    LearningTechnologyItem,
    MissionAssignmentItem,
    MissionCatalogueItem,
    MissionCatalogueResponse,
    MissionDetailResponse,
    MissionDifficulty,
    PathwayStepItem,
    SelectedTechnologyItem,
    SkillEvidenceResponse,
    SkillEvidenceSummaryItem,
    SkillGapPathwayItem,
    SkillGapPathwaysResponse,
    SkipAssignmentResponse,
    SubmissionCreateResponse,
    SubmissionItem,
    SubmissionListResponse,
    SubmissionStatusResponse,
    TaxonomyResponse,
    UpdateLearningPreferencesRequest,
    VerifiedChallengeItem,
    WeeklyMissionsSummaryResponse,
    WeeklyPlanResponse,
)
from app.repositories.weekly_missions import WeeklyMissionsRepository
from app.services.career_pathway_engine import (
    MarketIntelligenceSnapshot,
    build_recommendation_explanation,
    build_skill_gap_pathways,
)
from app.services.execution_evaluator import (
    evaluate_code_execution,
    evaluate_sql_execution,
)
from app.services.execution_provider import (
    CodeExecutionRequest,
    ExecutionProvider,
    ResourceLimits,
    SandboxProviderUnavailableError,
    SqlExecutionRequest,
    get_cached_execution_provider,
)
from app.services.mission_evaluators import (
    InvalidEvaluationConfigError,
    InvalidSubmissionPayloadError,
    extract_public_quiz_questions,
    get_evaluator,
)
from app.services.sql_safety import UnsafeSqlQueryError, validate_learner_sql
from app.services.weekly_mission_planner import (
    PlannerInputs,
    build_weekly_plan,
    compute_iso_week_bounds,
)


class WeeklyMissionNotFoundError(LookupError):
    """Raised when a mission template, assignment, or submission is not found."""


class InvalidWeeklyMissionInputError(ValueError):
    """Raised when request parameters or technology selections are invalid."""


class InvalidWeeklyMissionStateError(RuntimeError):
    """Raised when an assignment state transition is disallowed."""


class ExecutionRateLimitError(RuntimeError):
    """Raised when a user exceeds sandbox execution rate limits."""


execution_rate_limiter = SlidingWindowRateLimiter()


def _today_utc() -> date:
    return datetime.now(timezone.utc).date()


class WeeklyMissionsService:
    """Orchestrates taxonomy, preferences, planning, submissions, and skill evidence."""

    def __init__(
        self,
        repository: WeeklyMissionsRepository,
        settings: Settings | None = None,
        execution_provider: ExecutionProvider | None = None,
    ) -> None:
        self._repo = repository
        self._settings = settings or get_settings()
        self._execution_provider = execution_provider or get_cached_execution_provider(self._settings)

    def get_execution_capabilities(self) -> ExecutionCapabilitiesResponse:
        supports_code = bool(
            getattr(self._execution_provider, "supports_code", self._execution_provider.is_configured)
        )
        supports_sql = bool(
            getattr(self._execution_provider, "supports_sql", self._execution_provider.is_configured)
        )
        default_reason = getattr(self._execution_provider, "unavailable_reason", None)
        code_reason = (
            None
            if supports_code
            else getattr(self._execution_provider, "code_unavailable_reason", default_reason)
        )
        sql_reason = (
            None
            if supports_sql
            else getattr(self._execution_provider, "sql_unavailable_reason", default_reason)
        )
        return ExecutionCapabilitiesResponse(
            provider_configured=self._execution_provider.is_configured,
            provider_name=self._execution_provider.provider_name,
            supported_languages=["python", "javascript", "java"] if supports_code else [],
            supported_sql_dialects=["postgresql", "mysql"] if supports_sql else [],
            timeout_seconds=self._settings.sandbox_timeout_seconds,
            max_output_bytes=self._settings.sandbox_max_output_bytes,
            code_unavailable_reason=code_reason,
            sql_unavailable_reason=sql_reason,
        )

    async def get_taxonomy(self, category_slug: str | None = None) -> TaxonomyResponse:
        cache_key = f"weekly_missions:taxonomy:{category_slug or 'all'}"
        cached = analytics_cache.get(cache_key)
        if cached is not None:
            return cached

        categories_raw = await self._repo.list_categories()
        technologies_raw = await self._repo.list_technologies(category_slug=category_slug)
        response = TaxonomyResponse(
            categories=[LearningCategoryItem(**row) for row in categories_raw],
            technologies=[LearningTechnologyItem(**row) for row in technologies_raw],
        )
        analytics_cache.set(cache_key, response)
        return response

    async def get_preferences(self, user_id: UUID) -> LearningPreferencesResponse:
        pref, techs = await self._repo.get_user_preferences_and_technologies(user_id)
        if pref is None:
            return LearningPreferencesResponse(
                learning_mode="blended",
                daily_minutes=30,
                difficulty_preference="adaptive",
                selected_technologies=[],
                updated_at=None,
            )
        return LearningPreferencesResponse(
            learning_mode=pref["learning_mode"],
            daily_minutes=pref["daily_minutes"],
            difficulty_preference=pref["difficulty_preference"],
            selected_technologies=[SelectedTechnologyItem(**t) for t in techs],
            updated_at=pref.get("updated_at"),
        )

    async def update_preferences(
        self, user_id: UUID, body: UpdateLearningPreferencesRequest
    ) -> LearningPreferencesResponse:
        tech_ids = [item.technology_id for item in body.selected_technologies]
        if tech_ids:
            valid_ids = await self._repo.validate_technology_ids(tech_ids)
            missing = [str(tid) for tid in tech_ids if tid not in valid_ids]
            if missing:
                raise InvalidWeeklyMissionInputError(
                    f"Unknown or inactive technology_id(s): {', '.join(missing)}"
                )

        pairs = [(item.technology_id, item.priority) for item in body.selected_technologies]
        pref, techs = await self._repo.upsert_user_preferences_and_technologies(
            user_id=user_id,
            learning_mode=body.learning_mode,
            daily_minutes=body.daily_minutes,
            difficulty_preference=body.difficulty_preference,
            selected_technologies=pairs,
        )
        return LearningPreferencesResponse(
            learning_mode=pref["learning_mode"],
            daily_minutes=pref["daily_minutes"],
            difficulty_preference=pref["difficulty_preference"],
            selected_technologies=[SelectedTechnologyItem(**t) for t in techs],
            updated_at=pref.get("updated_at"),
        )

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
    ) -> MissionCatalogueResponse:
        cache_key = (
            f"weekly_missions:catalogue:{category_slug or ''}:{technology_slug or ''}:"
            f"{difficulty or ''}:{mission_type or ''}:{search or ''}:{page}:{page_size}"
        )
        cached = analytics_cache.get(cache_key)
        if cached is not None:
            return cached

        rows, total = await self._repo.list_catalogue(
            category_slug=category_slug,
            technology_slug=technology_slug,
            difficulty=difficulty,
            mission_type=mission_type,
            search=search,
            page=page,
            page_size=page_size,
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        response = MissionCatalogueResponse(
            items=[MissionCatalogueItem(**row) for row in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )
        analytics_cache.set(cache_key, response)
        return response

    async def get_catalogue_detail(self, mission_slug: str) -> MissionDetailResponse:
        cache_key = f"weekly_missions:detail:{mission_slug.strip().lower()}"
        cached = analytics_cache.get(cache_key)
        if cached is not None:
            return cached

        row = await self._repo.get_template_by_slug(mission_slug)
        if row is None:
            raise WeeklyMissionNotFoundError(f"Mission '{mission_slug}' not found.")
        quiz_questions = extract_public_quiz_questions(
            row["evaluation_mode"], row.get("evaluation_config")
        )
        sanitized = {k: v for k, v in row.items() if k != "evaluation_config"}
        response = MissionDetailResponse(**sanitized, quiz_questions=quiz_questions)
        analytics_cache.set(cache_key, response)
        return response

    async def get_weekly_plan(
        self,
        user_id: UUID,
        *,
        target_date: date | None = None,
        auto_create: bool = True,
    ) -> WeeklyPlanResponse:
        today = _today_utc()
        ref_date = target_date or today
        week_start, _ = compute_iso_week_bounds(ref_date)

        plan, assignments = await self._repo.get_plan_with_assignments(user_id, week_start)
        if plan is not None:
            return await self._enrich_and_to_plan_response(user_id, plan, assignments)

        if not auto_create:
            raise WeeklyMissionNotFoundError(
                f"No weekly learning plan exists for week starting {week_start.isoformat()}."
            )

        return await self.generate_weekly_plan(user_id, target_date=week_start, today_override=today)

    async def generate_weekly_plan(
        self,
        user_id: UUID,
        *,
        target_date: date | None = None,
        today_override: date | None = None,
    ) -> WeeklyPlanResponse:
        today = today_override or _today_utc()
        ref_date = target_date or today
        week_start, _ = compute_iso_week_bounds(ref_date)

        # Idempotent fast-path if plan already exists
        existing_plan, existing_assignments = await self._repo.get_plan_with_assignments(
            user_id, week_start
        )
        if existing_plan is not None:
            return await self._enrich_and_to_plan_response(
                user_id, existing_plan, existing_assignments
            )

        pref = await self.get_preferences(user_id)
        ctx = await self._repo.get_planner_context(user_id)
        candidates = await self._repo.list_active_candidate_templates()

        profile = ctx["profile"]
        confirmed_ids = set(profile.get("confirmed_skill_ids") or [])
        market = await self._repo.get_market_intelligence_snapshot(
            preferred_role=profile.get("preferred_role"),
            confirmed_skill_ids=confirmed_ids,
        )
        perf = ctx["performance"]
        planner_inputs = PlannerInputs(
            user_id=user_id,
            week_start=week_start,
            today=today,
            learning_mode=pref.learning_mode,
            daily_minutes=pref.daily_minutes,
            difficulty_preference=pref.difficulty_preference,
            preferred_role=profile.get("preferred_role"),
            experience_level=profile.get("experience_level") or "not_specified",
            confirmed_skill_ids=confirmed_ids,
            confirmed_skill_names=set(profile.get("confirmed_skill_names") or []),
            market_demand_skill_ids=(
                market.ordered_demand_skill_ids or ctx["market_demand_skill_ids"]
            ),
            selected_technology_ids=[t.technology_id for t in pref.selected_technologies],
            selected_technology_priorities={
                t.technology_id: t.priority for t in pref.selected_technologies
            },
            recent_completed_template_ids=ctx["recent_completed_template_ids"],
            verified_count=int(perf.get("verified_count") or 0),
            avg_verified_score=perf.get("avg_verified_score"),
            failed_attempts_count=int(perf.get("failed_attempts_count") or 0),
            hybrid_personalized_ratio=self._settings.weekly_missions_hybrid_personalized_ratio,
        )

        planned = build_weekly_plan(inputs=planner_inputs, candidates=candidates)
        plan, assignments = await self._repo.create_or_get_weekly_plan_atomic(
            user_id=user_id,
            planned=planned,
            daily_minutes=pref.daily_minutes,
            learning_mode=pref.learning_mode,
        )
        return await self._enrich_and_to_plan_response(user_id, plan, assignments)

    async def get_assignment_detail(
        self, user_id: UUID, assignment_id: UUID
    ) -> AssignmentDetailResponse:
        row = await self._repo.get_assignment_detail_for_user(user_id, assignment_id)
        if row is None:
            raise WeeklyMissionNotFoundError("Mission assignment not found.")
        config = row.get("evaluation_config") or {}
        quiz_questions = extract_public_quiz_questions(row["evaluation_mode"], config)
        supported_languages: list[str] = []
        sql_dialect: str | None = None
        if row["evaluation_mode"] == "deferred_sandbox" and isinstance(config, dict):
            langs = config.get("supported_languages")
            if isinstance(langs, list):
                supported_languages = [str(l) for l in langs]
            elif config.get("language"):
                supported_languages = [str(config["language"])]
            if config.get("dialect"):
                sql_dialect = str(config["dialect"])

        # Strip evaluator-only fields before returning
        sanitized = {
            k: v
            for k, v in row.items()
            if k not in {"evaluation_config", "canonical_skill_id"}
        }
        return AssignmentDetailResponse(
            **sanitized,
            quiz_questions=quiz_questions,
            supported_languages=supported_languages,
            sql_dialect=sql_dialect,
        )

    async def skip_assignment(
        self, user_id: UUID, assignment_id: UUID
    ) -> SkipAssignmentResponse:
        existing = await self._repo.get_assignment_detail_for_user(user_id, assignment_id)
        if existing is None:
            raise WeeklyMissionNotFoundError("Mission assignment not found.")
        if existing["status"] in {"verified", "self_completed", "skipped"}:
            raise InvalidWeeklyMissionStateError(
                f"Assignment in '{existing['status']}' state cannot be skipped."
            )
        updated = await self._repo.skip_assignment(user_id, assignment_id)
        if updated is None:
            raise InvalidWeeklyMissionStateError("Unable to skip assignment in its current state.")
        return SkipAssignmentResponse(
            assignment_id=updated["assignment_id"],
            status=updated["status"],
        )

    async def create_submission(
        self,
        user_id: UUID,
        assignment_id: UUID,
        body: CreateSubmissionRequest,
    ) -> SubmissionCreateResponse:
        assignment = await self._repo.get_assignment_detail_for_user(user_id, assignment_id)
        if assignment is None:
            raise WeeklyMissionNotFoundError("Mission assignment not found.")
        if assignment["status"] == "skipped":
            raise InvalidWeeklyMissionStateError("Skipped assignments cannot accept submissions.")
        if assignment["status"] in {"verified", "self_completed"}:
            raise InvalidWeeklyMissionStateError(
                f"Assignment is already '{assignment['status']}' and does not accept further attempts."
            )

        evaluator = get_evaluator(assignment["evaluation_mode"])
        config = dict(assignment.get("evaluation_config") or {})
        try:
            outcome = evaluator.evaluate(
                payload=body.payload,
                config=config,
                is_weekly_project=bool(assignment.get("is_weekly_project")),
            )
        except (InvalidEvaluationConfigError, InvalidSubmissionPayloadError) as exc:
            raise InvalidWeeklyMissionInputError(str(exc)) from exc

        exec_status: str | None = None
        exec_job_id: str | None = None
        exec_provider: str | None = None

        if assignment["evaluation_mode"] == "deferred_sandbox":
            if not self._execution_provider.is_configured:
                raise SandboxProviderUnavailableError(
                    "Isolated sandbox execution provider is not configured in this environment."
                )

            limits = ResourceLimits(
                timeout_seconds=self._settings.sandbox_timeout_seconds,
                max_output_bytes=self._settings.sandbox_max_output_bytes,
                network_enabled=False,
            )
            is_sql = bool(config.get("dialect"))
            supports_code = bool(
                getattr(self._execution_provider, "supports_code", self._execution_provider.is_configured)
            )
            supports_sql = bool(
                getattr(self._execution_provider, "supports_sql", self._execution_provider.is_configured)
            )
            if is_sql and not supports_sql:
                raise SandboxProviderUnavailableError(
                    "Isolated SQL execution provider is not configured in this environment."
                )
            if not is_sql and not supports_code:
                raise SandboxProviderUnavailableError(
                    "Isolated code execution provider is not configured in this environment."
                )
            safe_sql = ""
            requested_lang = "python"
            dialect = ""
            if is_sql:
                dialect = str(config["dialect"])
                raw_sql = str(body.payload.get("sql") or body.payload.get("code") or "")
                try:
                    safe_sql = validate_learner_sql(raw_sql, dialect=dialect)
                except UnsafeSqlQueryError as exc:
                    raise InvalidWeeklyMissionInputError(str(exc)) from exc
            else:
                requested_lang = str(
                    body.payload.get("language") or config.get("language") or "python"
                ).lower()
                allowed_langs = [
                    str(l).lower()
                    for l in (config.get("supported_languages") or [config.get("language", "python")])
                ]
                if requested_lang not in allowed_langs or requested_lang not in {"python", "javascript", "java"}:
                    raise InvalidWeeklyMissionInputError(
                        f"Unsupported programming language '{requested_lang}' for this mission."
                    )

            # If no idempotency_key is provided, enforce rate limit before reserving a row.
            # When idempotency_key is provided, reserve first so duplicate retries are never rate-limited.
            if not body.idempotency_key:
                allowed = execution_rate_limiter.check_and_record(
                    f"exec:{user_id}",
                    max_attempts=self._settings.execution_rate_limit_max_attempts,
                    window_seconds=self._settings.execution_rate_limit_window_seconds,
                )
                if not allowed:
                    raise ExecutionRateLimitError(
                        "Too many sandbox execution requests. Please wait a moment and try again."
                    )

            # Reserve idempotency key atomically BEFORE dispatching to worker
            try:
                reserved_row, attempts_count, is_duplicate = (
                    await self._repo.reserve_deferred_submission(
                        user_id=user_id,
                        assignment_id=assignment_id,
                        submission_type=body.submission_type,
                        payload=body.payload,
                        feedback=outcome.feedback,
                        execution_provider=self._execution_provider.provider_name,
                        idempotency_key=body.idempotency_key,
                    )
                )
            except LookupError as exc:
                raise WeeklyMissionNotFoundError(str(exc)) from exc
            except ValueError as exc:
                raise InvalidWeeklyMissionStateError(str(exc)) from exc

            if is_duplicate:
                return SubmissionCreateResponse(
                    submission=SubmissionItem(**reserved_row),
                    assignment_status=assignment["status"],
                    attempts_count=attempts_count,
                    evidence_recorded=False,
                    evidence_level=None,
                )

            if body.idempotency_key:
                allowed = execution_rate_limiter.check_and_record(
                    f"exec:{user_id}",
                    max_attempts=self._settings.execution_rate_limit_max_attempts,
                    window_seconds=self._settings.execution_rate_limit_window_seconds,
                )
                if not allowed:
                    await self._repo.mark_deferred_submission_dispatch_failed(
                        user_id=user_id,
                        assignment_id=assignment_id,
                        submission_id=reserved_row["submission_id"],
                        error_summary="Rate limit exceeded before sandbox dispatch.",
                    )
                    raise ExecutionRateLimitError(
                        "Too many sandbox execution requests. Please wait a moment and try again."
                    )

            worker_idem_key = body.idempotency_key or str(reserved_row["submission_id"])
            try:
                if is_sql:
                    handle = await self._execution_provider.submit_sql(
                        SqlExecutionRequest(
                            submission_ref=f"{assignment_id}:{user_id}",
                            dialect=dialect,  # type: ignore[arg-type]
                            dataset=str(config.get("dataset", "default")),
                            query=safe_sql,
                            limits=limits,
                            idempotency_key=worker_idem_key,
                        )
                    )
                else:
                    source_code = str(body.payload.get("code") or "")
                    handle = await self._execution_provider.submit_code(
                        CodeExecutionRequest(
                            submission_ref=f"{assignment_id}:{user_id}",
                            language=requested_lang,  # type: ignore[arg-type]
                            source_code=source_code,
                            test_cases=list(config.get("hidden_tests") or []),
                            limits=limits,
                            idempotency_key=worker_idem_key,
                            entry_point=(
                                str(config["function_name"])
                                if config.get("function_name")
                                else None
                            ),
                        )
                    )
            except SandboxProviderUnavailableError as exc:
                await self._repo.mark_deferred_submission_dispatch_failed(
                    user_id=user_id,
                    assignment_id=assignment_id,
                    submission_id=reserved_row["submission_id"],
                    error_summary=str(exc),
                )
                raise
            except ValueError as exc:
                await self._repo.mark_deferred_submission_dispatch_failed(
                    user_id=user_id,
                    assignment_id=assignment_id,
                    submission_id=reserved_row["submission_id"],
                    error_summary=str(exc),
                )
                raise InvalidWeeklyMissionInputError(str(exc)) from exc
            except Exception as exc:
                await self._repo.mark_deferred_submission_dispatch_failed(
                    user_id=user_id,
                    assignment_id=assignment_id,
                    submission_id=reserved_row["submission_id"],
                    error_summary="Unexpected error dispatching sandbox execution.",
                )
                raise SandboxProviderUnavailableError(
                    "Unable to dispatch isolated sandbox execution."
                ) from exc

            sub_row = await self._repo.attach_deferred_submission_job(
                user_id=user_id,
                submission_id=reserved_row["submission_id"],
                execution_job_id=handle.job_id,
                execution_status=handle.status,
                execution_provider=handle.provider,
            )
            return SubmissionCreateResponse(
                submission=SubmissionItem(**sub_row),
                assignment_status="submitted",
                attempts_count=attempts_count,
                evidence_recorded=False,
                evidence_level=None,
            )

        try:
            sub_row, attempts_count, evidence_recorded = (
                await self._repo.create_submission_and_apply_outcome(
                    user_id=user_id,
                    assignment_id=assignment_id,
                    submission_type=body.submission_type,
                    payload=body.payload,
                    evaluation_status=outcome.evaluation_status,
                    assignment_status=outcome.assignment_status,
                    score=outcome.score,
                    feedback=outcome.feedback,
                    is_evaluated_now=outcome.is_evaluated_now,
                    evidence_level=outcome.evidence_level,
                    canonical_skill_id=assignment.get("canonical_skill_id"),
                    difficulty=assignment["difficulty"],
                    execution_status=exec_status,
                    execution_job_id=exec_job_id,
                    execution_provider=exec_provider,
                    idempotency_key=body.idempotency_key,
                )
            )
        except LookupError as exc:
            raise WeeklyMissionNotFoundError(str(exc)) from exc
        except ValueError as exc:
            raise InvalidWeeklyMissionStateError(str(exc)) from exc

        return SubmissionCreateResponse(
            submission=SubmissionItem(**sub_row),
            assignment_status=outcome.assignment_status,
            attempts_count=attempts_count,
            evidence_recorded=evidence_recorded,
            evidence_level=outcome.evidence_level,
        )

    async def poll_submission_status(
        self, user_id: UUID, submission_id: UUID
    ) -> SubmissionStatusResponse:
        ctx = await self._repo.get_submission_with_context(user_id, submission_id)
        if ctx is None:
            raise WeeklyMissionNotFoundError("Submission not found.")

        exec_status = ctx.get("execution_status")
        job_id = ctx.get("execution_job_id")
        if exec_status not in {"queued", "running"} or not job_id:
            return SubmissionStatusResponse(
                submission=SubmissionItem(**ctx),
                assignment_status=ctx["assignment_status"],
                evidence_recorded=False,
                evidence_level=None,
            )

        if not self._execution_provider.is_configured:
            raise SandboxProviderUnavailableError(
                "Isolated sandbox execution provider is not configured in this environment."
            )

        result = await self._execution_provider.poll_job(str(job_id))
        config = dict(ctx.get("evaluation_config") or {})
        if config.get("dialect"):
            outcome = evaluate_sql_execution(
                result=result,
                config=config,
                is_weekly_project=bool(ctx.get("is_weekly_project")),
            )
        else:
            outcome = evaluate_code_execution(
                result=result,
                config=config,
                is_weekly_project=bool(ctx.get("is_weekly_project")),
            )

        updated_row, evidence_recorded = await self._repo.update_submission_execution_outcome(
            user_id=user_id,
            submission_id=submission_id,
            assignment_id=ctx["assignment_id"],
            evaluation_status=outcome.evaluation_status,
            execution_status=result.status,
            assignment_status=outcome.assignment_status,
            score=outcome.score,
            feedback=outcome.feedback,
            is_evaluated_now=outcome.is_evaluated_now,
            evidence_level=outcome.evidence_level,
            canonical_skill_id=ctx.get("canonical_skill_id"),
            difficulty=ctx["difficulty"],
        )
        return SubmissionStatusResponse(
            submission=SubmissionItem(**updated_row),
            assignment_status=outcome.assignment_status,
            evidence_recorded=evidence_recorded,
            evidence_level=outcome.evidence_level,
        )

    async def list_assignment_submissions(
        self, user_id: UUID, assignment_id: UUID
    ) -> SubmissionListResponse:
        assignment = await self._repo.get_assignment_detail_for_user(user_id, assignment_id)
        if assignment is None:
            raise WeeklyMissionNotFoundError("Mission assignment not found.")
        rows = await self._repo.list_submissions_for_assignment(user_id, assignment_id)
        return SubmissionListResponse(
            assignment_id=assignment_id,
            items=[SubmissionItem(**r) for r in rows],
            total=len(rows),
        )

    async def get_submission(self, user_id: UUID, submission_id: UUID) -> SubmissionItem:
        row = await self._repo.get_submission_for_user(user_id, submission_id)
        if row is None:
            raise WeeklyMissionNotFoundError("Submission not found.")
        return SubmissionItem(**row)

    async def get_skill_evidence(
        self, user_id: UUID, skill_id: int | None = None
    ) -> SkillEvidenceResponse:
        summary_rows, recent_rows = await self._repo.get_skill_evidence(user_id, skill_id=skill_id)
        diff_by_rank: dict[int, MissionDifficulty] = {
            1: "beginner",
            2: "intermediate",
            3: "advanced",
        }
        demonstrated: list[SkillEvidenceSummaryItem] = []
        total_verified = 0
        total_self = 0

        for row in summary_rows:
            v_count = int(row["verified_count"])
            s_count = int(row["self_reported_count"])
            distinct_missions = int(row["distinct_missions_count"])
            max_rank = int(row.get("max_diff_rank") or 1)
            total_verified += v_count
            total_self += s_count

            # Never claim mastery ("demonstrated") from repeated identical challenges alone
            if v_count >= 2 and distinct_missions >= 2 and max_rank >= 2:
                signal = "demonstrated"
            elif v_count >= 1:
                signal = "practiced"
            else:
                signal = "emerging"

            demonstrated.append(
                SkillEvidenceSummaryItem(
                    skill_id=int(row["skill_id"]),
                    skill_name=row["skill_name"],
                    verified_count=v_count,
                    self_reported_count=s_count,
                    distinct_missions_count=distinct_missions,
                    highest_difficulty=diff_by_rank.get(max_rank, "beginner"),
                    proficiency_signal=signal,
                    is_profile_confirmed=bool(row.get("is_profile_confirmed", False)),
                    latest_verified_at=row["latest_verified_at"],
                )
            )

        return SkillEvidenceResponse(
            demonstrated_skills=demonstrated,
            recent_evidence=[VerifiedChallengeItem(**r) for r in recent_rows],
            total_verified_evidence=total_verified,
            total_self_reported_evidence=total_self,
        )

    async def get_summary(
        self, user_id: UUID, *, target_date: date | None = None
    ) -> WeeklyMissionsSummaryResponse:
        ref_date = target_date or _today_utc()
        week_start, week_end = compute_iso_week_bounds(ref_date)
        pref = await self.get_preferences(user_id)
        data = await self._repo.get_summary_counts(user_id, week_start)
        plan = data["plan"]
        assignments = data["assignments"]

        verified = sum(1 for a in assignments if a["status"] == "verified")
        self_completed = sum(1 for a in assignments if a["status"] == "self_completed")
        submitted = sum(1 for a in assignments if a["status"] == "submitted")
        skipped = sum(1 for a in assignments if a["status"] == "skipped")
        remaining = sum(
            1 for a in assignments if a["status"] in {"assigned", "in_progress"}
        )

        passed = int(data.get("total_passed_submissions") or 0)
        graded = int(data.get("total_graded_submissions") or 0)
        pass_rate = round((passed / graded) * 100.0, 1) if graded > 0 else 0.0

        return WeeklyMissionsSummaryResponse(
            week_start=week_start,
            week_end=week_end,
            has_active_plan=plan is not None,
            learning_mode=plan["learning_mode"] if plan else pref.learning_mode,
            daily_minutes=plan["daily_minutes"] if plan else pref.daily_minutes,
            total_assigned=len(assignments),
            verified_count=verified,
            self_completed_count=self_completed,
            submitted_pending_count=submitted,
            skipped_count=skipped,
            remaining_count=remaining,
            verified_pass_rate_pct=pass_rate,
            total_skill_evidence_count=int(data.get("total_skill_evidence_count") or 0),
        )

    async def get_skill_gap_pathways(
        self, user_id: UUID, *, limit: int = 8
    ) -> SkillGapPathwaysResponse:
        ctx = await self._repo.get_planner_context(user_id)
        profile = ctx["profile"]
        confirmed_ids = set(profile.get("confirmed_skill_ids") or [])
        preferred_role = profile.get("preferred_role")

        market = await self._repo.get_market_intelligence_snapshot(
            preferred_role=preferred_role,
            confirmed_skill_ids=confirmed_ids,
        )
        candidates = await self._repo.list_active_candidate_templates()
        by_template, verified_skills = await self._repo.get_user_assignment_template_statuses(
            user_id
        )
        pathways = build_skill_gap_pathways(
            confirmed_skill_ids=confirmed_ids,
            market=market,
            candidates=candidates,
            assignment_statuses_by_template=by_template,
            verified_skill_ids=verified_skills,
            limit=limit,
        )
        return SkillGapPathwaysResponse(
            market_data_available=market.market_data_available,
            market_snapshot_date=market.latest_snapshot_date,
            comparison_snapshot_date=market.comparison_snapshot_date,
            market_data_stale=market.market_data_stale,
            active_jobs_population=market.active_jobs_population,
            target_role=preferred_role,
            pathways=[
                SkillGapPathwayItem(
                    skill_id=p.skill_id,
                    skill_name=p.skill_name,
                    market_job_count=p.market_job_count,
                    market_company_count=p.market_company_count,
                    demand_delta_pct=p.demand_delta_pct,
                    coverage_status=p.coverage_status,  # type: ignore[arg-type]
                    technology_name=p.technology_name,
                    steps=[
                        PathwayStepItem(
                            template_id=s.template_id,
                            slug=s.slug,
                            title=s.title,
                            difficulty=s.difficulty,  # type: ignore[arg-type]
                            estimated_minutes=s.estimated_minutes,
                            evaluation_mode=s.evaluation_mode,  # type: ignore[arg-type]
                            step_order=s.step_order,
                            status=s.status,  # type: ignore[arg-type]
                            is_prerequisite_met=s.is_prerequisite_met,
                        )
                        for s in p.steps
                    ],
                )
                for p in pathways
            ],
        )

    async def _enrich_and_to_plan_response(
        self,
        user_id: UUID,
        plan: dict[str, Any],
        assignments: list[dict[str, Any]],
    ) -> WeeklyPlanResponse:
        if not assignments:
            return self._to_plan_response(plan, assignments)

        ctx = await self._repo.get_planner_context(user_id)
        profile = ctx["profile"]
        confirmed_ids = set(profile.get("confirmed_skill_ids") or [])
        preferred_role = profile.get("preferred_role")
        market = await self._repo.get_market_intelligence_snapshot(
            preferred_role=preferred_role,
            confirmed_skill_ids=confirmed_ids,
        )
        candidates = await self._repo.list_active_candidate_templates()
        cand_by_id = {c.template_id: c for c in candidates}

        enriched: list[dict[str, Any]] = []
        for a in assignments:
            tid = UUID(str(a["template_id"]))
            tmpl = cand_by_id.get(tid)
            if tmpl is not None:
                expl = build_recommendation_explanation(
                    template=tmpl,
                    source_reason=a["source_reason"],
                    preferred_role=preferred_role,
                    confirmed_skill_ids=confirmed_ids,
                    market=market,
                )
                enriched.append({**a, **expl})
            else:
                enriched.append(a)
        return self._to_plan_response(plan, enriched)

    @staticmethod
    def _to_plan_response(
        plan: dict[str, Any], assignments: list[dict[str, Any]]
    ) -> WeeklyPlanResponse:
        items = [MissionAssignmentItem(**a) for a in assignments]
        total_minutes = sum(item.estimated_minutes for item in items)
        return WeeklyPlanResponse(
            plan_id=plan["plan_id"],
            week_start=plan["week_start"],
            week_end=plan["week_end"],
            daily_minutes=plan["daily_minutes"],
            learning_mode=plan["learning_mode"],
            joined_midweek=bool(plan["joined_midweek"]),
            weekly_objectives=list(plan.get("weekly_objectives") or []),
            estimated_total_minutes=total_minutes,
            assignments=items,
        )

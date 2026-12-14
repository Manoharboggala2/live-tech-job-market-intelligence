"""Business logic for Career Intelligence modules."""

from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta, timezone
from typing import Any

logger = logging.getLogger(__name__)

from app.models.career_intelligence import (
    CareerActivityEvent,
    CareerOverviewResponse,
    CareerProgressResponse,
    CareerReadinessResponse,
    DataCompleteness,
    MissionDismissResponse,
    MissionItem,
    MissionsListResponse,
    MissionsOverviewSummary,
    ReadinessComponent,
    ReadinessSnapshotPoint,
    SkillDemandRadarItem,
    SkillDemandRadarResponse,
    WeeklyReportDetail,
    WeeklyReportsListResponse,
    WeeklyReportSummary,
)
from app.repositories.career_intelligence import CareerIntelligenceRepository


class MissionNotFoundError(LookupError):
    """Raised when an active mission does not exist for the authenticated user."""


class WeeklyReportNotFoundError(LookupError):
    """Raised when the requested weekly career report does not exist."""


def _utc_today() -> date:
    return datetime.now(timezone.utc).date()


def _iso_week_bounds(ref_date: date) -> tuple[date, date]:
    week_start = ref_date - timedelta(days=ref_date.weekday())
    return week_start, week_start + timedelta(days=6)


def calculate_readiness(
    *,
    inputs: dict[str, Any],
    avg_match_pct: float | None,
    matched_jobs_count: int,
    calculated_at: datetime | None = None,
) -> CareerReadinessResponse:
    """Deterministic, transparent readiness scoring that distinguishes missing data from zero."""
    now = calculated_at or datetime.now(timezone.utc)
    has_profile = bool(inputs.get("has_profile", False))
    pref_role = (inputs.get("preferred_role") or "").strip()
    exp_level = (inputs.get("experience_level") or "not_specified").strip()
    country = (inputs.get("preferred_country") or inputs.get("country") or "").strip()
    headline_or_bio = ((inputs.get("headline") or "") or (inputs.get("bio") or "")).strip()
    confirmed_ids = list(inputs.get("confirmed_skill_ids") or [])
    confirmed_count = len(confirmed_ids)
    pending_count = int(inputs.get("pending_skills_count") or 0)
    has_resume = bool(inputs.get("has_completed_resume", False))
    recent_apps = int(inputs.get("recent_applications_count") or 0)
    recent_saved = int(inputs.get("recent_saved_count") or 0)
    latest_snapshot = inputs.get("latest_snapshot_date")
    has_snapshots = latest_snapshot is not None

    missing_inputs: list[str] = []
    if not pref_role:
        missing_inputs.append("preferred_role")
    if exp_level == "not_specified":
        missing_inputs.append("experience_level")
    if not country:
        missing_inputs.append("country")
    if confirmed_count == 0:
        missing_inputs.append("confirmed_skills")
    if not has_resume:
        missing_inputs.append("completed_resume")
    if not has_snapshots:
        missing_inputs.append("market_snapshots")

    # 1. Profile completeness (20 pts)
    profile_parts = sum(
        1
        for v in (pref_role, exp_level != "not_specified", country, headline_or_bio)
        if bool(v)
    )
    if not has_profile and profile_parts == 0:
        profile_comp = ReadinessComponent(
            key="profile_completeness",
            label="Profile Completeness",
            score=None,
            max_score=20.0,
            status="incomplete",
            explanation="Profile has not been created yet.",
        )
    else:
        profile_score = round(profile_parts * 5.0, 1)
        profile_comp = ReadinessComponent(
            key="profile_completeness",
            label="Profile Completeness",
            score=profile_score,
            max_score=20.0,
            status="scored",
            explanation=f"{profile_parts}/4 core profile fields completed.",
        )

    # 2. Skill verification (30 pts)
    if confirmed_count == 0:
        skill_comp = ReadinessComponent(
            key="skill_verification",
            label="Skill Verification",
            score=None,
            max_score=30.0,
            status="incomplete",
            explanation=(
                f"No confirmed skills yet ({pending_count} pending review)."
                if pending_count > 0
                else "No confirmed skills added yet."
            ),
        )
    else:
        base_skill_pts = min(24.0, confirmed_count * 4.0)
        review_bonus = max(0.0, 6.0 - pending_count * 1.5)
        skill_score = round(min(30.0, base_skill_pts + review_bonus), 1)
        skill_comp = ReadinessComponent(
            key="skill_verification",
            label="Skill Verification",
            score=skill_score,
            max_score=30.0,
            status="scored",
            explanation=f"{confirmed_count} confirmed skills ({pending_count} pending review).",
        )

    # 3. Resume readiness (15 pts)
    if has_resume:
        resume_comp = ReadinessComponent(
            key="resume_readiness",
            label="Resume Readiness",
            score=15.0,
            max_score=15.0,
            status="scored",
            explanation="Processed resume is on file.",
        )
    else:
        resume_comp = ReadinessComponent(
            key="resume_readiness",
            label="Resume Readiness",
            score=None,
            max_score=15.0,
            status="incomplete",
            explanation="No completed resume uploaded yet.",
        )

    # 4. Market alignment (25 pts)
    if not has_snapshots:
        market_comp = ReadinessComponent(
            key="market_alignment",
            label="Market Alignment",
            score=None,
            max_score=25.0,
            status="unavailable",
            explanation="No market analytics snapshots available yet.",
        )
    elif confirmed_count == 0:
        market_comp = ReadinessComponent(
            key="market_alignment",
            label="Market Alignment",
            score=None,
            max_score=25.0,
            status="incomplete",
            explanation="Confirm at least one skill to measure market alignment.",
        )
    elif avg_match_pct is None or matched_jobs_count == 0:
        market_comp = ReadinessComponent(
            key="market_alignment",
            label="Market Alignment",
            score=None,
            max_score=25.0,
            status="unavailable",
            explanation="No active jobs matched your current target filters.",
        )
    else:
        market_score = round(min(25.0, (avg_match_pct / 100.0) * 25.0), 1)
        market_comp = ReadinessComponent(
            key="market_alignment",
            label="Market Alignment",
            score=market_score,
            max_score=25.0,
            status="scored",
            explanation=f"Average {avg_match_pct:.1f}% skill match across {matched_jobs_count} relevant active jobs.",
        )

    # 5. Application momentum (10 pts)
    momentum_score = round(min(10.0, recent_apps * 3.5 + recent_saved * 1.5), 1)
    momentum_comp = ReadinessComponent(
        key="application_momentum",
        label="Application Momentum",
        score=momentum_score,
        max_score=10.0,
        status="scored",
        explanation=f"{recent_apps} application updates and {recent_saved} saved jobs in the last 14 days.",
    )

    components = [profile_comp, skill_comp, resume_comp, market_comp, momentum_comp]

    if not pref_role or confirmed_count == 0:
        status = "incomplete_profile"
        overall_score: float | None = None
    elif not has_snapshots or market_comp.status == "unavailable":
        status = "insufficient_market_data"
        overall_score = None
    else:
        status = "ready"
        overall_score = round(sum(c.score or 0.0 for c in components), 1)

    return CareerReadinessResponse(
        overall_score=overall_score,
        status=status,
        components=components,
        missing_inputs=missing_inputs,
        data_completeness=DataCompleteness(
            has_profile=has_profile,
            has_preferred_role=bool(pref_role),
            has_confirmed_skills=confirmed_count > 0,
            has_completed_resume=has_resume,
            has_market_snapshots=has_snapshots,
            confirmed_skills_count=confirmed_count,
            pending_skills_count=pending_count,
        ),
        calculated_at=now,
    )


def _mission_specs(facts: dict[str, Any]) -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = [
        {
            "mission_code": "complete_profile",
            "title": "Complete your career profile",
            "description": "Fill preferred role, experience level, country, and headline.",
            "target_value": 4,
        },
        {
            "mission_code": "confirm_5_skills",
            "title": "Confirm 5 core skills",
            "description": "Verify at least 5 canonical skills in your profile.",
            "target_value": 5,
        },
        {
            "mission_code": "upload_resume",
            "title": "Upload and process a resume",
            "description": "Upload a PDF or DOCX resume for skill extraction.",
            "target_value": 1,
        },
        {
            "mission_code": "weekly_applications_2",
            "title": "Track 2 job applications this week",
            "description": "Log at least 2 applications in Application Tracker this week.",
            "target_value": 2,
        },
    ]
    if int(facts.get("pending_skills_count") or 0) > 0:
        specs.append(
            {
                "mission_code": "clear_pending_skills",
                "title": "Review pending extracted skills",
                "description": "Confirm or reject skills extracted from your resume.",
                "target_value": 1,
            }
        )
    return specs


def _mission_current_value(code: str, facts: dict[str, Any], target: int) -> int:
    if code == "complete_profile":
        raw = int(facts.get("profile_fields_filled") or 0)
    elif code == "confirm_5_skills":
        raw = int(facts.get("confirmed_skills_count") or 0)
    elif code == "upload_resume":
        raw = 1 if int(facts.get("completed_resumes_count") or 0) > 0 else 0
    elif code == "weekly_applications_2":
        raw = int(facts.get("weekly_applications_count") or 0)
    elif code == "clear_pending_skills":
        raw = 1 if int(facts.get("pending_skills_count") or 0) == 0 else 0
    else:
        raw = 0
    return max(0, min(target, raw))


class CareerIntelligenceService:
    """Orchestrates Career Intelligence modules using real authenticated user and market data."""

    def __init__(self, repo: CareerIntelligenceRepository) -> None:
        self._repo = repo

    async def get_readiness(self, user_id: str) -> CareerReadinessResponse:
        inputs = await self._repo.get_readiness_inputs(user_id)
        confirmed_ids = [int(s) for s in (inputs.get("confirmed_skill_ids") or [])]
        avg_match_pct: float | None = None
        matched_jobs_count = 0
        if confirmed_ids and inputs.get("latest_snapshot_date") is not None:
            avg_match_pct, matched_jobs_count = await self._repo.get_market_alignment_summary(
                confirmed_skill_ids=confirmed_ids,
                preferred_role=inputs.get("preferred_role"),
                experience_level=inputs.get("experience_level"),
                country=inputs.get("preferred_country") or inputs.get("country"),
            )
        return calculate_readiness(
            inputs=inputs,
            avg_match_pct=avg_match_pct,
            matched_jobs_count=matched_jobs_count,
        )

    async def get_missions(
        self, *, user_id: str, ref_date: date | None = None
    ) -> MissionsListResponse:
        week_start, week_end = _iso_week_bounds(ref_date or _utc_today())
        facts = await self._repo.get_mission_progress_facts(
            user_id=user_id, week_start=week_start, week_end=week_end
        )
        rows = await self._repo.provision_missions(
            user_id=user_id, week_start=week_start, specs=_mission_specs(facts)
        )

        newly_completed_ids: list[str] = []
        items: list[MissionItem] = []
        for row in rows:
            target = int(row["target_value"])
            status = str(row["status"])
            if status == "completed":
                current = target
            else:
                current = _mission_current_value(row["mission_code"], facts, target)
                if status == "active" and current >= target:
                    newly_completed_ids.append(str(row["mission_id"]))
                    status = "completed"
            pct = round((current / target) * 100.0, 1) if target > 0 else 0.0
            items.append(
                MissionItem(
                    mission_id=str(row["mission_id"]),
                    week_start=row["week_start"],
                    mission_code=row["mission_code"],
                    title=row["title"],
                    description=row.get("description"),
                    target_value=target,
                    current_value=current,
                    progress_percentage=pct,
                    status=status,  # type: ignore[arg-type]
                    completed_at=row.get("completed_at"),
                )
            )

        if newly_completed_ids:
            await self._repo.update_mission_completions(
                user_id=user_id, mission_ids=newly_completed_ids
            )

        completed_count = sum(1 for item in items if item.status == "completed")
        return MissionsListResponse(
            week_start=week_start,
            week_end=week_end,
            items=items,
            completed_count=completed_count,
            total_count=len(items),
        )

    async def dismiss_mission(
        self, *, user_id: str, mission_id: str
    ) -> MissionDismissResponse:
        row = await self._repo.dismiss_mission(user_id=user_id, mission_id=mission_id)
        if row is None:
            raise MissionNotFoundError("Active mission not found.")
        return MissionDismissResponse(
            mission_id=str(row["mission_id"]),
            status=row["status"],
        )

    async def get_skill_demand(
        self,
        *,
        user_id: str,
        country: str | None = None,
        role: str | None = None,
        limit: int = 15,
    ) -> SkillDemandRadarResponse:
        raw = await self._repo.get_skill_demand_radar(
            user_id=user_id, country=country, role=role, limit=limit
        )
        pop = int(raw.get("population_jobs") or 0)
        comp_date = raw.get("comparison_snapshot_date")
        trend_available = comp_date is not None

        items: list[SkillDemandRadarItem] = []
        for row in raw.get("items") or []:
            jc = int(row["job_count"])
            prev_jc = int(row["prev_job_count"]) if row.get("prev_job_count") is not None else None
            share = round((jc / pop) * 100.0, 1) if pop > 0 else 0.0
            delta: float | None = None
            if trend_available and prev_jc is not None and prev_jc > 0:
                delta = round(((jc - prev_jc) / prev_jc) * 100.0, 1)
            items.append(
                SkillDemandRadarItem(
                    skill_id=int(row["skill_id"]),
                    skill_name=row["skill_name"],
                    category=row.get("category"),
                    job_count=jc,
                    share_percent=share,
                    previous_job_count=prev_jc if trend_available else None,
                    trend_delta_percent=delta,
                    user_skill_status=row.get("user_skill_status", "missing"),
                )
            )

        return SkillDemandRadarResponse(
            snapshot_date=raw.get("snapshot_date"),
            comparison_snapshot_date=comp_date,
            trend_available=trend_available,
            population_jobs=pop,
            items=items,
        )

    async def get_progress(self, *, user_id: str, days: int = 90) -> CareerProgressResponse:
        raw = await self._repo.get_progress_timeline(user_id=user_id, days=days)
        snapshots = [
            ReadinessSnapshotPoint(**s) for s in (raw.get("snapshots") or [])
        ]
        events = [
            CareerActivityEvent(**e) for e in (raw.get("events") or [])
        ]
        return CareerProgressResponse(
            days=days,
            snapshots=snapshots,
            events=events,
            has_snapshots=len(snapshots) > 0,
        )

    async def list_reports(
        self, *, user_id: str, page: int = 1, page_size: int = 12
    ) -> WeeklyReportsListResponse:
        rows, total = await self._repo.list_weekly_reports(
            user_id=user_id, page=page, page_size=page_size
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return WeeklyReportsListResponse(
            items=[WeeklyReportSummary(**r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_report(self, *, user_id: str, week_start: date) -> WeeklyReportDetail:
        row = await self._repo.get_weekly_report(user_id=user_id, week_start=week_start)
        if row is None:
            raise WeeklyReportNotFoundError("Weekly career report not found.")
        return WeeklyReportDetail(**row)

    async def get_overview(self, user_id: str) -> CareerOverviewResponse:
        readiness = await self.get_readiness(user_id)
        missions = await self.get_missions(user_id=user_id)
        radar = await self.get_skill_demand(user_id=user_id, limit=5)
        reports = await self.list_reports(user_id=user_id, page=1, page_size=1)
        return CareerOverviewResponse(
            readiness=readiness,
            missions_summary=MissionsOverviewSummary(
                week_start=missions.week_start,
                active_count=sum(1 for m in missions.items if m.status == "active"),
                completed_count=missions.completed_count,
                total_count=missions.total_count,
            ),
            top_skill_demand=radar.items,
            trend_available=radar.trend_available,
            latest_report=reports.items[0] if reports.items else None,
        )

    async def persist_readiness_snapshot_for_user(
        self, *, user_id: str, snapshot_date: date | None = None
    ) -> bool:
        """Compute and idempotently persist today's UTC readiness snapshot for one user."""
        target_date = snapshot_date or _utc_today()
        readiness = await self.get_readiness(user_id)
        comp_map = {c.key: c.score for c in readiness.components}
        return await self._repo.insert_readiness_snapshot_if_absent(
            user_id=user_id,
            snapshot_date=target_date,
            overall_score=readiness.overall_score,
            component_scores=comp_map,
            confirmed_skills_count=readiness.data_completeness.confirmed_skills_count,
        )

    async def run_daily_readiness_snapshots(
        self, *, snapshot_date: date | None = None, batch_size: int = 100
    ) -> dict[str, int]:
        """Persist daily readiness snapshots across active users in bounded keyset batches."""
        target_date = snapshot_date or _utc_today()
        stats = {"processed": 0, "created": 0, "skipped_existing": 0, "failed": 0}
        after_user_id: str | None = None
        while True:
            user_ids = await self._repo.list_active_user_ids_batch(
                after_user_id=after_user_id, limit=batch_size
            )
            if not user_ids:
                break
            for uid in user_ids:
                stats["processed"] += 1
                try:
                    created = await self.persist_readiness_snapshot_for_user(
                        user_id=uid, snapshot_date=target_date
                    )
                    if created:
                        stats["created"] += 1
                    else:
                        stats["skipped_existing"] += 1
                except Exception as exc:
                    stats["failed"] += 1
                    if hasattr(self._repo, "rollback_quietly"):
                        await self._repo.rollback_quietly()
                    logger.warning(
                        "Daily readiness snapshot failed for a user",
                        extra={"error_type": type(exc).__name__},
                    )
            after_user_id = user_ids[-1]
            if len(user_ids) < batch_size:
                break
        return stats

    async def generate_weekly_report_for_user(
        self, *, user_id: str, week_start: date
    ) -> str:
        """Generate and persist one immutable weekly report if absent and sufficient data exists."""
        iso_start, iso_end = _iso_week_bounds(week_start)
        inputs = await self._repo.get_readiness_inputs(user_id)
        if not inputs:
            return "skipped_insufficient_data"

        confirmed_ids = [int(s) for s in (inputs.get("confirmed_skill_ids") or [])]
        src = await self._repo.get_weekly_report_source_data(
            user_id=user_id,
            week_start=iso_start,
            week_end=iso_end,
            confirmed_skill_ids=confirmed_ids,
        )
        if src.get("report_exists"):
            return "skipped_existing"

        apps_cnt = int(src.get("applications_count") or 0)
        missions_cnt = int(src.get("missions_completed_count") or 0)
        has_sufficient = bool(
            inputs.get("has_profile")
            or confirmed_ids
            or inputs.get("has_completed_resume")
            or apps_cnt > 0
            or missions_cnt > 0
        )
        if not has_sufficient:
            return "skipped_insufficient_data"

        readiness = await self.get_readiness(user_id)
        prior_score = src.get("prior_report_score")
        if prior_score is None:
            prior_score = src.get("prior_snapshot_score")

        readiness_delta: float | None = None
        delta_status = "unavailable_no_prior_baseline"
        if readiness.overall_score is not None and prior_score is not None:
            readiness_delta = round(readiness.overall_score - float(prior_score), 2)
            delta_status = "computed"
        elif readiness.overall_score is None:
            delta_status = f"unavailable_{readiness.status}"

        radar = await self.get_skill_demand(
            user_id=user_id,
            country=inputs.get("preferred_country") or inputs.get("country"),
            role=inputs.get("preferred_role"),
            limit=10,
        )
        top_skill_gaps = [
            item.skill_name
            for item in radar.items
            if item.user_skill_status != "confirmed"
        ][:3]
        next_actions: list[str] = []
        if "preferred_role" in readiness.missing_inputs:
            next_actions.append("Set your preferred target role in your profile.")
        if "completed_resume" in readiness.missing_inputs:
            next_actions.append("Upload a PDF or DOCX resume to extract canonical skills.")
        if readiness.data_completeness.pending_skills_count > 0:
            next_actions.append("Review pending skills extracted from your resume.")
        if top_skill_gaps:
            next_actions.append(f"Build or verify high-demand skills: {', '.join(top_skill_gaps)}.")

        payload: dict[str, Any] = {
            "readiness_status": readiness.status,
            "missing_inputs": readiness.missing_inputs,
            "confirmed_skills_count": readiness.data_completeness.confirmed_skills_count,
            "skills_confirmed_in_week": int(src.get("skills_confirmed_in_week") or 0),
            "jobs_saved_in_week": int(src.get("jobs_saved_in_week") or 0),
            "top_skill_gaps": top_skill_gaps,
            "recommended_next_actions": next_actions,
            "delta_status": delta_status,
        }
        created = await self._repo.insert_weekly_report_if_absent(
            user_id=user_id,
            week_start=iso_start,
            week_end=iso_end,
            readiness_score=readiness.overall_score,
            readiness_delta=readiness_delta,
            new_matching_jobs_count=int(src.get("new_matching_jobs_count") or 0),
            applications_count=apps_cnt,
            missions_completed_count=missions_cnt,
            report_payload=payload,
        )
        return "created" if created else "skipped_existing"

    async def run_weekly_career_reports(
        self,
        *,
        week_start: date | None = None,
        batch_size: int = 100,
        today: date | None = None,
    ) -> dict[str, int]:
        """Generate weekly career reports for a completed Monday-Sunday ISO week."""
        ref_today = today or _utc_today()
        if week_start is None:
            current_monday, _ = _iso_week_bounds(ref_today)
            target_week_start = current_monday - timedelta(days=7)
        else:
            target_week_start, target_week_end = _iso_week_bounds(week_start)
            if target_week_end >= ref_today:
                raise ValueError(
                    "Cannot generate weekly report for an incomplete or future ISO week."
                )

        stats = {
            "processed": 0,
            "created": 0,
            "skipped_existing": 0,
            "skipped_insufficient_data": 0,
            "failed": 0,
        }
        after_user_id: str | None = None
        while True:
            user_ids = await self._repo.list_active_user_ids_batch(
                after_user_id=after_user_id, limit=batch_size
            )
            if not user_ids:
                break
            for uid in user_ids:
                stats["processed"] += 1
                try:
                    outcome = await self.generate_weekly_report_for_user(
                        user_id=uid, week_start=target_week_start
                    )
                    stats[outcome] += 1
                except Exception as exc:
                    stats["failed"] += 1
                    if hasattr(self._repo, "rollback_quietly"):
                        await self._repo.rollback_quietly()
                    logger.warning(
                        "Weekly career report generation failed for a user",
                        extra={"error_type": type(exc).__name__},
                    )
            after_user_id = user_ids[-1]
            if len(user_ids) < batch_size:
                break
        return stats

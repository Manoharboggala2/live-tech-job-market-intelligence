"""Deterministic personalized job recommendation engine (Phase 30.6)."""

from __future__ import annotations

import math
import re
from datetime import date, datetime, timezone
from typing import Any

from app.models.recommendations import (
    RecommendationDetailResponse,
    RecommendationFeedbackResponse,
    RecommendationItem,
    RecommendationListResponse,
    RecommendationScoreBreakdown,
    RecommendationSummaryResponse,
)
from app.repositories.recommendations import RecommendationsRepository
from app.services.skill_match import compute_skill_match

FORMULA_SUMMARY = (
    "50% Confirmed Skill Match + 20% Title Relevance + 15% Experience Compatibility "
    "+ 10% Location Compatibility + 5% Saved Activity & Freshness"
)

_EXP_ORDER = {"fresher": 0, "internship": 0, "junior": 1, "mid": 2, "senior": 3}
_STOP_TOKENS = {"and", "or", "the", "a", "an", "in", "of", "for", "with", "at"}


class RecommendationJobNotFoundError(Exception):
    """Raised when the requested active job posting does not exist."""


def _tokenize(text: str | None) -> set[str]:
    if not text:
        return set()
    return {
        tok
        for tok in re.findall(r"[a-z0-9]+", text.lower())
        if len(tok) > 1 and tok not in _STOP_TOKENS
    }


def _score_experience(user_exp: str, job_exp: str) -> tuple[float, str]:
    u = (user_exp or "not_specified").lower()
    j = (job_exp or "not_specified").lower()
    if u == "not_specified" or j == "not_specified":
        return 7.5, "neutral"
    if u == j:
        return 15.0, "exact"
    if u in _EXP_ORDER and j in _EXP_ORDER:
        diff = abs(_EXP_ORDER[u] - _EXP_ORDER[j])
        if diff == 1:
            return 10.0, "close"
        return 0.0, "mismatch"
    return 7.5, "neutral"


def _score_title(
    preferred_title: str | None,
    current_title: str | None,
    job_title: str,
    tech_role: str | None,
) -> tuple[float, str]:
    pref = (preferred_title or "").strip().lower()
    curr = (current_title or "").strip().lower()
    if not pref and not curr:
        return 0.0, "unknown"

    jt = (job_title or "").lower()
    tr = (tech_role or "").lower()
    if pref and (pref in jt or pref in tr):
        return 20.0, "strong"

    user_tokens = _tokenize(preferred_title) | _tokenize(current_title)
    job_tokens = _tokenize(job_title) | _tokenize(tech_role)
    if not user_tokens or not job_tokens:
        return 0.0, "none"
    overlap = len(user_tokens & job_tokens) / len(user_tokens)
    score = round(min(20.0, overlap * 20.0), 1)
    if score >= 12.0:
        return score, "strong"
    if score >= 6.0:
        return score, "partial"
    return score, "weak"


def _score_location(
    profile: dict[str, Any],
    job: dict[str, Any],
) -> tuple[float, str]:
    user_country = (profile.get("preferred_country") or profile.get("country") or "").strip().lower()
    user_city = (profile.get("preferred_city") or profile.get("location") or "").strip().lower()
    job_country = (job.get("country_code") or "").strip().lower()
    job_loc = (job.get("location_label") or "").strip().lower()
    job_wm = (job.get("work_mode") or "").strip().lower()

    if job_wm == "remote":
        return 10.0, "remote"
    if user_city and user_city in job_loc:
        return 10.0, "match"
    if user_country and (
        user_country == job_country or user_country in job_loc
    ):
        return 8.0, "match"
    if not user_country and not user_city:
        return 5.0, "unspecified"
    return 0.0, "mismatch"


def _score_activity_and_freshness(
    job: dict[str, Any],
    saved_roles: set[str],
) -> float:
    pts = 0.0
    role = str(job.get("technology_role") or "").lower()
    if role and role in saved_roles:
        pts += 3.0

    posted = job.get("posted_date")
    if isinstance(posted, datetime):
        posted = posted.date()
    if isinstance(posted, date):
        age_days = max(0, (datetime.now(timezone.utc).date() - posted).days)
        if age_days <= 7:
            pts += 2.0
        elif age_days <= 14:
            pts += 1.0
    return round(min(5.0, pts), 1)


def score_job_recommendation(
    *,
    job: dict[str, Any],
    job_skills: list[dict[str, Any]],
    signals: dict[str, Any],
) -> tuple[RecommendationItem, list[Any]]:
    """Compute deterministic recommendation score (0-100) and human explanation."""
    profile = signals.get("profile") or {}
    confirmed_skills = signals.get("confirmed_skills") or []
    saved_roles = signals.get("saved_roles") or set()
    feedback_by_job = signals.get("feedback_by_job") or {}

    skill_comp = compute_skill_match(
        confirmed_user_skills=confirmed_skills,
        job_required_skills=job_skills,
    )
    skill_pts = round((skill_comp.match_percentage / 100.0) * 50.0, 1)

    title_pts, title_rel = _score_title(
        profile.get("preferred_role"),
        profile.get("current_job_title"),
        job.get("title", ""),
        job.get("technology_role"),
    )
    exp_pts, exp_compat = _score_experience(
        profile.get("experience_level", "not_specified"),
        job.get("experience_level", "not_specified"),
    )
    loc_pts, loc_compat = _score_location(profile, job)
    act_pts = _score_activity_and_freshness(job, saved_roles)

    total_score = round(min(100.0, skill_pts + title_pts + exp_pts + loc_pts + act_pts), 1)

    reasons: list[str] = []
    if skill_comp.matched_count > 0:
        reasons.append(
            f"Matches {skill_comp.matched_count}/{skill_comp.total_required_skills} required skills"
        )
    if title_rel == "strong":
        reasons.append("Strong role title alignment")
    elif title_rel == "partial":
        reasons.append("Partial role title overlap")
    if exp_compat == "exact":
        reasons.append("Exact experience-level fit")
    elif exp_compat == "close":
        reasons.append("Adjacent experience level")
    if loc_compat == "remote":
        reasons.append("Remote-friendly")
    elif loc_compat == "match":
        reasons.append("Matches your location preference")
    if not reasons:
        reasons.append("Active opportunity matching your baseline profile")

    jid = int(job["job_id"])
    item = RecommendationItem(
        job_id=jid,
        title=job["title"],
        company_name=job["company_name"],
        location_label=job["location_label"],
        country_code=job["country_code"],
        work_mode=job["work_mode"],
        employment_type=job["employment_type"],
        experience_level=job["experience_level"],
        posted_date=job.get("posted_date"),
        job_url=job.get("job_url"),
        recommendation_score=total_score,
        skill_match_percentage=skill_comp.match_percentage,
        experience_compatibility=exp_compat,
        title_relevance=title_rel,
        location_compatibility=loc_compat,
        matching_skills=skill_comp.matching_skills,
        missing_required_skills=skill_comp.missing_required_skills,
        explanation="; ".join(reasons),
        breakdown=RecommendationScoreBreakdown(
            skill_score=skill_pts,
            title_score=title_pts,
            experience_score=exp_pts,
            location_score=loc_pts,
            activity_freshness_score=act_pts,
        ),
        user_feedback=feedback_by_job.get(jid),
    )
    return item, skill_comp.additional_matching_skills


def _has_sufficient_profile(signals: dict[str, Any]) -> bool:
    profile = signals.get("profile") or {}
    confirmed = signals.get("confirmed_skills") or []
    return bool(
        confirmed
        or profile.get("preferred_role")
        or profile.get("current_job_title")
        or profile.get("country")
        or (profile.get("experience_level") and profile.get("experience_level") != "not_specified")
    )


class RecommendationsService:
    """Orchestrates personalized job recommendations & feedback."""

    def __init__(self, repo: RecommendationsRepository) -> None:
        self._repo = repo

    @staticmethod
    def _excluded_job_ids(signals: dict[str, Any]) -> set[int]:
        excluded = set(signals["applied_job_ids"])
        for jid, fb in signals["feedback_by_job"].items():
            if fb in {"not_relevant", "already_applied"}:
                excluded.add(jid)
        return excluded

    async def _score_all(
        self,
        *,
        user_id: str,
        country: str | None = None,
        experience_level: str | None = None,
        min_score: float = 0.0,
        sort: str = "score_desc",
    ) -> tuple[list[RecommendationItem], dict[str, Any]]:
        signals = await self._repo.get_user_signals(user_id)
        excluded = self._excluded_job_ids(signals)

        jobs, skills_map = await self._repo.list_candidate_jobs(
            country=country,
            experience_level=experience_level,
            excluded_job_ids=excluded,
        )

        scored: list[RecommendationItem] = []
        seen_ids: set[int] = set()
        for job in jobs:
            jid = int(job["job_id"])
            if jid in seen_ids:
                continue
            seen_ids.add(jid)
            item, _ = score_job_recommendation(
                job=job,
                job_skills=skills_map.get(jid, []),
                signals=signals,
            )
            if item.recommendation_score >= min_score:
                scored.append(item)

        if sort == "newest":
            scored.sort(
                key=lambda r: (
                    r.posted_date or date.min,
                    r.recommendation_score,
                    r.job_id,
                ),
                reverse=True,
            )
        else:
            scored.sort(
                key=lambda r: (
                    r.recommendation_score,
                    r.posted_date or date.min,
                    r.job_id,
                ),
                reverse=True,
            )
        return scored, signals

    async def list_recommendations(
        self,
        *,
        user_id: str,
        country: str | None = None,
        experience_level: str | None = None,
        min_score: float = 0.0,
        sort: str = "score_desc",
        page: int = 1,
        page_size: int = 20,
    ) -> RecommendationListResponse:
        if hasattr(self._repo, "list_ranked_recommendations"):
            signals = await self._repo.get_user_signals(user_id)
            excluded = self._excluded_job_ids(signals)
            rows, total, skills_map = await self._repo.list_ranked_recommendations(
                signals=signals,
                country=country,
                experience_level=experience_level,
                excluded_job_ids=excluded,
                min_score=min_score,
                sort=sort,
                page=page,
                page_size=page_size,
            )
            items = [
                score_job_recommendation(
                    job=job,
                    job_skills=skills_map.get(int(job["job_id"]), []),
                    signals=signals,
                )[0]
                for job in rows
            ]
            total_pages = math.ceil(total / page_size) if total > 0 else 0
            return RecommendationListResponse(
                items=items,
                total=total,
                page=page,
                page_size=page_size,
                total_pages=total_pages,
                has_sufficient_profile=_has_sufficient_profile(signals),
            )

        scored, signals = await self._score_all(
            user_id=user_id,
            country=country,
            experience_level=experience_level,
            min_score=min_score,
            sort=sort,
        )
        total = len(scored)
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        start = (page - 1) * page_size
        return RecommendationListResponse(
            items=scored[start : start + page_size],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            has_sufficient_profile=_has_sufficient_profile(signals),
        )

    async def get_summary(self, user_id: str) -> RecommendationSummaryResponse:
        if hasattr(self._repo, "get_summary_recommendations"):
            signals = await self._repo.get_user_signals(user_id)
            excluded = self._excluded_job_ids(signals)
            rows, total, high_fit, avg_score, skills_map = (
                await self._repo.get_summary_recommendations(
                    signals=signals,
                    excluded_job_ids=excluded,
                    top_limit=5,
                )
            )
            top_items = [
                score_job_recommendation(
                    job=job,
                    job_skills=skills_map.get(int(job["job_id"]), []),
                    signals=signals,
                )[0]
                for job in rows
            ]
            return RecommendationSummaryResponse(
                total_recommendations=total,
                high_fit_count=high_fit,
                average_score=avg_score,
                confirmed_skills_count=len(signals["confirmed_skills"]),
                has_sufficient_profile=_has_sufficient_profile(signals),
                top_recommendations=top_items,
                formula_summary=FORMULA_SUMMARY,
            )

        scored, signals = await self._score_all(user_id=user_id)
        total = len(scored)
        high_fit = sum(1 for r in scored if r.recommendation_score >= 70.0)
        avg_score = round(sum(r.recommendation_score for r in scored) / total, 1) if total > 0 else 0.0
        return RecommendationSummaryResponse(
            total_recommendations=total,
            high_fit_count=high_fit,
            average_score=avg_score,
            confirmed_skills_count=len(signals["confirmed_skills"]),
            has_sufficient_profile=_has_sufficient_profile(signals),
            top_recommendations=scored[:5],
            formula_summary=FORMULA_SUMMARY,
        )

    async def get_recommendation_detail(
        self, *, user_id: str, job_id: int
    ) -> RecommendationDetailResponse:
        job = await self._repo.get_active_job(job_id)
        if job is None:
            raise RecommendationJobNotFoundError("Active job posting not found.")
        signals = await self._repo.get_user_signals(user_id)
        skills_map = await self._repo.get_skills_for_jobs([job_id])
        item, additional = score_job_recommendation(
            job=job,
            job_skills=skills_map.get(job_id, []),
            signals=signals,
        )
        return RecommendationDetailResponse(
            **item.model_dump(),
            description=job.get("description"),
            additional_matching_skills=additional,
            formula_summary=FORMULA_SUMMARY,
        )

    async def submit_feedback(
        self, *, user_id: str, job_id: int, feedback: str
    ) -> RecommendationFeedbackResponse:
        row = await self._repo.upsert_feedback(
            user_id=user_id, job_id=job_id, feedback=feedback
        )
        if row is None:
            raise RecommendationJobNotFoundError("Job posting not found.")
        return RecommendationFeedbackResponse(
            job_id=int(row["job_id"]),
            feedback=row["feedback"],
            updated_at=row.get("updated_at"),
        )

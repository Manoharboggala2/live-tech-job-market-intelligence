"""Explainable market-backed recommendation reasons and skill-gap learning pathways."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from app.services.weekly_mission_planner import CandidateTemplate


@dataclass(frozen=True, slots=True)
class SkillMarketSignal:
    skill_id: int
    skill_name: str
    active_job_count: int
    company_count: int
    latest_snapshot_count: int | None = None
    previous_snapshot_count: int | None = None
    demand_delta_pct: float | None = None


@dataclass(frozen=True, slots=True)
class MarketIntelligenceSnapshot:
    market_data_available: bool
    latest_snapshot_date: date | None
    comparison_snapshot_date: date | None
    market_data_stale: bool
    active_jobs_population: int
    skill_signals: dict[int, SkillMarketSignal]
    ordered_demand_skill_ids: list[int]
    cooccurring_skill_ids: set[int]


@dataclass(frozen=True, slots=True)
class PathwayStep:
    template_id: UUID
    slug: str
    title: str
    difficulty: str
    estimated_minutes: int
    evaluation_mode: str
    step_order: int
    status: str  # completed_verified | self_completed | in_progress | available | locked_prerequisite
    is_prerequisite_met: bool


@dataclass(frozen=True, slots=True)
class SkillGapPathway:
    skill_id: int
    skill_name: str
    market_job_count: int
    market_company_count: int
    demand_delta_pct: float | None
    coverage_status: str  # available | unavailable
    technology_name: str | None
    steps: list[PathwayStep]


def build_recommendation_explanation(
    *,
    template: CandidateTemplate,
    source_reason: str,
    preferred_role: str | None,
    confirmed_skill_ids: set[int],
    market: MarketIntelligenceSnapshot,
) -> dict[str, Any]:
    """Produce a grounded, non-fabricated explanation for a recommended or selected mission."""
    skill_id = template.canonical_skill_id
    sig = market.skill_signals.get(skill_id) if skill_id is not None else None

    if source_reason == "user_selected":
        reason = f"Continues your selected learning track ({template.technology_name})."
    elif sig is not None and skill_id not in confirmed_skill_ids and sig.active_job_count > 0:
        trend_note = (
            f" ({sig.demand_delta_pct:+.1f}% vs prior snapshot)"
            if sig.demand_delta_pct is not None
            else ""
        )
        reason = (
            f"Addresses skill gap in {sig.skill_name}, requested in "
            f"{sig.active_job_count:,} active jobs across {sig.company_count:,} employers{trend_note}."
        )
    elif sig is not None and skill_id in market.cooccurring_skill_ids and sig.active_job_count > 0:
        reason = (
            f"Frequently co-occurs with your confirmed skills across "
            f"{sig.active_job_count:,} active postings."
        )
    elif preferred_role and preferred_role.strip():
        reason = f"Aligned with your target role ({preferred_role.strip()})."
    elif skill_id is not None and skill_id in confirmed_skill_ids:
        reason = f"Builds deeper verified evidence for your existing {template.technology_name} skill."
    else:
        reason = f"Selected for {template.difficulty}-level progression in {template.technology_name}."

    return {
        "recommendation_reason": reason,
        "addressed_skill_name": sig.skill_name if sig is not None else template.technology_name,
        "market_job_count": sig.active_job_count if sig is not None else None,
        "market_company_count": sig.company_count if sig is not None else None,
        "market_snapshot_date": market.latest_snapshot_date,
        "market_demand_delta_pct": sig.demand_delta_pct if sig is not None else None,
    }


def build_skill_gap_pathways(
    *,
    confirmed_skill_ids: set[int],
    market: MarketIntelligenceSnapshot,
    candidates: list[CandidateTemplate],
    assignment_statuses_by_template: dict[UUID, str],
    verified_skill_ids: set[int],
    limit: int = 8,
) -> list[SkillGapPathway]:
    """Map top market-demanded skill gaps to ordered multi-step mission pathways."""
    if not market.market_data_available or not market.ordered_demand_skill_ids:
        return []

    diff_rank = {"beginner": 1, "intermediate": 2, "advanced": 3}
    gap_skill_ids = [
        sid for sid in market.ordered_demand_skill_ids if sid not in confirmed_skill_ids
    ][:limit]

    templates_by_skill: dict[int, list[CandidateTemplate]] = {}
    for tmpl in candidates:
        if tmpl.canonical_skill_id is not None:
            templates_by_skill.setdefault(tmpl.canonical_skill_id, []).append(tmpl)

    pathways: list[SkillGapPathway] = []
    for sid in gap_skill_ids:
        sig = market.skill_signals.get(sid)
        if sig is None:
            continue
        matching = list(templates_by_skill.get(sid, []))
        matching.sort(
            key=lambda t: (diff_rank.get(t.difficulty, 2), t.estimated_minutes, t.slug)
        )

        if not matching:
            pathways.append(
                SkillGapPathway(
                    skill_id=sid,
                    skill_name=sig.skill_name,
                    market_job_count=sig.active_job_count,
                    market_company_count=sig.company_count,
                    demand_delta_pct=sig.demand_delta_pct,
                    coverage_status="unavailable",
                    technology_name=None,
                    steps=[],
                )
            )
            continue

        has_foundational_verified = sid in verified_skill_ids or any(
            assignment_statuses_by_template.get(t.template_id) == "verified"
            and t.difficulty in {"beginner", "intermediate"}
            for t in matching
        )
        has_beginner_option = any(t.difficulty == "beginner" for t in matching)

        steps: list[PathwayStep] = []
        for idx, tmpl in enumerate(matching, start=1):
            raw_status = assignment_statuses_by_template.get(tmpl.template_id)
            prereq_met = True
            if tmpl.difficulty == "advanced" and has_beginner_option and not has_foundational_verified:
                prereq_met = False

            if raw_status == "verified":
                step_status = "completed_verified"
            elif raw_status == "self_completed":
                step_status = "self_completed"
            elif raw_status in {"assigned", "in_progress", "submitted"}:
                step_status = "in_progress"
            elif not prereq_met:
                step_status = "locked_prerequisite"
            else:
                step_status = "available"

            steps.append(
                PathwayStep(
                    template_id=tmpl.template_id,
                    slug=tmpl.slug,
                    title=tmpl.title,
                    difficulty=tmpl.difficulty,
                    estimated_minutes=tmpl.estimated_minutes,
                    evaluation_mode=tmpl.evaluation_mode if hasattr(tmpl, "evaluation_mode") else "structured_rubric",
                    step_order=idx,
                    status=step_status,
                    is_prerequisite_met=prereq_met,
                )
            )

        pathways.append(
            SkillGapPathway(
                skill_id=sid,
                skill_name=sig.skill_name,
                market_job_count=sig.active_job_count,
                market_company_count=sig.company_count,
                demand_delta_pct=sig.demand_delta_pct,
                coverage_status="available",
                technology_name=matching[0].technology_name,
                steps=steps,
            )
        )

    return pathways

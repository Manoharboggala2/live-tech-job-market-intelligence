"""Deterministic, explainable Weekly Mission Planner with hybrid allocation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from app.models.weekly_missions import LearningMode, MissionDifficulty, SourceReason


@dataclass(frozen=True, slots=True)
class CandidateTemplate:
    template_id: UUID
    slug: str
    category_slug: str
    category_name: str
    technology_id: UUID
    technology_slug: str
    technology_name: str
    canonical_skill_id: int | None
    title: str
    description: str
    mission_type: str
    difficulty: MissionDifficulty
    estimated_minutes: int
    learning_objectives: list[str]
    prerequisites: list[str]
    is_weekly_project: bool
    evaluation_mode: str = "structured_rubric"


@dataclass(frozen=True, slots=True)
class PlannerInputs:
    user_id: UUID
    week_start: date
    today: date
    learning_mode: LearningMode
    daily_minutes: int
    difficulty_preference: str
    preferred_role: str | None
    experience_level: str
    confirmed_skill_ids: set[int]
    confirmed_skill_names: set[str]
    market_demand_skill_ids: list[int]
    selected_technology_ids: list[UUID]
    selected_technology_priorities: dict[UUID, int]
    recent_completed_template_ids: set[UUID]
    verified_count: int
    avg_verified_score: float | None
    failed_attempts_count: int
    hybrid_personalized_ratio: float


@dataclass(frozen=True, slots=True)
class PlannedAssignment:
    template: CandidateTemplate
    scheduled_date: date
    day_index: int
    is_weekly_project: bool
    source_reason: SourceReason


@dataclass(frozen=True, slots=True)
class PlannedWeek:
    week_start: date
    week_end: date
    joined_midweek: bool
    target_difficulty: MissionDifficulty
    weekly_objectives: list[str]
    assignments: list[PlannedAssignment]


def compute_iso_week_bounds(reference_date: date) -> tuple[date, date]:
    """Return (Monday, Sunday) ISO week bounds for a given date."""
    monday = reference_date - timedelta(days=reference_date.isoweekday() - 1)
    sunday = monday + timedelta(days=6)
    return monday, sunday


def determine_target_difficulty(inputs: PlannerInputs) -> MissionDifficulty:
    """Adapt target difficulty using explicit preference, profile, and verified performance."""
    if inputs.difficulty_preference in {"beginner", "intermediate", "advanced"}:
        return inputs.difficulty_preference  # type: ignore[return-value]

    exp = (inputs.experience_level or "not_specified").strip().lower()
    if exp == "senior":
        base: MissionDifficulty = "advanced"
    elif exp == "mid":
        base = "intermediate"
    else:
        base = "beginner"

    # Genuine verified performance adaptation (never based on self-report checkboxes)
    if inputs.verified_count >= 2 and inputs.avg_verified_score is not None:
        if inputs.avg_verified_score >= 80.0:
            if base == "beginner":
                return "intermediate"
            if base == "intermediate":
                return "advanced"
        elif inputs.avg_verified_score < 60.0 and inputs.failed_attempts_count >= 2:
            if base == "advanced":
                return "intermediate"
            if base == "intermediate":
                return "beginner"
    return base


def _difficulty_distance(target: MissionDifficulty, actual: MissionDifficulty) -> int:
    order = {"beginner": 0, "intermediate": 1, "advanced": 2}
    return abs(order[target] - order[actual])


def _prerequisites_met(template: CandidateTemplate, inputs: PlannerInputs, target_diff: MissionDifficulty) -> bool:
    """Guard against assigning advanced missions when foundational prerequisites are unmet."""
    if template.difficulty == "advanced" and target_diff == "beginner" and inputs.verified_count == 0:
        return False
    if not template.prerequisites:
        return True
    # If user has verified missions or confirmed skills matching tech/prereq keywords, allow
    known_tokens = {name.lower() for name in inputs.confirmed_skill_names}
    known_tokens.add(template.technology_name.lower())
    if template.difficulty == "beginner":
        return True
    if inputs.verified_count >= 1 or template.technology_id in inputs.selected_technology_ids:
        return True
    if template.canonical_skill_id is not None and template.canonical_skill_id in inputs.confirmed_skill_ids:
        return True
    # Check if any prerequisite keyword appears in confirmed skills
    for prereq in template.prerequisites:
        prereq_lower = prereq.lower()
        if any(tok in prereq_lower for tok in known_tokens if len(tok) >= 2):
            return True
    # Allow intermediate if user is mid/senior; block unbacked advanced
    return template.difficulty != "advanced"


def _score_personalized_candidate(
    template: CandidateTemplate,
    inputs: PlannerInputs,
    target_diff: MissionDifficulty,
) -> tuple[float, SourceReason]:
    score = 0.0
    reason: SourceReason = "adaptive_review"

    skill_id = template.canonical_skill_id
    demand_rank = {sid: idx for idx, sid in enumerate(inputs.market_demand_skill_ids)}

    if skill_id is not None:
        if skill_id not in inputs.confirmed_skill_ids and skill_id in demand_rank:
            score += 45.0 - min(demand_rank[skill_id], 20)
            reason = "role_gap"
        elif skill_id in demand_rank:
            score += 25.0 - min(demand_rank[skill_id], 15) * 0.5
            reason = "market_demand"
        elif skill_id in inputs.confirmed_skill_ids:
            score += 18.0
            reason = "adaptive_review"

    role = (inputs.preferred_role or "").strip().lower()
    if role:
        role_words = [w for w in role.replace("/", " ").split() if len(w) >= 3]
        haystack = f"{template.title} {template.description} {template.category_name} {template.technology_name}".lower()
        if any(word in haystack for word in role_words):
            score += 22.0
            if reason == "adaptive_review":
                reason = "role_gap"

    # Workload fit
    if template.estimated_minutes <= inputs.daily_minutes:
        score += 15.0
    elif template.estimated_minutes <= inputs.daily_minutes + 15:
        score += 6.0
    else:
        score -= 10.0

    # Difficulty closeness
    diff_dist = _difficulty_distance(target_diff, template.difficulty)
    score += {0: 20.0, 1: 8.0, 2: -12.0}[diff_dist]

    return score, reason


def _score_custom_candidate(
    template: CandidateTemplate,
    inputs: PlannerInputs,
    target_diff: MissionDifficulty,
) -> float:
    score = 0.0
    if template.technology_id in inputs.selected_technology_priorities:
        priority = inputs.selected_technology_priorities[template.technology_id]
        score += 50.0 + priority * 5.0
    if template.estimated_minutes <= inputs.daily_minutes:
        score += 15.0
    elif template.estimated_minutes <= inputs.daily_minutes + 15:
        score += 6.0
    else:
        score -= 8.0
    score += {0: 18.0, 1: 7.0, 2: -10.0}[_difficulty_distance(target_diff, template.difficulty)]
    return score


def build_weekly_plan(
    *,
    inputs: PlannerInputs,
    candidates: list[CandidateTemplate],
) -> PlannedWeek:
    """Build a deterministic, deduplicated ISO Monday-Sunday weekly learning plan."""
    week_start, week_end = compute_iso_week_bounds(inputs.week_start)
    joined_midweek = inputs.today > week_start and inputs.today <= week_end
    start_day_index = inputs.today.isoweekday() if joined_midweek else 1

    target_diff = determine_target_difficulty(inputs)

    # Filter out recently completed templates when alternatives exist, and check prerequisites
    eligible = [
        t
        for t in candidates
        if t.template_id not in inputs.recent_completed_template_ids
        and _prerequisites_met(t, inputs, target_diff)
    ]
    if len(eligible) < 3:
        # Relax recent-completion exclusion only if catalogue is otherwise too small
        eligible = [t for t in candidates if _prerequisites_met(t, inputs, target_diff)]

    daily_candidates = [t for t in eligible if not t.is_weekly_project]
    project_candidates = [t for t in eligible if t.is_weekly_project]

    remaining_days = list(range(start_day_index, 8))
    include_project = bool(project_candidates) and 7 in remaining_days and (
        inputs.daily_minutes >= 45 or len(remaining_days) >= 3
    )
    daily_slots = [d for d in remaining_days if not (include_project and d == 7)]

    # Determine personalized vs custom slot counts
    num_daily = len(daily_slots)
    has_custom = bool(inputs.selected_technology_ids)
    if inputs.learning_mode == "custom" and has_custom:
        personalized_count = 0
        custom_count = num_daily
    elif inputs.learning_mode == "recommended" or not has_custom:
        personalized_count = num_daily
        custom_count = 0
    else:
        personalized_count = round(num_daily * inputs.hybrid_personalized_ratio)
        custom_count = num_daily - personalized_count

    used_template_ids: set[UUID] = set()
    chosen: list[tuple[CandidateTemplate, SourceReason]] = []

    # Rank custom pool (strictly user-selected technologies first)
    custom_pool = [
        t for t in daily_candidates if t.technology_id in inputs.selected_technology_priorities
    ]
    custom_pool.sort(
        key=lambda t: (-_score_custom_candidate(t, inputs, target_diff), t.slug)
    )

    # Rank personalized pool
    personalized_scored = [
        (t, *_score_personalized_candidate(t, inputs, target_diff))
        for t in daily_candidates
    ]
    personalized_scored.sort(key=lambda item: (-item[1], item[0].slug))

    # Pick custom missions
    for t in custom_pool:
        if len([x for x in chosen if x[1] == "user_selected"]) >= custom_count:
            break
        if t.template_id not in used_template_ids:
            used_template_ids.add(t.template_id)
            chosen.append((t, "user_selected"))

    # Pick personalized missions
    for t, _score, reason in personalized_scored:
        if len(chosen) >= num_daily:
            break
        if t.template_id not in used_template_ids:
            used_template_ids.add(t.template_id)
            chosen.append((t, reason))

    # Fill any remaining daily slots if custom pool was smaller than custom_count
    if len(chosen) < num_daily:
        for t, _score, reason in personalized_scored:
            if len(chosen) >= num_daily:
                break
            if t.template_id not in used_template_ids:
                used_template_ids.add(t.template_id)
                chosen.append((t, reason))

    assignments: list[PlannedAssignment] = []
    for day_idx, (template, reason) in zip(daily_slots, chosen):
        assignments.append(
            PlannedAssignment(
                template=template,
                scheduled_date=week_start + timedelta(days=day_idx - 1),
                day_index=day_idx,
                is_weekly_project=False,
                source_reason=reason,
            )
        )

    # Optional weekly mini-project on Sunday (day 7)
    if include_project:
        best_project: CandidateTemplate | None = None
        best_reason: SourceReason = "role_gap"
        if inputs.learning_mode in {"custom", "blended"} and has_custom:
            custom_projects = [
                p
                for p in project_candidates
                if p.template_id not in used_template_ids
                and p.technology_id in inputs.selected_technology_priorities
            ]
            if custom_projects:
                custom_projects.sort(
                    key=lambda p: (-_score_custom_candidate(p, inputs, target_diff), p.slug)
                )
                best_project = custom_projects[0]
                best_reason = "user_selected"

        if best_project is None:
            scored_projects = [
                (p, *_score_personalized_candidate(p, inputs, target_diff))
                for p in project_candidates
                if p.template_id not in used_template_ids
            ]
            if scored_projects:
                scored_projects.sort(key=lambda item: (-item[1], item[0].slug))
                best_project = scored_projects[0][0]
                best_reason = scored_projects[0][2]

        if best_project is not None:
            used_template_ids.add(best_project.template_id)
            assignments.append(
                PlannedAssignment(
                    template=best_project,
                    scheduled_date=week_end,
                    day_index=7,
                    is_weekly_project=True,
                    source_reason=best_reason,
                )
            )

    objectives = _build_weekly_objectives(assignments, target_diff, inputs.learning_mode)
    return PlannedWeek(
        week_start=week_start,
        week_end=week_end,
        joined_midweek=joined_midweek,
        target_difficulty=target_diff,
        weekly_objectives=objectives,
        assignments=assignments,
    )


def _build_weekly_objectives(
    assignments: list[PlannedAssignment],
    target_diff: MissionDifficulty,
    learning_mode: LearningMode,
) -> list[str]:
    if not assignments:
        return ["Select learning technologies or update your profile to generate weekly missions."]
    techs = list(dict.fromkeys(a.template.technology_name for a in assignments))
    objectives = [
        f"Complete {len(assignments)} scheduled {target_diff}-level learning missions ({learning_mode} mode).",
        f"Build hands-on depth across: {', '.join(techs[:4])}.",
    ]
    if any(a.is_weekly_project for a in assignments):
        objectives.append("Ship the end-of-week mini-project with verifiable repository evidence.")
    return objectives

"""Pydantic v2 request and response models for Weekly Learning Missions."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

LearningMode = Literal["recommended", "custom", "blended"]
DifficultyPreference = Literal["adaptive", "beginner", "intermediate", "advanced"]
MissionDifficulty = Literal["beginner", "intermediate", "advanced"]
MissionType = Literal[
    "coding",
    "dsa",
    "sql",
    "frontend",
    "backend",
    "debugging",
    "cloud",
    "devops",
    "ai_ml",
    "deep_learning",
    "rag",
    "system_design",
    "github_project",
    "quiz",
]
EvaluationMode = Literal[
    "deterministic_quiz",
    "structured_rubric",
    "self_report_evidence",
    "deferred_sandbox",
]
SourceReason = Literal["role_gap", "market_demand", "user_selected", "adaptive_review"]
AssignmentStatus = Literal[
    "assigned",
    "in_progress",
    "submitted",
    "verified",
    "self_completed",
    "skipped",
    "expired",
]
SubmissionType = Literal["quiz", "code", "sql", "url", "design_doc", "self_report"]
EvaluationStatus = Literal["pending", "passed", "failed", "needs_review", "error"]
ExecutionStatus = Literal[
    "queued",
    "running",
    "passed",
    "failed",
    "timed_out",
    "rejected",
    "infrastructure_error",
]
EvidenceLevel = Literal["self_reported", "automated_verified", "project_verified"]


class LearningCategoryItem(BaseModel):
    category_id: UUID
    slug: str
    name: str
    description: str | None = None
    sort_order: int


class LearningTechnologyItem(BaseModel):
    technology_id: UUID
    category_id: UUID
    category_slug: str
    category_name: str
    canonical_skill_id: int | None = None
    slug: str
    name: str
    description: str | None = None


class TaxonomyResponse(BaseModel):
    categories: list[LearningCategoryItem]
    technologies: list[LearningTechnologyItem]


class SelectedTechnologyItem(BaseModel):
    technology_id: UUID
    slug: str
    name: str
    category_slug: str
    priority: int = Field(ge=1, le=5)


class TechnologySelectionInput(BaseModel):
    technology_id: UUID
    priority: int = Field(default=1, ge=1, le=5)


class LearningPreferencesResponse(BaseModel):
    learning_mode: LearningMode
    daily_minutes: Literal[15, 30, 45, 60]
    difficulty_preference: DifficultyPreference
    selected_technologies: list[SelectedTechnologyItem]
    updated_at: datetime | None = None


class UpdateLearningPreferencesRequest(BaseModel):
    learning_mode: LearningMode
    daily_minutes: Literal[15, 30, 45, 60]
    difficulty_preference: DifficultyPreference = "adaptive"
    selected_technologies: list[TechnologySelectionInput] = Field(default_factory=list, max_length=25)

    @field_validator("selected_technologies")
    @classmethod
    def deduplicate_technologies(
        cls, items: list[TechnologySelectionInput]
    ) -> list[TechnologySelectionInput]:
        seen: set[UUID] = set()
        deduped: list[TechnologySelectionInput] = []
        for item in items:
            if item.technology_id not in seen:
                seen.add(item.technology_id)
                deduped.append(item)
        return deduped


class MissionCatalogueItem(BaseModel):
    """Public mission catalogue card without internal evaluator config or answer keys."""

    template_id: UUID
    slug: str
    category_slug: str
    category_name: str
    technology_slug: str
    technology_name: str
    canonical_skill_id: int | None = None
    title: str
    description: str
    mission_type: MissionType
    difficulty: MissionDifficulty
    estimated_minutes: int
    evaluation_mode: EvaluationMode
    is_weekly_project: bool


class MissionCatalogueResponse(BaseModel):
    items: list[MissionCatalogueItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class PublicQuizChoice(BaseModel):
    id: str
    text: str


class PublicQuizQuestion(BaseModel):
    id: str
    order: int
    prompt: str
    choices: list[PublicQuizChoice]
    context: str | None = None


class MissionDetailResponse(MissionCatalogueItem):
    """Public mission detail view; excludes evaluator-only evaluation_config."""

    learning_objectives: list[str]
    prerequisites: list[str]
    instructions_md: str
    hints: list[str]
    resources: list[str]
    acceptance_criteria: list[str]
    quiz_questions: list[PublicQuizQuestion] = Field(default_factory=list)


class MissionAssignmentItem(BaseModel):
    assignment_id: UUID
    plan_id: UUID
    template_id: UUID
    slug: str
    title: str
    description: str
    category_slug: str
    technology_slug: str
    technology_name: str
    mission_type: MissionType
    difficulty: MissionDifficulty
    estimated_minutes: int
    evaluation_mode: EvaluationMode
    scheduled_date: date
    day_index: int = Field(ge=1, le=7)
    is_weekly_project: bool
    source_reason: SourceReason
    status: AssignmentStatus
    attempts_count: int
    completed_at: datetime | None = None
    learning_objectives: list[str] = Field(default_factory=list)
    recommendation_reason: str | None = None
    addressed_skill_name: str | None = None
    market_job_count: int | None = None
    market_company_count: int | None = None
    market_snapshot_date: date | None = None
    market_demand_delta_pct: float | None = None


class AssignmentDetailResponse(MissionAssignmentItem):
    prerequisites: list[str] = Field(default_factory=list)
    instructions_md: str
    hints: list[str] = Field(default_factory=list)
    resources: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    quiz_questions: list[PublicQuizQuestion] = Field(default_factory=list)
    supported_languages: list[str] = Field(default_factory=list)
    sql_dialect: str | None = None


class WeeklyPlanResponse(BaseModel):
    plan_id: UUID
    week_start: date
    week_end: date
    daily_minutes: Literal[15, 30, 45, 60]
    learning_mode: LearningMode
    joined_midweek: bool
    weekly_objectives: list[str]
    estimated_total_minutes: int
    assignments: list[MissionAssignmentItem]


class GenerateWeeklyPlanRequest(BaseModel):
    week_start: date | None = None
    force_regenerate_pending: bool = False


class SkipAssignmentRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=300)


class SkipAssignmentResponse(BaseModel):
    assignment_id: UUID
    status: AssignmentStatus


class CreateSubmissionRequest(BaseModel):
    submission_type: SubmissionType
    payload: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)

    @field_validator("payload")
    @classmethod
    def validate_payload_size(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not value:
            raise ValueError("Submission payload cannot be empty.")
        if len(str(value)) > 60_000:
            raise ValueError("Submission payload exceeds maximum allowed size.")
        return value


class SubmissionItem(BaseModel):
    submission_id: UUID
    assignment_id: UUID
    attempt_number: int
    submission_type: SubmissionType
    payload: dict[str, Any]
    evaluation_status: EvaluationStatus
    execution_status: ExecutionStatus | None = None
    execution_job_id: str | None = None
    execution_provider: str | None = None
    score: float | None = None
    feedback: dict[str, Any]
    evaluated_at: datetime | None = None
    created_at: datetime


class SubmissionCreateResponse(BaseModel):
    submission: SubmissionItem
    assignment_status: AssignmentStatus
    attempts_count: int
    evidence_recorded: bool
    evidence_level: EvidenceLevel | None = None


class SubmissionListResponse(BaseModel):
    assignment_id: UUID
    items: list[SubmissionItem]
    total: int


class SubmissionStatusResponse(BaseModel):
    submission: SubmissionItem
    assignment_status: AssignmentStatus
    evidence_recorded: bool
    evidence_level: EvidenceLevel | None = None


class ExecutionCapabilitiesResponse(BaseModel):
    provider_configured: bool
    provider_name: str
    supported_languages: list[str]
    supported_sql_dialects: list[str]
    timeout_seconds: float
    max_output_bytes: int
    code_unavailable_reason: str | None = None
    sql_unavailable_reason: str | None = None


class PathwayStepItem(BaseModel):
    template_id: UUID
    slug: str
    title: str
    difficulty: MissionDifficulty
    estimated_minutes: int
    evaluation_mode: EvaluationMode
    step_order: int
    status: Literal[
        "completed_verified",
        "self_completed",
        "in_progress",
        "available",
        "locked_prerequisite",
    ]
    is_prerequisite_met: bool


class SkillGapPathwayItem(BaseModel):
    skill_id: int
    skill_name: str
    market_job_count: int
    market_company_count: int
    demand_delta_pct: float | None = None
    coverage_status: Literal["available", "unavailable"]
    technology_name: str | None = None
    steps: list[PathwayStepItem] = Field(default_factory=list)


class SkillGapPathwaysResponse(BaseModel):
    market_data_available: bool
    market_snapshot_date: date | None = None
    comparison_snapshot_date: date | None = None
    market_data_stale: bool
    active_jobs_population: int
    target_role: str | None = None
    pathways: list[SkillGapPathwayItem] = Field(default_factory=list)


class SkillEvidenceSummaryItem(BaseModel):
    skill_id: int
    skill_name: str
    verified_count: int
    self_reported_count: int
    distinct_missions_count: int
    highest_difficulty: MissionDifficulty
    proficiency_signal: Literal["emerging", "practiced", "demonstrated"]
    is_profile_confirmed: bool = False
    latest_verified_at: datetime


class VerifiedChallengeItem(BaseModel):
    evidence_id: UUID
    skill_id: int
    skill_name: str
    assignment_id: UUID
    submission_id: UUID
    mission_slug: str
    mission_title: str
    evidence_level: EvidenceLevel
    difficulty: MissionDifficulty
    verified_at: datetime


class SkillEvidenceResponse(BaseModel):
    demonstrated_skills: list[SkillEvidenceSummaryItem]
    recent_evidence: list[VerifiedChallengeItem]
    total_verified_evidence: int
    total_self_reported_evidence: int


class WeeklyMissionsSummaryResponse(BaseModel):
    week_start: date
    week_end: date
    has_active_plan: bool
    learning_mode: LearningMode
    daily_minutes: Literal[15, 30, 45, 60]
    total_assigned: int
    verified_count: int
    self_completed_count: int
    submitted_pending_count: int
    skipped_count: int
    remaining_count: int
    verified_pass_rate_pct: float
    total_skill_evidence_count: int

"""Pydantic v2 models for the Career Intelligence backend foundation."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ReadinessStatus = Literal["ready", "incomplete_profile", "insufficient_market_data"]
ComponentStatus = Literal["scored", "incomplete", "unavailable"]
MissionStatus = Literal["active", "completed", "dismissed", "expired"]
UserSkillPresence = Literal["confirmed", "pending_review", "rejected", "missing"]


class ReadinessComponent(BaseModel):
    key: str
    label: str
    score: float | None
    max_score: float
    status: ComponentStatus
    explanation: str


class DataCompleteness(BaseModel):
    has_profile: bool
    has_preferred_role: bool
    has_confirmed_skills: bool
    has_completed_resume: bool
    has_market_snapshots: bool
    confirmed_skills_count: int = Field(ge=0)
    pending_skills_count: int = Field(ge=0)


class CareerReadinessResponse(BaseModel):
    overall_score: float | None
    status: ReadinessStatus
    components: list[ReadinessComponent]
    missing_inputs: list[str]
    data_completeness: DataCompleteness
    calculated_at: datetime


class MissionItem(BaseModel):
    mission_id: str
    week_start: date
    mission_code: str
    title: str
    description: str | None = None
    target_value: int = Field(gt=0)
    current_value: int = Field(ge=0)
    progress_percentage: float = Field(ge=0.0, le=100.0)
    status: MissionStatus
    completed_at: datetime | None = None


class MissionsListResponse(BaseModel):
    week_start: date
    week_end: date
    items: list[MissionItem]
    completed_count: int = Field(ge=0)
    total_count: int = Field(ge=0)


class MissionDismissResponse(BaseModel):
    mission_id: str
    status: MissionStatus


class SkillDemandRadarItem(BaseModel):
    skill_id: int
    skill_name: str
    category: str | None = None
    job_count: int = Field(ge=0)
    share_percent: float = Field(ge=0.0, le=100.0)
    previous_job_count: int | None = None
    trend_delta_percent: float | None = None
    user_skill_status: UserSkillPresence


class SkillDemandRadarResponse(BaseModel):
    snapshot_date: date | None = None
    comparison_snapshot_date: date | None = None
    trend_available: bool
    population_jobs: int = Field(ge=0)
    items: list[SkillDemandRadarItem]


class ReadinessSnapshotPoint(BaseModel):
    snapshot_date: date
    overall_score: float | None = None
    confirmed_skills_count: int = Field(ge=0)


class CareerActivityEvent(BaseModel):
    event_type: str
    title: str
    detail: str | None = None
    occurred_at: datetime


class CareerProgressResponse(BaseModel):
    days: int = Field(ge=1, le=365)
    snapshots: list[ReadinessSnapshotPoint]
    events: list[CareerActivityEvent]
    has_snapshots: bool


class WeeklyReportSummary(BaseModel):
    report_id: str
    week_start: date
    week_end: date
    readiness_score: float | None = None
    readiness_delta: float | None = None
    new_matching_jobs_count: int = Field(ge=0)
    applications_count: int = Field(ge=0)
    missions_completed_count: int = Field(ge=0)
    created_at: datetime


class WeeklyReportDetail(WeeklyReportSummary):
    report_payload: dict[str, Any] = Field(default_factory=dict)


class WeeklyReportsListResponse(BaseModel):
    items: list[WeeklyReportSummary]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)


class MissionsOverviewSummary(BaseModel):
    week_start: date
    active_count: int = Field(ge=0)
    completed_count: int = Field(ge=0)
    total_count: int = Field(ge=0)


class CareerOverviewResponse(BaseModel):
    readiness: CareerReadinessResponse
    missions_summary: MissionsOverviewSummary
    top_skill_demand: list[SkillDemandRadarItem]
    trend_available: bool
    latest_report: WeeklyReportSummary | None = None

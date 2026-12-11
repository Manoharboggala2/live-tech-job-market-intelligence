"""Pydantic schemas for Phase 30.6 personalized job recommendations."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from app.models.skill_match import SkillRefItem

RecommendationSort = Literal["score_desc", "newest"]
FeedbackValue = Literal["relevant", "not_relevant", "already_applied"]


class RecommendationScoreBreakdown(BaseModel):
    skill_score: float
    title_score: float
    experience_score: float
    location_score: float
    activity_freshness_score: float


class RecommendationItem(BaseModel):
    job_id: int
    title: str
    company_name: str
    location_label: str
    country_code: str
    work_mode: str
    employment_type: str
    experience_level: str
    posted_date: date | None = None
    job_url: str | None = None
    recommendation_score: float
    skill_match_percentage: float
    experience_compatibility: str
    title_relevance: str
    location_compatibility: str
    matching_skills: list[SkillRefItem]
    missing_required_skills: list[SkillRefItem]
    explanation: str
    breakdown: RecommendationScoreBreakdown
    user_feedback: FeedbackValue | None = None


class RecommendationListResponse(BaseModel):
    items: list[RecommendationItem]
    total: int
    page: int
    page_size: int
    total_pages: int
    has_sufficient_profile: bool


class RecommendationDetailResponse(RecommendationItem):
    description: str | None = None
    additional_matching_skills: list[SkillRefItem]
    formula_summary: str


class RecommendationSummaryResponse(BaseModel):
    total_recommendations: int
    high_fit_count: int
    average_score: float
    confirmed_skills_count: int
    has_sufficient_profile: bool
    top_recommendations: list[RecommendationItem]
    formula_summary: str


class RecommendationFeedbackRequest(BaseModel):
    feedback: FeedbackValue


class RecommendationFeedbackResponse(BaseModel):
    job_id: int
    feedback: FeedbackValue
    updated_at: datetime | None = None

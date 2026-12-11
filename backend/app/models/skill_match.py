"""Pydantic schemas for Phase 30.4 skill matching & skill-gap intelligence."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel

SkillMatchSort = Literal["match_desc", "newest"]


class SkillRefItem(BaseModel):
    skill_id: int
    name: str
    category: str | None = None


class MissingSkillGapItem(BaseModel):
    skill_id: int
    name: str
    category: str | None = None
    missing_in_jobs_count: int


class SkillMatchSummaryResponse(BaseModel):
    confirmed_skills_count: int
    pending_review_skills_count: int
    confirmed_skills: list[SkillRefItem]
    total_active_jobs: int
    jobs_with_skills_count: int
    matching_jobs_count: int
    strong_matches_count: int
    average_match_percentage: float
    top_missing_skills: list[MissingSkillGapItem]
    formula: str = "(matched_required_skills / total_required_skills) * 100"


class JobSkillMatchCard(BaseModel):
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
    match_percentage: float
    matched_count: int
    total_required_skills: int
    has_skill_requirements: bool
    matching_skills: list[SkillRefItem]
    missing_required_skills: list[SkillRefItem]


class JobSkillMatchListResponse(BaseModel):
    items: list[JobSkillMatchCard]
    total: int
    page: int
    page_size: int
    total_pages: int
    confirmed_skills_count: int


class JobSkillMatchDetailResponse(BaseModel):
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
    description: str | None = None
    match_percentage: float
    matched_count: int
    total_required_skills: int
    has_skill_requirements: bool
    matching_skills: list[SkillRefItem]
    missing_required_skills: list[SkillRefItem]
    additional_matching_skills: list[SkillRefItem]
    suggested_skills_to_learn: list[SkillRefItem]
    formula: str = "(matched_required_skills / total_required_skills) * 100"

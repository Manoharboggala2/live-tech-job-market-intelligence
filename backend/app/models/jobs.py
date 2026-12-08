"""Pydantic schemas for Phase 30.1 public Job Explorer endpoints."""

from __future__ import annotations

from datetime import date, datetime
from pydantic import BaseModel, Field


class JobSkillBadge(BaseModel):
    skill_id: int
    name: str
    category: str | None = None


class JobSummaryItem(BaseModel):
    job_id: int
    title: str
    company_id: int
    company_name: str
    country_code: str
    country_name: str
    city: str | None = None
    location_label: str
    technology_role: str
    employment_type: str
    work_mode: str
    posted_date: date | None = None
    first_seen_at: datetime
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_period: str | None = None
    source_name: str
    job_url: str | None = None
    experience_level: str = "not_specified"
    experience_classification_status: str = "not_specified"
    experience_required_years_min: int | None = None
    experience_required_years_max: int | None = None
    skills: list[JobSkillBadge] = Field(default_factory=list)


class JobDetailResponse(JobSummaryItem):
    description: str | None = None
    is_active: bool
    last_seen_at: datetime
    company_website_url: str | None = None
    experience_classification_reason: str | None = None
    experience_evidence: str | None = None


class JobsListResponse(BaseModel):
    items: list[JobSummaryItem]
    total_count: int
    page: int
    page_size: int
    total_pages: int


class JobFilterOption(BaseModel):
    value: str
    label: str
    count: int = 0


class JobFiltersResponse(BaseModel):
    countries: list[JobFilterOption] = Field(default_factory=list)
    cities: list[JobFilterOption] = Field(default_factory=list)
    companies: list[JobFilterOption] = Field(default_factory=list)
    skills: list[JobFilterOption] = Field(default_factory=list)
    roles: list[str] = Field(default_factory=list)
    employment_types: list[str] = Field(default_factory=list)
    work_modes: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    experience_levels: list[JobFilterOption] = Field(default_factory=list)

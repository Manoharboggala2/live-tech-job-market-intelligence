"""Pydantic response schemas for read-only analytics endpoints."""

from __future__ import annotations

from datetime import date, datetime
from pydantic import BaseModel, Field


class BreakdownItem(BaseModel):
    label: str
    count: int


class CountryBreakdownItem(BaseModel):
    country_code: str
    country_name: str
    count: int


class SourceFreshnessItem(BaseModel):
    source_name: str
    last_success_at: datetime | None = None
    records_extracted: int = 0


class FreshnessMetadata(BaseModel):
    snapshot_dates_available: int
    latest_etl_run_at: datetime | None = None
    latest_etl_status: str | None = None
    sources: list[SourceFreshnessItem] = Field(default_factory=list)


class OverviewResponse(BaseModel):
    snapshot_date: date
    total_jobs: int
    by_source: list[BreakdownItem]
    by_work_mode: list[BreakdownItem]
    by_employment_type: list[BreakdownItem]
    by_location: list[CountryBreakdownItem]
    by_company: list[BreakdownItem]
    freshness: FreshnessMetadata


class SkillDemandRow(BaseModel):
    skill_id: int
    skill_name: str
    category: str | None = None
    job_count: int
    demand_percentage: float


class SkillsListResponse(BaseModel):
    snapshot_date: date
    population_jobs: int
    page: int
    page_size: int
    total_skills: int
    items: list[SkillDemandRow]


class SkillJobItem(BaseModel):
    job_id: int
    title: str
    company_name: str
    source_name: str
    country_code: str
    country_name: str
    work_mode: str
    employment_type: str
    posted_date: date | None = None
    job_url: str | None = None


class SkillDetailResponse(BaseModel):
    snapshot_date: date
    skill_id: int
    skill_name: str
    category: str | None = None
    demand_count: int
    jobs: list[SkillJobItem]


class LocationRow(BaseModel):
    country_code: str
    country_name: str
    location_category: str
    total_jobs: int
    remote_jobs: int
    hybrid_jobs: int
    on_site_jobs: int


class LocationsResponse(BaseModel):
    snapshot_date: date
    items: list[LocationRow]


class CompanyRow(BaseModel):
    company_id: int
    company_name: str
    job_count: int
    top_skills: list[str] = Field(default_factory=list)


class CompaniesResponse(BaseModel):
    snapshot_date: date
    items: list[CompanyRow]


class SourceCoverageItem(BaseModel):
    source_name: str
    core_jobs: int


class DataQualityResponse(BaseModel):
    total_core_jobs: int
    jobs_with_valid_url: int
    jobs_missing_location: int
    jobs_missing_skills: int
    cross_source_duplicate_candidates: int
    salary_coverage_count: int
    snapshot_dates_count: int
    latest_snapshot_date: date | None = None
    latest_snapshot_jobs: int
    source_coverage: list[SourceCoverageItem]
    summary_notes: list[str]


class CountryOption(BaseModel):
    code: str
    name: str


class FiltersMetadataResponse(BaseModel):
    sources: list[str]
    work_modes: list[str]
    employment_types: list[str]
    countries: list[CountryOption]
    snapshot_dates: list[date]
    skill_categories: list[str]

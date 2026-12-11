"""Data structures for core loader dry-run and execution reporting."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from app.models.enums import RunCompleteness, SalaryPeriod, WorkMode


@dataclass(frozen=True)
class StagingRowInput:
    """Represents a row read from `stg_job_postings`."""

    stg_id: int
    source_name: str
    source_job_id: str
    raw_payload: dict[str, Any]
    fetched_at: datetime
    status: str


@dataclass(frozen=True)
class ExistingCompany:
    company_id: int
    name: str
    normalized_name: str


@dataclass(frozen=True)
class ExistingLocation:
    location_id: int
    country_code: str | None
    country_name: str | None
    city: str | None
    region: str | None
    classification: str


@dataclass(frozen=True)
class ExistingSkill:
    skill_id: int
    name: str
    category: str | None


@dataclass(frozen=True)
class CoreExclusion:
    stg_id: int
    source_name: str
    source_job_id: str
    reason: str


@dataclass(frozen=True)
class ExistingJobState:
    job_id: int
    source_name: str
    source_job_id: str
    last_seen_at: datetime
    is_active: bool
    dedup_hash: str | None = None
    title: str | None = None
    description: str | None = None
    company_id: int | None = None
    location_id: int | None = None
    technology_role: str | None = None
    employment_type: str | None = None
    work_mode: str | None = None
    posted_date: Any | None = None
    salary_min: Decimal | None = None
    salary_max: Decimal | None = None
    salary_currency: str | None = None
    salary_period: str | None = None
    job_url: str | None = None
    first_seen_at: datetime | None = None
    consecutive_missing_runs: int = 0
    expired_at: datetime | None = None
    experience_level: str | None = None
    experience_classification_status: str | None = None
    experience_required_years_min: int | None = None
    experience_required_years_max: int | None = None
    experience_classification_reason: str | None = None
    experience_evidence: str | None = None
    experience_classifier_version: str | None = None


@dataclass(frozen=True)
class SourceObservation:
    """Explicit completeness & observed source_job_id set for safe source-scoped expiry."""

    source_name: str
    completeness: RunCompleteness
    observed_job_ids: set[str]
    observed_at: datetime


@dataclass(frozen=True)
class LifecycleConfig:
    """Configuration controlling re-observation refresh, reactivation, and source-scoped expiry."""

    reactivate_inactive: bool = True
    enable_expiry: bool = True
    expiry_after_days: int = 14
    require_complete_run: bool = True
    consecutive_missing_threshold: int = 1
    verify_before_expiry: bool = False


@dataclass(frozen=True)
class LifecycleDecision:
    """Auditable per-job lifecycle decision produced by CoreLoader."""

    source_name: str
    source_job_id: str
    action: str  # insert | refresh | reactivate | expire | protected
    reason: str


@dataclass(frozen=True)
class PlannedJobPosting:
    stg_id: int
    source_name: str
    source_job_id: str
    title: str
    company_normalized_name: str
    country_code: str
    work_mode: WorkMode
    employment_type: str
    salary_min: Decimal | None
    salary_max: Decimal | None
    salary_currency: str | None
    salary_period: SalaryPeriod
    dedup_hash: str
    skills_count: int
    job_url: str | None = None


@dataclass
class CoreLoadReport:
    dry_run: bool
    total_staging_scanned: int = 0
    eligible_staging_count: int = 0
    excluded_records: list[CoreExclusion] = field(default_factory=list)
    companies_inserted: list[str] = field(default_factory=list)
    companies_reused: list[str] = field(default_factory=list)
    locations_inserted: list[tuple[str | None, str | None, str | None, str]] = field(default_factory=list)
    locations_reused: list[tuple[str | None, str | None, str | None, str]] = field(default_factory=list)
    skills_inserted: list[str] = field(default_factory=list)
    skills_reused: list[str] = field(default_factory=list)
    excluded_skill_tags: list[tuple[str, str]] = field(default_factory=list)
    ambiguous_skill_tags: list[tuple[str, str]] = field(default_factory=list)
    duplicate_skill_tags: list[str] = field(default_factory=list)
    job_postings_inserted: list[PlannedJobPosting] = field(default_factory=list)
    job_postings_skipped_duplicate: list[tuple[str, str]] = field(default_factory=list)
    job_postings_updated: list[tuple[str, str]] = field(default_factory=list)
    job_postings_refreshed: list[tuple[str, str]] = field(default_factory=list)
    job_postings_reactivated: list[tuple[str, str]] = field(default_factory=list)
    job_postings_expired: list[tuple[str, str]] = field(default_factory=list)
    job_postings_protected_from_expiry: list[tuple[str, str, str]] = field(default_factory=list)
    expiry_verification_live_protected: int = 0
    expiry_candidates_incremented: int = 0
    unknown_role_excluded_count: int = 0
    lifecycle_decisions: list[LifecycleDecision] = field(default_factory=list)
    job_skills_created: int = 0
    duplicate_job_skill_prevented: int = 0
    urls_preserved_in_staging: int = 0
    urls_missing: int = 0
    core_url_column_available: bool = False
    cross_source_duplicate_candidates: list[tuple[str, str, str]] = field(default_factory=list)
    mapping_errors: list[CoreExclusion] = field(default_factory=list)
    manual_review_notes: list[str] = field(default_factory=list)
    batch_flushes: int = 0
    batch_size_used: int = 250
    excluded_non_technical_count: int = 0
    technical_role_count: int = 0
    non_technical_role_count: int = 0
    unknown_role_count: int = 0
    jobs_with_explicit_skills: int = 0
    jobs_with_description_fallback_skills: int = 0
    jobs_with_supplemented_skills: int = 0
    jobs_with_zero_skills: int = 0
    skills_from_explicit_count: int = 0
    skills_from_description_fallback_count: int = 0
    skills_from_supplementation_count: int = 0
    xx_country_mappings: int = 0
    remote_jobs_count: int = 0
    salary_parsed_count: int = 0
    same_source_duplicates_excluded: int = 0
    cross_source_duplicates_excluded: int = 0
    persisted_changed_job_ids: list[int] = field(default_factory=list)

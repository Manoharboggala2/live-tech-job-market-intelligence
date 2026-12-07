"""Models for Phase 14.1 AnalyticsLoader."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class CoreJobInput:
    """Represents a canonical job posting joined with its location metadata."""

    job_id: int
    technology_role: str
    employment_type: str
    work_mode: str
    country_code: str
    country_name: str
    salary_min: Decimal | None
    salary_max: Decimal | None
    salary_currency: str | None
    salary_period: str | None
    posted_date: date | None
    is_active: bool


@dataclass(frozen=True)
class CoreJobSkillInput:
    """Represents a core `job_skills` association."""

    job_id: int
    skill_id: int
    confidence: Decimal


@dataclass
class AnalyticsLoadReport:
    dry_run: bool
    snapshot_date: date
    core_jobs_scanned: int = 0
    eligible_jobs: int = 0
    invalid_jobs: list[tuple[int, str]] = field(default_factory=list)
    roles_inserted: list[str] = field(default_factory=list)
    roles_reused: list[str] = field(default_factory=list)
    employment_types_inserted: list[str] = field(default_factory=list)
    employment_types_reused: list[str] = field(default_factory=list)
    countries_inserted: list[str] = field(default_factory=list)
    countries_reused: list[str] = field(default_factory=list)
    skills_reused_count: int = 0
    facts_inserted: int = 0
    facts_updated: int = 0
    bridges_planned: int = 0
    bridges_deduplicated: int = 0
    errors: list[str] = field(default_factory=list)
    batch_flushes: int = 0
    batch_size_used: int = 250

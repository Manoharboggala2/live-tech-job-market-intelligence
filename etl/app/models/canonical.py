"""Canonical job data model aligned with PostgreSQL core `job_postings`."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, computed_field

from app.models.enums import EmploymentType, SalaryPeriod, WorkMode


class CanonicalJobRecord(BaseModel):
    """Normalized internal representation of a job posting before validation & staging/core load."""

    source_name: str
    source_job_id: str
    title: str
    company_name: str
    company_normalized_name: str
    raw_location: str | None = None
    country_code: str = "XX"
    country_name: str = "Unknown / Global"
    city: str | None = None
    region: str | None = None
    technology_role: str = "Unknown"
    source_role: str | None = None
    employment_type: EmploymentType = EmploymentType.UNKNOWN
    work_mode: WorkMode = WorkMode.UNKNOWN
    description: str | None = None
    salary_min: Decimal | None = None
    salary_max: Decimal | None = None
    salary_currency: str | None = None
    salary_period: SalaryPeriod = SalaryPeriod.UNKNOWN
    skills: list[str] = Field(default_factory=list)
    job_url: str | None = None
    posted_date: date | None = None
    expiry_date: date | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)
    extracted_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    dedup_hash: str | None = None

    @computed_field
    @property
    def is_remote(self) -> bool:
        """Derived from authoritative work_mode, matching PostgreSQL generated column."""
        return self.work_mode == WorkMode.REMOTE

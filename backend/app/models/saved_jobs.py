"""Pydantic schemas for Phase 30.3 saved jobs & application tracking."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ApplicationStatus = Literal[
    "interested",
    "applied",
    "interview",
    "assessment",
    "offer",
    "rejected",
    "withdrawn",
]

ApplicationSort = Literal[
    "updated_desc",
    "applied_desc",
    "company_asc",
    "status_asc",
]


class SaveJobRequest(BaseModel):
    job_id: int = Field(..., ge=1)


class SavedJobItem(BaseModel):
    saved_job_id: str
    job_id: int
    title: str
    company_name: str
    location_label: str
    country_code: str
    work_mode: str
    employment_type: str
    posted_date: date | None = None
    job_url: str | None = None
    is_active: bool
    saved_at: datetime


class SavedJobsListResponse(BaseModel):
    items: list[SavedJobItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class CreateApplicationRequest(BaseModel):
    job_id: int = Field(..., ge=1)
    application_status: ApplicationStatus = "interested"
    applied_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class UpdateApplicationRequest(BaseModel):
    application_status: ApplicationStatus | None = None
    applied_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class JobApplicationItem(BaseModel):
    application_id: str
    job_id: int
    title: str
    company_name: str
    location_label: str
    country_code: str
    work_mode: str
    employment_type: str
    job_url: str | None = None
    application_status: ApplicationStatus
    applied_at: datetime | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class ApplicationsListResponse(BaseModel):
    items: list[JobApplicationItem]
    total: int
    page: int
    page_size: int
    total_pages: int
    status_counts: dict[str, int]


class DeleteTrackingResponse(BaseModel):
    status: str = "deleted"

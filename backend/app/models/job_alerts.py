"""Pydantic schemas for Phase 30.5 job alerts & notifications."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ExperienceLevel = Literal[
    "fresher", "internship", "junior", "mid", "senior", "not_specified"
]


def _normalize_str_list(values: list[str], *, upper: bool = False) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for raw in values:
        cleaned = raw.strip()
        if upper:
            cleaned = cleaned.upper()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            out.append(cleaned)
    return out


class JobAlertCreateRequest(BaseModel):
    alert_name: str = Field(..., min_length=1, max_length=120)
    is_active: bool = True
    keywords: list[str] = Field(default_factory=list, max_length=25)
    countries: list[str] = Field(default_factory=list, max_length=30)
    locations: list[str] = Field(default_factory=list, max_length=25)
    experience_levels: list[ExperienceLevel] = Field(default_factory=list, max_length=6)
    required_skill_ids: list[int] = Field(default_factory=list, max_length=50)
    min_match_percentage: float | None = Field(default=None, ge=0.0, le=100.0)
    notify_in_app: bool = True
    notify_email: bool = False

    @field_validator("alert_name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Alert name cannot be blank.")
        return cleaned

    @field_validator("keywords", "locations")
    @classmethod
    def clean_terms(cls, v: list[str]) -> list[str]:
        return _normalize_str_list(v)

    @field_validator("countries")
    @classmethod
    def clean_countries(cls, v: list[str]) -> list[str]:
        normalized = _normalize_str_list(v, upper=True)
        for code in normalized:
            if len(code) != 2 or not code.isalpha():
                raise ValueError("Country codes must be 2-letter ISO codes.")
        return normalized

    @field_validator("required_skill_ids")
    @classmethod
    def dedupe_skill_ids(cls, v: list[int]) -> list[int]:
        for sid in v:
            if sid < 1:
                raise ValueError("Skill IDs must be positive integers.")
        return list(dict.fromkeys(v))


class JobAlertUpdateRequest(JobAlertCreateRequest):
    pass


class JobAlertItem(BaseModel):
    alert_id: str
    alert_name: str
    is_active: bool
    keywords: list[str]
    countries: list[str]
    locations: list[str]
    experience_levels: list[str]
    required_skill_ids: list[int]
    min_match_percentage: float | None = None
    notify_in_app: bool
    notify_email: bool
    last_evaluated_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class JobAlertsListResponse(BaseModel):
    items: list[JobAlertItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class NotificationItem(BaseModel):
    notification_id: str
    alert_id: str | None = None
    job_id: int
    job_title: str | None = None
    company_name: str | None = None
    title: str
    message: str
    match_percentage: float | None = None
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime


class NotificationsListResponse(BaseModel):
    items: list[NotificationItem]
    total: int
    unread_count: int
    page: int
    page_size: int
    total_pages: int


class UnreadCountResponse(BaseModel):
    unread_count: int


class DeleteAlertResponse(BaseModel):
    status: str = "deleted"

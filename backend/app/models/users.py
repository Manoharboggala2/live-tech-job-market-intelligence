"""Pydantic schemas for Phase 30.2.2 user profile & skills management."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator

ExperienceLevel = Literal[
    "fresher", "internship", "junior", "mid", "senior", "not_specified"
]
WorkMode = Literal["remote", "hybrid", "on_site", "unknown"]
SkillSource = Literal["user_added", "resume_extracted"]
SkillStatus = Literal["pending_review", "confirmed", "rejected"]

_PHONE_PATTERN = re.compile(r"^[+\d\s().-]{7,30}$")


def _clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _validate_optional_http_url(value: str | None) -> str | None:
    cleaned = _clean_optional_text(value)
    if cleaned is None:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must start with http:// or https:// and include a valid host.")
    return cleaned


class UserProfileResponse(BaseModel):
    user_id: str
    email: str
    full_name: str | None = None
    phone_number: str | None = None
    location: str | None = None
    country: str | None = None
    headline: str | None = None
    years_of_experience: float | None = None
    experience_level: ExperienceLevel = "not_specified"
    current_job_title: str | None = None
    preferred_job_title: str | None = None
    preferred_work_mode: WorkMode = "unknown"
    linkedin_url: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None
    summary: str | None = None
    completion_percentage: int = 0
    updated_at: datetime | None = None


class UserProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, max_length=150)
    phone_number: str | None = Field(default=None, max_length=30)
    location: str | None = Field(default=None, max_length=150)
    country: str | None = Field(default=None, max_length=100)
    headline: str | None = Field(default=None, max_length=200)
    years_of_experience: float | None = Field(default=None, ge=0, le=60)
    experience_level: ExperienceLevel | None = None
    current_job_title: str | None = Field(default=None, max_length=150)
    preferred_job_title: str | None = Field(default=None, max_length=100)
    preferred_work_mode: WorkMode | None = None
    linkedin_url: str | None = Field(default=None, max_length=500)
    github_url: str | None = Field(default=None, max_length=500)
    portfolio_url: str | None = Field(default=None, max_length=500)
    summary: str | None = Field(default=None, max_length=2000)

    @field_validator(
        "full_name",
        "location",
        "country",
        "headline",
        "current_job_title",
        "preferred_job_title",
        "summary",
    )
    @classmethod
    def strip_text(cls, v: str | None) -> str | None:
        return _clean_optional_text(v)

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        cleaned = _clean_optional_text(v)
        if cleaned is not None and not _PHONE_PATTERN.match(cleaned):
            raise ValueError("Phone number format is invalid.")
        return cleaned

    @field_validator("linkedin_url", "github_url", "portfolio_url")
    @classmethod
    def validate_url(cls, v: str | None) -> str | None:
        return _validate_optional_http_url(v)


class CanonicalSkillItem(BaseModel):
    skill_id: int
    name: str
    category: str | None = None


class UserSkillItem(BaseModel):
    user_skill_id: str
    skill_id: int
    name: str
    category: str | None = None
    source: SkillSource
    status: SkillStatus
    confidence: float | None = None
    updated_at: datetime | None = None


class UserSkillsResponse(BaseModel):
    skills: list[UserSkillItem]
    canonical_skills: list[CanonicalSkillItem]


class UserSkillSelectionItem(BaseModel):
    skill_id: int = Field(..., ge=1)
    status: SkillStatus = "confirmed"


class UpdateUserSkillsRequest(BaseModel):
    skills: list[UserSkillSelectionItem] = Field(default_factory=list, max_length=200)


class DeleteAccountRequest(BaseModel):
    confirm_email: str = Field(..., min_length=3, max_length=255)


class DeleteAccountResponse(BaseModel):
    status: str = "deleted"

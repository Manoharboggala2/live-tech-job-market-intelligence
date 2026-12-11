"""Pydantic schemas for Phase 30.2.3 resume upload, extraction, and skill review."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.models.users import UserSkillItem

ResumeProcessingStatus = Literal["pending", "processing", "completed", "failed"]


class ResumeItem(BaseModel):
    resume_id: str
    original_filename: str
    content_type: str
    file_size_bytes: int
    processing_status: ResumeProcessingStatus
    processing_error: str | None = None
    is_current: bool
    created_at: datetime
    updated_at: datetime


class ResumeUploadResponse(BaseModel):
    resume: ResumeItem
    extracted_skills: list[UserSkillItem]


class ResumeListResponse(BaseModel):
    resumes: list[ResumeItem]


class ResumeSkillsResponse(BaseModel):
    resume_id: str
    skills: list[UserSkillItem]


class SkillReviewRequest(BaseModel):
    status: Literal["confirmed", "rejected"]


class DeleteResumeResponse(BaseModel):
    status: str = "deleted"

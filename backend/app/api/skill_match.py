"""Authenticated skill-matching & skill-gap endpoints (Phase 30.4)."""

from __future__ import annotations

from typing import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.auth import get_current_user
from app.core.database import db_manager
from app.models.auth import UserResponse
from app.models.skill_match import (
    JobSkillMatchDetailResponse,
    JobSkillMatchListResponse,
    SkillMatchSort,
    SkillMatchSummaryResponse,
)
from app.models.users import ExperienceLevel
from app.repositories.skill_match import SkillMatchRepository
from app.services.skill_match import SkillMatchJobNotFoundError, SkillMatchService

router = APIRouter(prefix="/api/users/me/skill-match", tags=["skill-match"])


async def get_skill_match_service() -> AsyncIterator[SkillMatchService]:
    async with db_manager.connection() as conn:
        yield SkillMatchService(SkillMatchRepository(conn))


@router.get("/summary", response_model=SkillMatchSummaryResponse)
async def get_skill_match_summary(
    current_user: UserResponse = Depends(get_current_user),
    service: SkillMatchService = Depends(get_skill_match_service),
) -> SkillMatchSummaryResponse:
    return await service.get_summary(current_user.user_id)


@router.get("/jobs", response_model=JobSkillMatchListResponse)
async def list_skill_matched_jobs(
    country: str | None = Query(default=None, min_length=2, max_length=2),
    experience_level: ExperienceLevel | None = Query(default=None),
    min_match: float = Query(default=0.0, ge=0.0, le=100.0),
    sort: SkillMatchSort = Query(default="match_desc"),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: UserResponse = Depends(get_current_user),
    service: SkillMatchService = Depends(get_skill_match_service),
) -> JobSkillMatchListResponse:
    return await service.list_matched_jobs(
        user_id=current_user.user_id,
        country=country,
        experience_level=experience_level,
        min_match=min_match,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.get("/jobs/{job_id}", response_model=JobSkillMatchDetailResponse)
async def get_job_skill_match_detail(
    job_id: int,
    current_user: UserResponse = Depends(get_current_user),
    service: SkillMatchService = Depends(get_skill_match_service),
) -> JobSkillMatchDetailResponse:
    try:
        return await service.get_job_skill_match(
            user_id=current_user.user_id, job_id=job_id
        )
    except SkillMatchJobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

"""Authenticated FastAPI router for Career Intelligence modules."""

from __future__ import annotations

from datetime import date
from typing import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.auth import get_current_user
from app.core.database import db_manager
from app.models.auth import UserResponse
from app.models.career_intelligence import (
    CareerOverviewResponse,
    CareerProgressResponse,
    CareerReadinessResponse,
    MissionDismissResponse,
    MissionsListResponse,
    SkillDemandRadarResponse,
    WeeklyReportDetail,
    WeeklyReportsListResponse,
)
from app.repositories.career_intelligence import CareerIntelligenceRepository
from app.services.career_intelligence import (
    CareerIntelligenceService,
    MissionNotFoundError,
    WeeklyReportNotFoundError,
)

router = APIRouter(
    prefix="/api/users/me/career-intelligence",
    tags=["career-intelligence"],
)


async def get_career_intelligence_service() -> AsyncIterator[CareerIntelligenceService]:
    async with db_manager.connection() as conn:
        yield CareerIntelligenceService(CareerIntelligenceRepository(conn))


@router.get("/overview", response_model=CareerOverviewResponse)
async def get_career_overview(
    current_user: UserResponse = Depends(get_current_user),
    service: CareerIntelligenceService = Depends(get_career_intelligence_service),
) -> CareerOverviewResponse:
    return await service.get_overview(current_user.user_id)


@router.get("/readiness", response_model=CareerReadinessResponse)
async def get_career_readiness(
    current_user: UserResponse = Depends(get_current_user),
    service: CareerIntelligenceService = Depends(get_career_intelligence_service),
) -> CareerReadinessResponse:
    return await service.get_readiness(current_user.user_id)


@router.get("/missions", response_model=MissionsListResponse)
async def get_weekly_missions(
    current_user: UserResponse = Depends(get_current_user),
    service: CareerIntelligenceService = Depends(get_career_intelligence_service),
) -> MissionsListResponse:
    return await service.get_missions(user_id=current_user.user_id)


@router.post("/missions/{mission_id}/dismiss", response_model=MissionDismissResponse)
async def dismiss_weekly_mission(
    mission_id: str,
    current_user: UserResponse = Depends(get_current_user),
    service: CareerIntelligenceService = Depends(get_career_intelligence_service),
) -> MissionDismissResponse:
    try:
        return await service.dismiss_mission(
            user_id=current_user.user_id, mission_id=mission_id
        )
    except MissionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/skill-demand", response_model=SkillDemandRadarResponse)
async def get_skill_demand_radar(
    country: str | None = Query(default=None, min_length=2, max_length=2),
    role: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=15, ge=1, le=50),
    current_user: UserResponse = Depends(get_current_user),
    service: CareerIntelligenceService = Depends(get_career_intelligence_service),
) -> SkillDemandRadarResponse:
    return await service.get_skill_demand(
        user_id=current_user.user_id,
        country=country,
        role=role,
        limit=limit,
    )


@router.get("/progress", response_model=CareerProgressResponse)
async def get_career_progress(
    days: int = Query(default=90, ge=1, le=365),
    current_user: UserResponse = Depends(get_current_user),
    service: CareerIntelligenceService = Depends(get_career_intelligence_service),
) -> CareerProgressResponse:
    return await service.get_progress(user_id=current_user.user_id, days=days)


@router.get("/reports", response_model=WeeklyReportsListResponse)
async def list_weekly_reports(
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=12, ge=1, le=50),
    current_user: UserResponse = Depends(get_current_user),
    service: CareerIntelligenceService = Depends(get_career_intelligence_service),
) -> WeeklyReportsListResponse:
    return await service.list_reports(
        user_id=current_user.user_id, page=page, page_size=page_size
    )


@router.get("/reports/{week_start}", response_model=WeeklyReportDetail)
async def get_weekly_report(
    week_start: date,
    current_user: UserResponse = Depends(get_current_user),
    service: CareerIntelligenceService = Depends(get_career_intelligence_service),
) -> WeeklyReportDetail:
    try:
        return await service.get_report(
            user_id=current_user.user_id, week_start=week_start
        )
    except WeeklyReportNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

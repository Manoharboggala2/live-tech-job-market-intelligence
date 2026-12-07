"""Read-only FastAPI router for analytics endpoints."""

from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from app.core.database import get_db_connection
from app.models.analytics import (
    CompaniesResponse,
    DataQualityResponse,
    FiltersMetadataResponse,
    LocationsResponse,
    OverviewResponse,
    SkillDetailResponse,
    SkillsListResponse,
)
from app.repositories.analytics import AnalyticsRepository
from app.services.analytics import (
    AnalyticsService,
    SkillNotFoundError,
    SnapshotNotFoundError,
)

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def get_analytics_service(conn=Depends(get_db_connection)) -> AnalyticsService:
    """Dependency providing AnalyticsService backed by a pooled PostgreSQL connection."""
    return AnalyticsService(AnalyticsRepository(conn))


@router.get("/overview", response_model=OverviewResponse)
async def analytics_overview(
    snapshot_date: date | None = Query(default=None),
    service: AnalyticsService = Depends(get_analytics_service),
) -> OverviewResponse:
    try:
        return await service.get_overview(snapshot_date=snapshot_date)
    except SnapshotNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Analytics service temporarily unavailable.",
        ) from exc


@router.get("/skills", response_model=SkillsListResponse)
async def analytics_skills(
    snapshot_date: date | None = Query(default=None),
    country: str | None = Query(default=None, min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$"),
    work_mode: Literal["remote", "hybrid", "on_site", "unknown"] | None = Query(default=None),
    source: str | None = Query(default=None, min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$"),
    employment_type: str | None = Query(default=None, min_length=1, max_length=50),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    service: AnalyticsService = Depends(get_analytics_service),
) -> SkillsListResponse:
    try:
        return await service.get_skills(
            snapshot_date=snapshot_date,
            country=country,
            work_mode=work_mode,
            source=source,
            employment_type=employment_type,
            page=page,
            page_size=page_size,
        )
    except SnapshotNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Analytics service temporarily unavailable.",
        ) from exc


@router.get("/skills/{skill_id}", response_model=SkillDetailResponse)
async def analytics_skill_detail(
    skill_id: int = Path(..., ge=1),
    snapshot_date: date | None = Query(default=None),
    country: str | None = Query(default=None, min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$"),
    work_mode: Literal["remote", "hybrid", "on_site", "unknown"] | None = Query(default=None),
    source: str | None = Query(default=None, min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$"),
    employment_type: str | None = Query(default=None, min_length=1, max_length=50),
    limit: int = Query(default=20, ge=1, le=100),
    service: AnalyticsService = Depends(get_analytics_service),
) -> SkillDetailResponse:
    try:
        return await service.get_skill_detail(
            skill_id=skill_id,
            snapshot_date=snapshot_date,
            country=country,
            work_mode=work_mode,
            source=source,
            employment_type=employment_type,
            limit=limit,
        )
    except (SnapshotNotFoundError, SkillNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Analytics service temporarily unavailable.",
        ) from exc


@router.get("/locations", response_model=LocationsResponse)
async def analytics_locations(
    snapshot_date: date | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    service: AnalyticsService = Depends(get_analytics_service),
) -> LocationsResponse:
    try:
        return await service.get_locations(snapshot_date=snapshot_date, limit=limit)
    except SnapshotNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Analytics service temporarily unavailable.",
        ) from exc


@router.get("/companies", response_model=CompaniesResponse)
async def analytics_companies(
    snapshot_date: date | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    service: AnalyticsService = Depends(get_analytics_service),
) -> CompaniesResponse:
    try:
        return await service.get_companies(snapshot_date=snapshot_date, limit=limit)
    except SnapshotNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Analytics service temporarily unavailable.",
        ) from exc


@router.get("/data-quality", response_model=DataQualityResponse)
async def analytics_data_quality(
    service: AnalyticsService = Depends(get_analytics_service),
) -> DataQualityResponse:
    try:
        return await service.get_data_quality()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Analytics service temporarily unavailable.",
        ) from exc


@router.get("/filters", response_model=FiltersMetadataResponse)
async def analytics_filters(
    service: AnalyticsService = Depends(get_analytics_service),
) -> FiltersMetadataResponse:
    try:
        return await service.get_filters()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Analytics service temporarily unavailable.",
        ) from exc

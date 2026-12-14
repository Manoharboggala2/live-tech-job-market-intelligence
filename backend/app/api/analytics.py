"""Read-only FastAPI router for analytics endpoints."""

from __future__ import annotations

import asyncio
import logging
from datetime import date
from typing import Any, AsyncIterator, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from psycopg import Error as PsycopgError
from psycopg_pool import PoolClosed, PoolTimeout

from app.core.cache import analytics_cache
from app.core.database import (
    DatabaseManager,
    DatabaseUnavailableError,
    classify_database_error,
    db_manager,
    is_connectivity_or_pool_error,
)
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

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


class _LazyConnectionProvider:
    """Defers pool checkout until an uncached repository query actually runs."""

    def __init__(self, manager: DatabaseManager) -> None:
        self._manager = manager
        self._cm: Any = None
        self._conn: Any = None
        self._db_error: BaseException | None = None

    async def get_connection(self) -> Any:
        if self._conn is None:
            self._cm = self._manager.connection()
            self._conn = await self._cm.__aenter__()
        return self._conn

    def mark_error(self, exc: BaseException) -> None:
        self._db_error = exc

    async def close(self) -> None:
        if self._cm is not None:
            cm = self._cm
            err = self._db_error
            self._cm = None
            self._conn = None
            self._db_error = None
            if err is not None:
                try:
                    await cm.__aexit__(type(err), err, err.__traceback__)
                except DatabaseUnavailableError:
                    pass
            else:
                await cm.__aexit__(None, None, None)


class _LazyAnalyticsRepository:
    """Repository proxy that opens a pooled connection only on cache miss."""

    def __init__(self, provider: _LazyConnectionProvider) -> None:
        self._provider = provider
        self._repo: AnalyticsRepository | None = None

    def __getattr__(self, name: str) -> Any:
        async def _delegated(*args: Any, **kwargs: Any) -> Any:
            try:
                if self._repo is None:
                    conn = await self._provider.get_connection()
                    self._repo = AnalyticsRepository(conn)
                method = getattr(self._repo, name)
                return await method(*args, **kwargs)
            except DatabaseUnavailableError:
                raise
            except (PsycopgError, PoolTimeout, PoolClosed, asyncio.TimeoutError, OSError) as exc:
                if is_connectivity_or_pool_error(exc):
                    self._provider.mark_error(exc)
                    raise DatabaseUnavailableError(
                        "Database connection is temporarily unavailable."
                    ) from exc
                raise

        return _delegated


async def get_analytics_service() -> AsyncIterator[AnalyticsService]:
    """Dependency providing AnalyticsService that avoids DB checkout on cache hits."""
    provider = _LazyConnectionProvider(db_manager)
    try:
        yield AnalyticsService(_LazyAnalyticsRepository(provider), cache=analytics_cache)  # type: ignore[arg-type]
    finally:
        await provider.close()


def _handle_service_error(endpoint: str, exc: Exception) -> HTTPException:
    cause = exc.__cause__ if isinstance(exc, DatabaseUnavailableError) and exc.__cause__ is not None else exc
    failure_kind, sqlstate = classify_database_error(cause)
    extra: dict[str, Any] = {
        "error_type": type(cause).__name__,
        "db_failure_kind": failure_kind,
    }
    if sqlstate is not None:
        extra["sqlstate"] = sqlstate
    logger.warning("Analytics request failed on %s", endpoint, extra=extra)
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Analytics service temporarily unavailable.",
    )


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
        raise _handle_service_error("overview", exc) from exc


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
        raise _handle_service_error("skills", exc) from exc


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
        raise _handle_service_error("skill_detail", exc) from exc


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
        raise _handle_service_error("locations", exc) from exc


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
        raise _handle_service_error("companies", exc) from exc


@router.get("/data-quality", response_model=DataQualityResponse)
async def analytics_data_quality(
    service: AnalyticsService = Depends(get_analytics_service),
) -> DataQualityResponse:
    try:
        return await service.get_data_quality()
    except Exception as exc:
        raise _handle_service_error("data_quality", exc) from exc


@router.get("/filters", response_model=FiltersMetadataResponse)
async def analytics_filters(
    service: AnalyticsService = Depends(get_analytics_service),
) -> FiltersMetadataResponse:
    try:
        return await service.get_filters()
    except Exception as exc:
        raise _handle_service_error("filters", exc) from exc

"""Public read-only FastAPI router for Phase 30.1 Job Explorer endpoints."""

from __future__ import annotations

import asyncio
import logging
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
from app.models.jobs import JobDetailResponse, JobFiltersResponse, JobsListResponse
from app.repositories.jobs import JobsRepository
from app.services.jobs import JobNotFoundError, JobsService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


class _LazyJobsConnectionProvider:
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


class _LazyJobsRepository:
    def __init__(self, provider: _LazyJobsConnectionProvider) -> None:
        self._provider = provider
        self._repo: JobsRepository | None = None

    def __getattr__(self, name: str) -> Any:
        async def _delegated(*args: Any, **kwargs: Any) -> Any:
            try:
                if self._repo is None:
                    conn = await self._provider.get_connection()
                    self._repo = JobsRepository(conn)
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


async def get_jobs_service() -> AsyncIterator[JobsService]:
    provider = _LazyJobsConnectionProvider(db_manager)
    try:
        yield JobsService(_LazyJobsRepository(provider), cache=analytics_cache)  # type: ignore[arg-type]
    finally:
        await provider.close()


def _handle_jobs_error(endpoint: str, exc: Exception) -> HTTPException:
    cause = exc.__cause__ if isinstance(exc, DatabaseUnavailableError) and exc.__cause__ is not None else exc
    failure_kind, sqlstate = classify_database_error(cause)
    extra: dict[str, Any] = {
        "error_type": type(cause).__name__,
        "db_failure_kind": failure_kind,
    }
    if sqlstate is not None:
        extra["sqlstate"] = sqlstate
    logger.warning("Job Explorer request failed on %s", endpoint, extra=extra)
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Job Explorer service temporarily unavailable.",
    )


@router.get("/filters", response_model=JobFiltersResponse)
async def jobs_filters(
    service: JobsService = Depends(get_jobs_service),
) -> JobFiltersResponse:
    try:
        return await service.get_filters()
    except Exception as exc:
        raise _handle_jobs_error("filters", exc) from exc


@router.get("", response_model=JobsListResponse)
async def list_jobs(
    q: str | None = Query(default=None, min_length=1, max_length=120),
    include_descriptions: bool = Query(default=False),
    country: str | None = Query(default=None, min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$"),
    city: str | None = Query(default=None, min_length=1, max_length=80),
    company: str | None = Query(default=None, min_length=1, max_length=120),
    skills: list[str] | None = Query(default=None),
    role: str | None = Query(default=None, min_length=1, max_length=100),
    employment_type: str | None = Query(default=None, min_length=1, max_length=50),
    work_mode: Literal["remote", "hybrid", "on_site", "unknown"] | None = Query(default=None),
    source: str | None = Query(default=None, min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$"),
    experience_level: Literal["fresher", "internship", "junior", "mid", "senior", "not_specified"] | None = Query(
        default=None
    ),
    posted_within_days: int | None = Query(default=None, ge=1, le=365),
    salary_min: float | None = Query(default=None),
    salary_currency: str | None = Query(default=None),
    sort: Literal["newest", "oldest", "title_asc", "company_asc"] = Query(default="newest"),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=50),
    service: JobsService = Depends(get_jobs_service),
) -> JobsListResponse:
    if salary_min is not None or salary_currency is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Salary filtering is disabled until salary periods are normalized.",
        )
    try:
        return await service.search_jobs(
            q=q,
            include_descriptions=include_descriptions,
            country=country,
            city=city,
            company=company,
            skills=skills,
            role=role,
            employment_type=employment_type,
            work_mode=work_mode,
            source=source,
            experience_level=experience_level,
            posted_within_days=posted_within_days,
            sort=sort,
            page=page,
            page_size=page_size,
        )
    except Exception as exc:
        raise _handle_jobs_error("list", exc) from exc


@router.get("/{job_id}", response_model=JobDetailResponse)
async def job_detail(
    job_id: int = Path(..., ge=1),
    service: JobsService = Depends(get_jobs_service),
) -> JobDetailResponse:
    try:
        return await service.get_job_detail(job_id)
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        raise _handle_jobs_error("detail", exc) from exc

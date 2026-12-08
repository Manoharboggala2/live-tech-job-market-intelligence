"""Business logic service for read-only analytics endpoints."""

from __future__ import annotations

import logging
from datetime import date

from app.core.cache import AnalyticsTTLCache
from app.models.analytics import (
    BreakdownItem,
    CompaniesResponse,
    CompanyRow,
    CountryBreakdownItem,
    CountryOption,
    DataQualityResponse,
    FiltersMetadataResponse,
    FreshnessMetadata,
    LocationRow,
    LocationsResponse,
    OverviewResponse,
    SkillDetailResponse,
    SkillDemandRow,
    SkillJobItem,
    SkillsListResponse,
    SourceCoverageItem,
    SourceFreshnessItem,
)
from app.repositories.analytics import AnalyticsRepository

logger = logging.getLogger(__name__)


class SnapshotNotFoundError(LookupError):
    """Raised when no analytics snapshot exists or the requested snapshot_date is absent."""


class SkillNotFoundError(LookupError):
    """Raised when a requested skill_id does not exist."""


class AnalyticsService:
    """Orchestrates snapshot resolution, KPI calculations, caching, and response mapping."""

    def __init__(
        self,
        repo: AnalyticsRepository,
        cache: AnalyticsTTLCache | None = None,
    ) -> None:
        self._repo = repo
        self._cache = cache

    def _cache_get(self, key: str):
        if self._cache is None:
            return None
        hit = self._cache.get(key)
        if hit is not None:
            logger.debug("Analytics cache hit", extra={"cache_status": "hit"})
        return hit

    def _cache_set(self, key: str, value: object) -> None:
        if self._cache is not None:
            self._cache.set(key, value)

    async def _resolve_snapshot_date(self, snapshot_date: date | None) -> date:
        if snapshot_date is None:
            latest = await self._repo.get_latest_snapshot_date()
            if latest is None:
                raise SnapshotNotFoundError("No analytics snapshot available.")
            return latest

        if not await self._repo.snapshot_exists(snapshot_date):
            raise SnapshotNotFoundError(
                f"No analytics snapshot found for date {snapshot_date.isoformat()}."
            )
        return snapshot_date

    async def get_overview(self, snapshot_date: date | None = None) -> OverviewResponse:
        key = f"overview:{snapshot_date.isoformat() if snapshot_date else 'latest'}"
        cached = self._cache_get(key)
        if cached is not None:
            return cached

        resolved_date = await self._resolve_snapshot_date(snapshot_date)
        data = await self._repo.get_overview_counts(resolved_date)
        result = OverviewResponse(
            snapshot_date=resolved_date,
            total_jobs=data["total_jobs"],
            by_source=[BreakdownItem(**r) for r in data["by_source"]],
            by_work_mode=[BreakdownItem(**r) for r in data["by_work_mode"]],
            by_employment_type=[BreakdownItem(**r) for r in data["by_employment_type"]],
            by_location=[CountryBreakdownItem(**r) for r in data["by_location"]],
            by_company=[BreakdownItem(**r) for r in data["by_company"]],
            freshness=FreshnessMetadata(
                snapshot_dates_available=data["snapshot_dates_available"],
                latest_etl_run_at=data["latest_etl_run_at"],
                latest_etl_status=data.get("latest_etl_status"),
                sources=[SourceFreshnessItem(**r) for r in data["source_freshness"]],
            ),
        )
        self._cache_set(key, result)
        return result

    async def get_skills(
        self,
        *,
        snapshot_date: date | None = None,
        country: str | None = None,
        work_mode: str | None = None,
        source: str | None = None,
        employment_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> SkillsListResponse:
        norm_country = country.strip().upper() if country else ""
        norm_work_mode = work_mode.strip().lower() if work_mode else ""
        norm_source = source.strip().lower() if source else ""
        norm_emp = employment_type.strip() if employment_type else ""
        key = (
            f"skills:{snapshot_date.isoformat() if snapshot_date else 'latest'}:"
            f"{norm_country}:{norm_work_mode}:{norm_source}:{norm_emp}:{page}:{page_size}"
        )
        cached = self._cache_get(key)
        if cached is not None:
            return cached

        resolved_date = await self._resolve_snapshot_date(snapshot_date)
        data = await self._repo.get_skills_demand(
            snapshot_date=resolved_date,
            country=country,
            work_mode=work_mode,
            source=source,
            employment_type=employment_type,
            page=page,
            page_size=page_size,
        )
        pop = data["population_jobs"]
        items = [
            SkillDemandRow(
                skill_id=r["skill_id"],
                skill_name=r["skill_name"],
                category=r["category"],
                job_count=r["job_count"],
                demand_percentage=round((100.0 * r["job_count"] / pop), 2) if pop > 0 else 0.0,
            )
            for r in data["items"]
        ]
        result = SkillsListResponse(
            snapshot_date=resolved_date,
            population_jobs=pop,
            page=page,
            page_size=page_size,
            total_skills=data["total_skills"],
            items=items,
        )
        self._cache_set(key, result)
        return result

    async def get_skill_detail(
        self,
        *,
        skill_id: int,
        snapshot_date: date | None = None,
        country: str | None = None,
        work_mode: str | None = None,
        source: str | None = None,
        employment_type: str | None = None,
        limit: int = 20,
    ) -> SkillDetailResponse:
        norm_country = country.strip().upper() if country else ""
        norm_work_mode = work_mode.strip().lower() if work_mode else ""
        norm_source = source.strip().lower() if source else ""
        norm_emp = employment_type.strip() if employment_type else ""
        key = (
            f"skill_detail:{skill_id}:{snapshot_date.isoformat() if snapshot_date else 'latest'}:"
            f"{norm_country}:{norm_work_mode}:{norm_source}:{norm_emp}:{limit}"
        )
        cached = self._cache_get(key)
        if cached is not None:
            return cached

        resolved_date = await self._resolve_snapshot_date(snapshot_date)
        data = await self._repo.get_skill_detail(
            skill_id=skill_id,
            snapshot_date=resolved_date,
            country=country,
            work_mode=work_mode,
            source=source,
            employment_type=employment_type,
            limit=limit,
        )
        if data is None:
            raise SkillNotFoundError(f"Skill {skill_id} not found.")
        skill = data["skill"]
        result = SkillDetailResponse(
            snapshot_date=resolved_date,
            skill_id=skill["skill_id"],
            skill_name=skill["skill_name"],
            category=skill["category"],
            demand_count=data["demand_count"],
            jobs=[SkillJobItem(**j) for j in data["jobs"]],
        )
        self._cache_set(key, result)
        return result

    async def get_locations(
        self, *, snapshot_date: date | None = None, limit: int = 50
    ) -> LocationsResponse:
        key = f"locations:{snapshot_date.isoformat() if snapshot_date else 'latest'}:{limit}"
        cached = self._cache_get(key)
        if cached is not None:
            return cached

        resolved_date = await self._resolve_snapshot_date(snapshot_date)
        rows = await self._repo.get_locations_summary(resolved_date, limit=limit)
        result = LocationsResponse(
            snapshot_date=resolved_date,
            items=[LocationRow(**r) for r in rows],
        )
        self._cache_set(key, result)
        return result

    async def get_companies(
        self, *, snapshot_date: date | None = None, limit: int = 20
    ) -> CompaniesResponse:
        key = f"companies:{snapshot_date.isoformat() if snapshot_date else 'latest'}:{limit}"
        cached = self._cache_get(key)
        if cached is not None:
            return cached

        resolved_date = await self._resolve_snapshot_date(snapshot_date)
        rows = await self._repo.get_companies_summary(resolved_date, limit=limit)
        result = CompaniesResponse(
            snapshot_date=resolved_date,
            items=[CompanyRow(**r) for r in rows],
        )
        self._cache_set(key, result)
        return result

    async def get_data_quality(self) -> DataQualityResponse:
        key = "data_quality"
        cached = self._cache_get(key)
        if cached is not None:
            return cached

        data = await self._repo.get_data_quality_metrics()
        notes: list[str] = []
        if data["snapshot_dates_count"] <= 1:
            notes.append("Single snapshot available; longitudinal trends are not yet computable.")
        if data["salary_coverage_count"] == 0:
            notes.append("No salary records present in current core dataset.")
        result = DataQualityResponse(
            total_core_jobs=data["total_core_jobs"],
            jobs_with_valid_url=data["jobs_with_valid_url"],
            jobs_missing_location=data["jobs_missing_location"],
            jobs_missing_skills=data["jobs_missing_skills"],
            cross_source_duplicate_candidates=data["cross_source_duplicate_candidates"],
            salary_coverage_count=data["salary_coverage_count"],
            snapshot_dates_count=data["snapshot_dates_count"],
            latest_snapshot_date=data["latest_snapshot_date"],
            latest_snapshot_jobs=data["latest_snapshot_jobs"],
            source_coverage=[SourceCoverageItem(**r) for r in data["source_coverage"]],
            summary_notes=notes,
        )
        self._cache_set(key, result)
        return result

    async def get_filters(self) -> FiltersMetadataResponse:
        key = "filters"
        cached = self._cache_get(key)
        if cached is not None:
            return cached

        data = await self._repo.get_filters_metadata()
        result = FiltersMetadataResponse(
            sources=data["sources"],
            work_modes=data["work_modes"],
            employment_types=data["employment_types"],
            countries=[CountryOption(**c) for c in data["countries"]],
            snapshot_dates=data["snapshot_dates"],
            skill_categories=data["skill_categories"],
        )
        self._cache_set(key, result)
        return result

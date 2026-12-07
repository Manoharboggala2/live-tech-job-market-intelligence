"""Business logic service for read-only analytics endpoints."""

from __future__ import annotations

from datetime import date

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


class SnapshotNotFoundError(LookupError):
    """Raised when no analytics snapshot exists or the requested snapshot_date is absent."""


class SkillNotFoundError(LookupError):
    """Raised when a requested skill_id does not exist."""


class AnalyticsService:
    """Orchestrates snapshot resolution, KPI calculations, and response mapping."""

    def __init__(self, repo: AnalyticsRepository) -> None:
        self._repo = repo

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
        resolved_date = await self._resolve_snapshot_date(snapshot_date)
        data = await self._repo.get_overview_counts(resolved_date)
        return OverviewResponse(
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
                sources=[SourceFreshnessItem(**r) for r in data["source_freshness"]],
            ),
        )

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
        return SkillsListResponse(
            snapshot_date=resolved_date,
            population_jobs=pop,
            page=page,
            page_size=page_size,
            total_skills=data["total_skills"],
            items=items,
        )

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
        return SkillDetailResponse(
            snapshot_date=resolved_date,
            skill_id=skill["skill_id"],
            skill_name=skill["skill_name"],
            category=skill["category"],
            demand_count=data["demand_count"],
            jobs=[SkillJobItem(**j) for j in data["jobs"]],
        )

    async def get_locations(
        self, *, snapshot_date: date | None = None, limit: int = 50
    ) -> LocationsResponse:
        resolved_date = await self._resolve_snapshot_date(snapshot_date)
        rows = await self._repo.get_locations_summary(resolved_date, limit=limit)
        return LocationsResponse(
            snapshot_date=resolved_date,
            items=[LocationRow(**r) for r in rows],
        )

    async def get_companies(
        self, *, snapshot_date: date | None = None, limit: int = 20
    ) -> CompaniesResponse:
        resolved_date = await self._resolve_snapshot_date(snapshot_date)
        rows = await self._repo.get_companies_summary(resolved_date, limit=limit)
        return CompaniesResponse(
            snapshot_date=resolved_date,
            items=[CompanyRow(**r) for r in rows],
        )

    async def get_data_quality(self) -> DataQualityResponse:
        data = await self._repo.get_data_quality_metrics()
        notes: list[str] = []
        if data["snapshot_dates_count"] <= 1:
            notes.append("Single snapshot available; longitudinal trends are not yet computable.")
        if data["salary_coverage_count"] == 0:
            notes.append("No salary records present in current core dataset.")
        return DataQualityResponse(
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

    async def get_filters(self) -> FiltersMetadataResponse:
        data = await self._repo.get_filters_metadata()
        return FiltersMetadataResponse(
            sources=data["sources"],
            work_modes=data["work_modes"],
            employment_types=data["employment_types"],
            countries=[CountryOption(**c) for c in data["countries"]],
            snapshot_dates=data["snapshot_dates"],
            skill_categories=data["skill_categories"],
        )

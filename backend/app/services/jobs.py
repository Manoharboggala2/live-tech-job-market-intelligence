"""Service layer for public Job Explorer search, detail retrieval, and filters."""

from __future__ import annotations

import math
from typing import Any
from urllib.parse import urlparse

from app.core.cache import AnalyticsTTLCache
from app.models.jobs import (
    JobDetailResponse,
    JobFilterOption,
    JobFiltersResponse,
    JobSkillBadge,
    JobsListResponse,
    JobSummaryItem,
)
from app.repositories.jobs import JobsRepository


class JobNotFoundError(Exception):
    """Raised when a requested active job posting does not exist."""


def _sanitize_http_url(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    return cleaned


def _format_location_label(row: dict[str, Any]) -> str:
    city = (row.get("city") or "").strip()
    country_name = (row.get("country_name") or "Unknown / Global").strip()
    country_code = (row.get("country_code") or "XX").strip()
    if city and country_code != "XX":
        return f"{city}, {country_name}"
    if country_code != "XX":
        return country_name
    raw_loc = (row.get("raw_location") or "").strip()
    if raw_loc:
        return raw_loc
    return "Remote / Unspecified"


def _to_float_or_none(val: Any) -> float | None:
    return float(val) if val is not None else None


def _to_summary_item(row: dict[str, Any]) -> JobSummaryItem:
    return JobSummaryItem(
        job_id=int(row["job_id"]),
        title=row["title"],
        company_id=int(row["company_id"]),
        company_name=row["company_name"],
        country_code=(row.get("country_code") or "XX").strip(),
        country_name=row.get("country_name") or "Unknown / Global",
        city=(row.get("city") or "").strip() or None,
        location_label=_format_location_label(row),
        technology_role=row["technology_role"],
        employment_type=row["employment_type"],
        work_mode=row["work_mode"],
        posted_date=row.get("posted_date"),
        first_seen_at=row["first_seen_at"],
        salary_min=_to_float_or_none(row.get("salary_min")),
        salary_max=_to_float_or_none(row.get("salary_max")),
        salary_currency=(row.get("salary_currency") or "").strip() or None,
        salary_period=(row.get("salary_period") or "").strip() or None,
        source_name=row["source_name"],
        job_url=_sanitize_http_url(row.get("job_url")),
        experience_level=(row.get("experience_level") or "not_specified").strip(),
        experience_classification_status=(row.get("experience_classification_status") or "not_specified").strip(),
        experience_required_years_min=row.get("experience_required_years_min"),
        experience_required_years_max=row.get("experience_required_years_max"),
        skills=[JobSkillBadge(**s) for s in row.get("skills", [])],
    )


class JobsService:
    """Orchestrates public Job Explorer queries with safe URL & pagination formatting."""

    def __init__(self, repo: JobsRepository, cache: AnalyticsTTLCache | None = None) -> None:
        self._repo = repo
        self._cache = cache

    async def search_jobs(
        self,
        *,
        q: str | None = None,
        include_descriptions: bool = False,
        country: str | None = None,
        city: str | None = None,
        company: str | None = None,
        skills: list[str] | None = None,
        role: str | None = None,
        employment_type: str | None = None,
        work_mode: str | None = None,
        source: str | None = None,
        experience_level: str | None = None,
        posted_within_days: int | None = None,
        sort: str = "newest",
        page: int = 1,
        page_size: int = 20,
    ) -> JobsListResponse:
        norm_q = q.strip() if q and q.strip() else None
        norm_country = country.strip().upper() if country and country.strip() else None
        norm_city = city.strip() if city and city.strip() else None
        norm_company = company.strip() if company and company.strip() else None
        norm_skills = [s.strip() for s in (skills or []) if s and s.strip()]
        norm_role = role.strip() if role and role.strip() else None
        norm_emp = employment_type.strip() if employment_type and employment_type.strip() else None
        norm_wm = work_mode.strip().lower() if work_mode and work_mode.strip() else None
        norm_src = source.strip().lower() if source and source.strip() else None
        norm_exp = experience_level.strip().lower() if experience_level and experience_level.strip() else None

        data = await self._repo.search_jobs(
            q=norm_q,
            include_descriptions=include_descriptions,
            country=norm_country,
            city=norm_city,
            company=norm_company,
            skills=norm_skills or None,
            role=norm_role,
            employment_type=norm_emp,
            work_mode=norm_wm,
            source=norm_src,
            experience_level=norm_exp,
            posted_within_days=posted_within_days,
            sort=sort,
            page=page,
            page_size=page_size,
        )
        total_count = int(data["total_count"])
        total_pages = math.ceil(total_count / page_size) if total_count > 0 else 0
        return JobsListResponse(
            items=[_to_summary_item(r) for r in data["items"]],
            total_count=total_count,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_job_detail(self, job_id: int) -> JobDetailResponse:
        row = await self._repo.get_job_detail(job_id)
        if row is None:
            raise JobNotFoundError(f"Active job posting {job_id} was not found.")
        summary = _to_summary_item(row)
        return JobDetailResponse(
            **summary.model_dump(),
            description=row.get("description"),
            is_active=bool(row["is_active"]),
            last_seen_at=row["last_seen_at"],
            company_website_url=_sanitize_http_url(row.get("company_website_url")),
            experience_classification_reason=row.get("experience_classification_reason"),
            experience_evidence=row.get("experience_evidence"),
        )

    async def get_filters(self) -> JobFiltersResponse:
        if self._cache is not None:
            hit = self._cache.get("jobs:filters")
            if hit is not None:
                return hit

        data = await self._repo.get_job_filters()
        result = JobFiltersResponse(
            countries=[JobFilterOption(**c) for c in data["countries"]],
            cities=[JobFilterOption(**c) for c in data["cities"]],
            companies=[JobFilterOption(**c) for c in data["companies"]],
            skills=[JobFilterOption(**s) for s in data["skills"]],
            roles=data["roles"],
            employment_types=data["employment_types"],
            work_modes=data["work_modes"],
            sources=data["sources"],
            experience_levels=[JobFilterOption(**e) for e in data.get("experience_levels", [])],
        )
        if self._cache is not None:
            self._cache.set("jobs:filters", result)
        return result

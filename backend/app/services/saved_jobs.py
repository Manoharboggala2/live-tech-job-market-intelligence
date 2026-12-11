"""Business logic for Phase 30.3 saved jobs & application tracking."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from app.models.saved_jobs import (
    ApplicationsListResponse,
    CreateApplicationRequest,
    JobApplicationItem,
    SavedJobItem,
    SavedJobsListResponse,
    UpdateApplicationRequest,
)
from app.repositories.saved_jobs import SavedJobsRepository


class JobNotFoundError(Exception):
    """Raised when the referenced job posting does not exist."""


class DuplicateTrackingRecordError(Exception):
    """Raised when saving an already-saved job or creating a duplicate application."""


class TrackingRecordNotFoundError(Exception):
    """Raised when a saved job or application record is missing or not owned by the user."""


def _to_saved_item(row: dict[str, Any]) -> SavedJobItem:
    return SavedJobItem(
        saved_job_id=str(row["saved_job_id"]),
        job_id=int(row["job_id"]),
        title=row["title"],
        company_name=row["company_name"],
        location_label=row["location_label"],
        country_code=row["country_code"],
        work_mode=row["work_mode"],
        employment_type=row["employment_type"],
        posted_date=row.get("posted_date"),
        job_url=row.get("job_url"),
        is_active=bool(row.get("is_active", True)),
        saved_at=row["saved_at"],
    )


def _to_application_item(row: dict[str, Any]) -> JobApplicationItem:
    return JobApplicationItem(
        application_id=str(row["application_id"]),
        job_id=int(row["job_id"]),
        title=row["title"],
        company_name=row["company_name"],
        location_label=row["location_label"],
        country_code=row["country_code"],
        work_mode=row["work_mode"],
        employment_type=row["employment_type"],
        job_url=row.get("job_url"),
        application_status=row["application_status"],
        applied_at=row.get("applied_at"),
        notes=row.get("notes"),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class SavedJobsService:
    """Orchestrates saved jobs and application tracking for authenticated users."""

    def __init__(self, repo: SavedJobsRepository) -> None:
        self._repo = repo

    async def save_job(self, *, user_id: str, job_id: int) -> SavedJobItem:
        if not await self._repo.job_exists(job_id):
            raise JobNotFoundError("Job posting not found.")
        row = await self._repo.create_saved_job(user_id=user_id, job_id=job_id)
        if row is None:
            raise DuplicateTrackingRecordError("This job is already saved.")
        return _to_saved_item(row)

    async def list_saved_jobs(
        self,
        *,
        user_id: str,
        q: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> SavedJobsListResponse:
        cleaned_q = q.strip() if q and q.strip() else None
        rows, total = await self._repo.list_saved_jobs(
            user_id=user_id, q=cleaned_q, page=page, page_size=page_size
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return SavedJobsListResponse(
            items=[_to_saved_item(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def unsave_job(self, *, user_id: str, job_id: int) -> None:
        deleted = await self._repo.delete_saved_job(user_id=user_id, job_id=job_id)
        if not deleted:
            raise TrackingRecordNotFoundError("Saved job not found.")

    async def list_applications(
        self,
        *,
        user_id: str,
        status_filter: str | None = None,
        q: str | None = None,
        sort: str = "updated_desc",
        page: int = 1,
        page_size: int = 20,
    ) -> ApplicationsListResponse:
        cleaned_q = q.strip() if q and q.strip() else None
        rows, total, status_counts = await self._repo.list_applications(
            user_id=user_id,
            status_filter=status_filter,
            q=cleaned_q,
            sort=sort,
            page=page,
            page_size=page_size,
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return ApplicationsListResponse(
            items=[_to_application_item(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            status_counts=status_counts,
        )

    async def create_application(
        self, *, user_id: str, payload: CreateApplicationRequest
    ) -> JobApplicationItem:
        if not await self._repo.job_exists(payload.job_id):
            raise JobNotFoundError("Job posting not found.")

        applied_at = payload.applied_at
        if payload.application_status == "applied" and applied_at is None:
            applied_at = datetime.now(timezone.utc)

        row = await self._repo.create_application(
            user_id=user_id,
            job_id=payload.job_id,
            application_status=payload.application_status,
            applied_at=applied_at,
            notes=payload.notes,
        )
        if row is None:
            raise DuplicateTrackingRecordError(
                "An application record already exists for this job."
            )
        return _to_application_item(row)

    async def update_application(
        self,
        *,
        user_id: str,
        application_id: str,
        payload: UpdateApplicationRequest,
    ) -> JobApplicationItem:
        existing = await self._repo.get_application(
            user_id=user_id, application_id=application_id
        )
        if existing is None:
            raise TrackingRecordNotFoundError("Application record not found.")

        fields_set = payload.model_fields_set
        applied_at = payload.applied_at
        update_applied_at = "applied_at" in fields_set
        if (
            payload.application_status == "applied"
            and not update_applied_at
            and existing.get("applied_at") is None
        ):
            applied_at = datetime.now(timezone.utc)
            update_applied_at = True

        updated = await self._repo.update_application(
            user_id=user_id,
            application_id=application_id,
            application_status=payload.application_status,
            applied_at=applied_at,
            notes=payload.notes,
            update_notes="notes" in fields_set,
            update_applied_at=update_applied_at,
        )
        if updated is None:
            raise TrackingRecordNotFoundError("Application record not found.")
        return _to_application_item(updated)

    async def delete_application(self, *, user_id: str, application_id: str) -> None:
        deleted = await self._repo.delete_application(
            user_id=user_id, application_id=application_id
        )
        if not deleted:
            raise TrackingRecordNotFoundError("Application record not found.")

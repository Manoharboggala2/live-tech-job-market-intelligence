"""Authenticated saved jobs & application tracking endpoints (Phase 30.3)."""

from __future__ import annotations

from typing import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.auth import get_current_user
from app.core.database import db_manager
from app.models.auth import UserResponse
from app.models.saved_jobs import (
    ApplicationSort,
    ApplicationsListResponse,
    ApplicationStatus,
    CreateApplicationRequest,
    DeleteTrackingResponse,
    JobApplicationItem,
    SavedJobItem,
    SavedJobsListResponse,
    SaveJobRequest,
    UpdateApplicationRequest,
)
from app.repositories.saved_jobs import SavedJobsRepository
from app.services.saved_jobs import (
    DuplicateTrackingRecordError,
    JobNotFoundError,
    SavedJobsService,
    TrackingRecordNotFoundError,
)

router = APIRouter(prefix="/api/users/me", tags=["saved-jobs-applications"])


async def get_saved_jobs_service() -> AsyncIterator[SavedJobsService]:
    async with db_manager.connection() as conn:
        yield SavedJobsService(SavedJobsRepository(conn))


@router.post("/saved-jobs", response_model=SavedJobItem, status_code=status.HTTP_201_CREATED)
async def save_job(
    body: SaveJobRequest,
    current_user: UserResponse = Depends(get_current_user),
    service: SavedJobsService = Depends(get_saved_jobs_service),
) -> SavedJobItem:
    try:
        return await service.save_job(user_id=current_user.user_id, job_id=body.job_id)
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DuplicateTrackingRecordError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/saved-jobs", response_model=SavedJobsListResponse)
async def list_saved_jobs(
    q: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: UserResponse = Depends(get_current_user),
    service: SavedJobsService = Depends(get_saved_jobs_service),
) -> SavedJobsListResponse:
    return await service.list_saved_jobs(
        user_id=current_user.user_id, q=q, page=page, page_size=page_size
    )


@router.delete("/saved-jobs/{job_id}", response_model=DeleteTrackingResponse)
async def delete_saved_job(
    job_id: int,
    current_user: UserResponse = Depends(get_current_user),
    service: SavedJobsService = Depends(get_saved_jobs_service),
) -> DeleteTrackingResponse:
    try:
        await service.unsave_job(user_id=current_user.user_id, job_id=job_id)
    except TrackingRecordNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return DeleteTrackingResponse()


@router.get("/applications", response_model=ApplicationsListResponse)
async def list_applications(
    status_filter: ApplicationStatus | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, max_length=120),
    sort: ApplicationSort = Query(default="updated_desc"),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: UserResponse = Depends(get_current_user),
    service: SavedJobsService = Depends(get_saved_jobs_service),
) -> ApplicationsListResponse:
    return await service.list_applications(
        user_id=current_user.user_id,
        status_filter=status_filter,
        q=q,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/applications",
    response_model=JobApplicationItem,
    status_code=status.HTTP_201_CREATED,
)
async def create_application(
    body: CreateApplicationRequest,
    current_user: UserResponse = Depends(get_current_user),
    service: SavedJobsService = Depends(get_saved_jobs_service),
) -> JobApplicationItem:
    try:
        return await service.create_application(
            user_id=current_user.user_id, payload=body
        )
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DuplicateTrackingRecordError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.put("/applications/{application_id}", response_model=JobApplicationItem)
async def update_application(
    application_id: str,
    body: UpdateApplicationRequest,
    current_user: UserResponse = Depends(get_current_user),
    service: SavedJobsService = Depends(get_saved_jobs_service),
) -> JobApplicationItem:
    try:
        return await service.update_application(
            user_id=current_user.user_id,
            application_id=application_id,
            payload=body,
        )
    except TrackingRecordNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/applications/{application_id}", response_model=DeleteTrackingResponse)
async def delete_application(
    application_id: str,
    current_user: UserResponse = Depends(get_current_user),
    service: SavedJobsService = Depends(get_saved_jobs_service),
) -> DeleteTrackingResponse:
    try:
        await service.delete_application(
            user_id=current_user.user_id, application_id=application_id
        )
    except TrackingRecordNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return DeleteTrackingResponse()

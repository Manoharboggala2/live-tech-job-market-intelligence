"""Authenticated job alert & notification endpoints (Phase 30.5)."""

from __future__ import annotations

from typing import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.auth import get_current_user
from app.core.database import db_manager
from app.models.auth import UserResponse
from app.models.job_alerts import (
    DeleteAlertResponse,
    JobAlertCreateRequest,
    JobAlertItem,
    JobAlertsListResponse,
    JobAlertUpdateRequest,
    NotificationItem,
    NotificationsListResponse,
    UnreadCountResponse,
)
from app.repositories.job_alerts import JobAlertsRepository
from app.services.job_alerts import (
    AlertNotFoundError,
    AlertValidationError,
    JobAlertsService,
    NotificationNotFoundError,
)

router = APIRouter(prefix="/api/users/me", tags=["job-alerts-notifications"])


async def get_job_alerts_service() -> AsyncIterator[JobAlertsService]:
    async with db_manager.connection() as conn:
        yield JobAlertsService(JobAlertsRepository(conn))


@router.post("/job-alerts", response_model=JobAlertItem, status_code=status.HTTP_201_CREATED)
async def create_job_alert(
    body: JobAlertCreateRequest,
    current_user: UserResponse = Depends(get_current_user),
    service: JobAlertsService = Depends(get_job_alerts_service),
) -> JobAlertItem:
    try:
        return await service.create_alert(user_id=current_user.user_id, payload=body)
    except AlertValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/job-alerts", response_model=JobAlertsListResponse)
async def list_job_alerts(
    is_active: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: UserResponse = Depends(get_current_user),
    service: JobAlertsService = Depends(get_job_alerts_service),
) -> JobAlertsListResponse:
    return await service.list_alerts(
        user_id=current_user.user_id,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )


@router.get("/job-alerts/{alert_id}", response_model=JobAlertItem)
async def get_job_alert(
    alert_id: str,
    current_user: UserResponse = Depends(get_current_user),
    service: JobAlertsService = Depends(get_job_alerts_service),
) -> JobAlertItem:
    try:
        return await service.get_alert(user_id=current_user.user_id, alert_id=alert_id)
    except AlertNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.put("/job-alerts/{alert_id}", response_model=JobAlertItem)
async def update_job_alert(
    alert_id: str,
    body: JobAlertUpdateRequest,
    current_user: UserResponse = Depends(get_current_user),
    service: JobAlertsService = Depends(get_job_alerts_service),
) -> JobAlertItem:
    try:
        return await service.update_alert(
            user_id=current_user.user_id, alert_id=alert_id, payload=body
        )
    except AlertValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except AlertNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/job-alerts/{alert_id}", response_model=DeleteAlertResponse)
async def delete_job_alert(
    alert_id: str,
    current_user: UserResponse = Depends(get_current_user),
    service: JobAlertsService = Depends(get_job_alerts_service),
) -> DeleteAlertResponse:
    try:
        await service.delete_alert(user_id=current_user.user_id, alert_id=alert_id)
    except AlertNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return DeleteAlertResponse()


@router.get("/notifications", response_model=NotificationsListResponse)
async def list_notifications(
    unread_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: UserResponse = Depends(get_current_user),
    service: JobAlertsService = Depends(get_job_alerts_service),
) -> NotificationsListResponse:
    return await service.list_notifications(
        user_id=current_user.user_id,
        unread_only=unread_only,
        page=page,
        page_size=page_size,
    )


@router.get("/notifications/unread-count", response_model=UnreadCountResponse)
async def get_unread_notification_count(
    current_user: UserResponse = Depends(get_current_user),
    service: JobAlertsService = Depends(get_job_alerts_service),
) -> UnreadCountResponse:
    count = await service.get_unread_count(current_user.user_id)
    return UnreadCountResponse(unread_count=count)


@router.put("/notifications/read-all", response_model=UnreadCountResponse)
async def mark_all_notifications_read(
    current_user: UserResponse = Depends(get_current_user),
    service: JobAlertsService = Depends(get_job_alerts_service),
) -> UnreadCountResponse:
    await service.mark_all_read(current_user.user_id)
    return UnreadCountResponse(unread_count=0)


@router.put("/notifications/{notification_id}/read", response_model=NotificationItem)
async def mark_notification_read(
    notification_id: str,
    current_user: UserResponse = Depends(get_current_user),
    service: JobAlertsService = Depends(get_job_alerts_service),
) -> NotificationItem:
    try:
        return await service.mark_read(
            user_id=current_user.user_id, notification_id=notification_id
        )
    except NotificationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

"""Business logic for Phase 30.5 job alerts & notifications."""

from __future__ import annotations

import math
from typing import Any

from app.models.job_alerts import (
    JobAlertCreateRequest,
    JobAlertItem,
    JobAlertsListResponse,
    JobAlertUpdateRequest,
    NotificationItem,
    NotificationsListResponse,
)
from app.repositories.job_alerts import JobAlertsRepository


class AlertNotFoundError(Exception):
    """Raised when the alert does not exist or is not owned by the user."""


class AlertValidationError(Exception):
    """Raised when alert configuration references unknown canonical skills."""


class NotificationNotFoundError(Exception):
    """Raised when the notification does not exist or is not owned by the user."""


def _to_alert_item(row: dict[str, Any]) -> JobAlertItem:
    min_pct = row.get("min_match_percentage")
    return JobAlertItem(
        alert_id=str(row["alert_id"]),
        alert_name=row["alert_name"],
        is_active=bool(row.get("is_active", True)),
        keywords=list(row.get("keywords") or []),
        countries=[str(c).strip().upper() for c in (row.get("countries") or [])],
        locations=list(row.get("locations") or []),
        experience_levels=list(row.get("experience_levels") or []),
        required_skill_ids=[int(s) for s in (row.get("required_skill_ids") or [])],
        min_match_percentage=float(min_pct) if min_pct is not None else None,
        notify_in_app=bool(row.get("notify_in_app", True)),
        notify_email=bool(row.get("notify_email", False)),
        last_evaluated_at=row.get("last_evaluated_at"),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _to_notification_item(row: dict[str, Any]) -> NotificationItem:
    pct = row.get("match_percentage")
    return NotificationItem(
        notification_id=str(row["notification_id"]),
        alert_id=str(row["alert_id"]) if row.get("alert_id") else None,
        job_id=int(row["job_id"]),
        job_title=row.get("job_title"),
        company_name=row.get("company_name"),
        title=row["title"],
        message=row["message"],
        match_percentage=float(pct) if pct is not None else None,
        is_read=bool(row.get("is_read", False)),
        read_at=row.get("read_at"),
        created_at=row["created_at"],
    )


class JobAlertsService:
    """Orchestrates user job alerts and in-app notifications."""

    def __init__(self, repo: JobAlertsRepository) -> None:
        self._repo = repo

    async def _validate_skills(self, skill_ids: list[int]) -> None:
        if not skill_ids:
            return
        existing = await self._repo.validate_skill_ids_exist(skill_ids)
        if set(skill_ids) - existing:
            raise AlertValidationError("One or more selected skill IDs do not exist.")

    async def create_alert(
        self, *, user_id: str, payload: JobAlertCreateRequest
    ) -> JobAlertItem:
        await self._validate_skills(payload.required_skill_ids)
        row = await self._repo.create_alert(user_id=user_id, data=payload.model_dump())
        return _to_alert_item(row)

    async def list_alerts(
        self,
        *,
        user_id: str,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> JobAlertsListResponse:
        rows, total = await self._repo.list_alerts(
            user_id=user_id, is_active=is_active, page=page, page_size=page_size
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return JobAlertsListResponse(
            items=[_to_alert_item(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_alert(self, *, user_id: str, alert_id: str) -> JobAlertItem:
        row = await self._repo.get_alert(user_id=user_id, alert_id=alert_id)
        if row is None:
            raise AlertNotFoundError("Job alert not found.")
        return _to_alert_item(row)

    async def update_alert(
        self, *, user_id: str, alert_id: str, payload: JobAlertUpdateRequest
    ) -> JobAlertItem:
        await self._validate_skills(payload.required_skill_ids)
        row = await self._repo.update_alert(
            user_id=user_id, alert_id=alert_id, data=payload.model_dump()
        )
        if row is None:
            raise AlertNotFoundError("Job alert not found.")
        return _to_alert_item(row)

    async def delete_alert(self, *, user_id: str, alert_id: str) -> None:
        deleted = await self._repo.delete_alert(user_id=user_id, alert_id=alert_id)
        if not deleted:
            raise AlertNotFoundError("Job alert not found.")

    async def list_notifications(
        self,
        *,
        user_id: str,
        unread_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> NotificationsListResponse:
        rows, total, unread = await self._repo.list_notifications(
            user_id=user_id, unread_only=unread_only, page=page, page_size=page_size
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return NotificationsListResponse(
            items=[_to_notification_item(r) for r in rows],
            total=total,
            unread_count=unread,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_unread_count(self, user_id: str) -> int:
        return await self._repo.get_unread_count(user_id)

    async def mark_read(self, *, user_id: str, notification_id: str) -> NotificationItem:
        row = await self._repo.mark_notification_read(
            user_id=user_id, notification_id=notification_id
        )
        if row is None:
            raise NotificationNotFoundError("Notification not found.")
        return _to_notification_item(row)

    async def mark_all_read(self, user_id: str) -> int:
        return await self._repo.mark_all_notifications_read(user_id)

"""Offline unit & API tests for Phase 30.5 job alerts, notifications, and alert evaluation."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.api.auth import get_auth_service
from app.api.job_alerts import get_job_alerts_service
from app.core import database as db_module
from app.core.config import Settings
from app.core.security import auth_rate_limiter
from app.main import create_app
from app.services.alert_evaluator import AlertEvaluator
from app.services.auth import AuthService
from app.services.email_provider import MockEmailProvider
from app.services.job_alerts import JobAlertsService
from tests.test_auth_api import _InMemoryAuthRepo


class _InMemoryJobAlertsRepo:
    def __init__(self) -> None:
        self.canonical_skills = {1: "Python", 2: "PostgreSQL", 3: "React"}
        self.alerts: dict[str, dict] = {}
        self.notifications: dict[str, dict] = {}

    async def validate_skill_ids_exist(self, skill_ids: list[int]):
        return {sid for sid in skill_ids if sid in self.canonical_skills}

    async def create_alert(self, *, user_id: str, data: dict):
        aid = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        row = {
            "alert_id": aid,
            "user_id": user_id,
            **data,
            "last_evaluated_at": None,
            "created_at": now,
            "updated_at": now,
        }
        self.alerts[aid] = row
        return dict(row)

    async def list_alerts(self, *, user_id: str, is_active: bool | None = None, page: int = 1, page_size: int = 20):
        rows = [
            dict(a)
            for a in self.alerts.values()
            if a["user_id"] == user_id and (is_active is None or a["is_active"] == is_active)
        ]
        rows.sort(key=lambda r: r["updated_at"], reverse=True)
        total = len(rows)
        start = (page - 1) * page_size
        return rows[start : start + page_size], total

    async def get_alert(self, *, user_id: str, alert_id: str):
        a = self.alerts.get(alert_id)
        return dict(a) if a and a["user_id"] == user_id else None

    async def update_alert(self, *, user_id: str, alert_id: str, data: dict):
        a = self.alerts.get(alert_id)
        if not a or a["user_id"] != user_id:
            return None
        a.update(data)
        a["updated_at"] = datetime.now(timezone.utc)
        return dict(a)

    async def delete_alert(self, *, user_id: str, alert_id: str) -> bool:
        a = self.alerts.get(alert_id)
        if not a or a["user_id"] != user_id:
            return False
        del self.alerts[alert_id]
        return True

    async def list_notifications(self, *, user_id: str, unread_only: bool = False, page: int = 1, page_size: int = 20):
        all_u = [dict(n) for n in self.notifications.values() if n["user_id"] == user_id]
        unread = sum(1 for n in all_u if not n["is_read"])
        filtered = [n for n in all_u if not unread_only or not n["is_read"]]
        filtered.sort(key=lambda r: r["created_at"], reverse=True)
        total = len(filtered)
        start = (page - 1) * page_size
        return filtered[start : start + page_size], total, unread

    async def get_unread_count(self, user_id: str) -> int:
        return sum(1 for n in self.notifications.values() if n["user_id"] == user_id and not n["is_read"])

    async def mark_notification_read(self, *, user_id: str, notification_id: str):
        n = self.notifications.get(notification_id)
        if not n or n["user_id"] != user_id:
            return None
        n["is_read"] = True
        n["read_at"] = n["read_at"] or datetime.now(timezone.utc)
        return dict(n)

    async def mark_all_notifications_read(self, user_id: str) -> int:
        count = 0
        now = datetime.now(timezone.utc)
        for n in self.notifications.values():
            if n["user_id"] == user_id and not n["is_read"]:
                n["is_read"] = True
                n["read_at"] = now
                count += 1
        return count


def _build_client(monkeypatch):
    auth_rate_limiter.clear()
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock())
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock())
    auth_repo = _InMemoryAuthRepo()
    alerts_repo = _InMemoryJobAlertsRepo()
    settings = Settings(app_env="test", jwt_secret_key="test-secret-key-32-bytes-minimum!!")
    app = create_app()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(auth_repo, settings)
    app.dependency_overrides[get_job_alerts_service] = lambda: JobAlertsService(alerts_repo)
    return TestClient(app), alerts_repo


def _register_token(client: TestClient, email: str) -> tuple[str, str]:
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": "StrongPassword9!", "full_name": "Alert User"},
    )
    assert resp.status_code == 201
    data = resp.json()
    return data["access_token"], data["user"]["user_id"]


def test_job_alerts_crud_validation_isolation_and_notifications(monkeypatch) -> None:
    client, repo = _build_client(monkeypatch)
    with client:
        assert client.get("/api/users/me/job-alerts").status_code == 401
        assert client.get("/api/users/me/notifications").status_code == 401

        tok_a, uid_a = _register_token(client, "alerta@example.com")
        tok_b, _ = _register_token(client, "alertb@example.com")

        # Invalid country code -> 422
        assert (
            client.post(
                "/api/users/me/job-alerts",
                headers={"Authorization": f"Bearer {tok_a}"},
                json={"alert_name": "Bad Country", "countries": ["INDIA"]},
            ).status_code
            == 422
        )

        # Unknown skill_id -> 400
        assert (
            client.post(
                "/api/users/me/job-alerts",
                headers={"Authorization": f"Bearer {tok_a}"},
                json={"alert_name": "Bad Skill", "required_skill_ids": [999]},
            ).status_code
            == 400
        )

        # Valid create
        created = client.post(
            "/api/users/me/job-alerts",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "alert_name": "Python IN",
                "keywords": ["Python"],
                "countries": ["in"],
                "locations": ["Bengaluru"],
                "experience_levels": ["mid"],
                "required_skill_ids": [1],
                "min_match_percentage": 50,
                "notify_in_app": True,
                "notify_email": True,
            },
        )
        assert created.status_code == 201
        aid = created.json()["alert_id"]
        assert created.json()["countries"] == ["IN"]

        # Isolation: User B cannot view/update/delete User A's alert
        assert (
            client.get(
                f"/api/users/me/job-alerts/{aid}",
                headers={"Authorization": f"Bearer {tok_b}"},
            ).status_code
            == 404
        )
        assert (
            client.delete(
                f"/api/users/me/job-alerts/{aid}",
                headers={"Authorization": f"Bearer {tok_b}"},
            ).status_code
            == 404
        )

        # Seed two notifications for User A
        now = datetime.now(timezone.utc)
        for idx in (1, 2):
            nid = str(uuid.uuid4())
            repo.notifications[nid] = {
                "notification_id": nid,
                "user_id": uid_a,
                "alert_id": aid,
                "job_id": 100 + idx,
                "job_title": f"Role {idx}",
                "company_name": "Acme",
                "title": f"Match {idx}",
                "message": "Matched alert",
                "match_percentage": 100.0,
                "is_read": False,
                "read_at": None,
                "created_at": now,
            }

        assert (
            client.get(
                "/api/users/me/notifications/unread-count",
                headers={"Authorization": f"Bearer {tok_a}"},
            ).json()["unread_count"]
            == 2
        )

        nlist = client.get(
            "/api/users/me/notifications?unread_only=true",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert nlist.json()["total"] == 2
        first_nid = nlist.json()["items"][0]["notification_id"]

        # Mark one read
        r_one = client.put(
            f"/api/users/me/notifications/{first_nid}/read",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert r_one.status_code == 200
        assert r_one.json()["is_read"] is True
        assert (
            client.get(
                "/api/users/me/notifications/unread-count",
                headers={"Authorization": f"Bearer {tok_a}"},
            ).json()["unread_count"]
            == 1
        )

        # Mark all read
        assert (
            client.put(
                "/api/users/me/notifications/read-all",
                headers={"Authorization": f"Bearer {tok_a}"},
            ).json()["unread_count"]
            == 0
        )


class _InMemoryEvalStorage:
    def __init__(self, *, fail_on_user: str | None = None) -> None:
        self.fail_on_user = fail_on_user
        self.alerts = [
            {
                "alert_id": "a-1",
                "user_id": "u-1",
                "user_email": "u1@example.com",
                "alert_name": "Python Bengaluru",
                "keywords": ["Python"],
                "countries": ["IN"],
                "locations": ["Bengaluru"],
                "experience_levels": ["mid"],
                "required_skill_ids": [1],
                "min_match_percentage": 50.0,
                "notify_in_app": True,
                "notify_email": True,
            },
            {
                "alert_id": "a-fail",
                "user_id": "u-fail",
                "user_email": "ufail@example.com",
                "alert_name": "Broken Alert",
                "keywords": ["Python"],
                "countries": [],
                "locations": [],
                "experience_levels": [],
                "required_skill_ids": [],
                "min_match_percentage": None,
                "notify_in_app": True,
                "notify_email": False,
            },
        ]
        self.jobs = {
            101: {
                "job_id": 101,
                "title": "Senior Python Engineer",
                "company_name": "Acme",
                "description": "Python FastAPI PostgreSQL",
                "location_label": "Bengaluru, KA",
                "country_code": "IN",
                "experience_level": "mid",
            },
            102: {
                "job_id": 102,
                "title": "Historical Python Engineer",
                "company_name": "OldCo",
                "description": "Python",
                "location_label": "Bengaluru, KA",
                "country_code": "IN",
                "experience_level": "mid",
            },
        }
        self.job_skills = {
            101: [
                {"skill_id": 1, "name": "Python", "category": "Language"},
                {"skill_id": 2, "name": "PostgreSQL", "category": "Database"},
            ],
            102: [{"skill_id": 1, "name": "Python", "category": "Language"}],
        }
        self.user_skills = {
            "u-1": [{"skill_id": 1, "name": "Python", "category": "Language"}],
            "u-fail": [],
        }
        self.notifications: set[tuple[str, str, int]] = set()
        self.deliveries: dict[tuple[str, int, str], str] = {}
        self.evaluated_alerts: list[str] = []

    def fetch_active_alerts(self):
        return list(self.alerts)

    def fetch_jobs_by_ids(self, job_ids: list[int]):
        return [self.jobs[jid] for jid in job_ids if jid in self.jobs]

    def fetch_job_skills_map(self, job_ids: list[int]):
        return {jid: self.job_skills.get(jid, []) for jid in job_ids}

    def fetch_confirmed_user_skills_map(self, user_ids: list[str]):
        return {uid: self.user_skills.get(uid, []) for uid in user_ids}

    def insert_in_app_notification(self, *, user_id, alert_id, job_id, title, message, match_percentage):
        if self.fail_on_user and user_id == self.fail_on_user:
            raise RuntimeError("Simulated partial DB error")
        key = (user_id, alert_id, job_id)
        if key in self.notifications:
            return False
        self.notifications.add(key)
        return True

    def has_successful_delivery(self, *, alert_id: str, job_id: int, channel: str) -> bool:
        return self.deliveries.get((alert_id, job_id, channel)) == "sent"

    def record_delivery(self, *, alert_id, user_id, job_id, channel, delivery_status, error_message=None):
        self.deliveries[(alert_id, job_id, channel)] = delivery_status

    def mark_alerts_evaluated(self, alert_ids: list[str]) -> None:
        self.evaluated_alerts.extend(alert_ids)


def test_alert_evaluator_new_jobs_dedup_email_and_partial_failure() -> None:
    storage = _InMemoryEvalStorage(fail_on_user="u-fail")
    email_provider = MockEmailProvider()
    evaluator = AlertEvaluator(storage=storage, email_provider=email_provider, batch_size=50)

    # First run: evaluate only newly inserted job 101 (never historical 102)
    rep1 = evaluator.evaluate_changed_jobs([101])
    assert rep1.jobs_evaluated == 1
    assert rep1.in_app_notifications_created == 1
    assert rep1.emails_sent == 1
    assert len(email_provider.sent_messages) == 1
    assert len(rep1.errors) == 1  # u-fail isolated without stopping u-1!
    assert ("u-1", "a-1", 101) in storage.notifications
    assert ("u-1", "a-1", 102) not in storage.notifications

    # Second run on same job 101: duplicate notification and duplicate email prevented
    rep2 = evaluator.evaluate_changed_jobs([101])
    assert rep2.in_app_notifications_created == 0
    assert rep2.duplicate_notifications_skipped == 1
    assert rep2.emails_sent == 0
    assert rep2.emails_skipped_duplicate == 1
    assert len(email_provider.sent_messages) == 1

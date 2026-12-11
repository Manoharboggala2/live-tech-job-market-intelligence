"""Offline unit & API tests for Phase 30.3 saved jobs & application tracking."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.api.auth import get_auth_service
from app.api.saved_jobs import get_saved_jobs_service
from app.core import database as db_module
from app.core.config import Settings
from app.core.security import auth_rate_limiter
from app.main import create_app
from app.services.auth import AuthService
from app.services.saved_jobs import SavedJobsService
from tests.test_auth_api import _InMemoryAuthRepo


class _InMemorySavedJobsRepo:
    def __init__(self) -> None:
        self.jobs: dict[int, dict] = {
            101: {
                "job_id": 101,
                "title": "Senior Python Engineer",
                "company_name": "Acme Cloud",
                "location_label": "Bengaluru, KA",
                "country_code": "IN",
                "work_mode": "hybrid",
                "employment_type": "full_time",
                "posted_date": date(2026, 12, 8),
                "job_url": "https://acme.example/jobs/101",
                "is_active": True,
            },
            102: {
                "job_id": 102,
                "title": "Frontend React Developer",
                "company_name": "Beta Labs",
                "location_label": "Remote",
                "country_code": "US",
                "work_mode": "remote",
                "employment_type": "full_time",
                "posted_date": date(2026, 12, 7),
                "job_url": "https://beta.example/jobs/102",
                "is_active": True,
            },
            103: {
                "job_id": 103,
                "title": "Data Platform Engineer",
                "company_name": "Gamma Data",
                "location_label": "London",
                "country_code": "GB",
                "work_mode": "on_site",
                "employment_type": "full_time",
                "posted_date": date(2026, 12, 6),
                "job_url": "https://gamma.example/jobs/103",
                "is_active": True,
            },
        }
        self.saved: dict[tuple[str, int], dict] = {}
        self.applications: dict[str, dict] = {}

    async def job_exists(self, job_id: int) -> bool:
        return job_id in self.jobs

    async def get_saved_job(self, *, user_id: str, job_id: int):
        row = self.saved.get((user_id, job_id))
        if not row:
            return None
        return {**self.jobs[job_id], **row}

    async def create_saved_job(self, *, user_id: str, job_id: int):
        key = (user_id, job_id)
        if key in self.saved:
            return None
        self.saved[key] = {
            "saved_job_id": str(uuid.uuid4()),
            "user_id": user_id,
            "job_id": job_id,
            "saved_at": datetime.now(timezone.utc),
        }
        return await self.get_saved_job(user_id=user_id, job_id=job_id)

    async def list_saved_jobs(self, *, user_id: str, q: str | None = None, page: int = 1, page_size: int = 20):
        rows = []
        for (uid, jid), s in self.saved.items():
            if uid != user_id:
                continue
            merged = {**self.jobs[jid], **s}
            if q:
                ql = q.lower()
                if ql not in merged["title"].lower() and ql not in merged["company_name"].lower():
                    continue
            rows.append(merged)
        rows.sort(key=lambda r: (r["saved_at"], r["job_id"]), reverse=True)
        total = len(rows)
        start = (page - 1) * page_size
        return rows[start : start + page_size], total

    async def delete_saved_job(self, *, user_id: str, job_id: int) -> bool:
        return self.saved.pop((user_id, job_id), None) is not None

    async def get_application(self, *, user_id: str, application_id: str):
        app = self.applications.get(application_id)
        if not app or app["user_id"] != user_id:
            return None
        return {**self.jobs[app["job_id"]], **app}

    async def create_application(
        self, *, user_id: str, job_id: int, application_status: str, applied_at, notes: str | None
    ):
        for app in self.applications.values():
            if app["user_id"] == user_id and app["job_id"] == job_id:
                return None
        aid = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        self.applications[aid] = {
            "application_id": aid,
            "user_id": user_id,
            "job_id": job_id,
            "application_status": application_status,
            "applied_at": applied_at,
            "notes": notes,
            "created_at": now,
            "updated_at": now,
        }
        return await self.get_application(user_id=user_id, application_id=aid)

    async def update_application(
        self,
        *,
        user_id: str,
        application_id: str,
        application_status: str | None,
        applied_at,
        notes: str | None,
        update_notes: bool,
        update_applied_at: bool,
    ):
        app = self.applications.get(application_id)
        if not app or app["user_id"] != user_id:
            return None
        if application_status is not None:
            app["application_status"] = application_status
        if update_applied_at:
            app["applied_at"] = applied_at
        if update_notes:
            app["notes"] = notes
        app["updated_at"] = datetime.now(timezone.utc)
        return await self.get_application(user_id=user_id, application_id=application_id)

    async def delete_application(self, *, user_id: str, application_id: str) -> bool:
        app = self.applications.get(application_id)
        if not app or app["user_id"] != user_id:
            return False
        del self.applications[application_id]
        return True

    async def list_applications(
        self,
        *,
        user_id: str,
        status_filter: str | None = None,
        q: str | None = None,
        sort: str = "updated_desc",
        page: int = 1,
        page_size: int = 20,
    ):
        all_user = [
            {**self.jobs[app["job_id"]], **app}
            for app in self.applications.values()
            if app["user_id"] == user_id
        ]
        counts: dict[str, int] = {}
        for r in all_user:
            st = r["application_status"]
            counts[st] = counts.get(st, 0) + 1

        filtered = []
        for r in all_user:
            if status_filter and r["application_status"] != status_filter:
                continue
            if q:
                ql = q.lower()
                if ql not in r["title"].lower() and ql not in r["company_name"].lower():
                    continue
            filtered.append(r)

        if sort == "company_asc":
            filtered.sort(key=lambda r: (r["company_name"].lower(), r["title"].lower()))
        elif sort == "status_asc":
            filtered.sort(key=lambda r: r["application_status"])
        else:
            filtered.sort(key=lambda r: r["updated_at"], reverse=True)

        total = len(filtered)
        start = (page - 1) * page_size
        return filtered[start : start + page_size], total, counts


def _build_client(monkeypatch):
    auth_rate_limiter.clear()
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock())
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock())
    auth_repo = _InMemoryAuthRepo()
    saved_repo = _InMemorySavedJobsRepo()
    settings = Settings(app_env="test", jwt_secret_key="test-secret-key-32-bytes-minimum!!")
    app = create_app()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(auth_repo, settings)
    app.dependency_overrides[get_saved_jobs_service] = lambda: SavedJobsService(saved_repo)
    return TestClient(app)


def _register_token(client: TestClient, email: str) -> str:
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": "StrongPassword9!", "full_name": "Tracker User"},
    )
    assert resp.status_code == 201
    return resp.json()["access_token"]


def test_saved_jobs_auth_duplicate_invalid_pagination_and_isolation(monkeypatch) -> None:
    client = _build_client(monkeypatch)
    with client:
        assert client.get("/api/users/me/saved-jobs").status_code == 401
        assert client.post("/api/users/me/saved-jobs", json={"job_id": 101}).status_code == 401

        tok_a = _register_token(client, "alice@example.com")
        tok_b = _register_token(client, "bob@example.com")

        # Invalid job_id -> 404
        assert (
            client.post(
                "/api/users/me/saved-jobs",
                headers={"Authorization": f"Bearer {tok_a}"},
                json={"job_id": 999999},
            ).status_code
            == 404
        )

        # Save 101, 102, 103
        s1 = client.post(
            "/api/users/me/saved-jobs",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"job_id": 101},
        )
        assert s1.status_code == 201
        assert s1.json()["title"] == "Senior Python Engineer"

        # Duplicate save -> 409
        dup = client.post(
            "/api/users/me/saved-jobs",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"job_id": 101},
        )
        assert dup.status_code == 409

        assert (
            client.post(
                "/api/users/me/saved-jobs",
                headers={"Authorization": f"Bearer {tok_a}"},
                json={"job_id": 102},
            ).status_code
            == 201
        )

        # Pagination + search
        p1 = client.get(
            "/api/users/me/saved-jobs?page=1&page_size=1",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert p1.status_code == 200
        assert p1.json()["total"] == 2
        assert p1.json()["total_pages"] == 2
        assert len(p1.json()["items"]) == 1

        q_resp = client.get(
            "/api/users/me/saved-jobs?q=Acme",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert q_resp.json()["total"] == 1
        assert q_resp.json()["items"][0]["job_id"] == 101

        # User B isolation
        assert (
            client.get(
                "/api/users/me/saved-jobs",
                headers={"Authorization": f"Bearer {tok_b}"},
            ).json()["total"]
            == 0
        )
        assert (
            client.delete(
                "/api/users/me/saved-jobs/101",
                headers={"Authorization": f"Bearer {tok_b}"},
            ).status_code
            == 404
        )

        # Unsave by User A
        assert (
            client.delete(
                "/api/users/me/saved-jobs/101",
                headers={"Authorization": f"Bearer {tok_a}"},
            ).status_code
            == 200
        )


def test_applications_crud_all_statuses_duplicates_and_isolation(monkeypatch) -> None:
    client = _build_client(monkeypatch)
    with client:
        assert client.get("/api/users/me/applications").status_code == 401

        tok_a = _register_token(client, "appa@example.com")
        tok_b = _register_token(client, "appb@example.com")

        # Invalid job -> 404
        assert (
            client.post(
                "/api/users/me/applications",
                headers={"Authorization": f"Bearer {tok_a}"},
                json={"job_id": 88888, "application_status": "interested"},
            ).status_code
            == 404
        )

        # Create application
        c1 = client.post(
            "/api/users/me/applications",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"job_id": 101, "application_status": "interested", "notes": "Great team"},
        )
        assert c1.status_code == 201
        aid = c1.json()["application_id"]
        assert c1.json()["applied_at"] is None

        # Duplicate application -> 409
        dup = client.post(
            "/api/users/me/applications",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"job_id": 101, "application_status": "applied"},
        )
        assert dup.status_code == 409

        # Transition through all supported statuses
        for st in ["applied", "assessment", "interview", "offer", "rejected", "withdrawn"]:
            upd = client.put(
                f"/api/users/me/applications/{aid}",
                headers={"Authorization": f"Bearer {tok_a}"},
                json={"application_status": st, "notes": f"Stage: {st}"},
            )
            assert upd.status_code == 200
            assert upd.json()["application_status"] == st
            assert upd.json()["notes"] == f"Stage: {st}"
            if st == "applied":
                assert upd.json()["applied_at"] is not None

        # Filter + status_counts
        listed = client.get(
            "/api/users/me/applications?status=withdrawn",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert listed.status_code == 200
        assert listed.json()["total"] == 1
        assert listed.json()["status_counts"]["withdrawn"] == 1

        # User B isolation on update and delete
        assert (
            client.put(
                f"/api/users/me/applications/{aid}",
                headers={"Authorization": f"Bearer {tok_b}"},
                json={"application_status": "offer"},
            ).status_code
            == 404
        )
        assert (
            client.delete(
                f"/api/users/me/applications/{aid}",
                headers={"Authorization": f"Bearer {tok_b}"},
            ).status_code
            == 404
        )

        # Delete by owner
        assert (
            client.delete(
                f"/api/users/me/applications/{aid}",
                headers={"Authorization": f"Bearer {tok_a}"},
            ).status_code
            == 200
        )
        assert (
            client.get(
                "/api/users/me/applications",
                headers={"Authorization": f"Bearer {tok_a}"},
            ).json()["total"]
            == 0
        )

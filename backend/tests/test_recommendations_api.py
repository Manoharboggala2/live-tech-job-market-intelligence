"""Offline unit & API tests for Phase 30.6 personalized job recommendations."""

from __future__ import annotations

from datetime import date, datetime, timezone
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.api.auth import get_auth_service
from app.api.recommendations import get_recommendations_service
from app.core import database as db_module
from app.core.config import Settings
from app.core.security import auth_rate_limiter
from app.main import create_app
from app.services.auth import AuthService
from app.services.recommendations import RecommendationsService
from tests.test_auth_api import _InMemoryAuthRepo


class _InMemoryRecommendationsRepo:
    def __init__(self) -> None:
        self.user_profiles: dict[str, dict] = {}
        self.user_skills: dict[str, list[dict]] = {}
        self.applied_jobs: dict[str, set[int]] = {}
        self.saved_roles: dict[str, set[str]] = {}
        self.feedback: dict[tuple[str, int], dict] = {}
        self.jobs: dict[int, dict] = {
            1: {
                "job_id": 1,
                "title": "Senior Python Backend Engineer",
                "technology_role": "Backend Engineer",
                "company_name": "Acme Cloud",
                "location_label": "Bengaluru, KA",
                "country_code": "IN",
                "work_mode": "hybrid",
                "employment_type": "full_time",
                "experience_level": "mid",
                "posted_date": date(2026, 12, 10),
                "job_url": "https://acme.example/1",
                "description": "Python + PostgreSQL",
                "is_active": True,
            },
            2: {
                "job_id": 2,
                "title": "Frontend React Developer",
                "technology_role": "Frontend Engineer",
                "company_name": "Beta Labs",
                "location_label": "London",
                "country_code": "GB",
                "work_mode": "on_site",
                "employment_type": "full_time",
                "experience_level": "senior",
                "posted_date": date(2026, 12, 1),
                "job_url": "https://beta.example/2",
                "description": "React",
                "is_active": True,
            },
            3: {
                "job_id": 3,
                "title": "Already Applied Python Role",
                "technology_role": "Backend Engineer",
                "company_name": "Gamma",
                "location_label": "Remote",
                "country_code": "IN",
                "work_mode": "remote",
                "employment_type": "full_time",
                "experience_level": "mid",
                "posted_date": date(2026, 12, 10),
                "job_url": "https://gamma.example/3",
                "description": "Python",
                "is_active": True,
            },
            4: {
                "job_id": 4,
                "title": "Inactive Job",
                "technology_role": "Backend Engineer",
                "company_name": "OldCo",
                "location_label": "Remote",
                "country_code": "IN",
                "work_mode": "remote",
                "employment_type": "full_time",
                "experience_level": "mid",
                "posted_date": date(2026, 12, 10),
                "job_url": "https://old.example/4",
                "description": "Python",
                "is_active": False,
            },
        }
        self.job_skills: dict[int, list[dict]] = {
            1: [
                {"skill_id": 1, "name": "Python", "category": "Language"},
                {"skill_id": 2, "name": "PostgreSQL", "category": "Database"},
            ],
            2: [{"skill_id": 3, "name": "React", "category": "Frontend"}],
            3: [{"skill_id": 1, "name": "Python", "category": "Language"}],
            4: [{"skill_id": 1, "name": "Python", "category": "Language"}],
        }

    async def get_user_signals(self, user_id: str):
        confirmed = [
            {"skill_id": s["skill_id"], "name": s["name"], "category": s["category"]}
            for s in self.user_skills.get(user_id, [])
            if s["status"] == "confirmed"
        ]
        fb_map = {
            jid: row["feedback"]
            for (uid, jid), row in self.feedback.items()
            if uid == user_id
        }
        return {
            "profile": self.user_profiles.get(user_id, {}),
            "confirmed_skills": confirmed,
            "applied_job_ids": self.applied_jobs.get(user_id, set()),
            "saved_job_ids": set(),
            "saved_roles": self.saved_roles.get(user_id, set()),
            "feedback_by_job": fb_map,
        }

    async def list_candidate_jobs(
        self,
        *,
        country: str | None = None,
        experience_level: str | None = None,
        excluded_job_ids: set[int] | None = None,
    ):
        excluded = excluded_job_ids or set()
        rows = []
        for j in self.jobs.values():
            if not j["is_active"] or j["job_id"] in excluded:
                continue
            if country and j["country_code"] != country.upper():
                continue
            if experience_level and j["experience_level"] != experience_level.lower():
                continue
            rows.append(dict(j))
        skills_map = {r["job_id"]: self.job_skills.get(r["job_id"], []) for r in rows}
        return rows, skills_map

    async def get_active_job(self, job_id: int):
        j = self.jobs.get(job_id)
        return dict(j) if j and j["is_active"] else None

    async def get_skills_for_jobs(self, job_ids: list[int]):
        return {jid: self.job_skills.get(jid, []) for jid in job_ids}

    async def upsert_feedback(self, *, user_id: str, job_id: int, feedback: str):
        if job_id not in self.jobs:
            return None
        now = datetime.now(timezone.utc)
        self.feedback[(user_id, job_id)] = {
            "job_id": job_id,
            "feedback": feedback,
            "updated_at": now,
        }
        return dict(self.feedback[(user_id, job_id)])


def _build_client(monkeypatch):
    auth_rate_limiter.clear()
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock())
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock())
    auth_repo = _InMemoryAuthRepo()
    rec_repo = _InMemoryRecommendationsRepo()
    settings = Settings(app_env="test", jwt_secret_key="test-secret-key-32-bytes-minimum!!")
    app = create_app()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(auth_repo, settings)
    app.dependency_overrides[get_recommendations_service] = lambda: RecommendationsService(rec_repo)
    return TestClient(app), rec_repo


def _register_token(client: TestClient, email: str) -> tuple[str, str]:
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": "StrongPassword9!", "full_name": "Rec User"},
    )
    assert resp.status_code == 201
    data = resp.json()
    return data["access_token"], data["user"]["user_id"]


def test_recommendations_scoring_exclusions_feedback_and_isolation(monkeypatch) -> None:
    client, repo = _build_client(monkeypatch)
    with client:
        assert client.get("/api/users/me/recommendations").status_code == 401

        tok_a, uid_a = _register_token(client, "reca@example.com")
        tok_b, _ = _register_token(client, "recb@example.com")

        # Empty profile user B -> graceful response with has_sufficient_profile=False
        empty_b = client.get(
            "/api/users/me/recommendations",
            headers={"Authorization": f"Bearer {tok_b}"},
        )
        assert empty_b.status_code == 200
        assert empty_b.json()["has_sufficient_profile"] is False

        # Configure User A signals: Python & PostgreSQL confirmed, React pending_review (excluded),
        # applied to job 3 (excluded), saved Backend Engineer role, mid-level IN
        repo.user_profiles[uid_a] = {
            "preferred_role": "Python Backend Engineer",
            "current_job_title": "Backend Engineer",
            "experience_level": "mid",
            "country": "IN",
            "location": "Bengaluru",
        }
        repo.user_skills[uid_a] = [
            {"skill_id": 1, "name": "Python", "category": "Language", "status": "confirmed"},
            {"skill_id": 2, "name": "PostgreSQL", "category": "Database", "status": "confirmed"},
            {"skill_id": 3, "name": "React", "category": "Frontend", "status": "pending_review"},
        ]
        repo.applied_jobs[uid_a] = {3}
        repo.saved_roles[uid_a] = {"backend engineer"}

        recs = client.get(
            "/api/users/me/recommendations",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert recs.status_code == 200
        body = recs.json()
        assert body["has_sufficient_profile"] is True
        ids = [r["job_id"] for r in body["items"]]
        # Job 3 (applied) and Job 4 (inactive) excluded; Job 1 ranks above Job 2
        assert ids == [1, 2]
        top = body["items"][0]
        assert top["recommendation_score"] >= 90.0
        assert top["skill_match_percentage"] == 100.0
        assert top["experience_compatibility"] == "exact"
        assert top["title_relevance"] == "strong"
        assert top["location_compatibility"] == "match"

        # Job 2 has React which was pending_review -> skill_match_percentage must be 0.0
        second = body["items"][1]
        assert second["skill_match_percentage"] == 0.0

        # Detail endpoint + 404 on inactive job 4
        det = client.get(
            "/api/users/me/recommendations/1",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert det.status_code == 200
        assert det.json()["breakdown"]["skill_score"] == 50.0
        assert (
            client.get(
                "/api/users/me/recommendations/4",
                headers={"Authorization": f"Bearer {tok_a}"},
            ).status_code
            == 404
        )

        # Submit not_relevant feedback for Job 2 -> filtered out for User A, NOT User B
        fb = client.post(
            "/api/users/me/recommendations/2/feedback",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"feedback": "not_relevant"},
        )
        assert fb.status_code == 200
        recs_after = client.get(
            "/api/users/me/recommendations",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert [r["job_id"] for r in recs_after.json()["items"]] == [1]
        recs_b = client.get(
            "/api/users/me/recommendations",
            headers={"Authorization": f"Bearer {tok_b}"},
        )
        assert 2 in [r["job_id"] for r in recs_b.json()["items"]]

        # Summary endpoint
        summ = client.get(
            "/api/users/me/recommendations/summary",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert summ.status_code == 200
        assert summ.json()["total_recommendations"] == 1
        assert summ.json()["high_fit_count"] == 1

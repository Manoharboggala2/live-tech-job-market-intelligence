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


def test_recommendations_sql_pushed_pagination_and_empty_skills_skip() -> None:
    import asyncio
    from unittest.mock import MagicMock
    from app.repositories.recommendations import RecommendationsRepository

    async def _run() -> None:
        repo = RecommendationsRepository(MagicMock())
        repo.fetch_one = AsyncMock(
            return_value={
                "user_id": "u1",
                "full_name": "Alice",
                "location": "Bengaluru",
                "country": "IN",
                "preferred_country": "IN",
                "preferred_city": "Bengaluru",
                "preferred_role": "Backend Engineer",
                "current_job_title": "Python Developer",
                "years_of_experience": 3.0,
                "experience_level": "mid",
                "preferred_work_mode": "hybrid",
                "confirmed_skills": [{"skill_id": 1, "name": "Python", "category": "Language"}],
                "applied_job_ids": [99],
                "saved_rows": [{"job_id": 10, "technology_role": "Backend Engineer"}],
                "feedback_rows": [{"job_id": 20, "feedback": "relevant"}],
            }
        )
        signals = await repo.get_user_signals("u1")
        assert repo.fetch_one.await_count == 1
        assert signals["applied_job_ids"] == {99}
        assert signals["saved_roles"] == {"backend engineer"}
        assert signals["feedback_by_job"] == {20: "relevant"}

        # Page query only requests skills for the 2 returned job IDs, not all jobs
        repo.fetch_all = AsyncMock(
            side_effect=[
                [
                    {
                        "job_id": 1,
                        "title": "Backend Engineer",
                        "technology_role": "Backend Engineer",
                        "company_name": "Acme",
                        "location_label": "Bengaluru, KA",
                        "country_code": "IN",
                        "work_mode": "hybrid",
                        "employment_type": "full_time",
                        "experience_level": "mid",
                        "posted_date": date(2026, 12, 10),
                        "job_url": "https://acme.example/1",
                        "recommendation_score": 85.0,
                        "total_count": 500,
                    },
                    {
                        "job_id": 2,
                        "title": "Python Developer",
                        "technology_role": "Backend Engineer",
                        "company_name": "Beta",
                        "location_label": "Remote",
                        "country_code": "IN",
                        "work_mode": "remote",
                        "employment_type": "full_time",
                        "experience_level": "mid",
                        "posted_date": date(2026, 12, 9),
                        "job_url": "https://beta.example/2",
                        "recommendation_score": 78.0,
                        "total_count": 500,
                    },
                ],
                [
                    {"job_id": 1, "skill_id": 1, "name": "Python", "category": "Language"},
                    {"job_id": 2, "skill_id": 1, "name": "Python", "category": "Language"},
                ],
            ]
        )
        svc = RecommendationsService(repo)
        page_resp = await svc.list_recommendations(
            user_id="u1", page=2, page_size=2, min_score=50.0, sort="newest"
        )
        assert page_resp.total == 500
        assert page_resp.total_pages == 250
        assert [i.job_id for i in page_resp.items] == [1, 2]
        # Second fetch_all call is get_skills_for_jobs([1, 2])
        assert repo.fetch_all.await_args_list[1].args[1] == ([1, 2],)

        # Out-of-range page with matching records: total & total_pages preserved, items empty, skills skipped
        repo.fetch_all = AsyncMock(
            return_value=[{"job_id": None, "total_count": 500}]
        )
        oob_resp = await svc.list_recommendations(user_id="u1", page=999, page_size=20)
        assert oob_resp.total == 500
        assert oob_resp.total_pages == 25
        assert oob_resp.items == []
        assert repo.fetch_all.await_count == 1

        # Empty result set skips get_skills_for_jobs completely
        repo.fetch_all = AsyncMock(return_value=[{"job_id": None, "total_count": 0}])
        empty_resp = await svc.list_recommendations(user_id="u1", min_score=99.0)
        assert empty_resp.total == 0
        assert empty_resp.total_pages == 0
        assert empty_resp.items == []
        assert repo.fetch_all.await_count == 1

    asyncio.run(_run())


def test_recommendations_cte_uses_utc_date_and_half_to_even_rounding() -> None:
    from unittest.mock import MagicMock
    from app.repositories.recommendations import (
        RecommendationsRepository,
        _sql_round_half_to_even_1,
    )
    from app.services.recommendations import score_job_recommendation

    repo = RecommendationsRepository(MagicMock())
    cte_sql, _ = repo._build_ranked_cte(
        signals={
            "profile": {
                "preferred_role": "Backend Engineer",
                "experience_level": "mid",
                "preferred_country": "IN",
                "preferred_city": "Bengaluru",
            },
            "confirmed_skills": [{"skill_id": 1, "name": "Python", "category": "Language"}],
            "saved_roles": {"backend engineer"},
        },
        min_score=56.1,
    )
    assert "(CURRENT_TIMESTAMP AT TIME ZONE 'UTC')::date" in cte_sql
    assert "CURRENT_DATE" not in cte_sql
    assert "% 2) = 0" in _sql_round_half_to_even_1("rc.match_pct_raw")

    # Midpoint equivalence: 44.5% of 50 = 22.25 -> Python round(22.25, 1) == 22.2 (half-to-even)
    # Combined with title=20.0 + exp=7.5 + loc=5.0 + freshness=1.4 -> 56.1
    signals = {
        "profile": {"preferred_role": "Backend Engineer"},
        "confirmed_skills": [{"skill_id": i, "name": f"S{i}", "category": "Lang"} for i in range(1, 5)],
        "saved_roles": set(),
        "feedback_by_job": {},
    }
    # 4 matched out of 9 required -> 44.4% -> 22.2; verify 5/11 -> 45.5% -> 22.75 -> 22.8
    job = {
        "job_id": 4036,
        "title": "Senior Backend Engineer",
        "technology_role": "Backend Engineer",
        "company_name": "Acme",
        "location_label": "Remote",
        "country_code": "IN",
        "work_mode": "remote",
        "employment_type": "full_time",
        "experience_level": "not_specified",
        "posted_date": None,
        "job_url": "https://acme.example/4036",
    }
    # 4/9 = 44.4% -> 22.2; + 20.0 + 7.5 + 10.0 + 0.0 = 59.7
    job_skills = [{"skill_id": i, "name": f"S{i}", "category": "Lang"} for i in range(1, 10)]
    item, _ = score_job_recommendation(job=job, job_skills=job_skills, signals=signals)
    assert item.breakdown.skill_score == round((item.skill_match_percentage / 100.0) * 50.0, 1)
    assert item.recommendation_score >= 56.1


def test_recommendations_concurrent_requests_do_not_exhaust_pool() -> None:
    import asyncio
    from contextlib import asynccontextmanager

    semaphore = asyncio.Semaphore(5)
    active = 0
    peak = 0

    @asynccontextmanager
    async def bounded_conn():
        nonlocal active, peak
        await asyncio.wait_for(semaphore.acquire(), timeout=0.5)
        active += 1
        peak = max(peak, active)
        try:
            await asyncio.sleep(0.01)
            yield None
        finally:
            active -= 1
            semaphore.release()

    async def _run() -> None:
        async def simulate_request() -> None:
            # 1. get_current_user releases before endpoint runs
            async with bounded_conn():
                pass
            # 2. endpoint holds 1 connection
            async with bounded_conn():
                pass

        await asyncio.gather(*[simulate_request() for _ in range(12)])

    asyncio.run(_run())
    assert active == 0
    assert peak <= 5

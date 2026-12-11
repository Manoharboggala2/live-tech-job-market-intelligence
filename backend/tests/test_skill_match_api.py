"""Offline unit & API tests for Phase 30.4 skill matching & skill-gap intelligence."""

from __future__ import annotations

from datetime import date
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.api.auth import get_auth_service
from app.api.skill_match import get_skill_match_service
from app.core import database as db_module
from app.core.config import Settings
from app.core.security import auth_rate_limiter
from app.main import create_app
from app.services.auth import AuthService
from app.services.skill_match import SkillMatchService, compute_skill_match
from tests.test_auth_api import _InMemoryAuthRepo


def test_compute_skill_match_unit_cases() -> None:
    py = {"skill_id": 1, "name": "Python", "category": "Language"}
    pg = {"skill_id": 2, "name": "PostgreSQL", "category": "Database"}
    docker = {"skill_id": 3, "name": "Docker", "category": "DevOps"}
    react = {"skill_id": 4, "name": "React", "category": "Frontend"}

    # 100% match + additional skill
    exact = compute_skill_match(
        confirmed_user_skills=[py, pg, react],
        job_required_skills=[py, pg],
    )
    assert exact.match_percentage == 100.0
    assert exact.matched_count == 2
    assert exact.total_required_skills == 2
    assert [s.name for s in exact.additional_matching_skills] == ["React"]
    assert exact.missing_required_skills == []

    # Partial match with duplicate inputs -> deduplicated
    partial = compute_skill_match(
        confirmed_user_skills=[py, py, react],
        job_required_skills=[py, pg, docker, docker],
    )
    assert partial.total_required_skills == 3
    assert partial.matched_count == 1
    assert partial.match_percentage == 33.3
    assert [s.name for s in partial.missing_required_skills] == ["Docker", "PostgreSQL"]

    # Zero match
    none_match = compute_skill_match(
        confirmed_user_skills=[react],
        job_required_skills=[py, pg],
    )
    assert none_match.match_percentage == 0.0
    assert none_match.matched_count == 0

    # Job with no extracted skills
    no_reqs = compute_skill_match(
        confirmed_user_skills=[py],
        job_required_skills=[],
    )
    assert no_reqs.has_skill_requirements is False
    assert no_reqs.match_percentage == 0.0
    assert no_reqs.total_required_skills == 0


class _InMemorySkillMatchRepo:
    def __init__(self) -> None:
        self.user_skills: dict[str, list[dict]] = {}
        self.jobs: dict[int, dict] = {
            1: {
                "job_id": 1,
                "title": "Backend Python Engineer",
                "company_name": "Acme",
                "location_label": "Bengaluru",
                "country_code": "IN",
                "work_mode": "hybrid",
                "employment_type": "full_time",
                "experience_level": "mid",
                "posted_date": date(2026, 12, 8),
                "job_url": "https://acme.example/1",
                "description": "Python + FastAPI + PostgreSQL",
                "is_active": True,
            },
            2: {
                "job_id": 2,
                "title": "Frontend React Engineer",
                "company_name": "Beta",
                "location_label": "Remote",
                "country_code": "US",
                "work_mode": "remote",
                "employment_type": "full_time",
                "experience_level": "senior",
                "posted_date": date(2026, 12, 9),
                "job_url": "https://beta.example/2",
                "description": "React + TypeScript",
                "is_active": True,
            },
            3: {
                "job_id": 3,
                "title": "Generalist Role (No Extracted Skills)",
                "company_name": "Gamma",
                "location_label": "London",
                "country_code": "GB",
                "work_mode": "on_site",
                "employment_type": "full_time",
                "experience_level": "fresher",
                "posted_date": date(2026, 12, 7),
                "job_url": "https://gamma.example/3",
                "description": "Great team.",
                "is_active": True,
            },
        }
        self.job_skills: dict[int, list[dict]] = {
            1: [
                {"skill_id": 1, "name": "Python", "category": "Language"},
                {"skill_id": 2, "name": "PostgreSQL", "category": "Database"},
            ],
            2: [
                {"skill_id": 3, "name": "React", "category": "Frontend"},
                {"skill_id": 4, "name": "TypeScript", "category": "Language"},
            ],
            3: [],
        }

    async def get_confirmed_user_skills(self, user_id: str):
        seen: set[int] = set()
        out = []
        for row in self.user_skills.get(user_id, []):
            if row["status"] == "confirmed" and row["skill_id"] not in seen:
                seen.add(row["skill_id"])
                out.append(
                    {
                        "skill_id": row["skill_id"],
                        "name": row["name"],
                        "category": row["category"],
                    }
                )
        return sorted(out, key=lambda x: x["name"].lower())

    async def get_pending_review_count(self, user_id: str) -> int:
        return sum(
            1
            for row in self.user_skills.get(user_id, [])
            if row["status"] == "pending_review"
        )

    async def get_summary_metrics(self, *, user_id: str, confirmed_skill_ids: list[int]):
        cset = set(confirmed_skill_ids)
        active = [j for j in self.jobs.values() if j["is_active"]]
        with_skills = 0
        matching = 0
        strong = 0
        pcts: list[float] = []
        gap_counts: dict[int, tuple[dict, int]] = {}

        for j in active:
            reqs = self.job_skills.get(j["job_id"], [])
            if reqs:
                with_skills += 1
                matched = sum(1 for r in reqs if r["skill_id"] in cset)
                if matched > 0:
                    matching += 1
                pct = round((matched / len(reqs)) * 100.0, 1)
                pcts.append(pct)
                if pct >= 70.0:
                    strong += 1
                for r in reqs:
                    if r["skill_id"] not in cset:
                        prev = gap_counts.get(r["skill_id"], (r, 0))[1]
                        gap_counts[r["skill_id"]] = (r, prev + 1)

        top_missing = [
            {
                "skill_id": r["skill_id"],
                "name": r["name"],
                "category": r["category"],
                "missing_in_jobs_count": cnt,
            }
            for r, cnt in sorted(
                gap_counts.values(),
                key=lambda x: (-x[1], x[0]["name"].lower()),
            )
        ][:10]

        return {
            "total_active_jobs": len(active),
            "jobs_with_skills_count": with_skills,
            "matching_jobs_count": matching,
            "strong_matches_count": strong,
            "average_match_percentage": round(sum(pcts) / len(pcts), 1) if pcts else 0.0,
            "top_missing_skills": top_missing,
        }

    async def list_matched_jobs(
        self,
        *,
        confirmed_skill_ids: list[int],
        country: str | None = None,
        experience_level: str | None = None,
        min_match: float = 0.0,
        sort: str = "match_desc",
        page: int = 1,
        page_size: int = 20,
    ):
        cset = set(confirmed_skill_ids)
        rows = []
        for j in self.jobs.values():
            if not j["is_active"]:
                continue
            if country and j["country_code"] != country.upper():
                continue
            if experience_level and j["experience_level"] != experience_level.lower():
                continue
            reqs = self.job_skills.get(j["job_id"], [])
            matched = sum(1 for r in reqs if r["skill_id"] in cset)
            pct = round((matched / len(reqs)) * 100.0, 1) if reqs else 0.0
            if pct < min_match:
                continue
            rows.append({**j, "match_percentage": pct})

        if sort == "newest":
            rows.sort(key=lambda r: (r["posted_date"], r["match_percentage"], r["job_id"]), reverse=True)
        else:
            rows.sort(key=lambda r: (r["match_percentage"], r["posted_date"], r["job_id"]), reverse=True)

        total = len(rows)
        start = (page - 1) * page_size
        paged = rows[start : start + page_size]
        skills_map = {r["job_id"]: self.job_skills.get(r["job_id"], []) for r in paged}
        return paged, total, skills_map

    async def get_skills_for_jobs(self, job_ids: list[int]):
        return {jid: self.job_skills.get(jid, []) for jid in job_ids}

    async def get_active_job_detail(self, job_id: int):
        j = self.jobs.get(job_id)
        return dict(j) if j and j["is_active"] else None


def _build_client(monkeypatch):
    auth_rate_limiter.clear()
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock())
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock())
    auth_repo = _InMemoryAuthRepo()
    sm_repo = _InMemorySkillMatchRepo()
    settings = Settings(app_env="test", jwt_secret_key="test-secret-key-32-bytes-minimum!!")
    app = create_app()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(auth_repo, settings)
    app.dependency_overrides[get_skill_match_service] = lambda: SkillMatchService(sm_repo)
    return TestClient(app), sm_repo


def _register_token(client: TestClient, email: str) -> tuple[str, str]:
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": "StrongPassword9!", "full_name": "Match User"},
    )
    assert resp.status_code == 201
    data = resp.json()
    return data["access_token"], data["user"]["user_id"]


def test_skill_match_excludes_pending_rejected_and_isolates_users(monkeypatch) -> None:
    client, repo = _build_client(monkeypatch)
    with client:
        assert client.get("/api/users/me/skill-match/summary").status_code == 401
        assert client.get("/api/users/me/skill-match/jobs").status_code == 401

        tok_a, uid_a = _register_token(client, "alice@example.com")
        tok_b, _ = _register_token(client, "bob@example.com")

        # User A has Python (confirmed), React (pending_review -> MUST be excluded), PostgreSQL (rejected -> excluded)
        repo.user_skills[uid_a] = [
            {"skill_id": 1, "name": "Python", "category": "Language", "status": "confirmed"},
            {"skill_id": 3, "name": "React", "category": "Frontend", "status": "pending_review"},
            {"skill_id": 2, "name": "PostgreSQL", "category": "Database", "status": "rejected"},
        ]

        summary_a = client.get(
            "/api/users/me/skill-match/summary",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert summary_a.status_code == 200
        sbody = summary_a.json()
        assert sbody["confirmed_skills_count"] == 1
        assert sbody["pending_review_skills_count"] == 1
        assert sbody["matching_jobs_count"] == 1

        # User B has 0 confirmed skills -> completely isolated
        summary_b = client.get(
            "/api/users/me/skill-match/summary",
            headers={"Authorization": f"Bearer {tok_b}"},
        )
        assert summary_b.status_code == 200
        assert summary_b.json()["confirmed_skills_count"] == 0
        assert summary_b.json()["matching_jobs_count"] == 0

        # Jobs list with min_match=40 returns only Job 1 (50%)
        jobs_a = client.get(
            "/api/users/me/skill-match/jobs?min_match=40&country=IN&experience_level=mid",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert jobs_a.status_code == 200
        assert jobs_a.json()["total"] == 1
        card = jobs_a.json()["items"][0]
        assert card["job_id"] == 1
        assert card["match_percentage"] == 50.0
        assert [s["name"] for s in card["matching_skills"]] == ["Python"]
        assert [s["name"] for s in card["missing_required_skills"]] == ["PostgreSQL"]

        # Job 3 (no extracted skills) -> 0.0% and has_skill_requirements=False
        detail3 = client.get(
            "/api/users/me/skill-match/jobs/3",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert detail3.status_code == 200
        assert detail3.json()["has_skill_requirements"] is False
        assert detail3.json()["match_percentage"] == 0.0

        # Unknown job -> 404
        assert (
            client.get(
                "/api/users/me/skill-match/jobs/9999",
                headers={"Authorization": f"Bearer {tok_a}"},
            ).status_code
            == 404
        )

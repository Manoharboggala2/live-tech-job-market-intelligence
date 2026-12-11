"""Offline unit & API tests for Phase 30.2.2 user profile, skills, and account deletion."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.api.auth import get_auth_service
from app.api.users import get_users_service
from app.core import database as db_module
from app.core.config import Settings
from app.core.security import auth_rate_limiter
from app.main import create_app
from app.services.auth import AuthService
from app.services.users import UsersService
from tests.test_auth_api import _InMemoryAuthRepo


class _InMemoryUsersRepo:
    """In-memory double backed by `_InMemoryAuthRepo` for users/profiles + canonical/user skills."""

    def __init__(self, auth_repo: _InMemoryAuthRepo) -> None:
        self._auth = auth_repo
        self.canonical_skills: dict[int, dict] = {
            1: {"skill_id": 1, "name": "Python", "category": "Language"},
            2: {"skill_id": 2, "name": "FastAPI", "category": "Backend"},
            3: {"skill_id": 3, "name": "PostgreSQL", "category": "Database"},
            4: {"skill_id": 4, "name": "React", "category": "Frontend"},
        }
        self.user_skills: dict[str, list[dict]] = {}
        self._us_seq = 0

    async def get_user_profile(self, user_id: str):
        u = self._auth.users_by_id.get(user_id)
        if not u or not u.get("is_active", False):
            return None
        p = self._auth.profiles_by_user.get(user_id, {})
        return {
            "user_id": u["user_id"],
            "email": u["email"],
            "full_name": u.get("full_name"),
            "phone_number": p.get("phone_number"),
            "location": p.get("location"),
            "country": p.get("country"),
            "headline": p.get("headline"),
            "years_of_experience": p.get("years_of_experience"),
            "experience_level": p.get("experience_level", "not_specified"),
            "current_job_title": p.get("current_job_title"),
            "preferred_job_title": p.get("preferred_job_title"),
            "preferred_work_mode": p.get("preferred_work_mode", "unknown"),
            "linkedin_url": p.get("linkedin_url"),
            "github_url": p.get("github_url"),
            "portfolio_url": p.get("portfolio_url"),
            "summary": p.get("summary"),
            "updated_at": p.get("updated_at"),
        }

    async def upsert_user_profile(self, *, user_id: str, full_name: str | None, **fields):
        if user_id not in self._auth.users_by_id:
            return None
        self._auth.users_by_id[user_id]["full_name"] = full_name
        prof = self._auth.profiles_by_user.setdefault(user_id, {"user_id": user_id})
        prof.update(fields)
        prof["updated_at"] = datetime.now(timezone.utc)
        return await self.get_user_profile(user_id)

    async def list_canonical_skills(self):
        return sorted(self.canonical_skills.values(), key=lambda x: x["name"].lower())

    async def list_user_skills(self, user_id: str):
        return sorted(self.user_skills.get(user_id, []), key=lambda x: x["name"].lower())

    async def find_existing_skill_ids(self, skill_ids: list[int]):
        return {sid for sid in skill_ids if sid in self.canonical_skills}

    async def replace_user_added_skills(
        self,
        *,
        user_id: str,
        selections: list[tuple[int, str]],
    ):
        existing = self.user_skills.get(user_id, [])
        resume_rows = [r for r in existing if r["source"] == "resume_extracted"]
        resume_by_skill = {r["skill_id"]: r for r in resume_rows}

        updated_rows: list[dict] = []
        now = datetime.now(timezone.utc)

        # Preserve resume_extracted rows, updating status if also explicitly selected
        sel_map = dict(selections)
        for sid, row in resume_by_skill.items():
            copy_row = dict(row)
            if sid in sel_map:
                copy_row["status"] = sel_map[sid]
                copy_row["updated_at"] = now
            updated_rows.append(copy_row)

        for sid, status_val in selections:
            if sid in resume_by_skill:
                continue
            self._us_seq += 1
            canon = self.canonical_skills[sid]
            updated_rows.append(
                {
                    "user_skill_id": f"22222222-2222-2222-2222-{self._us_seq:012d}",
                    "skill_id": sid,
                    "name": canon["name"],
                    "category": canon["category"],
                    "source": "user_added",
                    "status": status_val,
                    "confidence": None,
                    "updated_at": now,
                }
            )
        self.user_skills[user_id] = updated_rows
        return await self.list_user_skills(user_id)

    async def delete_user_account(self, user_id: str) -> bool:
        if user_id not in self._auth.users_by_id:
            return False
        await self._auth.revoke_all_user_sessions(user_id)
        del self._auth.users_by_id[user_id]
        self._auth.profiles_by_user.pop(user_id, None)
        self.user_skills.pop(user_id, None)
        return True


def _build_client(monkeypatch):
    auth_rate_limiter.clear()
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock())
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock())
    auth_repo = _InMemoryAuthRepo()
    users_repo = _InMemoryUsersRepo(auth_repo)
    settings = Settings(app_env="test", jwt_secret_key="test-secret-key-32-bytes-minimum!!")
    app = create_app()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(auth_repo, settings)
    app.dependency_overrides[get_users_service] = lambda: UsersService(users_repo)
    return TestClient(app), users_repo


def _register_and_token(client: TestClient, email: str, full_name: str) -> tuple[str, str]:
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": "StrongPassword9!", "full_name": full_name},
    )
    assert resp.status_code == 201
    data = resp.json()
    return data["access_token"], data["user"]["user_id"]


def test_profile_requires_auth_and_isolates_users(monkeypatch) -> None:
    client, _ = _build_client(monkeypatch)
    with client:
        assert client.get("/api/users/me/profile").status_code == 401
        assert client.put("/api/users/me/profile", json={"headline": "Dev"}).status_code == 401
        assert client.get("/api/users/me/skills").status_code == 401

        tok_a, uid_a = _register_and_token(client, "alice@example.com", "Alice A")
        tok_b, uid_b = _register_and_token(client, "bob@example.com", "Bob B")

        upd = client.put(
            "/api/users/me/profile",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "full_name": "Alice Updated",
                "phone_number": "+1 555 123 4567",
                "location": "Bengaluru",
                "country": "India",
                "headline": "Senior Backend Engineer",
                "years_of_experience": 4.0,
                "current_job_title": "Software Engineer",
                "preferred_job_title": "Staff Engineer",
                "linkedin_url": "https://linkedin.com/in/alice",
                "github_url": "https://github.com/alice",
                "portfolio_url": "https://alice.dev",
                "summary": "Building distributed systems.",
            },
        )
        assert upd.status_code == 200
        body_a = upd.json()
        assert body_a["user_id"] == uid_a
        assert body_a["experience_level"] == "mid"
        assert body_a["completion_percentage"] == 100
        assert "password_hash" not in body_a

        # User B sees only their own untouched profile
        prof_b = client.get(
            "/api/users/me/profile",
            headers={"Authorization": f"Bearer {tok_b}"},
        )
        assert prof_b.status_code == 200
        assert prof_b.json()["user_id"] == uid_b
        assert prof_b.json()["headline"] is None


def test_profile_validation_errors(monkeypatch) -> None:
    client, _ = _build_client(monkeypatch)
    with client:
        tok, _ = _register_and_token(client, "val@example.com", "Val User")
        bad_url = client.put(
            "/api/users/me/profile",
            headers={"Authorization": f"Bearer {tok}"},
            json={"linkedin_url": "javascript:alert(1)"},
        )
        assert bad_url.status_code == 422

        bad_years = client.put(
            "/api/users/me/profile",
            headers={"Authorization": f"Bearer {tok}"},
            json={"years_of_experience": 99},
        )
        assert bad_years.status_code == 422


def test_skills_crud_duplicate_prevention_and_resume_isolation(monkeypatch) -> None:
    client, users_repo = _build_client(monkeypatch)
    with client:
        tok, uid = _register_and_token(client, "skills@example.com", "Skill User")

        # Seed a resume_extracted skill to ensure user_added updates do not delete it
        users_repo.user_skills[uid] = [
            {
                "user_skill_id": "33333333-3333-3333-3333-000000000001",
                "skill_id": 3,
                "name": "PostgreSQL",
                "category": "Database",
                "source": "resume_extracted",
                "status": "pending_review",
                "confidence": 0.92,
                "updated_at": datetime.now(timezone.utc),
            }
        ]

        dup = client.put(
            "/api/users/me/skills",
            headers={"Authorization": f"Bearer {tok}"},
            json={"skills": [{"skill_id": 1, "status": "confirmed"}, {"skill_id": 1, "status": "confirmed"}]},
        )
        assert dup.status_code == 400

        unknown = client.put(
            "/api/users/me/skills",
            headers={"Authorization": f"Bearer {tok}"},
            json={"skills": [{"skill_id": 9999, "status": "confirmed"}]},
        )
        assert unknown.status_code == 400

        ok = client.put(
            "/api/users/me/skills",
            headers={"Authorization": f"Bearer {tok}"},
            json={"skills": [{"skill_id": 1, "status": "confirmed"}, {"skill_id": 2, "status": "confirmed"}]},
        )
        assert ok.status_code == 200
        names = {s["name"]: s["source"] for s in ok.json()["skills"]}
        assert names == {
            "Python": "user_added",
            "FastAPI": "user_added",
            "PostgreSQL": "resume_extracted",
        }


def test_account_deletion_safeguard(monkeypatch) -> None:
    client, _ = _build_client(monkeypatch)
    with client:
        tok, _ = _register_and_token(client, "del@example.com", "Delete Me")

        wrong = client.request(
            "DELETE",
            "/api/users/me",
            headers={"Authorization": f"Bearer {tok}"},
            json={"confirm_email": "someone-else@example.com"},
        )
        assert wrong.status_code == 400

        ok = client.request(
            "DELETE",
            "/api/users/me",
            headers={"Authorization": f"Bearer {tok}"},
            json={"confirm_email": "del@example.com"},
        )
        assert ok.status_code == 200
        assert ok.json()["status"] == "deleted"

        # Token is no longer accepted after deletion
        after = client.get("/api/users/me/profile", headers={"Authorization": f"Bearer {tok}"})
        assert after.status_code == 401

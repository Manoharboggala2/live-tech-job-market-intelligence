"""Offline unit & API tests for Phase 30.2.1 authentication foundation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.api.auth import get_auth_service
from app.api.jobs import get_jobs_service
from app.core import database as db_module
from app.core.config import Settings
from app.core.security import auth_rate_limiter, create_access_token, hash_password, verify_password
from app.main import create_app
from app.repositories.jobs import JobsRepository
from app.services.auth import AuthService
from app.services.jobs import JobsService


class _InMemoryAuthRepo:
    """In-memory AuthRepository double supporting users, profiles, sessions, and replay detection."""

    def __init__(self) -> None:
        self.users_by_id: dict[str, dict] = {}
        self.profiles_by_user: dict[str, dict] = {}
        self.sessions_by_hash: dict[str, dict] = {}
        self._u_seq = 0
        self._s_seq = 0

    async def get_user_by_email(self, email: str):
        for u in self.users_by_id.values():
            if u["email"].lower() == email.lower():
                return dict(u)
        return None

    async def get_user_by_id(self, user_id: str):
        u = self.users_by_id.get(user_id)
        return dict(u) if u else None

    async def create_user_with_profile(self, *, email: str, password_hash: str, full_name: str | None):
        self._u_seq += 1
        uid = f"00000000-0000-0000-0000-{self._u_seq:012d}"
        now = datetime.now(timezone.utc)
        row = {
            "user_id": uid,
            "email": email,
            "password_hash": password_hash,
            "full_name": full_name,
            "is_active": True,
            "email_verified": False,
            "created_at": now,
            "last_login_at": None,
        }
        self.users_by_id[uid] = row
        self.profiles_by_user[uid] = {"user_id": uid}
        return dict(row)

    async def update_last_login(self, user_id: str) -> None:
        if user_id in self.users_by_id:
            self.users_by_id[user_id]["last_login_at"] = datetime.now(timezone.utc)

    async def create_session(
        self,
        *,
        user_id: str,
        refresh_token_hash: str,
        expires_at: datetime,
        user_agent: str | None,
        ip_address: str | None,
    ):
        self._s_seq += 1
        sid = f"11111111-1111-1111-1111-{self._s_seq:012d}"
        sess = {
            "session_id": sid,
            "user_id": user_id,
            "refresh_token_hash": refresh_token_hash,
            "expires_at": expires_at,
            "revoked_at": None,
            "replaced_by_session_id": None,
            "created_at": datetime.now(timezone.utc),
        }
        self.sessions_by_hash[refresh_token_hash] = sess
        return dict(sess)

    async def get_session_by_token_hash(self, refresh_token_hash: str):
        s = self.sessions_by_hash.get(refresh_token_hash)
        return dict(s) if s else None

    async def rotate_session(
        self,
        *,
        old_session_id: str,
        user_id: str,
        new_token_hash: str,
        new_expires_at: datetime,
        user_agent: str | None,
        ip_address: str | None,
    ):
        new_sess = await self.create_session(
            user_id=user_id,
            refresh_token_hash=new_token_hash,
            expires_at=new_expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        for s in self.sessions_by_hash.values():
            if s["session_id"] == old_session_id and s["revoked_at"] is None:
                s["revoked_at"] = datetime.now(timezone.utc)
                s["replaced_by_session_id"] = new_sess["session_id"]
        return new_sess

    async def revoke_session_by_token_hash(self, refresh_token_hash: str) -> bool:
        s = self.sessions_by_hash.get(refresh_token_hash)
        if s and s["revoked_at"] is None:
            s["revoked_at"] = datetime.now(timezone.utc)
            return True
        return False

    async def revoke_all_user_sessions(self, user_id: str) -> None:
        now = datetime.now(timezone.utc)
        for s in self.sessions_by_hash.values():
            if s["user_id"] == user_id and s["revoked_at"] is None:
                s["revoked_at"] = now


def _build_client(monkeypatch, repo: _InMemoryAuthRepo, settings: Settings | None = None) -> TestClient:
    auth_rate_limiter.clear()
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock(return_value=None))
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock(return_value=None))
    cfg = settings or Settings(app_env="test", jwt_secret_key="test-secret-key-32-bytes-minimum!!")
    jobs_repo = AsyncMock(spec=JobsRepository)
    jobs_repo.search_jobs.return_value = {"total_count": 0, "items": []}

    app = create_app()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(repo, cfg)  # type: ignore[arg-type]
    app.dependency_overrides[get_jobs_service] = lambda: JobsService(jobs_repo)
    return TestClient(app)


def test_argon2id_password_hashing_and_verification() -> None:
    hashed = hash_password("StrongPass123!")
    assert hashed.startswith("$argon2id$")
    assert "StrongPass123!" not in hashed
    assert verify_password("StrongPass123!", hashed) is True
    assert verify_password("WrongPass!", hashed) is False


def test_register_duplicate_login_invalid_password_and_me(monkeypatch) -> None:
    repo = _InMemoryAuthRepo()
    with _build_client(monkeypatch, repo) as client:
        # Unauthenticated /me -> 401
        assert client.get("/api/auth/me").status_code == 401

        # Public Job Explorer works without login
        assert client.get("/api/jobs").status_code == 200

        # Registration -> 201 + HttpOnly cookie + user profile created
        r_reg = client.post(
            "/api/auth/register",
            json={"email": "Alice@Example.com", "password": "MySecurePassword9!", "full_name": "Alice"},
        )
        assert r_reg.status_code == 201
        body = r_reg.json()
        assert body["user"]["email"] == "alice@example.com"
        assert "password" not in str(body).lower()
        assert "ltj_refresh_token" in r_reg.cookies

        # Duplicate email (case-insensitive) -> 409
        r_dup = client.post(
            "/api/auth/register",
            json={"email": "alice@example.com", "password": "MySecurePassword9!"},
        )
        assert r_dup.status_code == 409

        # Invalid password -> generic 401
        r_bad = client.post(
            "/api/auth/login",
            json={"email": "alice@example.com", "password": "WrongPassword"},
        )
        assert r_bad.status_code == 401
        assert r_bad.json()["detail"] == "Invalid email or password."

        # Valid login -> 200
        r_ok = client.post(
            "/api/auth/login",
            json={"email": "alice@example.com", "password": "MySecurePassword9!"},
        )
        assert r_ok.status_code == 200
        access = r_ok.json()["access_token"]

        # Authenticated /me -> 200
        r_me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {access}"})
        assert r_me.status_code == 200
        assert r_me.json()["email"] == "alice@example.com"


def test_expired_access_token_refresh_rotation_replay_detection_and_logout(monkeypatch) -> None:
    repo = _InMemoryAuthRepo()
    cfg = Settings(app_env="test", jwt_secret_key="test-secret-key-32-bytes-minimum!!")
    with _build_client(monkeypatch, repo, cfg) as client:
        r_reg = client.post(
            "/api/auth/register",
            json={"email": "bob@example.com", "password": "BobSecurePassword9!"},
        )
        assert r_reg.status_code == 201
        uid = r_reg.json()["user"]["user_id"]
        old_refresh = r_reg.cookies.get("ltj_refresh_token")
        assert old_refresh

        # Expired access token -> 401
        expired_tok, _ = create_access_token(
            user_id=uid,
            email="bob@example.com",
            settings=cfg,
            expires_delta=timedelta(seconds=-10),
        )
        assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_tok}"}).status_code == 401

        # Refresh token rotation -> new cookie & new access token
        r_ref = client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
        assert r_ref.status_code == 200
        new_refresh = r_ref.cookies.get("ltj_refresh_token")
        assert new_refresh and new_refresh != old_refresh

        # Replay/reuse of old refresh token -> 401 AND revokes all user sessions!
        client.cookies.clear()
        r_replay = client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
        assert r_replay.status_code == 401
        # Even the previously valid rotated token is now revoked due to replay detection
        client.cookies.clear()
        r_after_replay = client.post("/api/auth/refresh", json={"refresh_token": new_refresh})
        assert r_after_replay.status_code == 401

        # Login again, then logout -> session revoked
        r_login = client.post(
            "/api/auth/login",
            json={"email": "bob@example.com", "password": "BobSecurePassword9!"},
        )
        assert r_login.status_code == 200
        fresh_refresh = r_login.cookies.get("ltj_refresh_token")
        r_out = client.post("/api/auth/logout", json={"refresh_token": fresh_refresh})
        assert r_out.status_code == 200
        client.cookies.clear()
        assert client.post("/api/auth/refresh", json={"refresh_token": fresh_refresh}).status_code == 401


def test_cors_allows_credentials_for_configured_origin(monkeypatch) -> None:
    repo = _InMemoryAuthRepo()
    with _build_client(monkeypatch, repo) as client:
        resp = client.options(
            "/api/auth/login",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
        assert resp.headers.get("access-control-allow-credentials") == "true"

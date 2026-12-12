"""Regression tests for BaseRepository connection DI and lifecycle across all APIs."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.auth import get_auth_service, get_current_user
from app.api.job_alerts import get_job_alerts_service
from app.api.recommendations import get_recommendations_service
from app.api.resumes import get_resumes_service
from app.api.saved_jobs import get_saved_jobs_service
from app.api.skill_match import get_skill_match_service
from app.api.users import get_users_service
from app.core import database as db_module
from app.main import create_app
from app.models.auth import UserResponse
from app.repositories.analytics import AnalyticsRepository
from app.repositories.auth import AuthRepository
from app.repositories.base import BaseRepository
from app.repositories.job_alerts import JobAlertsRepository
from app.repositories.jobs import JobsRepository
from app.repositories.recommendations import RecommendationsRepository
from app.repositories.resumes import ResumesRepository
from app.repositories.saved_jobs import SavedJobsRepository
from app.repositories.skill_match import SkillMatchRepository
from app.repositories.users import UsersRepository


ALL_REPO_CLASSES = [
    AnalyticsRepository,
    AuthRepository,
    JobAlertsRepository,
    JobsRepository,
    RecommendationsRepository,
    ResumesRepository,
    SavedJobsRepository,
    SkillMatchRepository,
    UsersRepository,
]


def test_all_repositories_inherit_base_and_require_conn() -> None:
    sentinel_conn = object()
    for repo_cls in ALL_REPO_CLASSES:
        assert issubclass(repo_cls, BaseRepository)
        with pytest.raises(TypeError):
            repo_cls()  # type: ignore[call-arg]
        instance = repo_cls(sentinel_conn)
        assert instance._conn is sentinel_conn


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("provider_fn", "expected_repo_cls"),
    [
        (get_auth_service, AuthRepository),
        (get_users_service, UsersRepository),
        (get_resumes_service, ResumesRepository),
        (get_saved_jobs_service, SavedJobsRepository),
        (get_skill_match_service, SkillMatchRepository),
        (get_job_alerts_service, JobAlertsRepository),
        (get_recommendations_service, RecommendationsRepository),
    ],
)
async def test_service_dependencies_manage_connection_lifecycle(
    monkeypatch, provider_fn, expected_repo_cls
) -> None:
    events: list[str] = []
    fake_conn = MagicMock()

    @asynccontextmanager
    async def _fake_connection():
        events.append("open")
        try:
            yield fake_conn
        finally:
            events.append("close")

    monkeypatch.setattr(db_module.db_manager, "connection", _fake_connection)

    gen = provider_fn()
    service = await anext(gen)
    try:
        assert isinstance(service._repo, expected_repo_cls)
        assert service._repo._conn is fake_conn
        assert events == ["open"]
    finally:
        await gen.aclose()

    assert events == ["open", "close"]


@pytest.mark.anyio
async def test_repository_mutations_use_self_conn_transaction_not_db_manager(monkeypatch) -> None:
    tx_entered = 0

    class _FakeCursor:
        def __init__(self) -> None:
            self.rowcount = 1

        async def execute(self, *_args, **_kwargs) -> None:
            return None

        async def fetchone(self):
            return {"job_id": 101, "feedback": "relevant", "updated_at": datetime.now(timezone.utc)}

        async def fetchall(self):
            return []

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args) -> None:
            return None

    class _FakeTx:
        async def __aenter__(self):
            nonlocal tx_entered
            tx_entered += 1
            return self

        async def __aexit__(self, *_args) -> None:
            return None

    class _FakeConn:
        def transaction(self):
            return _FakeTx()

        def cursor(self, **_kwargs):
            return _FakeCursor()

    def _forbid_second_connection():
        raise AssertionError("Repository must use self._conn.transaction(), not db_manager.transaction()")

    monkeypatch.setattr(db_module.db_manager, "transaction", _forbid_second_connection)

    rec_repo = RecommendationsRepository(_FakeConn())
    res = await rec_repo.upsert_feedback(user_id="u-1", job_id=101, feedback="relevant")
    assert res is not None and res["feedback"] == "relevant"
    assert tx_entered == 1


def test_saved_jobs_route_uses_real_di_provider_with_connection(monkeypatch) -> None:
    events: list[str] = []

    class _FakeCursor:
        async def execute(self, *_args, **_kwargs) -> None:
            return None

        async def fetchone(self):
            return {"total": 0}

        async def fetchall(self):
            return []

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args) -> None:
            return None

    class _FakeConn:
        def cursor(self, **_kwargs):
            return _FakeCursor()

    @asynccontextmanager
    async def _fake_connection():
        events.append("open")
        try:
            yield _FakeConn()
        finally:
            events.append("close")

    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock())
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock())
    monkeypatch.setattr(db_module.db_manager, "connection", _fake_connection)

    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: UserResponse(
        user_id="00000000-0000-0000-0000-000000000001",
        email="di@example.com",
        full_name="DI Test",
        is_active=True,
        email_verified=False,
        created_at=datetime.now(timezone.utc),
    )

    with TestClient(app) as client:
        resp = client.get("/api/users/me/saved-jobs")
        assert resp.status_code == 200
        assert resp.json()["total"] == 0

    assert events == ["open", "close"]

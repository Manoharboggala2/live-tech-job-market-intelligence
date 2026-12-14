"""Regression tests for connection lifecycle, SQL schema compatibility, and DB observability."""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import psycopg
import psycopg_pool
import pytest
from fastapi.testclient import TestClient

from app.core import database as db_module
from app.core.config import Settings
from app.core.database import (
    DatabaseManager,
    DatabaseUnavailableError,
    classify_database_error,
)
from app.core.logging import StructuredJsonFormatter
from app.core.security import create_access_token
from app.main import create_app


def test_classify_database_error_distinguishes_pool_connectivity_and_schema() -> None:
    assert classify_database_error(psycopg_pool.PoolTimeout("timeout")) == (
        "pool_exhaustion",
        None,
    )
    assert classify_database_error(psycopg_pool.PoolClosed("closed")) == (
        "pool_closed",
        None,
    )
    assert classify_database_error(asyncio.TimeoutError()) == (
        "application_timeout",
        None,
    )
    assert classify_database_error(psycopg.OperationalError("conn lost")) == (
        "connectivity_failure",
        None,
    )

    undef_col = psycopg.errors.UndefinedColumn("column loc.state does not exist")
    kind, sqlstate = classify_database_error(undef_col)
    assert kind == "schema_mismatch"
    assert sqlstate == "42703"

    invalid_distinct = psycopg.errors.InvalidColumnReference(
        "for SELECT DISTINCT, ORDER BY expressions must appear in select list"
    )
    kind2, sqlstate2 = classify_database_error(invalid_distinct)
    assert kind2 == "schema_mismatch"
    assert sqlstate2 == "42P10"


@pytest.mark.anyio
async def test_database_manager_propagates_schema_mismatch_without_masking(caplog) -> None:
    manager = DatabaseManager(
        Settings(
            _env_file=None,
            database_url="postgresql://alice:secret@ep-demo.neon.tech/neondb?sslmode=require",
        )
    )
    fake_conn = MagicMock()
    fake_cm = MagicMock()
    fake_cm.__aenter__ = AsyncMock(return_value=fake_conn)
    fake_cm.__aexit__ = AsyncMock(return_value=False)
    fake_pool = MagicMock()
    fake_pool.connection = MagicMock(return_value=fake_cm)
    fake_pool.get_stats = MagicMock(
        return_value={"pool_size": 1, "pool_available": 0, "requests_waiting": 0}
    )
    manager._pool = fake_pool

    with caplog.at_level(logging.WARNING, logger="app.core.database"):
        with pytest.raises(psycopg.errors.UndefinedColumn):
            async with manager.connection():
                raise psycopg.errors.UndefinedColumn("column loc.state does not exist")

    records = [r for r in caplog.records if "Database connection error" in r.getMessage()]
    assert len(records) == 1
    assert getattr(records[0], "sqlstate", None) == "42703"
    assert getattr(records[0], "db_failure_kind", None) == "schema_mismatch"
    assert getattr(records[0], "pool_size", None) == 1


@pytest.mark.anyio
async def test_database_manager_raises_unavailable_on_pool_timeout(caplog) -> None:
    manager = DatabaseManager(
        Settings(
            _env_file=None,
            database_url="postgresql://alice:secret@ep-demo.neon.tech/neondb?sslmode=require",
        )
    )
    fake_cm = MagicMock()
    fake_cm.__aenter__ = AsyncMock(
        side_effect=psycopg_pool.PoolTimeout("pool exhausted")
    )
    fake_cm.__aexit__ = AsyncMock(return_value=False)
    fake_pool = MagicMock()
    fake_pool.connection = MagicMock(return_value=fake_cm)
    fake_pool.get_stats = MagicMock(
        return_value={"pool_size": 5, "pool_available": 0, "requests_waiting": 3}
    )
    manager._pool = fake_pool

    with caplog.at_level(logging.WARNING, logger="app.core.database"):
        with pytest.raises(DatabaseUnavailableError):
            async with manager.connection():
                pass

    records = [r for r in caplog.records if "Database connection error" in r.getMessage()]
    assert len(records) == 1
    assert getattr(records[0], "db_failure_kind", None) == "pool_exhaustion"
    assert getattr(records[0], "requests_waiting", None) == 3


def test_authenticated_route_holds_at_most_one_connection_at_a_time(monkeypatch) -> None:
    """get_current_user must release its connection before the route's service checks out one."""
    from app.api import auth as auth_api
    from app.api import users as users_api

    settings = Settings(
        _env_file=None,
        database_url="postgresql://alice:secret@ep-demo.neon.tech/neondb?sslmode=require",
        jwt_secret_key="test-secret-key-with-at-least-32-bytes-len",
    )
    monkeypatch.setattr(auth_api, "get_settings", lambda: settings)

    active_conns = 0
    max_concurrent_conns = 0

    class FakeCursor:
        def __init__(self) -> None:
            self._last_sql = ""

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def execute(self, query: str, params=None) -> None:
            self._last_sql = query

        async def fetchone(self):
            if "FROM public.users" in self._last_sql and "LEFT JOIN public.user_profiles" in self._last_sql:
                return {
                    "user_id": "11111111-1111-1111-1111-111111111111",
                    "email": "test@example.com",
                    "full_name": "Test User",
                    "phone_number": None,
                    "location": None,
                    "country": None,
                    "headline": None,
                    "years_of_experience": None,
                    "experience_level": "not_specified",
                    "current_job_title": None,
                    "preferred_job_title": None,
                    "preferred_work_mode": "unknown",
                    "linkedin_url": None,
                    "github_url": None,
                    "portfolio_url": None,
                    "summary": None,
                    "updated_at": None,
                }
            if "FROM public.users" in self._last_sql:
                return {
                    "user_id": "11111111-1111-1111-1111-111111111111",
                    "email": "test@example.com",
                    "full_name": "Test User",
                    "is_active": True,
                    "email_verified": True,
                    "created_at": "2026-12-01T00:00:00Z",
                }
            return None

    class FakeConn:
        def cursor(self, row_factory=None):
            return FakeCursor()

    @asynccontextmanager
    async def tracked_connection():
        nonlocal active_conns, max_concurrent_conns
        active_conns += 1
        max_concurrent_conns = max(max_concurrent_conns, active_conns)
        try:
            yield FakeConn()
        finally:
            active_conns -= 1

    monkeypatch.setattr(auth_api.db_manager, "connection", tracked_connection)
    monkeypatch.setattr(users_api.db_manager, "connection", tracked_connection)

    token, _ = create_access_token(
        user_id="11111111-1111-1111-1111-111111111111",
        email="test@example.com",
        settings=settings,
    )
    app = create_app()
    with TestClient(app) as client:
        res = client.get(
            "/api/users/me/profile",
            headers={"Authorization": f"Bearer {token}", "X-Request-ID": "req-123"},
        )
    assert res.status_code == 200
    assert active_conns == 0
    assert max_concurrent_conns == 1


def test_non_analytics_database_unavailable_returns_generic_database_message(monkeypatch) -> None:
    failing_cm = MagicMock()
    failing_cm.__aenter__ = AsyncMock(
        side_effect=DatabaseUnavailableError("Database connection is temporarily unavailable.")
    )
    failing_cm.__aexit__ = AsyncMock(return_value=False)
    monkeypatch.setattr(db_module.db_manager, "connection", lambda: failing_cm)

    app = create_app()
    with TestClient(app) as client:
        res = client.get(
            "/api/users/me/profile",
            headers={"Authorization": "Bearer dummy-token"},
        )
    assert res.status_code == 503
    assert res.json() == {"detail": "Database service temporarily unavailable."}


def test_structured_json_formatter_includes_db_observability_fields() -> None:
    formatter = StructuredJsonFormatter()
    record = logging.LogRecord(
        name="app.core.database",
        level=logging.WARNING,
        pathname=__file__,
        lineno=1,
        msg="Database connection error (PoolTimeout)",
        args=(),
        exc_info=None,
    )
    record.request_id = "req-abc"
    record.db_failure_kind = "pool_exhaustion"
    record.db_acquire_ms = 15002.4
    record.pool_size = 5
    record.pool_available = 0
    record.requests_waiting = 2

    parsed = json.loads(formatter.format(record))
    assert parsed["request_id"] == "req-abc"
    assert parsed["db_failure_kind"] == "pool_exhaustion"
    assert parsed["db_acquire_ms"] == 15002.4
    assert parsed["pool_size"] == 5
    assert parsed["pool_available"] == 0
    assert parsed["requests_waiting"] == 2


def test_repositories_have_no_known_neon_schema_column_mismatches() -> None:
    repo_dir = Path(__file__).resolve().parents[1] / "app" / "repositories"
    for py_file in repo_dir.glob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        assert "loc.state" not in text, f"{py_file.name} still references loc.state"
        assert "source_url" not in text, f"{py_file.name} still references source_url"
        assert not (
            "SELECT DISTINCT" in text and "ORDER BY LOWER(" in text
        ), f"{py_file.name} still uses SELECT DISTINCT with ORDER BY LOWER()"

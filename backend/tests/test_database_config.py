"""Local unit tests for Neon PostgreSQL configuration and DatabaseManager."""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.config import Settings
from app.core.database import DatabaseManager


def test_settings_accepts_empty_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    settings = Settings(_env_file=None)
    assert settings.database_url is None
    assert settings.redacted_database_url == "<not configured>"


def test_settings_rejects_non_postgres_scheme() -> None:
    with pytest.raises(ValueError, match="PostgreSQL scheme"):
        Settings(_env_file=None, database_url="mysql://user:pass@localhost/db")


def test_settings_normalizes_postgres_scheme_and_enforces_ssl() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgres://alice:secret123@ep-demo.us-east-2.aws.neon.tech/neondb",
    )
    normalized = settings.get_normalized_database_url()
    assert normalized.startswith("postgresql://")
    assert "sslmode=require" in normalized


def test_settings_preserves_localhost_without_forcing_ssl() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql://alice:secret123@localhost:5432/neondb",
    )
    normalized = settings.get_normalized_database_url()
    assert normalized == "postgresql://alice:secret123@localhost:5432/neondb"


def test_settings_redacts_password_in_logs() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql://alice:super_secret_pw@ep-demo.neon.tech/neondb?sslmode=require",
    )
    redacted = settings.redacted_database_url
    assert "super_secret_pw" not in redacted
    assert "alice:***@ep-demo.neon.tech/neondb" in redacted


def test_database_manager_unconfigured_state() -> None:
    settings = Settings(_env_file=None, database_url=None)
    manager = DatabaseManager(settings=settings)

    async def _run() -> dict[str, str]:
        await manager.open()
        assert manager.is_open is False
        return await manager.check_connectivity()

    result = asyncio.run(_run())
    assert result == {"status": "unconfigured", "database": "not_configured"}


def test_database_manager_mocked_connectivity_and_close() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql://alice:secret@ep-demo.neon.tech/neondb?sslmode=require",
    )
    manager = DatabaseManager(settings=settings)

    mock_cursor = MagicMock()
    mock_cursor.execute = AsyncMock(return_value=None)
    mock_cursor.fetchone = AsyncMock(return_value=(1,))

    mock_cursor_cm = MagicMock()
    mock_cursor_cm.__aenter__ = AsyncMock(return_value=mock_cursor)
    mock_cursor_cm.__aexit__ = AsyncMock(return_value=False)

    mock_conn = MagicMock()
    mock_conn.cursor = MagicMock(return_value=mock_cursor_cm)

    mock_conn_cm = MagicMock()
    mock_conn_cm.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_conn_cm.__aexit__ = AsyncMock(return_value=False)

    mock_pool = MagicMock()
    mock_pool.connection = MagicMock(return_value=mock_conn_cm)
    mock_pool.close = AsyncMock(return_value=None)

    manager._pool = mock_pool

    async def _run() -> dict[str, str]:
        res = await manager.check_connectivity()
        await manager.close()
        return res

    result = asyncio.run(_run())
    assert result == {"status": "ok", "database": "connected"}
    mock_cursor.execute.assert_awaited_once_with("SELECT 1")
    mock_pool.close.assert_awaited_once()
    assert manager.is_open is False


def test_env_example_contains_placeholders_only() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    env_example = repo_root / ".env.example"
    assert env_example.exists(), ".env.example must exist at repository root"
    content = env_example.read_text(encoding="utf-8")
    assert "DATABASE_URL=" in content
    assert "USER:PASSWORD@" in content
    assert "sslmode=require" in content
    assert "ep-example-123456.us-east-2.aws.neon.tech" in content
    assert "npg_" not in content

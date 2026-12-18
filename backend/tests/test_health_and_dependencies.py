"""Focused tests for FastAPI startup, health endpoints, DB dependencies, and BaseRepository."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from app.core import database as db_module
from app.main import create_app
from app.repositories.base import BaseRepository


def test_healthz_succeeds_without_database(monkeypatch) -> None:
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock(return_value=None))
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock(return_value=None))

    app = create_app()
    with TestClient(app) as client:
        response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_healthz_db_returns_200_when_connected(monkeypatch) -> None:
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock(return_value=None))
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock(return_value=None))
    monkeypatch.setattr(
        db_module.db_manager,
        "check_connectivity",
        AsyncMock(return_value={"status": "ok", "database": "connected"}),
    )

    app = create_app()
    with TestClient(app) as client:
        response = client.get("/healthz/db")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_healthz_db_returns_503_when_unconfigured(monkeypatch) -> None:
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock(return_value=None))
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock(return_value=None))
    monkeypatch.setattr(
        db_module.db_manager,
        "check_connectivity",
        AsyncMock(return_value={"status": "unconfigured", "database": "not_configured"}),
    )

    app = create_app()
    with TestClient(app) as client:
        response = client.get("/healthz/db")

    assert response.status_code == 503
    assert response.json() == {"status": "unconfigured", "database": "not_configured"}


def test_healthz_db_hides_internal_error_details_and_secrets(monkeypatch) -> None:
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock(return_value=None))
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock(return_value=None))
    monkeypatch.setattr(
        db_module.db_manager,
        "check_connectivity",
        AsyncMock(side_effect=RuntimeError("postgresql://user:TOP_SECRET_PW@host/db failed")),
    )

    app = create_app()
    with TestClient(app) as client:
        response = client.get("/healthz/db")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "connection_failed"}
    assert "TOP_SECRET_PW" not in response.text


def test_get_db_connection_and_transaction_dependencies(monkeypatch) -> None:
    mock_conn = MagicMock()
    mock_tx_cm = MagicMock()
    mock_tx_cm.__aenter__ = AsyncMock(return_value=None)
    mock_tx_cm.__aexit__ = AsyncMock(return_value=False)
    mock_conn.transaction = MagicMock(return_value=mock_tx_cm)

    mock_conn_cm = MagicMock()
    mock_conn_cm.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_conn_cm.__aexit__ = AsyncMock(return_value=False)

    mock_pool = MagicMock()
    mock_pool.connection = MagicMock(return_value=mock_conn_cm)
    monkeypatch.setattr(db_module.db_manager, "_pool", mock_pool)

    async def _exercise() -> None:
        async for conn in db_module.get_db_connection():
            assert conn is mock_conn

        async for tx_conn in db_module.get_db_transaction():
            assert tx_conn is mock_conn

    asyncio.run(_exercise())
    mock_conn.transaction.assert_called_once()


def test_base_repository_fetch_helpers() -> None:
    mock_cursor = MagicMock()
    mock_cursor.execute = AsyncMock(return_value=None)
    mock_cursor.fetchone = AsyncMock(side_effect=[(42,), {"id": 1, "name": "Python"}])
    mock_cursor.fetchall = AsyncMock(return_value=[{"id": 1}, {"id": 2}])
    mock_cursor.rowcount = 1

    mock_cursor_cm = MagicMock()
    mock_cursor_cm.__aenter__ = AsyncMock(return_value=mock_cursor)
    mock_cursor_cm.__aexit__ = AsyncMock(return_value=False)

    mock_conn = MagicMock()
    mock_conn.cursor = MagicMock(return_value=mock_cursor_cm)

    repo = BaseRepository(mock_conn)

    async def _exercise() -> None:
        assert await repo.fetch_val("SELECT 42") == 42
        assert await repo.fetch_one("SELECT id, name FROM skills WHERE id = %s", (1,)) == {
            "id": 1,
            "name": "Python",
        }
        assert await repo.fetch_all("SELECT id FROM skills") == [{"id": 1}, {"id": 2}]
        assert await repo.execute("SELECT 1") == 1

    asyncio.run(_exercise())


def test_settings_uses_render_port_env_var_when_api_port_unset(monkeypatch) -> None:
    from app.core.config import Settings

    monkeypatch.delenv("API_PORT", raising=False)
    monkeypatch.setenv("PORT", "10000")
    s = Settings(_env_file=None)
    assert s.api_host == "0.0.0.0"
    assert s.api_port == 10000


def test_healthz_starts_even_if_db_open_raises_and_sandbox_is_none(monkeypatch) -> None:
    import app.main as main_module

    monkeypatch.setattr(main_module.db_manager, "open", AsyncMock(side_effect=RuntimeError("db down")))
    monkeypatch.setattr(main_module.db_manager, "close", AsyncMock(return_value=None))

    app = create_app()
    with TestClient(app) as client:
        resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}

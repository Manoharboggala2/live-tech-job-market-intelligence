"""Tests for backend cold-start resilience, DB pool safety, caching, and observability."""

from __future__ import annotations

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient
import psycopg_pool

from app.core import database as db_module
from app.core.cache import AnalyticsTTLCache, analytics_cache
from app.core.config import Settings
from app.core.database import DatabaseManager, DatabaseUnavailableError
from app.core.logging import SecretRedactingFilter, redact_secrets
from app.main import create_app
from app.models.analytics import FiltersMetadataResponse
from app.repositories.analytics import AnalyticsRepository
from app.services.analytics import AnalyticsService, SnapshotNotFoundError


def test_pool_configuration_preserves_max_5_and_stale_connection_checks(monkeypatch) -> None:
    captured: dict = {}

    class FakePool:
        @staticmethod
        async def check_connection(_conn) -> None:
            return None

        def __init__(self, conninfo: str, **kwargs) -> None:
            captured["conninfo"] = conninfo
            captured["kwargs"] = kwargs

        async def open(self) -> None:
            captured["opened"] = True

        async def close(self) -> None:
            captured["closed"] = True

    monkeypatch.setattr(psycopg_pool, "AsyncConnectionPool", FakePool)
    settings = Settings(
        _env_file=None,
        database_url="postgresql://alice:secret@ep-demo.neon.tech/neondb?sslmode=require",
    )
    manager = DatabaseManager(settings=settings)

    async def _run() -> None:
        await manager.open()
        assert manager.is_open is True
        await manager.close()
        assert manager.is_open is False

    asyncio.run(_run())

    kwargs = captured["kwargs"]
    assert kwargs["min_size"] == 1
    assert kwargs["max_size"] == 5
    assert kwargs["max_idle"] == 300.0
    assert kwargs["max_lifetime"] == 1800.0
    assert kwargs["reconnect_timeout"] == 30.0
    assert kwargs["timeout"] == 15.0
    assert kwargs["check"] is FakePool.check_connection
    assert callable(kwargs["configure"])


def test_database_manager_startup_failure_is_non_fatal_and_recovers(monkeypatch) -> None:
    attempts = {"count": 0}

    class FlakyPool:
        @staticmethod
        async def check_connection(_conn) -> None:
            return None

        def __init__(self, conninfo: str, **kwargs) -> None:
            self.closed = False

        async def open(self) -> None:
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise RuntimeError("transient neon wakeup timeout")

        async def close(self) -> None:
            self.closed = True

        def connection(self):
            conn = MagicMock()
            cm = MagicMock()
            cm.__aenter__ = AsyncMock(return_value=conn)
            cm.__aexit__ = AsyncMock(return_value=False)
            return cm

    monkeypatch.setattr(psycopg_pool, "AsyncConnectionPool", FlakyPool)
    settings = Settings(
        _env_file=None,
        database_url="postgresql://alice:secret@ep-demo.neon.tech/neondb?sslmode=require",
    )
    manager = DatabaseManager(settings=settings)

    async def _run() -> None:
        # Initial startup failure does not raise
        await manager.open()
        assert manager.is_open is False

        # Subsequent request triggers lazy open and recovers cleanly
        async with manager.connection() as conn:
            assert conn is not None
        assert manager.is_open is True
        await manager.close()

    asyncio.run(_run())
    assert attempts["count"] == 2


def test_configure_connection_applies_statement_timeout_and_leaves_idle() -> None:
    from psycopg.pq import TransactionStatus

    settings = Settings(_env_file=None, db_statement_timeout_ms=12000)
    manager = DatabaseManager(settings=settings)

    class FakePgConn:
        def __init__(self, initial: TransactionStatus) -> None:
            self.transaction_status = initial

    class FakeConn:
        def __init__(self, *, fail_execute: bool = False, autocommit: bool = False) -> None:
            self.autocommit = autocommit
            self.fail_execute = fail_execute
            self.pgconn = FakePgConn(TransactionStatus.IDLE)
            self.executed: list[str] = []
            self.committed = 0
            self.rolled_back = 0

        async def execute(self, sql: str) -> None:
            self.executed.append(sql)
            if self.fail_execute:
                if not self.autocommit:
                    self.pgconn.transaction_status = TransactionStatus.INERROR
                raise RuntimeError("unsupported")
            if not self.autocommit:
                self.pgconn.transaction_status = TransactionStatus.INTRANS

        async def commit(self) -> None:
            self.committed += 1
            self.pgconn.transaction_status = TransactionStatus.IDLE

        async def rollback(self) -> None:
            self.rolled_back += 1
            self.pgconn.transaction_status = TransactionStatus.IDLE

    conn_ok = FakeConn()
    conn_fail = FakeConn(fail_execute=True)
    conn_autocommit = FakeConn(autocommit=True)

    async def _run() -> None:
        await manager._configure_connection(conn_ok)
        await manager._configure_connection(conn_fail)
        await manager._configure_connection(conn_autocommit)

    asyncio.run(_run())

    assert conn_ok.executed == ["SET statement_timeout = 12000"]
    assert conn_ok.committed == 1
    assert conn_ok.rolled_back == 0
    assert conn_ok.pgconn.transaction_status == TransactionStatus.IDLE

    assert conn_fail.committed == 0
    assert conn_fail.rolled_back == 1
    assert conn_fail.pgconn.transaction_status == TransactionStatus.IDLE

    assert conn_autocommit.executed == ["SET statement_timeout = 12000"]
    assert conn_autocommit.committed == 0
    assert conn_autocommit.rolled_back == 0
    assert conn_autocommit.pgconn.transaction_status == TransactionStatus.IDLE


def test_analytics_route_returns_503_when_pool_uninitialized_and_sets_request_id(monkeypatch) -> None:
    monkeypatch.setattr(db_module.db_manager, "_pool", None)
    monkeypatch.setattr(
        db_module.db_manager,
        "_settings",
        Settings(_env_file=None, database_url=None),
    )
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock(return_value=None))
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock(return_value=None))

    app = create_app()
    with TestClient(app) as client:
        res_health = client.get("/healthz")
        assert res_health.status_code == 200
        assert res_health.headers.get("X-Request-ID")

        res_ov = client.get("/api/analytics/overview")
        assert res_ov.status_code == 503
        assert res_ov.json() == {"detail": "Analytics service temporarily unavailable."}


def test_healthz_db_timeout_returns_503_without_leaking_secrets(monkeypatch) -> None:
    async def _slow_probe():
        await asyncio.sleep(0.2)

    settings = Settings(
        _env_file=None,
        database_url="postgresql://alice:TOP_SECRET_PASS@ep-demo.neon.tech/neondb",
        db_connect_timeout_seconds=1,
    )
    manager = DatabaseManager(settings=settings)

    async def _slow_timeout():
        raise asyncio.TimeoutError()

    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock(return_value=None))
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock(return_value=None))
    monkeypatch.setattr(db_module.db_manager, "check_connectivity", _slow_timeout)

    app = create_app()
    with TestClient(app) as client:
        resp = client.get("/healthz/db")
        assert resp.status_code == 503
        assert "TOP_SECRET_PASS" not in resp.text
        assert resp.json() == {"status": "error", "database": "connection_failed"}

    assert isinstance(manager, DatabaseManager)


def test_analytics_cache_ttl_lru_eviction_and_thread_safety() -> None:
    now = {"t": 100.0}
    cache = AnalyticsTTLCache(max_entries=2, ttl_seconds=60, clock=lambda: now["t"])

    m1 = FiltersMetadataResponse(
        sources=["remotive"],
        work_modes=["remote"],
        employment_types=["Full-time"],
        countries=[],
        snapshot_dates=[date(2026, 11, 30)],
        skill_categories=["Language"],
    )
    cache.set("k1", m1)
    cached = cache.get("k1")
    assert cached is not None
    cached.sources.append("mutated")
    assert cache.get("k1").sources == ["remotive"]  # deep-copy isolated

    # LRU eviction when max_entries=2
    cache.set("k2", m1)
    assert cache.get("k1") is not None  # k1 promoted to MRU
    cache.set("k3", m1)  # evicts k2
    assert cache.get("k2") is None
    assert cache.get("k1") is not None
    assert cache.get("k3") is not None

    # TTL expiry
    now["t"] += 61.0
    assert cache.get("k1") is None

    # Thread safety across concurrent readers/writers
    concurrent_cache = AnalyticsTTLCache(max_entries=32, ttl_seconds=60)

    def _worker(idx: int) -> None:
        concurrent_cache.set(f"key-{idx % 10}", {"idx": idx})
        concurrent_cache.get(f"key-{idx % 10}")

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(_worker, range(200)))
    assert concurrent_cache.stats()["entries"] <= 10


def test_analytics_service_caches_success_and_never_caches_errors() -> None:
    cache = AnalyticsTTLCache(max_entries=16, ttl_seconds=300)
    repo = AsyncMock(spec=AnalyticsRepository)
    snap = date(2026, 11, 30)

    repo.get_latest_snapshot_date.return_value = snap
    repo.snapshot_exists.return_value = True
    repo.get_overview_counts.return_value = {
        "total_jobs": 20,
        "by_source": [{"label": "remotive", "count": 20}],
        "by_work_mode": [{"label": "remote", "count": 20}],
        "by_employment_type": [{"label": "Full-time", "count": 20}],
        "by_location": [],
        "by_company": [],
        "snapshot_dates_available": 1,
        "latest_etl_run_at": datetime(2026, 11, 30, 8, 0, tzinfo=timezone.utc),
        "source_freshness": [],
    }

    service = AnalyticsService(repo, cache=cache)

    async def _run() -> None:
        # Failure first: must NOT be cached
        repo.get_data_quality_metrics.side_effect = RuntimeError("db error")
        try:
            await service.get_data_quality()
            assert False, "expected RuntimeError"
        except RuntimeError:
            pass
        assert cache.get("data_quality") is None

        # 404 SnapshotNotFoundError must NOT be cached
        repo.snapshot_exists.return_value = False
        try:
            await service.get_overview(snapshot_date=date(2025, 1, 1))
            assert False, "expected SnapshotNotFoundError"
        except SnapshotNotFoundError:
            pass

        # Subsequent success is cached; second call hits cache without extra DB query
        repo.snapshot_exists.return_value = True
        r1 = await service.get_overview()
        r2 = await service.get_overview()
        assert r1.total_jobs == 20
        assert r2.total_jobs == 20
        assert repo.get_overview_counts.await_count == 1

    asyncio.run(_run())
    analytics_cache.clear()


def test_secret_redacting_log_filter_masks_credentials() -> None:
    raw = "Failed connecting to postgresql://neon_user:SecretPw123!@ep-test.neon.tech/neondb?sslmode=require password=abc"
    masked = redact_secrets(raw)
    assert "SecretPw123!" not in masked
    assert "neon_user:***@ep-test.neon.tech/neondb" in masked
    assert "password=***" in masked

    filt = SecretRedactingFilter()
    rec = logging.LogRecord(
        name="app.test",
        level=logging.WARNING,
        pathname=__file__,
        lineno=1,
        msg="DSN %s failed",
        args=("postgres://user:pw999@host/db",),
        exc_info=None,
    )
    assert filt.filter(rec) is True
    assert "pw999" not in rec.getMessage()



def test_pool_timeout_and_operational_error_return_503_not_500(monkeypatch) -> None:
    import psycopg

    analytics_cache.clear()
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock(return_value=None))
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock(return_value=None))
    monkeypatch.setattr(
        db_module.db_manager,
        "_settings",
        Settings(
            _env_file=None,
            database_url="postgresql://alice:secret@ep-demo.neon.tech/neondb?sslmode=require",
        ),
    )

    failing_pool = MagicMock()
    failing_cm = MagicMock()
    failing_cm.__aenter__ = AsyncMock(
        side_effect=psycopg_pool.PoolTimeout("connection pool exhausted")
    )
    failing_cm.__aexit__ = AsyncMock(return_value=False)
    failing_pool.connection = MagicMock(return_value=failing_cm)
    monkeypatch.setattr(db_module.db_manager, "_pool", failing_pool)

    app = create_app()
    with TestClient(app) as client:
        r1 = client.get("/api/analytics/overview")
        assert r1.status_code == 503
        assert r1.json() == {"detail": "Analytics service temporarily unavailable."}

        failing_cm.__aenter__ = AsyncMock(
            side_effect=psycopg.OperationalError("connection closed unexpectedly")
        )
        r2 = client.get("/api/analytics/filters")
        assert r2.status_code == 503
        assert r2.json() == {"detail": "Analytics service temporarily unavailable."}


def test_cache_hit_skips_database_pool_checkout(monkeypatch) -> None:
    from app.models.analytics import DataQualityResponse

    analytics_cache.clear()
    analytics_cache.configure(max_entries=32, ttl_seconds=300)
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock(return_value=None))
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock(return_value=None))

    failing_pool = MagicMock()
    failing_pool.connection = MagicMock(
        side_effect=AssertionError("DB pool should not be touched on cache hit")
    )
    monkeypatch.setattr(db_module.db_manager, "_pool", failing_pool)

    app = create_app()
    with TestClient(app) as client:
        # Populate cache after TestClient enters lifespan (which configures cache)
        cached_payload = DataQualityResponse(
            total_core_jobs=20,
            jobs_with_valid_url=20,
            jobs_missing_location=0,
            jobs_missing_skills=0,
            cross_source_duplicate_candidates=0,
            salary_coverage_count=0,
            snapshot_dates_count=1,
            latest_snapshot_date=date(2026, 11, 30),
            latest_snapshot_jobs=20,
            source_coverage=[],
            summary_notes=[],
        )
        analytics_cache.set("data_quality", cached_payload)

        resp = client.get("/api/analytics/data-quality")
        assert resp.status_code == 200
        assert resp.json()["total_core_jobs"] == 20
        failing_pool.connection.assert_not_called()

    analytics_cache.clear()


def test_cors_origins_strips_trailing_slashes_and_preserves_security(monkeypatch) -> None:
    settings = Settings(
        _env_file=None,
        cors_origins=(
            "https://live-tech-job-market-intelligence.netlify.app/, "
            "http://localhost:5173/ , , / , "
            "https://live-tech-job-market-intelligence.netlify.app"
        ),
    )
    assert settings.cors_origin_list == [
        "https://live-tech-job-market-intelligence.netlify.app",
        "http://localhost:5173",
    ]

    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://live-tech-job-market-intelligence.netlify.app/,http://localhost:5173/",
    )
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        monkeypatch.setattr(db_module.db_manager, "open", AsyncMock(return_value=None))
        monkeypatch.setattr(db_module.db_manager, "close", AsyncMock(return_value=None))
        app = create_app()
        with TestClient(app) as client:
            ok_preflight = client.options(
                "/healthz",
                headers={
                    "Origin": "https://live-tech-job-market-intelligence.netlify.app",
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert (
                ok_preflight.headers.get("access-control-allow-origin")
                == "https://live-tech-job-market-intelligence.netlify.app"
            )

            blocked_preflight = client.options(
                "/healthz",
                headers={
                    "Origin": "https://evil.example.com",
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert blocked_preflight.headers.get("access-control-allow-origin") is None
    finally:
        get_settings.cache_clear()

"""PostgreSQL connection pool management and FastAPI dependencies."""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

_SLOW_ACQUIRE_MS = 500.0
_SLOW_HOLD_MS = 2000.0
_SCHEMA_SQLSTATES = frozenset({"42703", "42P01", "42P10", "42883"})


def classify_database_error(exc: BaseException) -> tuple[str, str | None]:
    """Classify a database/pool exception into a diagnostic kind and optional SQLSTATE."""
    from psycopg import DataError, Error as PsycopgError, InterfaceError, OperationalError, ProgrammingError
    from psycopg_pool import PoolClosed, PoolTimeout

    if isinstance(exc, PoolTimeout):
        return "pool_exhaustion", None
    if isinstance(exc, PoolClosed):
        return "pool_closed", None
    if isinstance(exc, asyncio.TimeoutError):
        return "application_timeout", None
    if isinstance(exc, PsycopgError):
        sqlstate = getattr(exc, "sqlstate", None)
        if sqlstate in _SCHEMA_SQLSTATES:
            return "schema_mismatch", sqlstate
        if isinstance(exc, (OperationalError, InterfaceError)) or (
            isinstance(sqlstate, str) and sqlstate.startswith(("08", "57"))
        ):
            return "connectivity_failure", sqlstate
        if isinstance(exc, (ProgrammingError, DataError)):
            return "sql_execution_failure", sqlstate
        return "database_error", sqlstate
    if isinstance(exc, OSError):
        return "connectivity_failure", None
    return "unexpected_error", None


def is_connectivity_or_pool_error(exc: BaseException) -> bool:
    """Return True when an exception indicates pool/connectivity/timeout unavailability."""
    kind, _ = classify_database_error(exc)
    return kind in {
        "pool_exhaustion",
        "pool_closed",
        "application_timeout",
        "connectivity_failure",
    }


class DatabaseUnavailableError(RuntimeError):
    """Raised when the PostgreSQL connection pool cannot serve a request."""


class DatabaseManager:
    """Manages an async PostgreSQL connection pool using psycopg_pool."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._pool: Any = None
        self._open_lock: asyncio.Lock | None = None
        self._open_lock_loop: asyncio.AbstractEventLoop | None = None

    def _get_open_lock(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._open_lock is None or self._open_lock_loop is not loop:
            self._open_lock = asyncio.Lock()
            self._open_lock_loop = loop
        return self._open_lock

    @property
    def is_configured(self) -> bool:
        return self._settings.database_url is not None

    @property
    def is_open(self) -> bool:
        return self._pool is not None

    async def _configure_connection(self, conn: Any) -> None:
        """Apply conservative per-session query timeout and leave connection IDLE."""
        timeout_ms = int(self._settings.db_statement_timeout_ms)
        autocommit = getattr(conn, "autocommit", False) is True
        try:
            await conn.execute(f"SET statement_timeout = {timeout_ms}")
            if not autocommit:
                await conn.commit()
        except Exception as exc:
            logger.warning("Skipping session statement_timeout setup (%s)", type(exc).__name__)
            if not autocommit:
                try:
                    await conn.rollback()
                except Exception:
                    pass

    async def open(self) -> None:
        """Initialize and open the async connection pool if DATABASE_URL is configured."""
        if not self.is_configured:
            logger.warning("DATABASE_URL is not set; skipping PostgreSQL pool initialization.")
            return

        async with self._get_open_lock():
            if self._pool is not None:
                return

            from psycopg_pool import AsyncConnectionPool

            conninfo = self._settings.get_normalized_database_url()
            pool = AsyncConnectionPool(
                conninfo=conninfo,
                min_size=self._settings.db_pool_min_size,
                max_size=self._settings.db_pool_max_size,
                timeout=self._settings.db_pool_wait_timeout_seconds,
                max_idle=self._settings.db_pool_max_idle_seconds,
                max_lifetime=self._settings.db_pool_max_lifetime_seconds,
                reconnect_timeout=self._settings.db_pool_reconnect_timeout_seconds,
                check=AsyncConnectionPool.check_connection,
                configure=self._configure_connection,
                kwargs={"connect_timeout": self._settings.db_connect_timeout_seconds},
                open=False,
            )
            try:
                await pool.open()
            except Exception as exc:
                logger.warning(
                    "PostgreSQL connection pool initialization failed (%s) for %s; service starting degraded.",
                    type(exc).__name__,
                    self._settings.redacted_database_url,
                )
                try:
                    await pool.close()
                except Exception:
                    pass
                return

            self._pool = pool
            logger.info(
                "PostgreSQL connection pool opened for %s (min=%d, max=%d)",
                self._settings.redacted_database_url,
                self._settings.db_pool_min_size,
                self._settings.db_pool_max_size,
            )

    async def close(self) -> None:
        """Close the connection pool cleanly on application shutdown."""
        async with self._get_open_lock():
            if self._pool is not None:
                try:
                    await self._pool.close()
                finally:
                    self._pool = None
                    logger.info("PostgreSQL connection pool closed.")

    def get_pool_stats(self) -> dict[str, int]:
        """Return safe non-sensitive pool counters when available."""
        if self._pool is None or not hasattr(self._pool, "get_stats"):
            return {}
        try:
            stats = self._pool.get_stats()
        except Exception:
            return {}
        if not isinstance(stats, dict):
            return {}
        out: dict[str, int] = {}
        for key in ("pool_size", "pool_available", "requests_waiting"):
            val = stats.get(key)
            if isinstance(val, int):
                out[key] = val
        return out

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[Any]:
        """Yield a pooled PostgreSQL connection, attempting lazy pool recovery if needed."""
        if self._pool is None:
            if not self.is_configured:
                raise DatabaseUnavailableError("Database connection is not configured.")
            await self.open()
        if self._pool is None:
            raise DatabaseUnavailableError("Database connection pool is not initialized.")

        from psycopg import Error as PsycopgError
        from psycopg_pool import PoolClosed, PoolTimeout

        acquire_start = time.perf_counter()
        hold_start: float | None = None
        try:
            async with self._pool.connection() as conn:
                acquire_ms = round((time.perf_counter() - acquire_start) * 1000.0, 2)
                if acquire_ms >= _SLOW_ACQUIRE_MS:
                    logger.warning(
                        "Slow database connection acquisition",
                        extra={"db_acquire_ms": acquire_ms, **self.get_pool_stats()},
                    )
                hold_start = time.perf_counter()
                yield conn
        except DatabaseUnavailableError:
            raise
        except (PsycopgError, PoolTimeout, PoolClosed, asyncio.TimeoutError, OSError) as exc:
            elapsed_ms = round((time.perf_counter() - acquire_start) * 1000.0, 2)
            failure_kind, sqlstate = classify_database_error(exc)
            extra_fields: dict[str, Any] = {
                "error_type": type(exc).__name__,
                "db_failure_kind": failure_kind,
                "db_acquire_ms": elapsed_ms if hold_start is None else round((hold_start - acquire_start) * 1000.0, 2),
                **self.get_pool_stats(),
            }
            if hold_start is not None:
                extra_fields["db_hold_ms"] = round((time.perf_counter() - hold_start) * 1000.0, 2)
            if sqlstate is not None:
                extra_fields["sqlstate"] = sqlstate
            logger.warning("Database connection error (%s)", type(exc).__name__, extra=extra_fields)
            if is_connectivity_or_pool_error(exc) or failure_kind == "database_error":
                raise DatabaseUnavailableError(
                    "Database connection is temporarily unavailable."
                ) from exc
            raise
        except Exception as exc:
            logger.warning(
                "Unexpected database connection error (%s)",
                type(exc).__name__,
                extra={"error_type": type(exc).__name__, **self.get_pool_stats()},
            )
            raise
        finally:
            if hold_start is not None:
                hold_ms = round((time.perf_counter() - hold_start) * 1000.0, 2)
                if hold_ms >= _SLOW_HOLD_MS:
                    logger.warning(
                        "Long database connection hold",
                        extra={"db_hold_ms": hold_ms, **self.get_pool_stats()},
                    )

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[Any]:
        """Yield a pooled PostgreSQL connection wrapped in a transaction."""
        async with self.connection() as conn:
            async with conn.transaction():
                yield conn

    async def check_connectivity(self) -> dict[str, str]:
        """Execute a lightweight read-only SELECT 1 query to verify connectivity."""
        if not self.is_configured:
            return {"status": "unconfigured", "database": "not_configured"}
        if self._pool is None:
            await self.open()
        if self._pool is None:
            return {"status": "unavailable", "database": "pool_not_initialized"}

        timeout = float(self._settings.db_connect_timeout_seconds)

        async def _probe() -> None:
            async with self._pool.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT 1")
                    await cur.fetchone()

        await asyncio.wait_for(_probe(), timeout=timeout)
        return {"status": "ok", "database": "connected"}


db_manager = DatabaseManager()


async def get_db_connection() -> AsyncIterator[Any]:
    """FastAPI dependency yielding a pooled PostgreSQL connection."""
    async with db_manager.connection() as conn:
        yield conn


async def get_db_transaction() -> AsyncIterator[Any]:
    """FastAPI dependency yielding a pooled PostgreSQL connection inside a transaction."""
    async with db_manager.transaction() as conn:
        yield conn

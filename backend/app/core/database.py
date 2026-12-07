"""PostgreSQL connection pool management and FastAPI dependencies."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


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

        try:
            async with self._pool.connection() as conn:
                yield conn
        except DatabaseUnavailableError:
            raise
        except (PsycopgError, PoolTimeout, PoolClosed, asyncio.TimeoutError, OSError) as exc:
            logger.warning("Database connection error (%s)", type(exc).__name__)
            raise DatabaseUnavailableError(
                "Database connection is temporarily unavailable."
            ) from exc
        except Exception as exc:
            logger.warning("Unexpected database connection error (%s)", type(exc).__name__)
            raise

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

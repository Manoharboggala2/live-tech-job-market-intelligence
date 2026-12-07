"""PostgreSQL connection pool management and FastAPI dependencies."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages an async PostgreSQL connection pool using psycopg_pool."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._pool: Any = None

    @property
    def is_configured(self) -> bool:
        return self._settings.database_url is not None

    @property
    def is_open(self) -> bool:
        return self._pool is not None

    async def open(self) -> None:
        """Initialize and open the async connection pool if DATABASE_URL is configured."""
        if not self.is_configured:
            logger.warning("DATABASE_URL is not set; skipping PostgreSQL pool initialization.")
            return
        if self._pool is not None:
            return

        from psycopg_pool import AsyncConnectionPool

        conninfo = self._settings.get_normalized_database_url()
        self._pool = AsyncConnectionPool(
            conninfo=conninfo,
            min_size=self._settings.db_pool_min_size,
            max_size=self._settings.db_pool_max_size,
            kwargs={"connect_timeout": self._settings.db_connect_timeout_seconds},
            open=False,
        )
        await self._pool.open()
        logger.info("PostgreSQL connection pool opened for %s", self._settings.redacted_database_url)

    async def close(self) -> None:
        """Close the connection pool cleanly on application shutdown."""
        if self._pool is not None:
            await self._pool.close()
            self._pool = None
            logger.info("PostgreSQL connection pool closed.")

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[Any]:
        """Yield a pooled PostgreSQL connection."""
        if self._pool is None:
            raise RuntimeError("Database connection pool is not initialized.")
        async with self._pool.connection() as conn:
            yield conn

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
            return {"status": "unavailable", "database": "pool_not_initialized"}

        async with self.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT 1")
                await cur.fetchone()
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

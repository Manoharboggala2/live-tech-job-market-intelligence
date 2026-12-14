"""Base repository providing parameterized raw-SQL helpers over psycopg connections."""

from __future__ import annotations

import logging
import time
from typing import Any, Sequence

from psycopg import Error as PsycopgError
from psycopg.rows import dict_row

from app.core.database import classify_database_error

logger = logging.getLogger(__name__)
_SLOW_QUERY_MS = 1000.0


class BaseRepository:
    """Thin data-access base class using direct parameterized SQL (no ORM)."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    async def _execute_timed(
        self, cur: Any, query: str, params: Sequence[Any] | dict[str, Any] | None = None
    ) -> None:
        start = time.perf_counter()
        try:
            await cur.execute(query, params)
        except PsycopgError as exc:
            query_ms = round((time.perf_counter() - start) * 1000.0, 2)
            failure_kind, sqlstate = classify_database_error(exc)
            extra: dict[str, Any] = {
                "error_type": type(exc).__name__,
                "db_failure_kind": failure_kind,
                "db_query_ms": query_ms,
            }
            if sqlstate is not None:
                extra["sqlstate"] = sqlstate
            logger.warning("Database query failed", extra=extra)
            raise
        query_ms = round((time.perf_counter() - start) * 1000.0, 2)
        if query_ms >= _SLOW_QUERY_MS:
            logger.warning("Slow database query", extra={"db_query_ms": query_ms})

    async def fetch_val(self, query: str, params: Sequence[Any] | dict[str, Any] | None = None) -> Any:
        """Execute a query and return the first column of the first row, or None."""
        async with self._conn.cursor() as cur:
            await self._execute_timed(cur, query, params)
            row = await cur.fetchone()
            return row[0] if row is not None else None

    async def fetch_one(
        self, query: str, params: Sequence[Any] | dict[str, Any] | None = None
    ) -> dict[str, Any] | None:
        """Execute a query and return a single row as a dict, or None."""
        async with self._conn.cursor(row_factory=dict_row) as cur:
            await self._execute_timed(cur, query, params)
            return await cur.fetchone()

    async def fetch_all(
        self, query: str, params: Sequence[Any] | dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Execute a query and return all rows as a list of dicts."""
        async with self._conn.cursor(row_factory=dict_row) as cur:
            await self._execute_timed(cur, query, params)
            return list(await cur.fetchall())

    async def execute(self, query: str, params: Sequence[Any] | dict[str, Any] | None = None) -> int:
        """Execute a statement and return affected row count."""
        async with self._conn.cursor() as cur:
            await self._execute_timed(cur, query, params)
            return cur.rowcount

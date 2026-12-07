"""Base repository providing parameterized raw-SQL helpers over psycopg connections."""

from __future__ import annotations

from typing import Any, Sequence

from psycopg.rows import dict_row


class BaseRepository:
    """Thin data-access base class using direct parameterized SQL (no ORM)."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    async def fetch_val(self, query: str, params: Sequence[Any] | dict[str, Any] | None = None) -> Any:
        """Execute a query and return the first column of the first row, or None."""
        async with self._conn.cursor() as cur:
            await cur.execute(query, params)
            row = await cur.fetchone()
            return row[0] if row is not None else None

    async def fetch_one(
        self, query: str, params: Sequence[Any] | dict[str, Any] | None = None
    ) -> dict[str, Any] | None:
        """Execute a query and return a single row as a dict, or None."""
        async with self._conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(query, params)
            return await cur.fetchone()

    async def fetch_all(
        self, query: str, params: Sequence[Any] | dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Execute a query and return all rows as a list of dicts."""
        async with self._conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(query, params)
            return list(await cur.fetchall())

    async def execute(self, query: str, params: Sequence[Any] | dict[str, Any] | None = None) -> int:
        """Execute a statement and return affected row count."""
        async with self._conn.cursor() as cur:
            await cur.execute(query, params)
            return cur.rowcount

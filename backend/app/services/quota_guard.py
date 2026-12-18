"""Atomic global quota guard and circuit breaker for metered third-party execution providers."""

from __future__ import annotations

import asyncio
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class QuotaExceededOrUnavailableError(RuntimeError):
    """Raised when global provider quota is reached, circuit is open, or usage state fails closed."""


class GlobalQuotaGuard:
    """Concurrency-safe local usage ceiling and circuit breaker (never replaces authoritative provider billing)."""

    def __init__(
        self,
        *,
        enabled: bool = True,
        daily_limit: int = 100,
        monthly_limit: int = 1000,
        usage_db_path: str | Path | None = None,
    ) -> None:
        self._enabled = enabled
        self._daily_limit = max(0, int(daily_limit))
        self._monthly_limit = max(0, int(monthly_limit))
        self._db_path = Path(usage_db_path) if usage_db_path else None
        self._lock: asyncio.Lock | None = None
        self._lock_loop: asyncio.AbstractEventLoop | None = None
        self._mem_daily: dict[str, int] = {}
        self._mem_monthly: dict[str, int] = {}
        self._circuit_open_until: float = 0.0

        if self._db_path is not None:
            self._init_db()

    def _get_lock(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._lock is None or self._lock_loop is not loop:
            self._lock = asyncio.Lock()
            self._lock_loop = loop
        return self._lock

    def _connect(self) -> sqlite3.Connection:
        assert self._db_path is not None
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(str(self._db_path), timeout=5.0, isolation_level=None)

    def _init_db(self) -> None:
        try:
            with self._connect() as conn:
                conn.execute("PRAGMA journal_mode=WAL;")
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS provider_usage_counters (
                        period_key TEXT PRIMARY KEY,
                        used_count INTEGER NOT NULL DEFAULT 0
                    )
                    """
                )
        except sqlite3.Error as exc:
            raise QuotaExceededOrUnavailableError(
                "Unable to initialize SandboxAPI usage state; failing closed."
            ) from exc

    @staticmethod
    def _period_keys() -> tuple[str, str]:
        now = datetime.now(timezone.utc)
        return f"day:{now.strftime('%Y-%m-%d')}", f"month:{now.strftime('%Y-%m')}"

    @property
    def is_enabled(self) -> bool:
        return self._enabled and self._daily_limit > 0 and self._monthly_limit > 0

    async def reserve_one(self) -> tuple[str, str]:
        """Atomically reserve 1 local execution slot or fail closed."""
        if not self._enabled:
            raise QuotaExceededOrUnavailableError(
                "SandboxAPI execution is administratively disabled."
            )
        if self._daily_limit <= 0 or self._monthly_limit <= 0:
            raise QuotaExceededOrUnavailableError(
                "SandboxAPI local usage ceiling is set to zero; execution disabled."
            )

        async with self._get_lock():
            if time.monotonic() < self._circuit_open_until:
                raise QuotaExceededOrUnavailableError(
                    "SandboxAPI circuit breaker is open after upstream rate limit. Retry later."
                )

            day_key, month_key = self._period_keys()
            if self._db_path is None:
                d_used = self._mem_daily.get(day_key, 0)
                m_used = self._mem_monthly.get(month_key, 0)
                if d_used >= self._daily_limit or m_used >= self._monthly_limit:
                    raise QuotaExceededOrUnavailableError(
                        "SandboxAPI local safety quota ceiling reached. Execution paused."
                    )
                self._mem_daily[day_key] = d_used + 1
                self._mem_monthly[month_key] = m_used + 1
                return day_key, month_key

            try:
                with self._connect() as conn:
                    conn.execute("BEGIN IMMEDIATE;")
                    conn.execute(
                        "INSERT OR IGNORE INTO provider_usage_counters (period_key, used_count) VALUES (?, 0)",
                        (day_key,),
                    )
                    conn.execute(
                        "INSERT OR IGNORE INTO provider_usage_counters (period_key, used_count) VALUES (?, 0)",
                        (month_key,),
                    )
                    d_row = conn.execute(
                        "SELECT used_count FROM provider_usage_counters WHERE period_key = ?",
                        (day_key,),
                    ).fetchone()
                    m_row = conn.execute(
                        "SELECT used_count FROM provider_usage_counters WHERE period_key = ?",
                        (month_key,),
                    ).fetchone()
                    d_used = int(d_row[0]) if d_row else 0
                    m_used = int(m_row[0]) if m_row else 0
                    if d_used >= self._daily_limit or m_used >= self._monthly_limit:
                        conn.execute("ROLLBACK;")
                        raise QuotaExceededOrUnavailableError(
                            "SandboxAPI local safety quota ceiling reached. Execution paused."
                        )
                    conn.execute(
                        "UPDATE provider_usage_counters SET used_count = used_count + 1 WHERE period_key IN (?, ?)",
                        (day_key, month_key),
                    )
                    conn.execute("COMMIT;")
                    return day_key, month_key
            except QuotaExceededOrUnavailableError:
                raise
            except sqlite3.Error as exc:
                raise QuotaExceededOrUnavailableError(
                    "SandboxAPI usage state unavailable; failing closed to protect allowance."
                ) from exc

    async def release_one(self, day_key: str, month_key: str) -> None:
        """Release a reserved slot when an upstream network error prevented reaching the provider."""
        async with self._get_lock():
            if self._db_path is None:
                if self._mem_daily.get(day_key, 0) > 0:
                    self._mem_daily[day_key] -= 1
                if self._mem_monthly.get(month_key, 0) > 0:
                    self._mem_monthly[month_key] -= 1
                return
            try:
                with self._connect() as conn:
                    conn.execute("BEGIN IMMEDIATE;")
                    conn.execute(
                        "UPDATE provider_usage_counters SET used_count = MAX(used_count - 1, 0) WHERE period_key IN (?, ?)",
                        (day_key, month_key),
                    )
                    conn.execute("COMMIT;")
            except sqlite3.Error:
                pass

    async def trip_circuit_breaker(self, cooldown_seconds: float = 300.0) -> None:
        async with self._get_lock():
            self._circuit_open_until = max(
                self._circuit_open_until, time.monotonic() + cooldown_seconds
            )

    def get_status(self) -> dict[str, Any]:
        day_key, month_key = self._period_keys()
        if self._db_path is None:
            d_used = self._mem_daily.get(day_key, 0)
            m_used = self._mem_monthly.get(month_key, 0)
        else:
            try:
                with self._connect() as conn:
                    d_row = conn.execute(
                        "SELECT used_count FROM provider_usage_counters WHERE period_key = ?",
                        (day_key,),
                    ).fetchone()
                    m_row = conn.execute(
                        "SELECT used_count FROM provider_usage_counters WHERE period_key = ?",
                        (month_key,),
                    ).fetchone()
                    d_used = int(d_row[0]) if d_row else 0
                    m_used = int(m_row[0]) if m_row else 0
            except sqlite3.Error:
                d_used = -1
                m_used = -1
        return {
            "enabled": self._enabled,
            "locally_tracked_daily_used": d_used,
            "daily_limit": self._daily_limit,
            "locally_tracked_monthly_used": m_used,
            "monthly_limit": self._monthly_limit,
            "circuit_open": time.monotonic() < self._circuit_open_until,
            "note": "Local tracking only; does not reflect SandboxAPI authoritative dashboard quota.",
        }

"""Atomic global quota guard and circuit breaker for metered third-party execution providers."""

from __future__ import annotations

import asyncio
import sqlite3
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol


class QuotaExceededOrUnavailableError(RuntimeError):
    """Raised when global provider quota is reached, circuit is open, or usage state fails closed."""


@dataclass(frozen=True, slots=True)
class QuotaReservation:
    reservation_id: str
    day_key: str
    month_key: str
    already_reserved: bool = False


class QuotaGuardProtocol(Protocol):
    @property
    def is_enabled(self) -> bool: ...

    async def reserve_one(self, reservation_id: str | None = None) -> QuotaReservation: ...

    async def mark_consumed(
        self,
        reservation_id: str,
        *,
        provider_job_id: str | None = None,
        http_status: int | None = None,
    ) -> None: ...

    async def mark_uncertain(
        self,
        reservation_id: str,
        *,
        http_status: int | None = None,
        error_detail: str | None = None,
    ) -> None: ...

    async def release_one(
        self,
        reservation_id: str,
        *,
        http_status: int | None = None,
        error_detail: str | None = None,
    ) -> bool: ...

    async def trip_circuit_breaker(
        self, cooldown_seconds: float = 300.0, reason: str = "HTTP 429"
    ) -> None: ...


def _utc_period_keys() -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    return f"day:{now.strftime('%Y-%m-%d')}", f"month:{now.strftime('%Y-%m')}"


class GlobalQuotaGuard:
    """In-memory or SQLite WAL quota guard for local development and offline tests ONLY."""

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
        self._reservations: dict[str, dict[str, Any]] = {}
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

    @property
    def is_enabled(self) -> bool:
        return self._enabled and self._daily_limit > 0 and self._monthly_limit > 0

    async def reserve_one(self, reservation_id: str | None = None) -> QuotaReservation:
        if not self._enabled:
            raise QuotaExceededOrUnavailableError(
                "SandboxAPI execution is administratively disabled."
            )
        if self._daily_limit <= 0 or self._monthly_limit <= 0:
            raise QuotaExceededOrUnavailableError(
                "SandboxAPI local usage ceiling is set to zero; execution disabled."
            )

        res_id = reservation_id or str(uuid.uuid4())
        async with self._get_lock():
            existing = self._reservations.get(res_id)
            if existing is not None:
                st = existing["status"]
                if st in {"reserved", "consumed"}:
                    return QuotaReservation(
                        reservation_id=res_id,
                        day_key=existing["day_key"],
                        month_key=existing["month_key"],
                        already_reserved=True,
                    )
                raise QuotaExceededOrUnavailableError(
                    f"Reservation '{res_id}' is in '{st}' state and cannot be reused."
                )

            if time.monotonic() < self._circuit_open_until:
                raise QuotaExceededOrUnavailableError(
                    "SandboxAPI circuit breaker is open after upstream rate limit. Retry later."
                )

            day_key, month_key = _utc_period_keys()
            if self._db_path is None:
                d_used = self._mem_daily.get(day_key, 0)
                m_used = self._mem_monthly.get(month_key, 0)
                if d_used >= self._daily_limit or m_used >= self._monthly_limit:
                    raise QuotaExceededOrUnavailableError(
                        "SandboxAPI local safety quota ceiling reached. Execution paused."
                    )
                self._mem_daily[day_key] = d_used + 1
                self._mem_monthly[month_key] = m_used + 1
                self._reservations[res_id] = {
                    "day_key": day_key,
                    "month_key": month_key,
                    "status": "reserved",
                }
                return QuotaReservation(reservation_id=res_id, day_key=day_key, month_key=month_key)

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
                    self._reservations[res_id] = {
                        "day_key": day_key,
                        "month_key": month_key,
                        "status": "reserved",
                    }
                    return QuotaReservation(
                        reservation_id=res_id, day_key=day_key, month_key=month_key
                    )
            except QuotaExceededOrUnavailableError:
                raise
            except sqlite3.Error as exc:
                raise QuotaExceededOrUnavailableError(
                    "SandboxAPI usage state unavailable; failing closed to protect allowance."
                ) from exc

    async def mark_consumed(
        self,
        reservation_id: str,
        *,
        provider_job_id: str | None = None,
        http_status: int | None = None,
    ) -> None:
        async with self._get_lock():
            rec = self._reservations.get(reservation_id)
            if rec is not None and rec["status"] == "reserved":
                rec["status"] = "consumed"

    async def mark_uncertain(
        self,
        reservation_id: str,
        *,
        http_status: int | None = None,
        error_detail: str | None = None,
    ) -> None:
        async with self._get_lock():
            rec = self._reservations.get(reservation_id)
            if rec is not None and rec["status"] == "reserved":
                rec["status"] = "uncertain"

    async def release_one(
        self,
        reservation_id: str,
        *,
        http_status: int | None = None,
        error_detail: str | None = None,
    ) -> bool:
        async with self._get_lock():
            rec = self._reservations.get(reservation_id)
            if rec is None or rec["status"] != "reserved":
                return False
            rec["status"] = "released"
            day_key = rec["day_key"]
            month_key = rec["month_key"]
            if self._db_path is None:
                if self._mem_daily.get(day_key, 0) > 0:
                    self._mem_daily[day_key] -= 1
                if self._mem_monthly.get(month_key, 0) > 0:
                    self._mem_monthly[month_key] -= 1
                return True
            try:
                with self._connect() as conn:
                    conn.execute("BEGIN IMMEDIATE;")
                    conn.execute(
                        "UPDATE provider_usage_counters SET used_count = MAX(used_count - 1, 0) WHERE period_key IN (?, ?)",
                        (day_key, month_key),
                    )
                    conn.execute("COMMIT;")
                return True
            except sqlite3.Error:
                return False

    async def trip_circuit_breaker(
        self, cooldown_seconds: float = 300.0, reason: str = "HTTP 429"
    ) -> None:
        async with self._get_lock():
            self._circuit_open_until = max(
                self._circuit_open_until, time.monotonic() + cooldown_seconds
            )

    def get_status(self) -> dict[str, Any]:
        day_key, month_key = _utc_period_keys()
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


class PostgresGlobalQuotaGuard:
    """Durable, multi-instance Neon PostgreSQL quota ledger and shared circuit breaker."""

    def __init__(
        self,
        *,
        db: Any,
        provider_name: str = "sandboxapi",
        enabled: bool = True,
        daily_limit: int = 100,
        monthly_limit: int = 1000,
    ) -> None:
        self._db = db
        self._provider = provider_name
        self._enabled = enabled
        self._daily_limit = max(0, int(daily_limit))
        self._monthly_limit = max(0, int(monthly_limit))

    @property
    def is_enabled(self) -> bool:
        return (
            self._enabled
            and self._daily_limit > 0
            and self._monthly_limit > 0
            and bool(getattr(self._db, "is_configured", False))
        )

    async def reserve_one(self, reservation_id: str | None = None) -> QuotaReservation:
        if not self._enabled:
            raise QuotaExceededOrUnavailableError(
                "SandboxAPI execution is administratively disabled."
            )
        if self._daily_limit <= 0 or self._monthly_limit <= 0:
            raise QuotaExceededOrUnavailableError(
                "SandboxAPI quota ceiling is set to zero; execution disabled."
            )
        if not getattr(self._db, "is_configured", False):
            raise QuotaExceededOrUnavailableError(
                "PostgreSQL quota database is not configured; failing closed."
            )

        res_id = reservation_id or str(uuid.uuid4())
        day_key, month_key = _utc_period_keys()

        try:
            async with self._db.connection() as conn:
                async with conn.transaction():
                    async with conn.cursor() as cur:
                        await cur.execute(
                            """
                            INSERT INTO public.sandbox_provider_reservations (
                                reservation_id, provider_name, day_key, month_key, status
                            )
                            VALUES (%s, %s, %s, %s, 'reserved')
                            ON CONFLICT (reservation_id) DO NOTHING
                            RETURNING reservation_id
                            """,
                            (res_id, self._provider, day_key, month_key),
                        )
                        inserted = await cur.fetchone()
                        if inserted is None:
                            await cur.execute(
                                """
                                SELECT day_key, month_key, status
                                FROM public.sandbox_provider_reservations
                                WHERE reservation_id = %s
                                FOR UPDATE
                                """,
                                (res_id,),
                            )
                            existing = await cur.fetchone()
                            if existing is None:
                                raise QuotaExceededOrUnavailableError(
                                    "Quota reservation conflict; failing closed."
                                )
                            ex_day, ex_month, ex_status = str(existing[0]), str(existing[1]), str(existing[2])
                            if ex_status in {"reserved", "consumed"}:
                                return QuotaReservation(
                                    reservation_id=res_id,
                                    day_key=ex_day,
                                    month_key=ex_month,
                                    already_reserved=True,
                                )
                            raise QuotaExceededOrUnavailableError(
                                f"Reservation '{res_id}' is in '{ex_status}' state; cannot dispatch."
                            )

                        # Shared circuit-breaker check
                        await cur.execute(
                            """
                            INSERT INTO public.sandbox_provider_circuit_state (provider_name)
                            VALUES (%s)
                            ON CONFLICT (provider_name) DO NOTHING
                            """,
                            (self._provider,),
                        )
                        await cur.execute(
                            """
                            SELECT (circuit_open_until IS NOT NULL AND circuit_open_until > CURRENT_TIMESTAMP) AS is_open
                            FROM public.sandbox_provider_circuit_state
                            WHERE provider_name = %s
                            FOR UPDATE
                            """,
                            (self._provider,),
                        )
                        cb_row = await cur.fetchone()
                        if cb_row and bool(cb_row[0]):
                            raise QuotaExceededOrUnavailableError(
                                "SandboxAPI circuit breaker is open across cluster. Retry after cooldown."
                            )

                        # Atomic daily + monthly counter reservation (deterministic lock order)
                        await cur.execute(
                            """
                            INSERT INTO public.sandbox_provider_quota_counters (
                                provider_name, period_type, period_key, used_count
                            )
                            VALUES (%s, 'daily', %s, 0), (%s, 'monthly', %s, 0)
                            ON CONFLICT (provider_name, period_key) DO NOTHING
                            """,
                            (self._provider, day_key, self._provider, month_key),
                        )
                        await cur.execute(
                            """
                            SELECT period_key, used_count
                            FROM public.sandbox_provider_quota_counters
                            WHERE provider_name = %s AND period_key IN (%s, %s)
                            ORDER BY period_key ASC
                            FOR UPDATE
                            """,
                            (self._provider, day_key, month_key),
                        )
                        rows = await cur.fetchall()
                        counts = {str(r[0]): int(r[1]) for r in rows}
                        if counts.get(day_key, 0) >= self._daily_limit:
                            raise QuotaExceededOrUnavailableError(
                                "SandboxAPI global daily quota ceiling reached. Execution paused."
                            )
                        if counts.get(month_key, 0) >= self._monthly_limit:
                            raise QuotaExceededOrUnavailableError(
                                "SandboxAPI global monthly quota ceiling reached. Execution paused."
                            )

                        await cur.execute(
                            """
                            UPDATE public.sandbox_provider_quota_counters
                            SET used_count = used_count + 1,
                                updated_at = CURRENT_TIMESTAMP
                            WHERE provider_name = %s AND period_key IN (%s, %s)
                            """,
                            (self._provider, day_key, month_key),
                        )
                        return QuotaReservation(
                            reservation_id=res_id, day_key=day_key, month_key=month_key
                        )
        except QuotaExceededOrUnavailableError:
            raise
        except Exception as exc:
            raise QuotaExceededOrUnavailableError(
                "PostgreSQL quota ledger unavailable; failing closed to protect allowance."
            ) from exc

    async def mark_consumed(
        self,
        reservation_id: str,
        *,
        provider_job_id: str | None = None,
        http_status: int | None = None,
    ) -> None:
        try:
            async with self._db.connection() as conn:
                async with conn.transaction():
                    async with conn.cursor() as cur:
                        await cur.execute(
                            """
                            UPDATE public.sandbox_provider_reservations
                            SET status = 'consumed',
                                provider_job_id = COALESCE(%s, provider_job_id),
                                http_status = COALESCE(%s, http_status),
                                updated_at = CURRENT_TIMESTAMP
                            WHERE reservation_id = %s AND status = 'reserved'
                            """,
                            (provider_job_id, http_status, reservation_id),
                        )
        except Exception:
            pass

    async def mark_uncertain(
        self,
        reservation_id: str,
        *,
        http_status: int | None = None,
        error_detail: str | None = None,
    ) -> None:
        try:
            async with self._db.connection() as conn:
                async with conn.transaction():
                    async with conn.cursor() as cur:
                        await cur.execute(
                            """
                            UPDATE public.sandbox_provider_reservations
                            SET status = 'uncertain',
                                http_status = COALESCE(%s, http_status),
                                error_detail = COALESCE(%s, error_detail),
                                updated_at = CURRENT_TIMESTAMP
                            WHERE reservation_id = %s AND status = 'reserved'
                            """,
                            (http_status, error_detail, reservation_id),
                        )
        except Exception:
            pass

    async def release_one(
        self,
        reservation_id: str,
        *,
        http_status: int | None = None,
        error_detail: str | None = None,
    ) -> bool:
        try:
            async with self._db.connection() as conn:
                async with conn.transaction():
                    async with conn.cursor() as cur:
                        await cur.execute(
                            """
                            UPDATE public.sandbox_provider_reservations
                            SET status = 'released',
                                http_status = COALESCE(%s, http_status),
                                error_detail = COALESCE(%s, error_detail),
                                updated_at = CURRENT_TIMESTAMP
                            WHERE reservation_id = %s AND status = 'reserved'
                            RETURNING day_key, month_key
                            """,
                            (http_status, error_detail, reservation_id),
                        )
                        row = await cur.fetchone()
                        if row is None:
                            return False
                        day_key, month_key = str(row[0]), str(row[1])
                        await cur.execute(
                            """
                            UPDATE public.sandbox_provider_quota_counters
                            SET used_count = GREATEST(used_count - 1, 0),
                                updated_at = CURRENT_TIMESTAMP
                            WHERE provider_name = %s AND period_key IN (%s, %s)
                            """,
                            (self._provider, day_key, month_key),
                        )
                        return True
        except Exception:
            return False

    async def reconcile_uncertain(
        self,
        reservation_id: str,
        *,
        consumed: bool,
        error_detail: str | None = None,
    ) -> bool:
        """Reconcile an 'uncertain' reservation once its true upstream outcome is known."""
        async with self._db.connection() as conn:
            async with conn.transaction():
                async with conn.cursor() as cur:
                    new_status = "consumed" if consumed else "released"
                    await cur.execute(
                        """
                        UPDATE public.sandbox_provider_reservations
                        SET status = %s,
                            error_detail = COALESCE(%s, error_detail),
                            updated_at = CURRENT_TIMESTAMP
                        WHERE reservation_id = %s AND status = 'uncertain'
                        RETURNING day_key, month_key
                        """,
                        (new_status, error_detail, reservation_id),
                    )
                    row = await cur.fetchone()
                    if row is None:
                        return False
                    if not consumed:
                        day_key, month_key = str(row[0]), str(row[1])
                        await cur.execute(
                            """
                            UPDATE public.sandbox_provider_quota_counters
                            SET used_count = GREATEST(used_count - 1, 0),
                                updated_at = CURRENT_TIMESTAMP
                            WHERE provider_name = %s AND period_key IN (%s, %s)
                            """,
                            (self._provider, day_key, month_key),
                        )
                    return True

    async def trip_circuit_breaker(
        self, cooldown_seconds: float = 300.0, reason: str = "HTTP 429"
    ) -> None:
        try:
            async with self._db.connection() as conn:
                async with conn.transaction():
                    async with conn.cursor() as cur:
                        await cur.execute(
                            """
                            INSERT INTO public.sandbox_provider_circuit_state (
                                provider_name, circuit_open_until, last_tripped_reason, updated_at
                            )
                            VALUES (
                                %s,
                                CURRENT_TIMESTAMP + make_interval(secs => %s),
                                %s,
                                CURRENT_TIMESTAMP
                            )
                            ON CONFLICT (provider_name) DO UPDATE
                            SET circuit_open_until = GREATEST(
                                    COALESCE(public.sandbox_provider_circuit_state.circuit_open_until, CURRENT_TIMESTAMP),
                                    CURRENT_TIMESTAMP + make_interval(secs => %s)
                                ),
                                last_tripped_reason = EXCLUDED.last_tripped_reason,
                                updated_at = CURRENT_TIMESTAMP
                            """,
                            (self._provider, float(cooldown_seconds), reason, float(cooldown_seconds)),
                        )
        except Exception:
            pass

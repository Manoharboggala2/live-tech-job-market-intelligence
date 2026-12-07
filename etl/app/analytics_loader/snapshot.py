"""Idempotent daily analytics snapshot runner for Phase 17.5B / audited in Phase 18.4."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, datetime, timezone
import os
import re
from typing import Any
from urllib.parse import urlparse

from app.analytics_loader.loader import AnalyticsLoader
from app.analytics_loader.models import AnalyticsLoadReport
from app.analytics_loader.repository import AnalyticsRepository, PsycopgAnalyticsRepository
from app.core.logging import get_etl_logger

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ALLOWED_ENVS = {"development", "staging", "production"}


@dataclass(frozen=True)
class DailySnapshotConfig:
    """Configuration for daily UTC analytics snapshot execution."""

    batch_size: int = 250
    ensure_date_in_dim_date: bool = True
    dry_run: bool = True


def validate_database_url(db_url: str | None) -> str:
    """Validate PostgreSQL DSN without logging or exposing credentials."""
    if not db_url or not db_url.strip():
        raise RuntimeError("DATABASE_URL environment variable is required")
    cleaned = db_url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise ValueError("DATABASE_URL must use postgres:// or postgresql:// scheme")
    if not parsed.hostname:
        raise ValueError("DATABASE_URL must include a hostname")
    is_local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    if not is_local and "sslmode=" not in (parsed.query or "").lower():
        sep = "&" if parsed.query else "?"
        cleaned = f"{cleaned}{sep}sslmode=require"
    return cleaned


class DailySnapshotRunner:
    """Generates idempotent daily analytics snapshots without overwriting historical dates."""

    def __init__(self, repository: AnalyticsRepository, conn: Any | None = None) -> None:
        self._repo = repository
        self._conn = conn
        self._logger = get_etl_logger("etl.daily_snapshot")

    @staticmethod
    def resolve_snapshot_date(snapshot_date: date | str | None = None) -> date:
        """Resolve explicit date or ISO string (YYYY-MM-DD), defaulting to current UTC date."""
        if snapshot_date is None:
            return datetime.now(timezone.utc).date()
        if isinstance(snapshot_date, date):
            return snapshot_date
        cleaned = snapshot_date.strip()
        if not cleaned:
            return datetime.now(timezone.utc).date()
        if not _DATE_RE.match(cleaned):
            raise ValueError("snapshot_date must match YYYY-MM-DD")
        return date.fromisoformat(cleaned)

    def run(
        self,
        snapshot_date: date | str | None = None,
        *,
        config: DailySnapshotConfig | None = None,
        limit: int | None = None,
    ) -> AnalyticsLoadReport:
        cfg = config or DailySnapshotConfig()
        target_date = self.resolve_snapshot_date(snapshot_date)

        def _run_loader() -> AnalyticsLoadReport:
            if cfg.ensure_date_in_dim_date and not cfg.dry_run:
                self._repo.ensure_date(target_date)
            return AnalyticsLoader(self._repo, conn=None).run(
                snapshot_date=target_date,
                dry_run=cfg.dry_run,
                limit=limit,
                batch_size=cfg.batch_size,
            )

        if not cfg.dry_run and self._conn is not None:
            with self._conn.transaction():
                report = _run_loader()
        else:
            report = _run_loader()

        self._logger.info(
            "DailySnapshotRunner finished (date=%s, dry_run=%s): ins=%d, upd=%d, bridges=%d",
            target_date.isoformat(),
            cfg.dry_run,
            report.facts_inserted,
            report.facts_updated,
            report.bridges_planned,
        )
        return report


def parse_cli_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run idempotent daily analytics snapshot.")
    parser.add_argument(
        "--date",
        dest="snapshot_date",
        default=None,
        help="Target UTC snapshot date (YYYY-MM-DD). Defaults to today UTC.",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Request live writes against DATABASE_URL (requires --confirm-live).",
    )
    parser.add_argument(
        "--confirm-live",
        action="store_true",
        help="Explicit second confirmation flag required for live writes.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=250,
        help="Batch size for fact upserts (default: 250).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logger = get_etl_logger("etl.daily_snapshot.cli")
    args = parse_cli_args(argv)
    if args.live and not args.confirm_live:
        logger.error("Refusing live snapshot write without --confirm-live")
        return 2

    app_env = os.environ.get("APP_ENV", "development").strip().lower()
    if app_env not in _ALLOWED_ENVS:
        logger.error("Unsupported APP_ENV value; aborting")
        return 2

    try:
        db_url = validate_database_url(os.environ.get("DATABASE_URL"))
        DailySnapshotRunner.resolve_snapshot_date(args.snapshot_date)
    except Exception as exc:
        logger.error("Snapshot pre-check failed: %s", type(exc).__name__)
        return 2

    import psycopg

    dry_run = not (args.live and args.confirm_live)
    try:
        with psycopg.connect(db_url, connect_timeout=15) as conn:
            repo = PsycopgAnalyticsRepository(conn)
            runner = DailySnapshotRunner(repo, conn=conn)
            report = runner.run(
                snapshot_date=args.snapshot_date,
                config=DailySnapshotConfig(
                    batch_size=args.batch_size,
                    ensure_date_in_dim_date=True,
                    dry_run=dry_run,
                ),
            )
            if report.errors:
                logger.error("Snapshot reported %d error(s)", len(report.errors))
                return 1
    except Exception as exc:
        logger.error("Snapshot execution failed (%s)", type(exc).__name__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

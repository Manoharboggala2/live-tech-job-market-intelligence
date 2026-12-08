"""Idempotent daily analytics snapshot runner for Phase 17.5B / audited in Phase 18.4."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlparse
import uuid
from zoneinfo import ZoneInfo

from app.analytics_loader.loader import AnalyticsLoader
from app.analytics_loader.models import AnalyticsLoadReport
from app.analytics_loader.repository import AnalyticsRepository, PsycopgAnalyticsRepository
from app.core.logging import get_etl_logger, redact_secrets

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ALLOWED_ENVS = {"development", "staging", "production"}
_DAILY_SNAPSHOT_ADVISORY_LOCK_KEY = 28_002_026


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
    def resolve_snapshot_date(
        snapshot_date: date | str | None = None,
        *,
        timezone_name: str = "UTC",
    ) -> date:
        """Resolve explicit date or ISO string (YYYY-MM-DD), defaulting to today in target timezone."""
        tz = ZoneInfo(timezone_name)
        if snapshot_date is None:
            return datetime.now(tz).date()
        if isinstance(snapshot_date, date):
            return snapshot_date
        cleaned = snapshot_date.strip()
        if not cleaned:
            return datetime.now(tz).date()
        if not _DATE_RE.match(cleaned):
            raise ValueError("snapshot_date must match YYYY-MM-DD")
        return date.fromisoformat(cleaned)

    def run(
        self,
        snapshot_date: date | str | None = None,
        *,
        config: DailySnapshotConfig | None = None,
        limit: int | None = None,
        timezone_name: str = "UTC",
    ) -> AnalyticsLoadReport:
        cfg = config or DailySnapshotConfig()
        target_date = self.resolve_snapshot_date(snapshot_date, timezone_name=timezone_name)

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


def build_snapshot_report(
    report: AnalyticsLoadReport | None,
    *,
    run_id: str,
    target_date: date,
    timezone_name: str,
    dry_run: bool,
    started_at: datetime,
    finished_at: datetime,
    error_message: str | None = None,
) -> dict[str, Any]:
    """Build a credential-redacted JSON execution report for a snapshot run."""
    duration_seconds = round((finished_at - started_at).total_seconds(), 3)
    raw_errors = list(report.errors) if report is not None else []
    if error_message:
        raw_errors.append(error_message)
    redacted_errors = [redact_secrets(str(e)) for e in raw_errors]
    status = "success" if not redacted_errors and report is not None else "failed"
    return {
        "run_id": run_id,
        "pipeline_name": "daily_analytics_snapshot",
        "snapshot_date": target_date.isoformat(),
        "timezone": timezone_name,
        "dry_run": dry_run,
        "status": status,
        "execution_timestamp": started_at.isoformat(),
        "completed_at": finished_at.isoformat(),
        "duration_seconds": duration_seconds,
        "core_jobs_scanned": report.core_jobs_scanned if report is not None else 0,
        "eligible_jobs": report.eligible_jobs if report is not None else 0,
        "invalid_jobs_count": len(report.invalid_jobs) if report is not None else 0,
        "facts_inserted": report.facts_inserted if report is not None else 0,
        "facts_updated": report.facts_updated if report is not None else 0,
        "bridges_planned": report.bridges_planned if report is not None else 0,
        "roles_inserted": list(report.roles_inserted) if report is not None else [],
        "employment_types_inserted": list(report.employment_types_inserted) if report is not None else [],
        "countries_inserted": list(report.countries_inserted) if report is not None else [],
        "errors": redacted_errors,
    }


def format_snapshot_step_summary(report: dict[str, Any]) -> str:
    """Format a concise redacted Markdown summary for GitHub Actions step summary."""
    return "\n".join(
        [
            "### Daily Analytics Snapshot Summary",
            f"- **Run ID:** `{report['run_id']}` | **Snapshot Date:** `{report['snapshot_date']}` (`{report['timezone']}`) | **Mode:** `{'dry-run' if report['dry_run'] else 'LIVE'}` | **Status:** `{report['status']}`",
            f"- **Duration:** `{report['duration_seconds']}s` | **Core Jobs Scanned:** `{report['core_jobs_scanned']}` | **Eligible:** `{report['eligible_jobs']}`",
            f"- **Facts Inserted:** `{report['facts_inserted']}` | **Facts Updated:** `{report['facts_updated']}` | **Skill Bridges:** `{report['bridges_planned']}` | **Invalid Jobs:** `{report['invalid_jobs_count']}`",
            f"- **Errors:** `{len(report['errors'])}`",
        ]
    )


def parse_cli_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run idempotent daily analytics snapshot.")
    parser.add_argument(
        "--date",
        dest="snapshot_date",
        default=None,
        help="Target snapshot date (YYYY-MM-DD). Defaults to today in --timezone.",
    )
    parser.add_argument(
        "--timezone",
        default="UTC",
        help="IANA timezone used when --date is omitted (default: UTC, e.g. Asia/Kolkata).",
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
        "--require-live-if-scheduled",
        action="store_true",
        help="Abort if invoked without --live --confirm-live (for scheduled runs).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=250,
        help="Batch size for fact upserts (default: 250).",
    )
    parser.add_argument(
        "--report-path",
        default=None,
        help="Optional path to write redacted JSON execution report.",
    )
    parser.add_argument(
        "--step-summary-path",
        default=None,
        help="Optional GitHub Step Summary Markdown output path.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logger = get_etl_logger("etl.daily_snapshot.cli")
    args = parse_cli_args(argv)
    if args.require_live_if_scheduled and not (args.live and args.confirm_live):
        logger.error("Scheduled snapshot requires --live --confirm-live")
        return 2
    if args.live and not args.confirm_live:
        logger.error("Refusing live snapshot write without --confirm-live")
        return 2

    app_env = os.environ.get("APP_ENV", "development").strip().lower()
    if app_env not in _ALLOWED_ENVS:
        logger.error("Unsupported APP_ENV value; aborting")
        return 2

    try:
        db_url = validate_database_url(os.environ.get("DATABASE_URL"))
        target_date = DailySnapshotRunner.resolve_snapshot_date(
            args.snapshot_date, timezone_name=args.timezone
        )
    except Exception as exc:
        logger.error("Snapshot pre-check failed: %s", type(exc).__name__)
        return 2

    import psycopg

    dry_run = not (args.live and args.confirm_live)
    started_at = datetime.now(timezone.utc)
    run_id = uuid.uuid4().hex[:16]
    load_report: AnalyticsLoadReport | None = None
    error_message: str | None = None
    exit_code = 0

    try:
        with psycopg.connect(db_url, connect_timeout=15) as conn:
            repo = PsycopgAnalyticsRepository(conn)
            runner = DailySnapshotRunner(repo, conn=conn)
            if dry_run:
                with conn.cursor() as cur:
                    cur.execute("BEGIN READ ONLY")
                try:
                    load_report = runner.run(
                        snapshot_date=target_date,
                        config=DailySnapshotConfig(
                            batch_size=args.batch_size,
                            ensure_date_in_dim_date=True,
                            dry_run=True,
                        ),
                    )
                finally:
                    conn.rollback()
            else:
                with conn.cursor() as cur:
                    cur.execute("SELECT pg_try_advisory_lock(%s)", (_DAILY_SNAPSHOT_ADVISORY_LOCK_KEY,))
                    acquired = bool(cur.fetchone()[0])
                conn.rollback()
                if not acquired:
                    logger.error("Another daily_analytics_snapshot instance holds the advisory lock; aborting")
                    return 3
                try:
                    load_report = runner.run(
                        snapshot_date=target_date,
                        config=DailySnapshotConfig(
                            batch_size=args.batch_size,
                            ensure_date_in_dim_date=True,
                            dry_run=False,
                        ),
                    )
                finally:
                    conn.rollback()
                    with conn.cursor() as cur:
                        cur.execute("SELECT pg_advisory_unlock(%s)", (_DAILY_SNAPSHOT_ADVISORY_LOCK_KEY,))
                    conn.rollback()

            if load_report.errors:
                logger.error("Snapshot reported %d error(s)", len(load_report.errors))
                exit_code = 1
    except Exception as exc:
        error_message = f"{type(exc).__name__}: {exc}"
        logger.error("Snapshot execution failed (%s)", type(exc).__name__)
        exit_code = 1

    finished_at = datetime.now(timezone.utc)
    payload = build_snapshot_report(
        load_report,
        run_id=run_id,
        target_date=target_date,
        timezone_name=args.timezone,
        dry_run=dry_run,
        started_at=started_at,
        finished_at=finished_at,
        error_message=error_message,
    )
    if args.report_path:
        out_path = Path(args.report_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    if args.step_summary_path:
        summary_path = Path(args.step_summary_path)
        with summary_path.open("a", encoding="utf-8") as fh:
            fh.write(format_snapshot_step_summary(payload) + "\n")

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

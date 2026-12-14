"""CLI runner for Career Intelligence daily snapshots and weekly reports."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from datetime import date

from app.core.config import get_settings
from app.core.database import db_manager
from app.core.event_loop import configure_windows_event_loop_policy
from app.core.logging import configure_logging
from app.repositories.career_intelligence import CareerIntelligenceRepository
from app.services.career_intelligence import CareerIntelligenceService

logger = logging.getLogger(__name__)


async def _run_batch(args: argparse.Namespace) -> dict[str, object]:
    settings = get_settings()
    configure_logging(settings.log_level)
    if args.dry_run:
        return {
            "task": args.task,
            "dry_run": True,
            "status": "dry_run_ok",
        }
    if not args.confirm_live:
        raise SystemExit("Refusing live execution without --confirm-live.")

    await db_manager.open()
    try:
        async with db_manager.connection() as conn:
            service = CareerIntelligenceService(CareerIntelligenceRepository(conn))
            if args.task == "daily-snapshots":
                target_date = date.fromisoformat(args.date) if args.date else None
                stats = await service.run_daily_readiness_snapshots(
                    snapshot_date=target_date, batch_size=args.batch_size
                )
            else:
                target_week = date.fromisoformat(args.date) if args.date else None
                stats = await service.run_weekly_career_reports(
                    week_start=target_week, batch_size=args.batch_size
                )
            return {"task": args.task, "dry_run": False, "stats": stats}
    finally:
        await db_manager.close()


def main() -> None:
    configure_windows_event_loop_policy()
    parser = argparse.ArgumentParser(description="Career Intelligence batch runner")
    parser.add_argument(
        "--task",
        required=True,
        choices=["daily-snapshots", "weekly-reports"],
    )
    parser.add_argument("--date", default=None, help="Optional ISO date (YYYY-MM-DD)")
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--confirm-live", action="store_true")
    args = parser.parse_args()
    if args.batch_size < 1 or args.batch_size > 1000:
        raise SystemExit("--batch-size must be between 1 and 1000.")
    if args.date is not None:
        try:
            date.fromisoformat(args.date)
        except ValueError as exc:
            raise SystemExit(f"Invalid --date format: {args.date}") from exc
    result = asyncio.run(_run_batch(args))
    print(json.dumps(result))


if __name__ == "__main__":
    main()

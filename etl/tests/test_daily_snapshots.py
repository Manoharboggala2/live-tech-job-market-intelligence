"""Offline tests for Phase 17.5B daily analytics snapshots and scheduling config."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml

from app.analytics_loader.models import CoreJobInput, CoreJobSkillInput
from app.analytics_loader.repository import InMemoryAnalyticsRepository
from app.analytics_loader.snapshot import (
    DailySnapshotConfig,
    DailySnapshotRunner,
    main as snapshot_cli_main,
    parse_cli_args,
    validate_database_url,
)


def _sample_repo() -> InMemoryAnalyticsRepository:
    return InMemoryAnalyticsRepository(
        core_jobs=[
            CoreJobInput(
                job_id=1,
                technology_role="Backend Engineer",
                employment_type="Full-time",
                work_mode="remote",
                country_code="US",
                country_name="United States",
                salary_min=Decimal("120000.00"),
                salary_max=Decimal("150000.00"),
                salary_currency="USD",
                salary_period="annual",
                posted_date=date(2026, 11, 29),
                is_active=True,
            ),
            CoreJobInput(
                job_id=2,
                technology_role="Data Engineer",
                employment_type="Full-time",
                work_mode="hybrid",
                country_code="DE",
                country_name="Germany",
                salary_min=None,
                salary_max=None,
                salary_currency=None,
                salary_period="unknown",
                posted_date=date(2026, 11, 28),
                is_active=False,
            ),
        ],
        core_job_skills=[
            CoreJobSkillInput(job_id=1, skill_id=10, confidence=Decimal("1.00")),
            CoreJobSkillInput(job_id=2, skill_id=10, confidence=Decimal("1.00")),
        ],
        valid_dates=set(),
        dim_skills={10},
    )


def test_daily_snapshot_ensures_date_and_is_idempotent_across_reruns() -> None:
    repo = _sample_repo()
    runner = DailySnapshotRunner(repo)
    d1 = date(2026, 11, 30)

    first = runner.run(d1, config=DailySnapshotConfig(dry_run=False, batch_size=250))
    assert first.errors == []
    assert first.facts_inserted == 2
    assert first.facts_updated == 0
    assert first.bridges_planned == 2
    assert d1 in repo.dim_dates
    assert len(repo.facts) == 2
    assert len(repo.bridges) == 2

    # Repeated execution on same day updates existing facts without duplicating
    second = runner.run(d1, config=DailySnapshotConfig(dry_run=False, batch_size=250))
    assert second.facts_inserted == 0
    assert second.facts_updated == 2
    assert len(repo.facts) == 2
    assert len(repo.bridges) == 2


def test_daily_snapshot_preserves_historical_snapshots_and_lifecycle_state() -> None:
    repo = _sample_repo()
    runner = DailySnapshotRunner(repo)
    d1 = date(2026, 11, 30)
    d2 = date(2026, 12, 1)

    runner.run(d1, config=DailySnapshotConfig(dry_run=False))
    # Simulate job 1 becoming inactive on day 2
    repo.core_jobs[0] = CoreJobInput(
        job_id=1,
        technology_role="Backend Engineer",
        employment_type="Full-time",
        work_mode="remote",
        country_code="US",
        country_name="United States",
        salary_min=Decimal("120000.00"),
        salary_max=Decimal("150000.00"),
        salary_currency="USD",
        salary_period="annual",
        posted_date=date(2026, 11, 29),
        is_active=False,
    )
    runner.run(d2, config=DailySnapshotConfig(dry_run=False))

    assert len(repo.facts) == 4
    assert repo.facts[(1, d1)]["is_active"] is True
    assert repo.facts[(1, d2)]["is_active"] is False
    assert repo.facts[(2, d1)]["is_active"] is False


def test_daily_snapshot_dry_run_and_transaction_rollback_on_failure() -> None:
    repo = _sample_repo()
    dry = DailySnapshotRunner(repo).run(
        date(2026, 11, 30), config=DailySnapshotConfig(dry_run=True)
    )
    # Dry run does not mutate dim_dates or facts
    assert len(repo.dim_dates) == 0
    assert len(repo.facts) == 0
    assert "not found in dim_date" in dry.errors[0]

    class FailingRepo(InMemoryAnalyticsRepository):
        def upsert_fact_job_postings_batch(self, payloads, *, batch_size=250):
            raise RuntimeError("Simulated snapshot DB failure")

    class FakeTx:
        def __init__(self) -> None:
            self.rolled_back = False

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            if exc_type is not None:
                self.rolled_back = True
            return False

    tx = FakeTx()
    mock_conn = MagicMock()
    mock_conn.transaction.return_value = tx
    with pytest.raises(RuntimeError, match="Simulated snapshot DB failure"):
        DailySnapshotRunner(FailingRepo(dim_skills={10}, core_jobs=_sample_repo().core_jobs), conn=mock_conn).run(
            date(2026, 11, 30), config=DailySnapshotConfig(dry_run=False)
        )
    assert tx.rolled_back is True


def test_snapshot_cli_args_and_workflow_file_safety() -> None:
    args = parse_cli_args(["--date", "2026-11-30", "--batch-size", "100", "--timezone", "Asia/Kolkata"])
    assert args.snapshot_date == "2026-11-30"
    assert args.live is False
    assert args.batch_size == 100
    assert args.timezone == "Asia/Kolkata"

    wf_path = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "daily-analytics-snapshot.yml"
    assert wf_path.exists()
    content = wf_path.read_text(encoding="utf-8")
    wf = yaml.safe_load(content)
    triggers = wf.get("on") if "on" in wf else wf.get(True)

    assert triggers["schedule"] == [{"cron": "30 19 * * *"}]
    assert triggers["workflow_dispatch"]["inputs"]["dry_run"]["default"] is True
    assert wf["permissions"] == {"contents": "read"}
    assert wf["concurrency"] == {"group": "daily-analytics-snapshot", "cancel-in-progress": False}

    job = wf["jobs"]["daily-analytics-snapshot"]
    assert job["if"] == "${{ github.event_name == 'workflow_dispatch' || vars.ENABLE_DAILY_SNAPSHOT == 'true' }}"
    assert "ALLOW_MANUAL_LIVE_COLLECTION" not in content
    assert "ALLOW_MANUAL_LIVE_SNAPSHOT" in content
    assert "LIVE_SNAPSHOT_CONFIRMED" in content
    assert "--timezone Asia/Kolkata" in content
    assert "--require-live-if-scheduled" in content
    assert "daily_collection" not in content
    assert "upload-artifact@v4" in content


def _evaluate_snapshot_workflow_gate(
    *,
    event_name: str,
    enable_snapshot: str,
    allow_manual_live_snapshot: str,
    dry_run: bool,
    confirm_live: str,
    has_db_secret: bool = True,
) -> tuple[bool, str]:
    job_runs = event_name == "workflow_dispatch" or enable_snapshot == "true"
    if not job_runs:
        return False, "skipped_by_job_if"
    if not has_db_secret:
        return False, "missing_db_secret"
    if event_name == "schedule":
        if enable_snapshot != "true":
            return False, "scheduled_disabled"
        return True, "scheduled_live"
    if event_name == "workflow_dispatch" and not dry_run:
        if allow_manual_live_snapshot != "true":
            return False, "manual_live_disabled"
        if confirm_live != "LIVE_SNAPSHOT_CONFIRMED":
            return False, "missing_confirmation"
        return True, "manual_live"
    return True, "manual_dry_run"


def test_snapshot_workflow_permission_matrix() -> None:
    # 1. Manual dry-run works while all activation variables are false
    assert _evaluate_snapshot_workflow_gate(
        event_name="workflow_dispatch",
        enable_snapshot="false",
        allow_manual_live_snapshot="false",
        dry_run=True,
        confirm_live="",
    ) == (True, "manual_dry_run")

    # 2. Scheduled gate blocked when disabled, allowed only when ENABLE_DAILY_SNAPSHOT=true
    assert _evaluate_snapshot_workflow_gate(
        event_name="schedule",
        enable_snapshot="false",
        allow_manual_live_snapshot="true",
        dry_run=False,
        confirm_live="",
    ) == (False, "skipped_by_job_if")
    assert _evaluate_snapshot_workflow_gate(
        event_name="schedule",
        enable_snapshot="true",
        allow_manual_live_snapshot="false",
        dry_run=False,
        confirm_live="",
    ) == (True, "scheduled_live")

    # 3. Manual live blocked without separate ALLOW_MANUAL_LIVE_SNAPSHOT approval
    assert _evaluate_snapshot_workflow_gate(
        event_name="workflow_dispatch",
        enable_snapshot="true",
        allow_manual_live_snapshot="false",
        dry_run=False,
        confirm_live="LIVE_SNAPSHOT_CONFIRMED",
    ) == (False, "manual_live_disabled")

    # 4. Manual live blocked without exact confirmation
    assert _evaluate_snapshot_workflow_gate(
        event_name="workflow_dispatch",
        enable_snapshot="false",
        allow_manual_live_snapshot="true",
        dry_run=False,
        confirm_live="WRONG",
    ) == (False, "missing_confirmation")

    # 5. Manual live allowed only with both separate approval and exact confirmation
    assert _evaluate_snapshot_workflow_gate(
        event_name="workflow_dispatch",
        enable_snapshot="false",
        allow_manual_live_snapshot="true",
        dry_run=False,
        confirm_live="LIVE_SNAPSHOT_CONFIRMED",
    ) == (True, "manual_live")

    # 6. Missing Neon secret blocked
    assert _evaluate_snapshot_workflow_gate(
        event_name="workflow_dispatch",
        enable_snapshot="false",
        allow_manual_live_snapshot="false",
        dry_run=True,
        confirm_live="",
        has_db_secret=False,
    ) == (False, "missing_db_secret")


def test_asia_kolkata_snapshot_date_resolution_at_utc_boundary() -> None:
    # At 19:30 UTC on Dec 8, UTC date is Dec 8 while Asia/Kolkata (+05:30) is ALREADY Dec 9 (01:00 IST)
    fake_now_utc = datetime(2026, 12, 8, 19, 30, 0, tzinfo=timezone.utc)
    with patch("app.analytics_loader.snapshot.datetime") as mock_dt:
        mock_dt.now.side_effect = lambda tz=None: fake_now_utc.astimezone(tz) if tz else fake_now_utc
        ist_date = DailySnapshotRunner.resolve_snapshot_date(None, timezone_name="Asia/Kolkata")
        utc_date = DailySnapshotRunner.resolve_snapshot_date(None, timezone_name="UTC")

    assert ist_date == date(2026, 12, 9)
    assert utc_date == date(2026, 12, 8)
    # Explicit date still overrides timezone default
    assert DailySnapshotRunner.resolve_snapshot_date("2026-12-08", timezone_name="Asia/Kolkata") == date(2026, 12, 8)


def test_snapshot_cli_safety_guards_and_dsn_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    # Refuses --live without --confirm-live
    assert snapshot_cli_main(["--live"]) == 2

    # Refuses invalid APP_ENV
    monkeypatch.setenv("APP_ENV", "invalid_env")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/db")
    assert snapshot_cli_main([]) == 2

    # Refuses scheduled run without --live --confirm-live
    assert snapshot_cli_main(["--require-live-if-scheduled"]) == 2

    # Refuses missing DATABASE_URL
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("APP_ENV", "production")
    assert snapshot_cli_main([]) == 2

    # Refuses malformed date
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/db")
    monkeypatch.setenv("APP_ENV", "development")
    assert snapshot_cli_main(["--date", "2026/11/30"]) == 2

    # Concurrent advisory lock held -> aborts with exit code 3
    fake_conn = MagicMock()
    fake_cur = MagicMock()
    fake_cur.fetchone.return_value = (False,)
    fake_conn.__enter__.return_value = fake_conn
    fake_conn.cursor.return_value.__enter__.return_value = fake_cur
    with patch("psycopg.connect", return_value=fake_conn):
        assert snapshot_cli_main(["--live", "--confirm-live", "--timezone", "Asia/Kolkata"]) == 3

    # Failed snapshot execution writes redacted JSON report (no credentials leaked) and returns 1
    report_path = Path(__file__).resolve().parent / "_tmp_snapshot_fail_report.json"
    try:
        with patch("psycopg.connect", side_effect=RuntimeError("db failed postgresql://u:SUPER_SECRET@host/db")):
            rc = snapshot_cli_main(["--timezone", "Asia/Kolkata", "--report-path", str(report_path)])
        assert rc == 1
        data = json.loads(report_path.read_text(encoding="utf-8"))
        assert data["status"] == "failed"
        assert data["timezone"] == "Asia/Kolkata"
        assert "SUPER_SECRET" not in json.dumps(data)
    finally:
        if report_path.exists():
            report_path.unlink()

    # DSN validation enforces postgres scheme & sslmode for remote hosts
    assert (
        validate_database_url("postgresql://u:p@ep-example.neon.tech/neondb")
        == "postgresql://u:p@ep-example.neon.tech/neondb?sslmode=require"
    )
    assert (
        validate_database_url("postgresql://u:p@localhost:5432/neondb")
        == "postgresql://u:p@localhost:5432/neondb"
    )
    with pytest.raises(ValueError):
        validate_database_url("mysql://u:p@host/db")

"""Offline tests for Phase 17.5B daily analytics snapshots and scheduling config."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock

import pytest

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
    args = parse_cli_args(["--date", "2026-11-30", "--batch-size", "100"])
    assert args.snapshot_date == "2026-11-30"
    assert args.live is False
    assert args.batch_size == 100

    wf_path = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "daily-analytics-snapshot.yml"
    assert wf_path.exists()
    content = wf_path.read_text(encoding="utf-8")
    assert "ENABLE_DAILY_SNAPSHOT == 'true'" in content
    assert "NEON_DATABASE_URL" in content
    assert "0 2 * * *" in content
    assert "contents: read" in content
    assert "concurrency:" in content
    assert "--confirm-live" in content


def test_snapshot_cli_safety_guards_and_dsn_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    # Refuses --live without --confirm-live
    assert snapshot_cli_main(["--live"]) == 2

    # Refuses invalid APP_ENV
    monkeypatch.setenv("APP_ENV", "invalid_env")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/db")
    assert snapshot_cli_main([]) == 2

    # Refuses malformed date
    monkeypatch.setenv("APP_ENV", "development")
    assert snapshot_cli_main(["--date", "2026/11/30"]) == 2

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

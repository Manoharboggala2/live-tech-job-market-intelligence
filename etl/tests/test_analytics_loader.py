"""Offline unit tests for AnalyticsLoader (dimensions, snapshot grain, bridge dedup, idempotency)."""

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

from app.analytics_loader.loader import AnalyticsLoader
from app.analytics_loader.models import CoreJobInput, CoreJobSkillInput
from app.analytics_loader.repository import InMemoryAnalyticsRepository


def _job(
    job_id: int,
    *,
    role: str = "Software Engineer",
    emp: str = "Full-time",
    work_mode: str = "remote",
    cc: str = "US",
    cn: str = "United States",
    is_active: bool = True,
) -> CoreJobInput:
    return CoreJobInput(
        job_id=job_id,
        technology_role=role,
        employment_type=emp,
        work_mode=work_mode,
        country_code=cc,
        country_name=cn,
        salary_min=None,
        salary_max=None,
        salary_currency=None,
        salary_period="unknown",
        posted_date=date(2026, 11, 25),
        is_active=is_active,
    )


def test_analytics_loader_syncs_dimensions_including_unknown_and_dedups_bridges() -> None:
    snap = date(2026, 11, 30)
    repo = InMemoryAnalyticsRepository(
        core_jobs=[
            _job(1, role="Software Development", emp="Full-time", cc="DE", cn="Germany"),
            _job(2, role="Software Development", emp="Unknown", cc="DE", cn="Germany"),
        ],
        core_job_skills=[
            CoreJobSkillInput(1, 10, Decimal("1.00")),
            CoreJobSkillInput(1, 10, Decimal("1.00")),  # duplicate bridge input
            CoreJobSkillInput(1, 11, Decimal("1.00")),
            CoreJobSkillInput(2, 10, Decimal("1.00")),
        ],
        valid_dates={snap},
        dim_skills={10, 11},
    )
    repo.dim_employment_types["Full-time"] = 1
    repo.dim_countries["DE"] = "Germany"

    report = AnalyticsLoader(repo).run(snapshot_date=snap, dry_run=False)
    assert report.eligible_jobs == 2
    assert report.roles_inserted == ["Software Development"]
    assert report.roles_reused == ["Software Development"]
    assert report.employment_types_inserted == ["Unknown"]
    assert report.employment_types_reused == ["Full-time"]
    assert report.countries_inserted == []
    assert report.countries_reused == ["DE", "DE"]
    assert report.facts_inserted == 2
    assert report.facts_updated == 0
    assert report.bridges_planned == 3
    assert report.bridges_deduplicated == 1
    assert len(repo.facts) == 2
    assert len(repo.bridges) == 3


def test_analytics_loader_rerun_upserts_fact_idempotently() -> None:
    snap = date(2026, 11, 30)
    repo = InMemoryAnalyticsRepository(
        core_jobs=[_job(1, role="Data Engineer", emp="Contract", is_active=True)],
        core_job_skills=[CoreJobSkillInput(1, 10, Decimal("1.00"))],
        valid_dates={snap},
        dim_skills={10},
    )

    first = AnalyticsLoader(repo).run(snapshot_date=snap, dry_run=False)
    assert first.facts_inserted == 1
    assert first.facts_updated == 0

    # Mutate core job active status and rerun same snapshot_date
    repo.core_jobs = [_job(1, role="Data Engineer", emp="Contract", is_active=False)]
    second = AnalyticsLoader(repo).run(snapshot_date=snap, dry_run=False)
    assert second.facts_inserted == 0
    assert second.facts_updated == 1
    assert len(repo.facts) == 1
    assert repo.facts[(1, snap)]["is_active"] is False


def test_analytics_loader_handles_missing_date_invalid_jobs_and_dry_run_isolation() -> None:
    bad_date_repo = InMemoryAnalyticsRepository(
        core_jobs=[_job(1)],
        valid_dates=set(),
    )
    bad_report = AnalyticsLoader(bad_date_repo).run(snapshot_date=date(2026, 11, 30), dry_run=True)
    assert len(bad_report.errors) == 1
    assert bad_report.facts_inserted == 0

    snap = date(2026, 11, 30)
    repo = InMemoryAnalyticsRepository(
        core_jobs=[
            _job(1, role="", emp="Full-time"),  # invalid missing role
            _job(2, role="SRE", emp="Unknown"),
        ],
        core_job_skills=[CoreJobSkillInput(2, 10, Decimal("1.00"))],
        valid_dates={snap},
        dim_skills={10},
    )
    dry_report = AnalyticsLoader(repo).run(snapshot_date=snap, dry_run=True)
    assert len(dry_report.invalid_jobs) == 1
    assert dry_report.eligible_jobs == 1
    assert dry_report.facts_inserted == 1
    assert dry_report.bridges_planned == 1
    assert len(repo.dim_roles) == 0
    assert len(repo.dim_employment_types) == 0
    assert len(repo.facts) == 0
    assert len(repo.bridges) == 0

    mock_conn = MagicMock()
    AnalyticsLoader(repo, conn=mock_conn).run(snapshot_date=snap, dry_run=False)
    mock_conn.transaction.assert_called_once()

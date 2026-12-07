"""Offline unit tests for CoreLoader (dry-run, idempotency, dedup, and transactional safety)."""

from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock

from app.core_loader.loader import CoreLoader
from app.core_loader.models import ExistingSkill, StagingRowInput
from app.core_loader.repository import InMemoryCoreRepository


def _stg(stg_id: int, source: str, job_id: str, payload: dict, status: str = "validated") -> StagingRowInput:
    return StagingRowInput(
        stg_id=stg_id,
        source_name=source,
        source_job_id=job_id,
        raw_payload=payload,
        fetched_at=datetime.now(timezone.utc),
        status=status,
    )


def test_core_loader_maps_and_reuses_companies_locations_and_skills() -> None:
    repo = InMemoryCoreRepository(
        [
            _stg(
                1,
                "remotive",
                "r-1",
                {
                    "title": "Backend Engineer",
                    "company_name": "Acme Inc.",
                    "candidate_required_location": "USA",
                    "work_mode": "remote",
                    "tags": ["python3", "PostgreSQL", "python"],
                    "description": "Mentions AWS and Kubernetes in text, which must NOT be invented.",
                },
            ),
            _stg(
                2,
                "remotive",
                "r-2",
                {
                    "title": "Data Engineer",
                    "company_name": "Acme Corp",  # normalizes to 'acme' -> reused
                    "candidate_required_location": "USA",  # same location -> reused
                    "work_mode": "remote",
                    "tags": ["Python"],  # reused
                },
            ),
        ]
    )
    repo.skills["python"] = ExistingSkill(1, "Python", "Language")

    report = CoreLoader(repo).run(dry_run=False)
    assert report.eligible_staging_count == 2
    assert report.companies_inserted == ["acme"]
    assert report.companies_reused == ["acme"]
    assert len(report.locations_inserted) == 1
    assert len(report.locations_reused) == 1
    assert report.skills_inserted == ["PostgreSQL"]
    assert report.skills_reused == ["Python", "Python"]
    assert len(report.job_postings_inserted) == 2
    assert report.job_skills_created == 3
    assert len(repo.companies) == 1
    assert len(repo.locations) == 1
    assert len(repo.job_postings) == 2


def test_core_loader_excludes_ineligible_and_invalid_records() -> None:
    repo = InMemoryCoreRepository(
        [
            _stg(1, "remotive", "bad-status", {"title": "Eng", "company": "Co"}, status="rejected"),
            _stg(2, "remotive", "raw-status", {"title": "Eng", "company": "Co"}, status="raw"),
            _stg(3, "remotive", "missing-title", {"title": "", "company": "Co"}, status="validated"),
        ]
    )
    report = CoreLoader(repo).run(dry_run=False)
    assert report.eligible_staging_count == 1
    assert len(report.excluded_records) == 3
    assert len(report.job_postings_inserted) == 0


def test_core_loader_is_idempotent_and_flags_cross_source_duplicates() -> None:
    repo = InMemoryCoreRepository(
        [
            _stg(
                1,
                "remotive",
                "r-1",
                {"title": "Platform Engineer", "company": "CloudCo", "location": "Germany"},
            ),
            _stg(
                2,
                "arbeitnow",
                "a-99",
                {"title": "Platform Engineer", "company": "CloudCo", "location": "Germany"},
            ),
        ]
    )
    first = CoreLoader(repo).run(dry_run=False)
    assert len(first.job_postings_inserted) == 2
    assert len(first.cross_source_duplicate_candidates) == 1

    # Second run over same staging rows skips both as duplicates
    second = CoreLoader(repo).run(dry_run=False)
    assert len(second.job_postings_inserted) == 0
    assert len(second.job_postings_skipped_duplicate) == 2


def test_core_loader_dry_run_makes_zero_writes_and_live_uses_transaction() -> None:
    repo = InMemoryCoreRepository(
        [
            _stg(
                1,
                "remotive",
                "r-1",
                {"title": "SRE", "company": "OpsCo", "work_mode": "remote", "tags": ["Docker"]},
            )
        ]
    )
    dry_report = CoreLoader(repo).run(dry_run=True)
    assert dry_report.dry_run is True
    assert len(dry_report.job_postings_inserted) == 1
    assert len(repo.companies) == 0
    assert len(repo.locations) == 0
    assert len(repo.skills) == 0
    assert len(repo.job_postings) == 0
    assert len(repo.job_skills) == 0

    mock_conn = MagicMock()
    live_report = CoreLoader(repo, conn=mock_conn).run(dry_run=False)
    assert len(live_report.job_postings_inserted) == 1
    mock_conn.transaction.assert_called_once()

"""Offline tests and synthetic benchmarks for Phase 17.4 batched ETL scalability."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import time
import tracemalloc
from unittest.mock import MagicMock

import pytest

from app.analytics_loader.loader import AnalyticsLoader
from app.analytics_loader.models import CoreJobInput, CoreJobSkillInput
from app.analytics_loader.repository import InMemoryAnalyticsRepository, PsycopgAnalyticsRepository
from app.core_loader.loader import CoreLoader
from app.core_loader.models import LifecycleConfig, SourceObservation, StagingRowInput
from app.core_loader.repository import InMemoryCoreRepository, PsycopgCoreRepository
from app.models.enums import RunCompleteness


def _make_staging_rows(count: int, *, base_time: datetime | None = None) -> list[StagingRowInput]:
    ts = base_time or datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
    rows: list[StagingRowInput] = []
    for i in range(count):
        rows.append(
            StagingRowInput(
                stg_id=i + 1,
                source_name="greenhouse" if i % 2 == 0 else "lever",
                source_job_id=f"job-{i + 1}",
                raw_payload={
                    "title": f"Senior Software Engineer {i % 10}",
                    "company_name": f"TechCo {i % 25}",
                    "location": {"name": "Berlin, Germany" if i % 3 == 0 else "Remote - US"},
                    "content": "Build distributed systems with Python, PostgreSQL, Docker, Kubernetes, and AWS.",
                    "work_mode": "remote" if i % 2 == 0 else "hybrid",
                    "employment_type": "full_time",
                },
                fetched_at=ts,
                status="validated",
            )
        )
    return rows


def test_batched_core_loader_handles_in_batch_reobservation_and_lifecycle() -> None:
    t0 = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
    rows = _make_staging_rows(7, base_time=t0)
    # Duplicate key within same staging batch with newer timestamp
    rows.append(
        StagingRowInput(
            stg_id=99,
            source_name="greenhouse",
            source_job_id="job-1",
            raw_payload=rows[0].raw_payload,
            fetched_at=t1,
            status="validated",
        )
    )
    repo = InMemoryCoreRepository(rows)
    report = CoreLoader(repo).run(dry_run=False, batch_size=3)

    assert len(report.job_postings_inserted) == 7
    assert report.job_postings_skipped_duplicate == [("greenhouse", "job-1")]
    assert report.job_postings_refreshed == [("greenhouse", "job-1")]
    assert report.batch_flushes >= 3
    assert repo.job_postings[("greenhouse", "job-1")]["last_seen_at"] == t1

    # Complete run expiry still works after batched load
    obs = {
        "greenhouse": SourceObservation(
            source_name="greenhouse",
            completeness=RunCompleteness.COMPLETE,
            observed_job_ids={"job-1"},
            observed_at=t1,
        )
    }
    exp_report = CoreLoader(repo).run(
        dry_run=False,
        batch_size=3,
        source_observations=obs,
        lifecycle_config=LifecycleConfig(expiry_after_days=14),
    )
    expired_ids = {jid for _, jid in exp_report.job_postings_expired}
    assert "job-3" in expired_ids
    assert "job-1" not in expired_ids


def test_psycopg_batch_repositories_chunk_sql_with_mock_cursor() -> None:
    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur

    # Simulate 5 payloads with batch_size=2 -> 3 chunks
    payloads = [
        {
            "source_name": "greenhouse",
            "source_job_id": f"gh-{i}",
            "dedup_hash": f"hash-{i}",
            "title": f"Engineer {i}",
            "description": "Python AWS",
            "company_id": 1,
            "location_id": 1,
            "technology_role": "Backend Engineer",
            "employment_type": "full_time",
            "work_mode": "remote",
            "posted_date": None,
            "salary_min": None,
            "salary_max": None,
            "salary_currency": None,
            "salary_period": "unknown",
        }
        for i in range(5)
    ]

    # First execute = supports_job_url_column -> False; then 3 INSERT chunks
    mock_cur.fetchone.return_value = (False,)
    mock_cur.fetchall.side_effect = [
        [("greenhouse", "gh-0", 10), ("greenhouse", "gh-1", 11)],
        [("greenhouse", "gh-2", 12), ("greenhouse", "gh-3", 13)],
        [("greenhouse", "gh-4", 14)],
    ]

    core_repo = PsycopgCoreRepository(mock_conn)
    id_map = core_repo.insert_job_postings_batch(payloads, batch_size=2)
    assert id_map[("greenhouse", "gh-0")] == 10
    assert id_map[("greenhouse", "gh-4")] == 14
    assert mock_cur.execute.call_count == 4  # 1 schema check + 3 batch inserts

    # Analytics batch upsert with batch_size=2 over 3 facts
    mock_cur.reset_mock()
    mock_cur.fetchall.side_effect = [
        [(10, 100), (11, 101)],
        [(12, 102)],
    ]
    ana_repo = PsycopgAnalyticsRepository(mock_conn)
    fact_payloads = [
        {
            "job_id": jid,
            "date_key": datetime(2026, 11, 30, tzinfo=timezone.utc).date(),
            "country_code": "US",
            "role_id": 1,
            "employment_type_id": 1,
            "work_mode": "remote",
            "salary_min": None,
            "salary_max": None,
            "salary_currency": None,
            "salary_period": "unknown",
            "posted_date": None,
            "is_active": True,
        }
        for jid in (10, 11, 12)
    ]
    fact_map = ana_repo.upsert_fact_job_postings_batch(fact_payloads, batch_size=2)
    assert fact_map == {10: 100, 11: 101, 12: 102}
    assert mock_cur.execute.call_count == 2


def test_batch_failure_rolls_back_transaction() -> None:
    class FailingBatchRepo(InMemoryCoreRepository):
        def insert_job_postings_batch(self, payloads, *, batch_size=250):
            raise RuntimeError("Simulated mid-batch DB constraint failure")

    class FakeTransaction:
        def __init__(self) -> None:
            self.committed = False
            self.rolled_back = False

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            if exc_type is not None:
                self.rolled_back = True
            else:
                self.committed = True
            return False

    tx = FakeTransaction()
    mock_conn = MagicMock()
    mock_conn.transaction.return_value = tx

    repo = FailingBatchRepo(_make_staging_rows(5))
    with pytest.raises(RuntimeError, match="Simulated mid-batch"):
        CoreLoader(repo, conn=mock_conn).run(dry_run=False, batch_size=2)
    assert tx.rolled_back is True
    assert tx.committed is False
    assert len(repo.job_postings) == 0


def run_synthetic_benchmark(job_count: int, *, batch_size: int = 250) -> dict[str, float | int]:
    """Offline in-memory benchmark (measures Python/loader throughput, NOT Neon DB latency)."""
    rows = _make_staging_rows(job_count)
    core_repo = InMemoryCoreRepository(rows)

    tracemalloc.start()
    t_core_start = time.perf_counter()
    core_report = CoreLoader(core_repo).run(dry_run=False, batch_size=batch_size)
    core_elapsed = time.perf_counter() - t_core_start

    snap_date = datetime(2026, 11, 30, tzinfo=timezone.utc).date()
    core_jobs = [
        CoreJobInput(
            job_id=v["job_id"],
            technology_role=v["technology_role"],
            employment_type=v["employment_type"],
            work_mode=v["work_mode"],
            country_code="US",
            country_name="United States",
            salary_min=v.get("salary_min"),
            salary_max=v.get("salary_max"),
            salary_currency=v.get("salary_currency"),
            salary_period=v.get("salary_period"),
            posted_date=v.get("posted_date"),
            is_active=v["is_active"],
        )
        for v in core_repo.job_postings.values()
    ]
    core_skills = [
        CoreJobSkillInput(job_id=jid, skill_id=sid, confidence=Decimal("1.00"))
        for jid, sid in core_repo.job_skills
    ]
    dim_skills = {s.skill_id for s in core_repo.skills.values()}

    ana_repo = InMemoryAnalyticsRepository(
        core_jobs=core_jobs,
        core_job_skills=core_skills,
        valid_dates={snap_date},
        dim_skills=dim_skills,
    )
    t_ana_start = time.perf_counter()
    ana_report = AnalyticsLoader(ana_repo).run(
        snapshot_date=snap_date, dry_run=False, batch_size=batch_size
    )
    ana_elapsed = time.perf_counter() - t_ana_start
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    return {
        "jobs": job_count,
        "batch_size": batch_size,
        "core_sec": round(core_elapsed, 4),
        "analytics_sec": round(ana_elapsed, 4),
        "total_sec": round(core_elapsed + ana_elapsed, 4),
        "core_flushes": core_report.batch_flushes,
        "analytics_flushes": ana_report.batch_flushes,
        "job_skills": core_report.job_skills_created,
        "peak_mb": round(peak_bytes / (1024 * 1024), 2),
    }


def test_offline_scalability_benchmarks_100_and_1000_jobs() -> None:
    b100 = run_synthetic_benchmark(100)
    b1000 = run_synthetic_benchmark(1000)
    assert b100["core_flushes"] == 1
    assert b1000["core_flushes"] == 4
    assert b1000["job_skills"] == 5000
    assert b1000["total_sec"] < 5.0

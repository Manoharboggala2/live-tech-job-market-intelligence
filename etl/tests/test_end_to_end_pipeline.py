"""Offline end-to-end integration tests for Phases 18.1, 18.2, and 18.3."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.analytics_loader.repository import InMemoryAnalyticsRepository
from app.connectors.arbeitnow import ArbeitnowConnector
from app.connectors.base import InMemorySourceConnector, SourceConnector
from app.connectors.config import (
    ArbeitnowConfig,
    GreenhouseConfig,
    LeverConfig,
    RemotiveConfig,
)
from app.connectors.greenhouse import GreenhouseConnector
from app.connectors.http_client import ConnectorHttpError
from app.connectors.lever import LeverConnector
from app.connectors.remotive import RemotiveConnector
from app.core_loader.loader import CoreLoader
from app.core_loader.models import LifecycleConfig
from app.core_loader.repository import InMemoryCoreRepository
from app.models.enums import ETLRunStatus, RunCompleteness, SourceLogStatus
from app.models.raw import RawJobRecord
from app.pipeline.orchestrator import ETLOrchestrator
from app.pipeline.preflight import REQUIRED_TABLES, collect_read_only_preflight
from app.pipeline.runner import IntegratedPipelineRunner, ReadOnlyReconcilingCoreRepository
from app.staging.writer import InMemoryStagingWriter, StagingWriter


class _FakeHttpClient:
    """Deterministic HTTP mock for all 4 connector types."""

    def __init__(self, responses: dict[str, Any]) -> None:
        self._responses = responses

    def get_json(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        key = self._match_key(url, params)
        val = self._responses[key]
        if isinstance(val, Exception):
            raise val
        return val

    def get_json_any(self, url: str, params: dict[str, Any] | None = None) -> Any:
        key = self._match_key(url, params)
        val = self._responses[key]
        if isinstance(val, Exception):
            raise val
        return val

    def _match_key(self, url: str, params: dict[str, Any] | None) -> str:
        if "arbeitnow" in url and params and "page" in params:
            return f"{url}?page={params['page']}"
        if "lever" in url and params and "skip" in params:
            return f"{url}?skip={params['skip']}"
        return url

    def close(self) -> None:
        pass


def _build_four_source_connectors(
    *,
    fail_arbeitnow: bool = False,
    fail_greenhouse_partial: bool = False,
    fail_lever: bool = False,
    cap_arbeitnow: bool = False,
    empty_remotive: bool = False,
) -> list[SourceConnector]:
    responses: dict[str, Any] = {}

    if empty_remotive:
        responses["https://remotive.com/api/remote-jobs"] = {"jobs": []}
    else:
        responses["https://remotive.com/api/remote-jobs"] = {
            "jobs": [
                {
                    "id": 101,
                    "title": "Senior Python Engineer",
                    "company_name": "Acme Cloud",
                    "candidate_required_location": "Remote - US",
                    "salary": "$130k - $160k / year",
                    "tags": ["python3", "PostgreSQL", "fintech"],
                    "description": "Build FastAPI services. We plan to go to market in Spring 2026.",
                    "url": "https://remotive.com/jobs/101",
                    "publication_date": "2026-11-28T10:00:00Z",
                },
                {
                    "id": 101,  # Same-source duplicate
                    "title": "Senior Python Engineer",
                    "company_name": "Acme Cloud",
                    "candidate_required_location": "Remote - US",
                },
                {
                    "id": 102,  # Invalid: missing title
                    "title": "",
                    "company_name": "BrokenCo",
                },
            ]
        }

    if fail_arbeitnow:
        responses["https://www.arbeitnow.com/api/job-board-api?page=1"] = ConnectorHttpError(
            "Arbeitnow 503", status_code=503
        )
    elif cap_arbeitnow:
        responses["https://www.arbeitnow.com/api/job-board-api?page=1"] = {
            "data": [
                {
                    "slug": "arb-1",
                    "title": "Backend Engineer",
                    "company_name": "EuroTech",
                    "location": "Berlin, Germany",
                    "remote": False,
                    "tags": ["Docker", "k8s"],
                    "description": "Hybrid Berlin role.",
                }
            ],
            "links": {"next": "https://www.arbeitnow.com/api/job-board-api?page=2"},
        }
    else:
        responses["https://www.arbeitnow.com/api/job-board-api?page=1"] = {
            "data": [
                {
                    "slug": "arb-1",
                    "title": "Backend Engineer",
                    "company_name": "EuroTech",
                    "location": "Berlin, Germany",
                    "remote": False,
                    "tags": ["Docker", "k8s"],
                    "description": "On-site Berlin role with Go, Python, and Kubernetes.",
                },
                {
                    # Cross-source duplicate of remotive 101 (title+company+country_code)
                    "slug": "arb-dup",
                    "title": "Senior Python Engineer",
                    "company_name": "Acme Cloud",
                    "location": "Remote - US",
                    "remote": True,
                },
            ],
            "links": {"next": None},
        }

    responses["https://boards-api.greenhouse.io/v1/boards/goodboard/jobs"] = {
        "jobs": [
            {
                "id": 501,
                "title": "Staff Platform Engineer",
                "location": {"name": "Hybrid - London, UK"},
                "content": "Scale services with TypeScript, React, AWS, and Terraform.",
                "updated_at": "2026-11-29T08:00:00Z",
                "absolute_url": "https://boards.greenhouse.io/goodboard/jobs/501",
            }
        ]
    }
    if fail_greenhouse_partial:
        responses["https://boards-api.greenhouse.io/v1/boards/badboard/jobs"] = ConnectorHttpError(
            "404 not found", status_code=404
        )

    if fail_lever:
        responses["https://api.lever.co/v0/postings/leverco?skip=0"] = ConnectorHttpError(
            "429 rate limited", status_code=429
        )
    else:
        responses["https://api.lever.co/v0/postings/leverco?skip=0"] = [
            {
                "id": "lv-1",
                "text": "Data Analyst",
                "categories": {"location": "Toronto, Canada", "commitment": "Full-time"},
                "descriptionPlain": "Analyze data with Python, R, SQL, and Microsoft Excel.",
                "createdAt": 1700000000000,
                "hostedUrl": "https://jobs.lever.co/leverco/lv-1",
            }
        ]

    client = _FakeHttpClient(responses)
    gh_tokens = ["goodboard", "badboard"] if fail_greenhouse_partial else ["goodboard"]
    return [
        RemotiveConnector(RemotiveConfig(limit=None), http_client=client),
        ArbeitnowConnector(ArbeitnowConfig(max_pages=1 if cap_arbeitnow else 3), http_client=client),
        GreenhouseConnector(GreenhouseConfig(board_tokens=gh_tokens), http_client=client),
        LeverConnector(LeverConfig(company_slugs=["leverco"]), http_client=client),
    ]


def test_full_pipeline_all_four_sources_and_analytics_snapshot() -> None:
    staging = InMemoryStagingWriter()
    core_repo = InMemoryCoreRepository(supports_job_url=True)
    ana_repo = InMemoryAnalyticsRepository()
    runner = IntegratedPipelineRunner(
        staging_writer=staging,
        core_repo=core_repo,
        analytics_repo=ana_repo,
    )

    snap_date = date(2026, 11, 30)
    res = runner.run(
        _build_four_source_connectors(),
        dry_run=False,
        run_snapshot=True,
        snapshot_date=snap_date,
    )

    assert res.ingestion.run.status == ETLRunStatus.SUCCESS
    assert res.ingestion.run.records_rejected == 2  # same-source dup + missing title
    assert len(res.core.job_postings_inserted) == 5  # 1 rem + 2 arb + 1 gh + 1 lv
    assert len(res.core.cross_source_duplicate_candidates) == 1
    assert res.core.urls_preserved_in_staging == 3

    # Salary text parsed on Remotive 101
    rem_job = core_repo.job_postings[("remotive", "101")]
    assert rem_job["salary_min"] == Decimal("130000.00")
    assert rem_job["salary_max"] == Decimal("160000.00")
    assert rem_job["salary_currency"] == "USD"

    # Description skill extraction worked for Greenhouse & Lever (which had no explicit tags)
    gh_posting = next(j for j in res.core.job_postings_inserted if j.source_name == "greenhouse")
    assert gh_posting.skills_count >= 4  # TypeScript, React, AWS, Terraform
    lv_posting = next(j for j in res.core.job_postings_inserted if j.source_name == "lever")
    assert lv_posting.skills_count >= 4  # Python, R, SQL, Excel

    # Analytics snapshot created and idempotent on re-run
    assert res.analytics is not None
    assert res.analytics.facts_inserted == 5
    assert res.analytics.bridges_planned > 0
    assert len(ana_repo.facts) == 5

    # Re-run same day: core refreshes, analytics updates idempotently
    res2 = runner.run(
        _build_four_source_connectors(),
        dry_run=False,
        run_snapshot=True,
        snapshot_date=snap_date,
    )
    assert len(res2.core.job_postings_inserted) == 0
    assert res2.analytics is not None
    assert res2.analytics.facts_inserted == 0
    assert res2.analytics.facts_updated == 5
    assert len(ana_repo.facts) == 5


def test_source_failures_partial_capped_empty_and_limited_runs_protect_expiry() -> None:
    # Seed old active jobs across all 4 sources that would expire if runs were complete
    old_time = datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc)
    core_repo = InMemoryCoreRepository()
    for idx, src in enumerate(("remotive", "arbeitnow", "greenhouse", "lever"), start=1):
        core_repo.insert_job_posting(
            {
                "source_name": src,
                "source_job_id": f"old-{idx}",
                "dedup_hash": f"h-{idx}",
                "title": "Legacy Role",
                "description": "Python",
                "company_id": 1,
                "location_id": 1,
                "technology_role": "Backend Engineer",
                "employment_type": "Full-time",
                "work_mode": "remote",
                "posted_date": date(2026, 10, 1),
                "last_seen_at": old_time,
                "is_active": True,
                "salary_min": None,
                "salary_max": None,
                "salary_currency": None,
                "salary_period": "unknown",
            }
        )

    staging = InMemoryStagingWriter()
    ana_repo = InMemoryAnalyticsRepository()
    runner = IntegratedPipelineRunner(
        staging_writer=staging,
        core_repo=core_repo,
        analytics_repo=ana_repo,
    )

    # Case A: arbeitnow fails, greenhouse is partial (1/2 boards failed), lever is rate-limited, remotive is empty
    res = runner.run(
        _build_four_source_connectors(
            fail_arbeitnow=True,
            fail_greenhouse_partial=True,
            fail_lever=True,
            empty_remotive=True,
        ),
        dry_run=False,
        lifecycle_config=LifecycleConfig(expiry_after_days=14),
        run_snapshot=True,
        snapshot_date=date(2026, 11, 30),
    )
    assert res.ingestion.run.status == ETLRunStatus.PARTIAL_SUCCESS
    assert res.source_observations["remotive"].completeness == RunCompleteness.EMPTY
    assert res.source_observations["arbeitnow"].completeness == RunCompleteness.FAILED
    assert res.source_observations["greenhouse"].completeness == RunCompleteness.PARTIAL
    assert res.source_observations["lever"].completeness == RunCompleteness.RATE_LIMITED
    assert res.core.job_postings_expired == []  # ALL 4 protected!
    protected_ids = {(src, jid) for src, jid, _ in res.core.job_postings_protected_from_expiry}
    assert {
        ("remotive", "old-1"),
        ("arbeitnow", "old-2"),
        ("greenhouse", "old-3"),
        ("lever", "old-4"),
    }.issubset(protected_ids)

    # Case B: arbeitnow capped by max_pages
    res_cap = runner.run(
        _build_four_source_connectors(cap_arbeitnow=True),
        dry_run=False,
        lifecycle_config=LifecycleConfig(expiry_after_days=14),
    )
    assert res_cap.source_observations["arbeitnow"].completeness == RunCompleteness.CAPPED
    expired_sources = {src for src, _ in res_cap.core.job_postings_expired}
    assert "arbeitnow" not in expired_sources  # Protected because capped
    assert {"remotive", "greenhouse", "lever"}.issubset(expired_sources)  # Complete runs expired old jobs

    # Case C: core_limit or max_records_per_source disables expiry globally
    core_repo.job_postings[("remotive", "old-1")]["is_active"] = True
    res_lim = runner.run(
        _build_four_source_connectors(),
        dry_run=False,
        core_limit=2,
        lifecycle_config=LifecycleConfig(expiry_after_days=14),
    )
    assert res_lim.core.job_postings_expired == []
    assert "core_limit" in (res_lim.expiry_protected_reason or "")


def test_reactivation_and_historical_snapshot_preservation() -> None:
    t0 = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)

    core_repo = InMemoryCoreRepository()
    ana_repo = InMemoryAnalyticsRepository()

    def _run_day(records: list[RawJobRecord], snap_day: date) -> Any:
        writer = InMemoryStagingWriter()
        runner = IntegratedPipelineRunner(
            staging_writer=writer, core_repo=core_repo, analytics_repo=ana_repo
        )
        return runner.run(
            [InMemorySourceConnector("remotive", records)],
            dry_run=False,
            run_snapshot=True,
            snapshot_date=snap_day,
        )

    job_a = RawJobRecord(
        source_name="remotive",
        source_job_id="a-1",
        raw_payload={"title": "Python Dev", "company": "Co", "tags": ["Python"]},
        fetched_at=t0,
    )
    job_b = RawJobRecord(
        source_name="remotive",
        source_job_id="b-1",
        raw_payload={"title": "Go Dev", "company": "Co", "tags": ["Go"]},
        fetched_at=t0,
    )

    # Day 1: both active
    r1 = _run_day([job_a, job_b], date(2026, 11, 1))
    assert len(r1.core.job_postings_inserted) == 2

    # Day 2 (20 days later): only job_a observed -> job_b expires
    job_a_t1 = RawJobRecord(
        source_name="remotive",
        source_job_id="a-1",
        raw_payload=job_a.raw_payload,
        fetched_at=t1,
    )
    r2 = _run_day([job_a_t1], date(2026, 11, 20))
    assert r2.core.job_postings_expired == [("remotive", "b-1")]
    assert core_repo.job_postings[("remotive", "b-1")]["is_active"] is False

    # Day 3: job_b reappears -> reactivated!
    job_b_t2 = RawJobRecord(
        source_name="remotive",
        source_job_id="b-1",
        raw_payload=job_b.raw_payload,
        fetched_at=t2,
    )
    r3 = _run_day([job_a_t1, job_b_t2], date(2026, 11, 25))
    assert r3.core.job_postings_reactivated == [("remotive", "b-1")]
    assert core_repo.job_postings[("remotive", "b-1")]["is_active"] is True

    # Historical snapshots preserved across all 3 days with accurate is_active per day
    assert ana_repo.facts[(2, date(2026, 11, 1))]["is_active"] is True
    assert ana_repo.facts[(2, date(2026, 11, 20))]["is_active"] is False
    assert ana_repo.facts[(2, date(2026, 11, 25))]["is_active"] is True


def test_core_failure_prevents_snapshot_and_rolls_back() -> None:
    class FailingCoreRepo(InMemoryCoreRepository):
        def insert_job_postings_batch(self, payloads, *, batch_size=250):
            raise RuntimeError("Simulated core failure")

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

    ana_repo = InMemoryAnalyticsRepository()
    runner = IntegratedPipelineRunner(
        staging_writer=InMemoryStagingWriter(),
        core_repo=FailingCoreRepo(),
        analytics_repo=ana_repo,
        conn=mock_conn,
    )
    with pytest.raises(RuntimeError, match="Simulated core failure"):
        runner.run(
            [
                InMemorySourceConnector(
                    "remotive",
                    [
                        RawJobRecord(
                            source_name="remotive",
                            source_job_id="1",
                            raw_payload={"title": "Eng", "company": "Co"},
                        )
                    ],
                )
            ],
            dry_run=False,
            run_snapshot=True,
            snapshot_date=date(2026, 11, 30),
        )
    assert tx.rolled_back is True
    assert len(ana_repo.facts) == 0


def test_read_only_preflight_executes_select_only_with_mock_cursor() -> None:
    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur

    mock_cur.fetchone.side_effect = [
        ("on",),  # SHOW transaction_read_only
        ("neondb", "public", "neondb_owner", "PostgreSQL 16.4"),
        (True,),  # has_job_url
        *[(10,) for _ in REQUIRED_TABLES],
        (0,),  # duplicate_dedup_hashes
    ]
    mock_cur.fetchall.side_effect = [
        [(t,) for t in REQUIRED_TABLES],
        [(date(2026, 11, 30),)],
        [("remotive", 10)],
    ]

    rep = collect_read_only_preflight(mock_conn, detailed=False)
    assert rep.database_name == "neondb"
    assert rep.schema_name == "public"
    assert rep.transaction_read_only == "on"
    assert rep.missing_tables == []
    assert rep.has_job_url_column is True
    assert rep.read_only_transaction_ok is True
    assert rep.snapshot_dates == ["2026-11-30"]
    executed_sql = [call.args[0] for call in mock_cur.execute.call_args_list]
    assert executed_sql[0] == "BEGIN READ ONLY"
    assert executed_sql[-1] == "ROLLBACK"
    for sql in executed_sql:
        assert not any(w in sql.upper() for w in ("INSERT ", "UPDATE ", "DELETE ", "DROP ", "ALTER ", "CREATE "))


def test_dry_run_blocks_external_staging_writer_and_core_writes() -> None:
    forbidden_writer = MagicMock(spec=StagingWriter)
    backing_core = InMemoryCoreRepository()
    ro_repo = ReadOnlyReconcilingCoreRepository(backing_core, [])

    with pytest.raises(RuntimeError, match="blocked in read-only dry-run"):
        ro_repo.insert_company("Acme", "acme")
    with pytest.raises(RuntimeError, match="blocked in read-only dry-run"):
        ro_repo.insert_job_postings_batch([{"source_name": "remotive", "source_job_id": "1"}])
    with pytest.raises(RuntimeError, match="blocked in read-only dry-run"):
        ro_repo.expire_jobs_batch([1])

    runner = IntegratedPipelineRunner(
        staging_writer=forbidden_writer,
        core_repo=backing_core,
    )
    res = runner.run(
        [
            InMemorySourceConnector(
                "remotive",
                [
                    RawJobRecord(
                        source_name="remotive",
                        source_job_id="1",
                        raw_payload={"title": "Eng", "company": "Co", "tags": ["Python"]},
                    )
                ],
            )
        ],
        dry_run=True,
    )
    forbidden_writer.write_batch.assert_not_called()
    forbidden_writer.record_run.assert_not_called()
    assert len(backing_core.job_postings) == 0
    assert len(res.core.job_postings_inserted) == 1


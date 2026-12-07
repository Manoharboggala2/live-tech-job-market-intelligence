"""Offline tests and deterministic simulation for Phase 17.2 job lifecycle tracking."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import httpx
import pytest

from app.connectors.base import SourceConnector
from app.connectors.http_client import ConnectorHttpError
from app.core_loader.loader import CoreLoader
from app.core_loader.models import LifecycleConfig, SourceObservation, StagingRowInput
from app.core_loader.repository import InMemoryCoreRepository
from app.models.enums import RunCompleteness, SourceLogStatus
from app.models.raw import RawJobRecord
from app.pipeline.orchestrator import ETLOrchestrator
from app.staging.writer import InMemoryStagingWriter


def _stg(
    stg_id: int,
    source: str,
    job_id: str,
    fetched_at: datetime,
    title: str = "Backend Engineer",
    company: str = "Acme",
) -> StagingRowInput:
    return StagingRowInput(
        stg_id=stg_id,
        source_name=source,
        source_job_id=job_id,
        raw_payload={
            "title": title,
            "company": company,
            "work_mode": "remote",
            "location": "Germany",
            "tags": ["Python"],
        },
        fetched_at=fetched_at,
        status="validated",
    )


def test_reobservation_refreshes_last_seen_and_reactivates_inactive() -> None:
    t0 = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)

    repo = InMemoryCoreRepository([_stg(1, "remotive", "r-1", t0), _stg(2, "remotive", "r-2", t0)])
    CoreLoader(repo).run(dry_run=False)

    # Mark r-2 inactive to simulate prior expiry
    repo.job_postings[("remotive", "r-2")]["is_active"] = False

    # Re-observe both at t1
    repo.staging_rows = [_stg(3, "remotive", "r-1", t1), _stg(4, "remotive", "r-2", t1)]
    report = CoreLoader(repo).run(dry_run=False)

    assert len(report.job_postings_inserted) == 0
    assert report.job_postings_refreshed == [("remotive", "r-1")]
    assert report.job_postings_reactivated == [("remotive", "r-2")]
    assert repo.job_postings[("remotive", "r-1")]["last_seen_at"] == t1
    assert repo.job_postings[("remotive", "r-2")]["last_seen_at"] == t1
    assert repo.job_postings[("remotive", "r-2")]["is_active"] is True
    assert len(repo.job_postings) == 2


def test_source_scoped_expiry_and_grace_window() -> None:
    t_old = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
    t_recent = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)
    t_now = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)

    repo = InMemoryCoreRepository(
        [
            _stg(1, "greenhouse", "gh-old", t_old),
            _stg(2, "greenhouse", "gh-recent", t_recent),
            _stg(3, "remotive", "rem-old", t_old),
        ]
    )
    CoreLoader(repo).run(dry_run=False)

    # Complete observation for greenhouse only sees "gh-keep" (new); gh-old >=14d expires, gh-recent <14d protected
    repo.staging_rows = [_stg(4, "greenhouse", "gh-keep", t_now)]
    observations = {
        "greenhouse": SourceObservation(
            source_name="greenhouse",
            completeness=RunCompleteness.COMPLETE,
            observed_job_ids={"gh-keep"},
            observed_at=t_now,
        )
    }
    report = CoreLoader(repo).run(
        dry_run=False,
        source_observations=observations,
        lifecycle_config=LifecycleConfig(expiry_after_days=14),
    )

    assert report.job_postings_expired == [("greenhouse", "gh-old")]
    assert repo.job_postings[("greenhouse", "gh-old")]["is_active"] is False
    # Within 14-day grace window -> protected
    assert repo.job_postings[("greenhouse", "gh-recent")]["is_active"] is True
    # Other source ("remotive") untouched
    assert repo.job_postings[("remotive", "rem-old")]["is_active"] is True


@pytest.mark.parametrize(
    "completeness,observed_ids",
    [
        (RunCompleteness.PARTIAL, {"gh-1"}),
        (RunCompleteness.FAILED, {"gh-1"}),
        (RunCompleteness.RATE_LIMITED, {"gh-1"}),
        (RunCompleteness.TRUNCATED, {"gh-1"}),
        (RunCompleteness.CAPPED, {"gh-1"}),
        (RunCompleteness.EMPTY, set()),
        (RunCompleteness.COMPLETE, set()),
    ],
)
def test_incomplete_or_empty_runs_never_expire_jobs(
    completeness: RunCompleteness, observed_ids: set[str]
) -> None:
    t_old = datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc)
    t_now = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)

    repo = InMemoryCoreRepository([_stg(1, "greenhouse", "gh-missing", t_old)])
    CoreLoader(repo).run(dry_run=False)

    repo.staging_rows = []
    report = CoreLoader(repo).run(
        dry_run=False,
        source_observations={
            "greenhouse": SourceObservation(
                source_name="greenhouse",
                completeness=completeness,
                observed_job_ids=observed_ids,
                observed_at=t_now,
            )
        },
        lifecycle_config=LifecycleConfig(expiry_after_days=14),
    )

    assert report.job_postings_expired == []
    assert len(report.job_postings_protected_from_expiry) == 1
    assert repo.job_postings[("greenhouse", "gh-missing")]["is_active"] is True


def test_orchestrator_tracks_complete_capped_empty_and_rate_limited_runs() -> None:
    class StubConnector(SourceConnector):
        def __init__(self, name: str, items: list[RawJobRecord] | Exception) -> None:
            self.source_name = name
            self._items = items

        def fetch_raw_jobs(self):
            if isinstance(self._items, Exception):
                raise self._items
            return self._items

    now = datetime(2026, 11, 30, tzinfo=timezone.utc)
    raws = [
        RawJobRecord(
            source_name="lever",
            source_job_id=f"id-{i}",
            raw_payload={"text": "Eng", "company": "Co", "hostedUrl": f"https://jobs.lever.co/co/{i}"},
            fetched_at=now,
        )
        for i in range(3)
    ]

    summary = ETLOrchestrator(
        staging_writer=InMemoryStagingWriter(),
        max_records_per_source=2,
    ).run(
        [
            StubConnector("lever", raws),  # 3 > cap 2 -> CAPPED
            StubConnector("greenhouse", []),  # 0 -> EMPTY
            StubConnector("remotive", ConnectorHttpError("429", status_code=429)),  # RATE_LIMITED
        ]
    )

    by_src = {log.source_name: log for log in summary.run.source_logs}
    assert by_src["lever"].status == SourceLogStatus.SUCCESS
    assert by_src["lever"].completeness == RunCompleteness.CAPPED
    assert by_src["greenhouse"].completeness == RunCompleteness.EMPTY
    assert by_src["remotive"].status == SourceLogStatus.FAILED
    assert by_src["remotive"].completeness == RunCompleteness.RATE_LIMITED


def test_transaction_failure_prevents_partial_lifecycle_commit() -> None:
    t0 = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
    repo = InMemoryCoreRepository([_stg(1, "remotive", "r-1", t0)])
    CoreLoader(repo).run(dry_run=False)

    mock_conn = MagicMock()
    mock_conn.transaction.return_value.__enter__.side_effect = RuntimeError("DB failure")
    repo.staging_rows = [_stg(2, "remotive", "r-1", t0 + timedelta(days=5))]

    with pytest.raises(RuntimeError, match="DB failure"):
        CoreLoader(repo, conn=mock_conn).run(dry_run=False)

    # last_seen_at must remain unchanged on failed transaction entry
    assert repo.job_postings[("remotive", "r-1")]["last_seen_at"] == t0


def test_deterministic_lifecycle_simulation_report() -> None:
    """Offline simulation covering all required Phase 17.2 lifecycle scenarios."""
    t_old = datetime(2026, 11, 1, 0, 0, tzinfo=timezone.utc)
    t_now = datetime(2026, 11, 30, 0, 0, tzinfo=timezone.utc)

    repo = InMemoryCoreRepository(
        [
            _stg(1, "greenhouse", "gh-active-reseen", t_old),
            _stg(2, "greenhouse", "gh-inactive-reseen", t_old),
            _stg(3, "greenhouse", "gh-missing-complete", t_old),
            _stg(4, "lever", "lv-missing-capped", t_old),
            _stg(5, "remotive", "rem-missing-failed", t_old),
            _stg(6, "arbeitnow", "arb-missing-empty", t_old),
        ]
    )
    CoreLoader(repo).run(dry_run=False)
    repo.job_postings[("greenhouse", "gh-inactive-reseen")]["is_active"] = False

    # Day 2 staging: re-observed jobs + 1 brand-new job
    repo.staging_rows = [
        _stg(7, "greenhouse", "gh-active-reseen", t_now),
        _stg(8, "greenhouse", "gh-inactive-reseen", t_now),
        _stg(9, "greenhouse", "gh-new-insert", t_now),
    ]

    observations = {
        "greenhouse": SourceObservation(
            source_name="greenhouse",
            completeness=RunCompleteness.COMPLETE,
            observed_job_ids={"gh-active-reseen", "gh-inactive-reseen", "gh-new-insert"},
            observed_at=t_now,
        ),
        "lever": SourceObservation(
            source_name="lever",
            completeness=RunCompleteness.CAPPED,
            observed_job_ids={"lv-other"},
            observed_at=t_now,
        ),
        "remotive": SourceObservation(
            source_name="remotive",
            completeness=RunCompleteness.FAILED,
            observed_job_ids=set(),
            observed_at=t_now,
        ),
        "arbeitnow": SourceObservation(
            source_name="arbeitnow",
            completeness=RunCompleteness.EMPTY,
            observed_job_ids=set(),
            observed_at=t_now,
        ),
    }

    report = CoreLoader(repo).run(
        dry_run=True,  # zero writes in simulation
        source_observations=observations,
        lifecycle_config=LifecycleConfig(expiry_after_days=14),
    )

    assert [j.source_job_id for j in report.job_postings_inserted] == ["gh-new-insert"]
    assert report.job_postings_refreshed == [("greenhouse", "gh-active-reseen")]
    assert report.job_postings_reactivated == [("greenhouse", "gh-inactive-reseen")]
    assert report.job_postings_expired == [("greenhouse", "gh-missing-complete")]
    protected_ids = {(s, j) for s, j, _ in report.job_postings_protected_from_expiry}
    assert protected_ids == {
        ("lever", "lv-missing-capped"),
        ("remotive", "rem-missing-failed"),
        ("arbeitnow", "arb-missing-empty"),
    }
    actions = {(d.source_job_id, d.action) for d in report.lifecycle_decisions}
    assert ("gh-new-insert", "insert") in actions
    assert ("gh-active-reseen", "refresh") in actions
    assert ("gh-inactive-reseen", "reactivate") in actions
    assert ("gh-missing-complete", "expire") in actions
    assert ("lv-missing-capped", "protected") in actions
    assert ("rem-missing-failed", "protected") in actions
    assert ("arb-missing-empty", "protected") in actions

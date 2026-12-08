"""Regression tests for Phase 26 daily job collection, incremental updates, safety gates, and lifecycle thresholds."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
import yaml

from app.connectors.base import InMemorySourceConnector, SourceConnector
from app.connectors.http_client import ConnectorHttpError, PoliteHttpClient
from app.core_loader.loader import CoreLoader
from app.core_loader.models import LifecycleConfig, SourceObservation
from app.core_loader.repository import InMemoryCoreRepository
from app.models.enums import ETLRunStatus, RunCompleteness, SourceLogStatus
from app.models.raw import RawJobRecord
from app.pipeline import daily_collection
from app.pipeline.daily_collection import (
    DailyCollectionConfig,
    execute_daily_collection,
    format_markdown_step_summary,
)
from app.staging.writer import InMemoryStagingWriter


class _BrokenConnector(SourceConnector):
    source_name = "broken_source"

    def fetch_raw_jobs(self):
        raise ConnectorHttpError("Upstream HTTP 503", status_code=503)


def _raw_job(
    source_name: str,
    source_job_id: str,
    *,
    title: str = "Senior Backend Engineer",
    company: str = "AcmeTech",
    location: str = "Berlin, Germany",
    description: str = "Build scalable Python and PostgreSQL services.",
    url: str = "https://jobs.example.com/1",
    work_mode: str = "hybrid",
    employment_type: str = "Full-time",
    salary: str | None = "$140,000 - $170,000 per year",
    tags: list[str] | None = None,
    fetched_at: datetime | None = None,
) -> RawJobRecord:
    payload: dict = {
        "title": title,
        "company_name": company,
        "location": location,
        "description": description,
        "url": url,
        "work_mode": work_mode,
        "employment_type": employment_type,
        "tags": tags if tags is not None else ["Python", "PostgreSQL"],
    }
    if salary is not None:
        payload["salary"] = salary
    return RawJobRecord(
        source_name=source_name,
        source_job_id=source_job_id,
        raw_payload=payload,
        fetched_at=fetched_at or datetime(2026, 12, 8, 2, 0, tzinfo=timezone.utc),
    )


def test_incremental_insert_update_idempotency_and_missing_field_protection() -> None:
    t0 = datetime(2026, 12, 1, 2, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 12, 2, 2, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 3, 2, 0, tzinfo=timezone.utc)

    repo = InMemoryCoreRepository(supports_job_url=True)
    cfg = DailyCollectionConfig(dry_run=False, enable_expiry=False, verify_url_sample_limit=0)

    # Run 1: Initial insertion
    _, rep1 = execute_daily_collection(
        connectors=[InMemorySourceConnector("greenhouse", [_raw_job("greenhouse", "g-1", fetched_at=t0)])],
        staging_writer=InMemoryStagingWriter(),
        core_repo=repo,
        config=cfg,
    )
    assert rep1["totals"]["new_jobs_inserted"] == 1
    assert rep1["totals"]["existing_jobs_updated"] == 0
    row = repo.job_postings[("greenhouse", "g-1")]
    assert row["first_seen_at"] == t0
    assert row["last_seen_at"] == t0
    assert row["description"] == "Build scalable Python and PostgreSQL services."
    assert row["salary_min"] == Decimal("140000")

    # Run 2: Identical payload re-observed -> idempotent refresh, 0 duplicates, first_seen_at preserved
    _, rep2 = execute_daily_collection(
        connectors=[InMemorySourceConnector("greenhouse", [_raw_job("greenhouse", "g-1", fetched_at=t1)])],
        staging_writer=InMemoryStagingWriter(),
        core_repo=repo,
        config=cfg,
    )
    assert rep2["totals"]["new_jobs_inserted"] == 0
    assert rep2["totals"]["existing_jobs_updated"] == 0
    assert rep2["totals"]["existing_jobs_refreshed"] == 1
    assert len(repo.job_postings) == 1
    assert repo.job_postings[("greenhouse", "g-1")]["first_seen_at"] == t0
    assert repo.job_postings[("greenhouse", "g-1")]["last_seen_at"] == t1

    # Run 3: Source sends richer title BUT empty description, missing salary, XX location, unknown mode!
    # Title should update, while good description, salary, location, work_mode MUST be protected!
    degraded_update = _raw_job(
        "greenhouse",
        "g-1",
        title="Staff Backend Engineer",
        description="",
        location="",
        work_mode="",
        employment_type="",
        salary=None,
        tags=["Kubernetes"],
        fetched_at=t2,
    )
    _, rep3 = execute_daily_collection(
        connectors=[InMemorySourceConnector("greenhouse", [degraded_update])],
        staging_writer=InMemoryStagingWriter(),
        core_repo=repo,
        config=cfg,
    )
    assert rep3["totals"]["new_jobs_inserted"] == 0
    assert rep3["totals"]["existing_jobs_updated"] == 1
    updated_row = repo.job_postings[("greenhouse", "g-1")]
    assert updated_row["title"] == "Staff Backend Engineer"
    assert updated_row["description"] == "Build scalable Python and PostgreSQL services."
    assert updated_row["salary_min"] == Decimal("140000")
    assert updated_row["work_mode"] == "hybrid"
    assert updated_row["employment_type"] == "Full-time"
    assert updated_row["first_seen_at"] == t0
    assert updated_row["last_seen_at"] == t2
    # New skill Kubernetes should be appended without deleting Python/PostgreSQL
    assert len(repo.job_skills) >= 3


def test_consecutive_missing_run_threshold_and_live_verification_protection() -> None:
    t0 = datetime(2026, 11, 1, 2, 0, tzinfo=timezone.utc)
    t_old_check = datetime(2026, 11, 20, 2, 0, tzinfo=timezone.utc)
    repo = InMemoryCoreRepository(supports_job_url=True)

    # Seed 3 distinct jobs in greenhouse at t0 (distinct titles so dedup_hashes don't collide)
    cfg_init = DailyCollectionConfig(dry_run=False, enable_expiry=False, verify_url_sample_limit=0)
    execute_daily_collection(
        connectors=[
            InMemorySourceConnector(
                "greenhouse",
                [
                    _raw_job("greenhouse", "gh-vanish", title="Backend Engineer", url="https://jobs.example.com/vanish", fetched_at=t0),
                    _raw_job("greenhouse", "gh-live", title="Frontend Engineer", company="BetaCorp", url="https://jobs.example.com/live", fetched_at=t0),
                    _raw_job("greenhouse", "gh-keep", title="Data Engineer", company="GammaCorp", url="https://jobs.example.com/keep", fetched_at=t0),
                ],
            )
        ],
        staging_writer=InMemoryStagingWriter(),
        core_repo=repo,
        config=cfg_init,
    )

    cfg_expiry = DailyCollectionConfig(
        dry_run=False,
        enable_expiry=True,
        consecutive_missing_threshold=3,
        expiry_after_days=14,
        verify_before_expiry=True,
        verify_url_sample_limit=0,
    )

    # Simulate only gh-keep observed across runs 1 & 2 (missing 1 and 2 times -> MUST NOT expire)
    for step in (1, 2):
        ts = t_old_check + timedelta(days=step)
        _, rep = execute_daily_collection(
            connectors=[
                InMemorySourceConnector(
                    "greenhouse",
                    [_raw_job("greenhouse", "gh-keep", title="Data Engineer", company="GammaCorp", url="https://jobs.example.com/keep", fetched_at=ts)],
                )
            ],
            staging_writer=InMemoryStagingWriter(),
            core_repo=repo,
            config=cfg_expiry,
        )
        assert rep["totals"]["expired_jobs_detected"] == 0
        assert rep["totals"]["jobs_deactivated"] == 0
        assert repo.job_postings[("greenhouse", "gh-vanish")]["consecutive_missing_runs"] == step
        assert repo.job_postings[("greenhouse", "gh-vanish")]["is_active"] is True

    # Run 3: threshold=3 reached! availability_checker says gh-live is still open, gh-vanish is 404/closed
    def _avail(url: str | None) -> bool | None:
        if url and "live" in url:
            return True
        return False

    ts3 = t_old_check + timedelta(days=3)
    _, rep3 = execute_daily_collection(
        connectors=[
            InMemorySourceConnector(
                "greenhouse",
                [_raw_job("greenhouse", "gh-keep", title="Data Engineer", company="GammaCorp", url="https://jobs.example.com/keep", fetched_at=ts3)],
            )
        ],
        staging_writer=InMemoryStagingWriter(),
        core_repo=repo,
        config=cfg_expiry,
        availability_checker=_avail,
    )
    assert rep3["totals"]["expired_jobs_detected"] == 1
    assert rep3["totals"]["jobs_deactivated"] == 1
    assert rep3["totals"]["expiry_verification_live_protected"] == 1
    assert repo.job_postings[("greenhouse", "gh-vanish")]["is_active"] is False
    assert repo.job_postings[("greenhouse", "gh-vanish")]["expired_at"] is not None
    # Live-verified job stayed active!
    assert repo.job_postings[("greenhouse", "gh-live")]["is_active"] is True


def test_failed_and_partial_runs_do_not_increment_missing_or_expire() -> None:
    t0 = datetime(2026, 11, 1, 2, 0, tzinfo=timezone.utc)
    t_now = datetime(2026, 12, 1, 2, 0, tzinfo=timezone.utc)
    repo = InMemoryCoreRepository(supports_job_url=True)

    execute_daily_collection(
        connectors=[
            InMemorySourceConnector("broken_source", [_raw_job("broken_source", "b-1", title="Security Engineer", company="SecCo", fetched_at=t0)]),
            InMemorySourceConnector("ashby", [_raw_job("ashby", "a-1", title="Platform Engineer", company="PlatCo", fetched_at=t0)]),
        ],
        staging_writer=InMemoryStagingWriter(),
        core_repo=repo,
        config=DailyCollectionConfig(dry_run=False, enable_expiry=False, verify_url_sample_limit=0),
    )

    cfg_expiry = DailyCollectionConfig(
        dry_run=False,
        enable_expiry=True,
        consecutive_missing_threshold=1,
        expiry_after_days=1,
        verify_url_sample_limit=0,
    )
    _, rep = execute_daily_collection(
        connectors=[
            _BrokenConnector(),
            InMemorySourceConnector("ashby", [_raw_job("ashby", "a-1", title="Platform Engineer", company="PlatCo", fetched_at=t_now)]),
        ],
        staging_writer=InMemoryStagingWriter(),
        core_repo=repo,
        config=cfg_expiry,
    )

    assert rep["run_status"] == ETLRunStatus.PARTIAL_SUCCESS.value
    assert rep["totals"]["expired_jobs_detected"] == 0
    assert repo.job_postings[("broken_source", "b-1")]["is_active"] is True
    assert repo.job_postings[("broken_source", "b-1")]["consecutive_missing_runs"] == 0


def test_http_client_bounded_backoff_jitter_and_retry_count_tracking() -> None:
    sleeps: list[float] = []
    attempts = {"n": 0}

    def _handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] <= 2:
            return httpx.Response(503, text="service unavailable")
        return httpx.Response(200, json={"jobs": []})

    client = httpx.Client(transport=httpx.MockTransport(_handler))
    http = PoliteHttpClient(
        max_retries=3,
        backoff_base_seconds=10.0,
        max_backoff_seconds=15.0,
        min_request_interval_seconds=0.0,
        jitter_ratio=0.2,
        rand_fn=lambda: 1.0,  # +20% jitter deterministic
        sleep_fn=sleeps.append,
        client=client,
    )
    data = http.get_json("https://api.example.com/jobs")
    assert data == {"jobs": []}
    assert http.retry_count == 2
    # Attempt 0: 10.0 * 1.2 = 12.0; Attempt 1: min(20.0, 15.0) * 1.2 = 18.0 (bounded base to 15.0)
    assert sleeps == [12.0, 18.0]


def test_collection_report_contains_all_required_fields_and_redacts_secrets() -> None:
    class _SecretFailingConnector(SourceConnector):
        source_name = "secret_broken"

        def fetch_raw_jobs(self):
            raise RuntimeError("connect failed postgresql://user:supersecret@db.host/neondb")

    repo = InMemoryCoreRepository(supports_job_url=True)
    raws = [
        _raw_job("greenhouse", "g-tech", title="Software Engineer"),
        _raw_job("greenhouse", "g-nontech", title="Account Executive"),
        _raw_job("greenhouse", "g-unknown", title="Deployment Strategist", work_mode="unknown"),
    ]
    _, report = execute_daily_collection(
        connectors=[InMemorySourceConnector("greenhouse", raws), _SecretFailingConnector()],
        staging_writer=InMemoryStagingWriter(),
        core_repo=repo,
        config=DailyCollectionConfig(
            dry_run=True,
            exclude_unknown_roles=True,
            verify_url_sample_limit=5,
        ),
        availability_checker=lambda _url: True,
        run_id="test-run-26",
    )

    assert report["run_id"] == "test-run-26"
    assert "execution_timestamp" in report
    assert report["totals"]["new_jobs_inserted"] == 1
    assert report["totals"]["non_technical_exclusions"] == 1
    assert report["totals"]["unknown_role_exclusions"] == 1
    assert report["totals"]["url_verification"]["verified_open"] == 1
    assert "supersecret" not in json.dumps(report)
    assert "user:***@db.host" in json.dumps(report["sources"]["secret_broken"]["errors"])
    md = format_markdown_step_summary(report)
    assert "Daily Job Collection Summary" in md
    assert "test-run-26" in md


def test_cli_safety_gates_and_advisory_lock_concurrency_protection(monkeypatch: pytest.MonkeyPatch) -> None:
    # 1. --live without --confirm-live rejected (exit 2)
    assert daily_collection.main(["--live"]) == 2

    # 2. Scheduled trigger without --live --confirm-live rejected (exit 2)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    assert daily_collection.main(["--require-live-if-scheduled"]) == 2
    monkeypatch.delenv("GITHUB_EVENT_NAME", raising=False)

    # 3. Advisory lock already held -> aborts cleanly with exit code 3 without executing pipeline
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/neondb")
    mock_cur = MagicMock()
    mock_cur.fetchone.return_value = (False,)
    mock_cur.__enter__.return_value = mock_cur
    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value = mock_cur

    with patch("app.pipeline.daily_collection.build_enabled_connectors", return_value=[]):
        with patch("psycopg.connect", return_value=mock_conn):
            rc = daily_collection.main(["--live", "--confirm-live"])
    assert rc == 3


def test_daily_collection_github_workflow_safety_contract() -> None:
    wf_path = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "daily-job-collection.yml"
    wf = yaml.safe_load(wf_path.read_text(encoding="utf-8"))

    # PyYAML parses bare `on` key as boolean True in YAML 1.1; handle both safely
    triggers = wf.get("on") if "on" in wf else wf.get(True)
    assert triggers["schedule"] == [{"cron": "0 */6 * * *"}]
    assert "workflow_dispatch" in triggers
    assert triggers["workflow_dispatch"]["inputs"]["dry_run"]["default"] is True
    assert wf["permissions"] == {"contents": "read"}
    assert wf["concurrency"]["group"] == "daily-job-collection"
    assert wf["concurrency"]["cancel-in-progress"] is False

    job = wf["jobs"]["daily-job-collection"]
    assert "ENABLE_DAILY_JOB_COLLECTION == 'true'" in job["if"]
    assert "workflow_dispatch" in job["if"]
    assert "ALLOW_MANUAL_LIVE_COLLECTION" not in job["if"]
    assert job["timeout-minutes"] >= 20
    assert triggers["workflow_dispatch"]["inputs"]["enable_expiry"]["default"] is False

    gate_step = next(s for s in job["steps"] if s["name"] == "Validate execution safety gates")
    assert gate_step["env"]["ENABLE_DAILY"] == "${{ vars.ENABLE_DAILY_JOB_COLLECTION }}"
    assert gate_step["env"]["ALLOW_MANUAL_LIVE"] == "${{ vars.ALLOW_MANUAL_LIVE_COLLECTION }}"
    gate_script = gate_step["run"]
    assert 'if [ "$ALLOW_MANUAL_LIVE" != "true" ]' in gate_script
    assert 'if [ "$CONFIRM_LIVE_INPUT" != "LIVE_COLLECTION_CONFIRMED" ]' in gate_script
    assert 'if [ "$ENABLE_DAILY" != "true" ]' in gate_script

    full_text = wf_path.read_text(encoding="utf-8")
    assert "LIVE_COLLECTION_CONFIRMED" in full_text
    assert "--require-live-if-scheduled" in full_text
    assert "analytics_loader" not in full_text


def _evaluate_workflow_gate(
    *,
    event_name: str,
    enable_daily: str,
    allow_manual_live: str,
    dry_run: bool,
    confirm_live: str,
    has_db_secret: bool = True,
) -> tuple[bool, str]:
    """Mirror the exact job-level `if:` + `Validate execution safety gates` rules in daily-job-collection.yml."""
    job_runs = event_name == "workflow_dispatch" or enable_daily == "true"
    if not job_runs:
        return False, "skipped_by_job_if"
    if not has_db_secret:
        return False, "missing_db_secret"
    if event_name == "schedule":
        if enable_daily != "true":
            return False, "scheduled_disabled"
        return True, "scheduled_live"
    if event_name == "workflow_dispatch" and not dry_run:
        if allow_manual_live != "true":
            return False, "manual_live_disabled"
        if confirm_live != "LIVE_COLLECTION_CONFIRMED":
            return False, "missing_confirmation"
        return True, "manual_live"
    return True, "manual_dry_run"


def test_workflow_permission_separation_matrix() -> None:
    wf_path = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "daily-job-collection.yml"
    wf = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
    triggers = wf.get("on") if "on" in wf else wf.get(True)
    job = wf["jobs"]["daily-job-collection"]

    # Verify YAML actually matches the 7-case contract rules
    assert triggers["schedule"] == [{"cron": "0 */6 * * *"}]
    assert triggers["workflow_dispatch"]["inputs"]["dry_run"]["default"] is True
    assert triggers["workflow_dispatch"]["inputs"]["enable_expiry"]["default"] is False
    assert job["if"] == "${{ github.event_name == 'workflow_dispatch' || vars.ENABLE_DAILY_JOB_COLLECTION == 'true' }}"

    # 1. Manual dry-run works with both variables false
    ok, mode = _evaluate_workflow_gate(
        event_name="workflow_dispatch",
        enable_daily="false",
        allow_manual_live="false",
        dry_run=True,
        confirm_live="",
    )
    assert (ok, mode) == (True, "manual_dry_run")

    # 2. Manual live execution is blocked when manual approval variable is false (even if scheduled var is true!)
    ok, reason = _evaluate_workflow_gate(
        event_name="workflow_dispatch",
        enable_daily="true",
        allow_manual_live="false",
        dry_run=False,
        confirm_live="LIVE_COLLECTION_CONFIRMED",
    )
    assert (ok, reason) == (False, "manual_live_disabled")

    # 3. Manual live execution requires BOTH explicit manual approval AND exact confirmation
    ok_no_confirm, reason_no_confirm = _evaluate_workflow_gate(
        event_name="workflow_dispatch",
        enable_daily="false",
        allow_manual_live="true",
        dry_run=False,
        confirm_live="wrong",
    )
    assert (ok_no_confirm, reason_no_confirm) == (False, "missing_confirmation")

    ok_live, mode_live = _evaluate_workflow_gate(
        event_name="workflow_dispatch",
        enable_daily="false",
        allow_manual_live="true",
        dry_run=False,
        confirm_live="LIVE_COLLECTION_CONFIRMED",
    )
    assert (ok_live, mode_live) == (True, "manual_live")

    # 4. Scheduled collection is blocked when scheduled variable is false (even if manual var is true!)
    ok_sched_off, reason_sched_off = _evaluate_workflow_gate(
        event_name="schedule",
        enable_daily="false",
        allow_manual_live="true",
        dry_run=False,
        confirm_live="",
    )
    assert (ok_sched_off, reason_sched_off) == (False, "skipped_by_job_if")

    # 5. Scheduled collection is permitted only when scheduled variable is true
    ok_sched_on, mode_sched_on = _evaluate_workflow_gate(
        event_name="schedule",
        enable_daily="true",
        allow_manual_live="false",
        dry_run=False,
        confirm_live="",
    )
    assert (ok_sched_on, mode_sched_on) == (True, "scheduled_live")

    # 6. Manual live execution does not activate scheduled collection (`ALLOW_MANUAL_LIVE` absent from schedule gate)
    gate_step = next(s for s in job["steps"] if s["name"] == "Validate execution safety gates")
    schedule_branch = gate_step["run"].split('elif [ "$EVENT_NAME" = "workflow_dispatch" ]')[0]
    assert "ALLOW_MANUAL_LIVE" not in schedule_branch

    # 7. Lifecycle expiry stays disabled by default
    assert triggers["workflow_dispatch"]["inputs"]["enable_expiry"]["default"] is False


class _RecordingStagingWriter(InMemoryStagingWriter):
    def __init__(self, event_log: list[str] | None = None) -> None:
        super().__init__()
        self.events = event_log if event_log is not None else []
        self.recorded_runs: list = []

    def write_batch(self, valid_records, rejected_records) -> int:
        self.events.append("staging_write")
        return super().write_batch(valid_records, rejected_records)

    def record_run(self, run) -> None:
        self.events.append(f"record_run:{run.status.value}")
        self.recorded_runs.append(run)
        super().record_run(run)


class _FailingCoreRepo(InMemoryCoreRepository):
    def __init__(self, event_log: list[str]) -> None:
        super().__init__()
        self.events = event_log
        self.should_fail = True

    def insert_job_postings_batch(self, payloads, *, batch_size: int = 250):
        self.events.append("core_insert_attempt")
        if self.should_fail:
            raise RuntimeError("Simulated DB error postgresql://user:TOP_SECRET@db.example/neondb")
        return super().insert_job_postings_batch(payloads, batch_size=batch_size)


def test_persist_live_run_orders_core_before_run_history_and_handles_failure_rollback() -> None:
    from app.core_loader.models import StagingRowInput
    from app.pipeline.daily_collection import _persist_live_run
    from app.pipeline.orchestrator import ETLOrchestrator
    from app.pipeline.runner import build_source_observations

    events: list[str] = []
    conn = MagicMock()
    staged_mem = InMemoryStagingWriter()
    orchestrator = ETLOrchestrator(staging_writer=staged_mem)
    connector = InMemorySourceConnector("greenhouse", [_raw_job("greenhouse", "gh-101")])
    summary = orchestrator.run([connector], pipeline_name="daily_job_collection")
    observations = build_source_observations(summary)

    # 1. Failed CoreLoader promotion must roll back, record FAILED run_history, and mark source_logs FAILED
    failing_writer = _RecordingStagingWriter(events)
    failing_repo = _FailingCoreRepo(events)
    failing_repo.staging_rows = [
        StagingRowInput(
            stg_id=1,
            source_name=r.source_name,
            source_job_id=r.source_job_id,
            raw_payload=r.raw_payload,
            fetched_at=r.fetched_at,
            status=r.status.value,
        )
        for r in staged_mem.staging_records
    ]
    cfg = DailyCollectionConfig(dry_run=False, enable_expiry=False)
    lifecycle = LifecycleConfig(reactivate_inactive=True, enable_expiry=False)

    with pytest.raises(RuntimeError, match="Simulated DB error"):
        _persist_live_run(
            conn=conn,
            staging_writer=failing_writer,
            core_repo=failing_repo,
            staged_mem=staged_mem,
            ingestion_summary=summary,
            observations=observations,
            lifecycle_config=lifecycle,
            cfg=cfg,
            availability_checker=None,
        )

    assert events == ["staging_write", "core_insert_attempt", "record_run:failed"]
    assert conn.rollback.called
    assert len(failing_repo.job_postings) == 0
    failed_run = failing_writer.recorded_runs[-1]
    assert failed_run.status == ETLRunStatus.FAILED
    assert failed_run.records_inserted == 0
    assert "core_publication_failed" in (failed_run.error_message or "")
    assert "TOP_SECRET" not in (failed_run.error_message or "")
    # Source collection status remains truthful (SUCCESS for healthy connector) even when publication failed
    assert all(s.status == SourceLogStatus.SUCCESS for s in failed_run.source_logs)

    # 2. Retry after rollback succeeds cleanly with zero duplicate jobs and records SUCCESS after CoreLoader
    events.clear()
    failing_repo.should_fail = False
    retry_writer = _RecordingStagingWriter(events)

    report_retry = _persist_live_run(
        conn=conn,
        staging_writer=retry_writer,
        core_repo=failing_repo,
        staged_mem=staged_mem,
        ingestion_summary=summary,
        observations=observations,
        lifecycle_config=lifecycle,
        cfg=cfg,
        availability_checker=None,
    )
    assert len(report_retry.job_postings_inserted) == 1
    assert len(failing_repo.job_postings) == 1
    assert events[-1] == "record_run:success"

    # 3. Second retry with identical payload updates/refreshes without creating duplicate jobs
    report_second = _persist_live_run(
        conn=conn,
        staging_writer=retry_writer,
        core_repo=failing_repo,
        staged_mem=staged_mem,
        ingestion_summary=summary,
        observations=observations,
        lifecycle_config=lifecycle,
        cfg=cfg,
        availability_checker=None,
    )
    assert len(report_second.job_postings_inserted) == 0
    assert len(failing_repo.job_postings) == 1


def test_persist_live_run_distinguishes_partial_success_and_total_collection_failure() -> None:
    from app.core_loader.models import StagingRowInput
    from app.pipeline.daily_collection import _persist_live_run
    from app.pipeline.orchestrator import ETLOrchestrator
    from app.pipeline.runner import build_source_observations

    conn = MagicMock()
    cfg = DailyCollectionConfig(dry_run=False, enable_expiry=False)
    lifecycle = LifecycleConfig(reactivate_inactive=True, enable_expiry=False)

    # Partial collection + successful promotion
    staged_partial = InMemoryStagingWriter()
    orch_partial = ETLOrchestrator(staging_writer=staged_partial)
    healthy = InMemorySourceConnector("greenhouse", [_raw_job("greenhouse", "gh-202")])
    partial_summary = orch_partial.run([healthy, _BrokenConnector()], pipeline_name="daily_job_collection")
    partial_obs = build_source_observations(partial_summary)

    writer_partial = _RecordingStagingWriter()
    repo_partial = InMemoryCoreRepository()
    repo_partial.staging_rows = [
        StagingRowInput(
            stg_id=1,
            source_name=r.source_name,
            source_job_id=r.source_job_id,
            raw_payload=r.raw_payload,
            fetched_at=r.fetched_at,
            status=r.status.value,
        )
        for r in staged_partial.staging_records
    ]

    rep_partial = _persist_live_run(
        conn=conn,
        staging_writer=writer_partial,
        core_repo=repo_partial,
        staged_mem=staged_partial,
        ingestion_summary=partial_summary,
        observations=partial_obs,
        lifecycle_config=lifecycle,
        cfg=cfg,
        availability_checker=None,
    )
    assert len(rep_partial.job_postings_inserted) == 1
    assert writer_partial.recorded_runs[-1].status == ETLRunStatus.PARTIAL_SUCCESS

    # Total collection failure
    staged_failed = InMemoryStagingWriter()
    orch_failed = ETLOrchestrator(staging_writer=staged_failed)
    failed_summary = orch_failed.run([_BrokenConnector()], pipeline_name="daily_job_collection")
    failed_obs = build_source_observations(failed_summary)

    writer_failed = _RecordingStagingWriter()
    repo_failed = InMemoryCoreRepository()
    rep_failed = _persist_live_run(
        conn=conn,
        staging_writer=writer_failed,
        core_repo=repo_failed,
        staged_mem=staged_failed,
        ingestion_summary=failed_summary,
        observations=failed_obs,
        lifecycle_config=lifecycle,
        cfg=cfg,
        availability_checker=None,
    )
    assert len(rep_failed.job_postings_inserted) == 0
    assert writer_failed.recorded_runs[-1].status == ETLRunStatus.FAILED


def test_persist_live_run_rolls_back_core_when_record_run_fails_and_recovers_without_duplicates() -> None:
    from contextlib import contextmanager
    import copy

    from app.core_loader.models import StagingRowInput
    from app.pipeline.daily_collection import _persist_live_run
    from app.pipeline.orchestrator import ETLOrchestrator
    from app.pipeline.runner import build_source_observations

    class _TransactionalFakeConn:
        def __init__(self, repo: InMemoryCoreRepository) -> None:
            self._repo = repo
            self._tx_depth = 0
            self._snapshot = None
            self.rollback_calls = 0

        @contextmanager
        def transaction(self):
            is_outer = self._tx_depth == 0
            if is_outer:
                self._snapshot = copy.deepcopy(self._repo.job_postings)
            self._tx_depth += 1
            try:
                yield
            except Exception:
                if is_outer and self._snapshot is not None:
                    self._repo.job_postings = copy.deepcopy(self._snapshot)
                raise
            finally:
                self._tx_depth -= 1

        def rollback(self) -> None:
            self.rollback_calls += 1

    class _FailFirstRecordRunWriter(_RecordingStagingWriter):
        def __init__(self) -> None:
            super().__init__()
            self._calls = 0

        def record_run(self, run) -> None:
            self._calls += 1
            if self._calls == 1:
                raise RuntimeError("Transient etl_runs write error")
            super().record_run(run)

    staged_mem = InMemoryStagingWriter()
    orch = ETLOrchestrator(staging_writer=staged_mem)
    summary = orch.run(
        [InMemorySourceConnector("greenhouse", [_raw_job("greenhouse", "gh-303")])],
        pipeline_name="daily_job_collection",
    )
    observations = build_source_observations(summary)

    repo = InMemoryCoreRepository()
    repo.staging_rows = [
        StagingRowInput(
            stg_id=1,
            source_name=r.source_name,
            source_job_id=r.source_job_id,
            raw_payload=r.raw_payload,
            fetched_at=r.fetched_at,
            status=r.status.value,
        )
        for r in staged_mem.staging_records
    ]
    conn = _TransactionalFakeConn(repo)
    writer = _FailFirstRecordRunWriter()
    cfg = DailyCollectionConfig(dry_run=False, enable_expiry=False)
    lifecycle = LifecycleConfig(reactivate_inactive=True, enable_expiry=False)

    # 1. History write fails AFTER CoreLoader promotes inside outer tx -> CoreLoader rolls back cleanly!
    with pytest.raises(RuntimeError, match="Transient etl_runs write error"):
        _persist_live_run(
            conn=conn,
            staging_writer=writer,
            core_repo=repo,
            staged_mem=staged_mem,
            ingestion_summary=summary,
            observations=observations,
            lifecycle_config=lifecycle,
            cfg=cfg,
            availability_checker=None,
        )

    assert conn.rollback_calls >= 1
    assert len(repo.job_postings) == 0  # Zero orphaned production jobs without run history!
    fallback_run = writer.recorded_runs[-1]
    assert fallback_run.status == ETLRunStatus.FAILED
    assert fallback_run.records_inserted == 0
    assert fallback_run.source_logs[0].status == SourceLogStatus.SUCCESS

    # 2. Retry succeeds and commits exactly 1 production job + SUCCESS run history without duplicates
    retry_report = _persist_live_run(
        conn=conn,
        staging_writer=writer,
        core_repo=repo,
        staged_mem=staged_mem,
        ingestion_summary=summary,
        observations=observations,
        lifecycle_config=lifecycle,
        cfg=cfg,
        availability_checker=None,
    )
    assert len(retry_report.job_postings_inserted) == 1
    assert len(repo.job_postings) == 1
    assert writer.recorded_runs[-1].status == ETLRunStatus.SUCCESS

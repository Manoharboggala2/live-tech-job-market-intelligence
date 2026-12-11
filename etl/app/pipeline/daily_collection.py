"""Daily automated job collection entrypoint, structured reporting, and safety gates."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time
from typing import Any, Callable
import uuid

import httpx

from app.analytics_loader.snapshot import validate_database_url
from app.connectors.config import build_phase1_expansion_settings
from app.connectors.factory import build_enabled_connectors
from app.core.logging import get_etl_logger, redact_secrets
from app.core_loader.loader import CoreLoader
from app.core_loader.models import CoreLoadReport, LifecycleConfig, PlannedJobPosting, StagingRowInput
from app.core_loader.repository import CoreRepository, PsycopgCoreRepository
from app.models.enums import ETLRunStatus, SourceLogStatus
from app.models.staging import ETLRunRecord, ETLSourceLogRecord
from app.pipeline.alert_hook import run_post_etl_alert_evaluation
from app.pipeline.orchestrator import ETLOrchestrator, PipelineExecutionSummary
from app.pipeline.preflight import load_dotenv_into_env
from app.pipeline.runner import (
    FullPipelineResult,
    IntegratedPipelineRunner,
    ReadOnlyReconcilingCoreRepository,
    build_source_observations,
)
from app.staging.writer import InMemoryStagingWriter, PsycopgStagingWriter, StagingWriter

_DAILY_COLLECTION_ADVISORY_LOCK_KEY = 26_002_026

_CLOSED_BANNER_PHRASES: tuple[str, ...] = (
    "this job has expired",
    "no longer accepting applications",
    "no longer accepting",
    "job is closed",
    "position has been filled",
    "this position has been closed",
    "this job is no longer available",
    "this posting has closed",
    "nicht mehr verfügbar",
    "stelle ist besetzt",
    "anzeige ist abgelaufen",
)


@dataclass(frozen=True)
class DailyCollectionConfig:
    """Execution parameters for a daily collection run."""

    dry_run: bool = True
    enable_expiry: bool = False
    consecutive_missing_threshold: int = 3
    expiry_after_days: int = 14
    verify_before_expiry: bool = True
    exclude_unknown_roles: bool = True
    verify_url_sample_limit: int = 25
    batch_size: int = 250
    pipeline_name: str = "daily_job_collection"


def verify_application_url_open(
    url: str | None,
    *,
    client: httpx.Client | None = None,
    timeout_seconds: float = 10.0,
) -> bool | None:
    """Return True if URL shows open posting signals, False if dead/closed, None if inconclusive."""
    if not url or not url.lower().startswith(("http://", "https://")):
        return False
    owns_client = client is None
    http_client = client or httpx.Client(
        timeout=timeout_seconds,
        follow_redirects=True,
        headers={"User-Agent": "live-tech-job-market-intelligence-etl/0.2"},
    )
    try:
        resp = http_client.get(url)
        if resp.status_code in {404, 410}:
            return False
        if resp.status_code >= 400:
            return None
        no_script = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", resp.text or "", flags=re.I | re.S)
        visible = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", no_script)).strip().lower()
        for phrase in _CLOSED_BANNER_PHRASES:
            if phrase in visible:
                return False
        return True
    except Exception:
        return None
    finally:
        if owns_client:
            http_client.close()


def _sample_verify_candidate_urls(
    candidates: list[PlannedJobPosting],
    *,
    sample_limit: int,
    checker: Callable[[str | None], bool | None],
) -> dict[str, Any]:
    if sample_limit <= 0 or not candidates:
        return {"checked": 0, "verified_open": 0, "closed_or_invalid": 0, "inconclusive": 0, "by_source": {}}

    from collections import deque

    queues: dict[str, deque[PlannedJobPosting]] = defaultdict(deque)
    for item in candidates:
        queues[item.source_name].append(item)

    by_source: dict[str, Counter[str]] = defaultdict(Counter)
    checked = 0
    verified_open = 0
    closed_or_invalid = 0
    inconclusive = 0

    active_sources = deque(sorted(queues.keys()))
    while active_sources and checked < sample_limit:
        src = active_sources.popleft()
        q = queues[src]
        if not q:
            continue
        item = q.popleft()
        if q:
            active_sources.append(src)
        outcome = checker(item.job_url)
        checked += 1
        if outcome is True:
            verified_open += 1
            by_source[item.source_name]["verified_open"] += 1
        elif outcome is False:
            closed_or_invalid += 1
            by_source[item.source_name]["closed_or_invalid"] += 1
        else:
            inconclusive += 1
            by_source[item.source_name]["inconclusive"] += 1

    return {
        "checked": checked,
        "verified_open": verified_open,
        "closed_or_invalid": closed_or_invalid,
        "inconclusive": inconclusive,
        "by_source": {k: dict(v) for k, v in sorted(by_source.items())},
    }


def build_daily_collection_report(
    result: FullPipelineResult,
    *,
    run_id: str,
    started_at: datetime,
    finished_at: datetime,
    config: DailyCollectionConfig,
    url_verification: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble the Task 5 operational daily collection summary with redacted errors."""
    run = result.ingestion.run
    core = result.core
    duration_seconds = round(max(0.0, (finished_at - started_at).total_seconds()), 3)

    inserted_by_src = Counter(j.source_name for j in core.job_postings_inserted)
    updated_by_src = Counter(src for src, _sid in core.job_postings_updated)
    refreshed_by_src = Counter(src for src, _sid in core.job_postings_refreshed)
    reactivated_by_src = Counter(src for src, _sid in core.job_postings_reactivated)
    expired_by_src = Counter(src for src, _sid in core.job_postings_expired)

    same_dup_by_src: Counter[str] = Counter()
    cross_dup_by_src: Counter[str] = Counter()
    nontech_by_src: Counter[str] = Counter()
    unknown_excl_by_src: Counter[str] = Counter()
    for ex in core.excluded_records:
        if ex.reason.startswith("Confirmed same-source duplicate"):
            same_dup_by_src[ex.source_name] += 1
        elif ex.reason.startswith("Cross-source duplicate"):
            cross_dup_by_src[ex.source_name] += 1
        elif ex.reason.startswith("Excluded non-technical role"):
            nontech_by_src[ex.source_name] += 1
        elif ex.reason.startswith("Excluded unvetted unknown role"):
            unknown_excl_by_src[ex.source_name] += 1

    validated_by_src = Counter(rec.source_name for rec in result.ingestion.valid_records)
    url_ver = url_verification or {"checked": 0, "verified_open": 0, "closed_or_invalid": 0, "inconclusive": 0, "by_source": {}}
    url_by_src = url_ver.get("by_source", {})

    sources_report: dict[str, dict[str, Any]] = {}
    for src_log in run.source_logs:
        sname = src_log.source_name
        expired_cnt = expired_by_src[sname]
        deactivated_cnt = 0 if config.dry_run else expired_cnt
        src_errors = [redact_secrets(src_log.error_message)] if src_log.error_message else []
        sources_report[sname] = {
            "source_name": sname,
            "fetch_status": src_log.status.value,
            "completeness": src_log.completeness.value,
            "raw_postings_fetched": src_log.records_extracted,
            "schema_validation_count": validated_by_src[sname],
            "schema_rejected_count": src_log.records_rejected,
            "new_jobs_inserted": inserted_by_src[sname],
            "existing_jobs_updated": updated_by_src[sname],
            "existing_jobs_refreshed": refreshed_by_src[sname],
            "reactivated_jobs": reactivated_by_src[sname],
            "same_source_duplicates": same_dup_by_src[sname],
            "cross_source_duplicates": cross_dup_by_src[sname],
            "non_technical_exclusions": nontech_by_src[sname],
            "unknown_role_exclusions": unknown_excl_by_src[sname],
            "expired_jobs_detected": expired_cnt,
            "jobs_deactivated": deactivated_cnt,
            "url_verification": url_by_src.get(sname, {}),
            "errors": src_errors,
            "retry_count": src_log.retry_count,
        }

    total_expired = len(core.job_postings_expired)
    return {
        "run_id": run_id,
        "pipeline_name": config.pipeline_name,
        "execution_timestamp": started_at.isoformat(),
        "completed_at": finished_at.isoformat(),
        "duration_seconds": duration_seconds,
        "dry_run": config.dry_run,
        "run_status": run.status.value,
        "expiry_enabled": config.enable_expiry and not config.dry_run,
        "expiry_protected_reason": result.expiry_protected_reason,
        "totals": {
            "raw_postings_fetched": run.records_extracted,
            "schema_validation_count": len(result.ingestion.valid_records),
            "schema_rejected_count": run.records_rejected,
            "new_jobs_inserted": len(core.job_postings_inserted),
            "existing_jobs_updated": len(core.job_postings_updated),
            "existing_jobs_refreshed": len(core.job_postings_refreshed),
            "reactivated_jobs": len(core.job_postings_reactivated),
            "same_source_duplicates": core.same_source_duplicates_excluded,
            "cross_source_duplicates": core.cross_source_duplicates_excluded,
            "non_technical_exclusions": core.excluded_non_technical_count,
            "unknown_role_exclusions": core.unknown_role_excluded_count,
            "expired_jobs_detected": total_expired,
            "jobs_deactivated": 0 if config.dry_run else total_expired,
            "expiry_candidates_incremented": core.expiry_candidates_incremented,
            "expiry_verification_live_protected": core.expiry_verification_live_protected,
            "total_retry_count": sum(s.retry_count for s in run.source_logs),
            "url_verification": {k: v for k, v in url_ver.items() if k != "by_source"},
        },
        "sources": sources_report,
        "run_error": redact_secrets(run.error_message) if run.error_message else None,
    }


def _build_failed_promotion_run(
    run: ETLRunRecord,
    *,
    error: Exception,
) -> ETLRunRecord:
    """Build a failed ETLRunRecord when publication fails, preserving truthful source collection statuses."""
    safe_error = redact_secrets(f"core_publication_failed: {type(error).__name__}: {error}")
    finished_at = datetime.now(timezone.utc)
    preserved_sources = [
        ETLSourceLogRecord(
            source_name=src.source_name,
            start_timestamp=src.start_timestamp,
            end_timestamp=src.end_timestamp or finished_at,
            status=src.status,
            completeness=src.completeness,
            records_extracted=src.records_extracted,
            records_rejected=src.records_rejected,
            retry_count=src.retry_count,
            error_message=src.error_message,
        )
        for src in run.source_logs
    ]
    return ETLRunRecord(
        pipeline_name=run.pipeline_name,
        start_timestamp=run.start_timestamp,
        end_timestamp=finished_at,
        status=ETLRunStatus.FAILED,
        records_extracted=run.records_extracted,
        records_validated=run.records_validated,
        records_inserted=0,
        records_updated=0,
        records_rejected=run.records_rejected,
        error_message=safe_error,
        source_logs=preserved_sources,
    )


def _persist_live_run(
    *,
    conn: Any,
    staging_writer: StagingWriter,
    core_repo: CoreRepository,
    staged_mem: InMemoryStagingWriter,
    ingestion_summary: PipelineExecutionSummary,
    observations: dict[str, Any],
    lifecycle_config: LifecycleConfig,
    cfg: DailyCollectionConfig,
    availability_checker: Callable[[str | None], bool | None] | None,
) -> CoreLoadReport:
    """Persist staging rows, then atomically commit CoreLoader promotion + etl_runs history."""
    staging_writer.write_batch(staged_mem.staging_records, staged_mem.rejected_records)
    tx_ctx = conn.transaction() if (conn is not None and hasattr(conn, "transaction")) else nullcontext()
    try:
        with tx_ctx:
            core_report = CoreLoader(core_repo, conn=conn).run(
                dry_run=False,
                source_observations=observations,
                lifecycle_config=lifecycle_config,
                extract_skills_from_description=True,
                supplement_skills_from_description=False,
                batch_size=cfg.batch_size,
                normalize_roles=True,
                include_non_technical=False,
                include_unknown_roles=not cfg.exclude_unknown_roles,
                skip_same_source_duplicate_hashes=True,
                skip_cross_source_duplicates=True,
                prefer_ats_precedence=True,
                update_existing_changed_fields=True,
                availability_checker=availability_checker,
            )
            ingestion_summary.run.end_timestamp = datetime.now(timezone.utc)
            staging_writer.record_run(ingestion_summary.run)
    except Exception as exc:
        if conn is not None and hasattr(conn, "rollback"):
            try:
                conn.rollback()
            except Exception:
                pass
        failed_run = _build_failed_promotion_run(ingestion_summary.run, error=exc)
        try:
            staging_writer.record_run(failed_run)
        except Exception:
            logger.exception("Failed to record core_publication_failed run in etl_runs")
        raise

    return core_report


def execute_daily_collection(
    *,
    connectors: list[Any],
    staging_writer: StagingWriter,
    core_repo: CoreRepository,
    config: DailyCollectionConfig | None = None,
    conn: Any | None = None,
    availability_checker: Callable[[str | None], bool | None] | None = None,
    run_id: str | None = None,
) -> tuple[FullPipelineResult, dict[str, Any]]:
    """Run incremental daily collection cleanly through IntegratedPipelineRunner (analytics snapshot excluded)."""
    cfg = config or DailyCollectionConfig()
    effective_run_id = run_id or uuid.uuid4().hex[:16]
    started_at = datetime.now(timezone.utc)

    orchestrator = ETLOrchestrator(staging_writer=staging_writer, batch_size=cfg.batch_size)
    runner = IntegratedPipelineRunner(
        staging_writer=staging_writer,
        core_repo=core_repo,
        orchestrator=orchestrator,
        conn=conn,
    )

    result = runner.run(
        connectors,
        pipeline_name=cfg.pipeline_name,
        dry_run=cfg.dry_run,
        core_batch_size=cfg.batch_size,
        lifecycle_config=LifecycleConfig(
            reactivate_inactive=True,
            enable_expiry=cfg.enable_expiry and not cfg.dry_run,
            expiry_after_days=cfg.expiry_after_days,
            require_complete_run=True,
            consecutive_missing_threshold=cfg.consecutive_missing_threshold,
            verify_before_expiry=cfg.verify_before_expiry,
        ),
        extract_skills_from_description=True,
        supplement_skills_from_description=False,
        normalize_roles=True,
        include_non_technical=False,
        include_unknown_roles=not cfg.exclude_unknown_roles,
        skip_same_source_duplicate_hashes=True,
        skip_cross_source_duplicates=True,
        prefer_ats_precedence=True,
        update_existing_changed_fields=True,
        availability_checker=availability_checker,
        run_snapshot=False,
    )

    url_ver: dict[str, Any] | None = None
    if cfg.verify_url_sample_limit > 0 and availability_checker is not None:
        url_ver = _sample_verify_candidate_urls(
            result.core.job_postings_inserted,
            sample_limit=cfg.verify_url_sample_limit,
            checker=availability_checker,
        )

    finished_at = datetime.now(timezone.utc)
    report = build_daily_collection_report(
        result,
        run_id=effective_run_id,
        started_at=started_at,
        finished_at=finished_at,
        config=cfg,
        url_verification=url_ver,
    )
    return result, report


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Execute Phase 26 daily tech job collection pipeline.")
    parser.add_argument("--live", action="store_true", help="Request live Neon writes (requires --confirm-live).")
    parser.add_argument("--confirm-live", action="store_true", help="Explicit confirmation for live writes.")
    parser.add_argument(
        "--require-live-if-scheduled",
        action="store_true",
        help="Fail fast if executed from scheduled trigger without live confirmation.",
    )
    parser.add_argument("--enable-expiry", action="store_true", help="Enable conservative lifecycle expiry.")
    parser.add_argument("--missing-threshold", type=int, default=3, help="Consecutive complete missing runs required.")
    parser.add_argument("--expiry-days", type=int, default=14, help="Grace window days before expiry.")
    parser.add_argument("--verify-url-sample", type=int, default=25, help="Sample new candidate URLs to verify live.")
    parser.add_argument("--batch-size", type=int, default=250, help="SQL batch chunk size.")
    parser.add_argument("--report-path", default="", help="Optional path to write JSON collection report.")
    parser.add_argument("--step-summary-path", default="", help="Optional markdown summary path (e.g. GITHUB_STEP_SUMMARY).")
    return parser.parse_args(argv)


def format_markdown_step_summary(report: dict[str, Any]) -> str:
    """Format a concise credential-free Markdown summary of a daily collection report."""
    t = report.get("totals", {})
    lines = [
        "### Daily Job Collection Summary",
        f"- Run ID: `{report.get('run_id')}` | Status: **{report.get('run_status')}** | Dry-Run: `{report.get('dry_run')}` | Duration: `{report.get('duration_seconds')}s`",
        f"- Fetched: **{t.get('raw_postings_fetched', 0)}** | Validated: **{t.get('schema_validation_count', 0)}** | Inserted: **{t.get('new_jobs_inserted', 0)}** | Updated: **{t.get('existing_jobs_updated', 0)}** | Refreshed: **{t.get('existing_jobs_refreshed', 0)}**",
        f"- Same-Source Dups: **{t.get('same_source_duplicates', 0)}** | Cross-Source Dups: **{t.get('cross_source_duplicates', 0)}** | Non-Tech Excl: **{t.get('non_technical_exclusions', 0)}** | Unknown Excl: **{t.get('unknown_role_exclusions', 0)}**",
        f"- Expired Detected: **{t.get('expired_jobs_detected', 0)}** | Deactivated: **{t.get('jobs_deactivated', 0)}** | Retries: **{t.get('total_retry_count', 0)}**",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    logger = get_etl_logger("etl.daily_collection")
    load_dotenv_into_env()

    is_scheduled = os.environ.get("GITHUB_EVENT_NAME", "").strip().lower() == "schedule"
    live_requested = bool(args.live and args.confirm_live)
    if args.live and not args.confirm_live:
        logger.error("Refusing live execution without --confirm-live flag")
        return 2
    if args.require_live_if_scheduled and is_scheduled and not live_requested:
        logger.error("Scheduled run must never silently fall back to dry-run")
        return 2

    dry_run = not live_requested
    try:
        db_url = validate_database_url(os.environ.get("DATABASE_URL"))
    except ValueError as exc:
        logger.error("Collection pre-check failed: %s", type(exc).__name__)
        return 2

    cfg = DailyCollectionConfig(
        dry_run=dry_run,
        enable_expiry=bool(args.enable_expiry and not dry_run),
        consecutive_missing_threshold=max(1, args.missing_threshold),
        expiry_after_days=max(1, args.expiry_days),
        verify_before_expiry=True,
        exclude_unknown_roles=True,
        verify_url_sample_limit=max(0, args.verify_url_sample),
        batch_size=max(1, args.batch_size),
    )

    settings = build_phase1_expansion_settings()
    connectors = build_enabled_connectors(settings)

    import psycopg

    started_at = datetime.now(timezone.utc)
    run_id = uuid.uuid4().hex[:16]

    try:
        # Phase A: Fetch, normalize, validate, and stage in memory BEFORE opening DB connections
        # so multi-minute source intervals (e.g. Remotive 35s) never leave Neon PgBouncer idle.
        staged_mem = InMemoryStagingWriter()
        orchestrator = ETLOrchestrator(staging_writer=staged_mem, batch_size=cfg.batch_size)
        ingestion_summary = orchestrator.run(connectors, pipeline_name=cfg.pipeline_name)
        observations = build_source_observations(ingestion_summary)
        staged_inputs = [
            StagingRowInput(
                stg_id=idx,
                source_name=rec.source_name,
                source_job_id=rec.source_job_id,
                raw_payload=rec.raw_payload,
                fetched_at=rec.fetched_at,
                status=rec.status.value,
            )
            for idx, rec in enumerate(staged_mem.staging_records, start=1)
        ]

        effective_lifecycle = LifecycleConfig(
            reactivate_inactive=True,
            enable_expiry=cfg.enable_expiry and not dry_run,
            expiry_after_days=cfg.expiry_after_days,
            require_complete_run=True,
            consecutive_missing_threshold=cfg.consecutive_missing_threshold,
            verify_before_expiry=cfg.verify_before_expiry,
        )

        with httpx.Client(
            timeout=10.0,
            follow_redirects=True,
            headers={"User-Agent": settings.user_agent},
        ) as http_chk:
            def _check_url(u: str | None) -> bool | None:
                time.sleep(0.05)
                return verify_application_url_open(u, client=http_chk)

            with psycopg.connect(db_url, connect_timeout=15) as conn:
                if dry_run:
                    with conn.cursor() as cur:
                        cur.execute("BEGIN READ ONLY")
                        try:
                            backing_repo = PsycopgCoreRepository(conn)
                            ro_repo = ReadOnlyReconcilingCoreRepository(backing_repo, staged_inputs)
                            core_report = CoreLoader(ro_repo, conn=None).run(
                                dry_run=True,
                                source_observations=observations,
                                lifecycle_config=LifecycleConfig(
                                    reactivate_inactive=True,
                                    enable_expiry=False,
                                    expiry_after_days=cfg.expiry_after_days,
                                    require_complete_run=True,
                                    consecutive_missing_threshold=cfg.consecutive_missing_threshold,
                                    verify_before_expiry=cfg.verify_before_expiry,
                                ),
                                extract_skills_from_description=True,
                                supplement_skills_from_description=False,
                                batch_size=cfg.batch_size,
                                normalize_roles=True,
                                include_non_technical=False,
                                include_unknown_roles=not cfg.exclude_unknown_roles,
                                skip_same_source_duplicate_hashes=True,
                                skip_cross_source_duplicates=True,
                                prefer_ats_precedence=True,
                                update_existing_changed_fields=True,
                            )
                        finally:
                            cur.execute("ROLLBACK")
                    expiry_reason = "dry_run=True disables lifecycle expiry"
                else:
                    with conn.cursor() as cur:
                        cur.execute("SELECT pg_try_advisory_lock(%s)", (_DAILY_COLLECTION_ADVISORY_LOCK_KEY,))
                        acquired = bool(cur.fetchone()[0])
                    conn.rollback()
                    if not acquired:
                        logger.error("Another daily_job_collection instance holds the PostgreSQL advisory lock; aborting")
                        return 3
                    try:
                        staging_writer = PsycopgStagingWriter(conn)
                        core_repo = PsycopgCoreRepository(conn)
                        core_report = _persist_live_run(
                            conn=conn,
                            staging_writer=staging_writer,
                            core_repo=core_repo,
                            staged_mem=staged_mem,
                            ingestion_summary=ingestion_summary,
                            observations=observations,
                            lifecycle_config=effective_lifecycle,
                            cfg=cfg,
                            availability_checker=_check_url if cfg.enable_expiry else None,
                        )
                        expiry_reason = None
                        if core_report.persisted_changed_job_ids:
                            run_post_etl_alert_evaluation(
                                conn, core_report.persisted_changed_job_ids
                            )
                    finally:
                        conn.rollback()
                        with conn.cursor() as cur:
                            cur.execute("SELECT pg_advisory_unlock(%s)", (_DAILY_COLLECTION_ADVISORY_LOCK_KEY,))
                        conn.rollback()

            result = FullPipelineResult(
                ingestion=ingestion_summary,
                source_observations=observations,
                core=core_report,
                analytics=None,
                expiry_protected_reason=expiry_reason,
            )
            url_ver = (
                _sample_verify_candidate_urls(
                    core_report.job_postings_inserted,
                    sample_limit=cfg.verify_url_sample_limit,
                    checker=_check_url,
                )
                if cfg.verify_url_sample_limit > 0
                else None
            )

        finished_at = datetime.now(timezone.utc)
        report = build_daily_collection_report(
            result,
            run_id=run_id,
            started_at=started_at,
            finished_at=finished_at,
            config=cfg,
            url_verification=url_ver,
        )

        if args.report_path:
            out_path = Path(args.report_path)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

        if args.step_summary_path:
            sum_path = Path(args.step_summary_path)
            sum_path.parent.mkdir(parents=True, exist_ok=True)
            with sum_path.open("a", encoding="utf-8") as fh:
                fh.write(format_markdown_step_summary(report))

        logger.info(
            "Daily collection completed (dry_run=%s, status=%s, inserted=%d, updated=%d, expired=%d)",
            dry_run,
            report["run_status"],
            report["totals"]["new_jobs_inserted"],
            report["totals"]["existing_jobs_updated"],
            report["totals"]["expired_jobs_detected"],
        )
        if result.ingestion.run.status == ETLRunStatus.FAILED:
            return 1
        return 0
    except Exception as exc:
        logger.error("Daily collection execution failed (%s: %s)", type(exc).__name__, redact_secrets(str(exc)))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

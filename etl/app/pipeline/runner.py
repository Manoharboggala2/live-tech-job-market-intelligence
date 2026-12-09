"""Integrated end-to-end pipeline bridge: ETLOrchestrator -> CoreLoader -> DailySnapshotRunner."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Callable

from app.analytics_loader.models import AnalyticsLoadReport, CoreJobInput, CoreJobSkillInput
from app.analytics_loader.repository import AnalyticsRepository, InMemoryAnalyticsRepository
from app.analytics_loader.snapshot import DailySnapshotConfig, DailySnapshotRunner
from app.connectors.base import SourceConnector
from app.core.logging import get_etl_logger
from app.core_loader.loader import CoreLoader
from app.core_loader.models import (
    CoreLoadReport,
    LifecycleConfig,
    SourceObservation,
    StagingRowInput,
)
from app.core_loader.repository import CoreRepository, InMemoryCoreRepository
from app.models.enums import RunCompleteness, SourceLogStatus
from app.pipeline.orchestrator import ETLOrchestrator, PipelineExecutionSummary
from app.staging.writer import InMemoryStagingWriter, StagingWriter


@dataclass
class FullPipelineResult:
    """Structured result across ingestion, staging, core loading, and optional analytics snapshot."""

    ingestion: PipelineExecutionSummary
    source_observations: dict[str, SourceObservation]
    core: CoreLoadReport
    analytics: AnalyticsLoadReport | None = None
    expiry_protected_reason: str | None = None


def build_source_observations(summary: PipelineExecutionSummary) -> dict[str, SourceObservation]:
    """Build verified per-source SourceObservation objects from an ETLOrchestrator summary."""
    observations: dict[str, SourceObservation] = {}
    for src_log in summary.run.source_logs:
        comp = src_log.completeness
        if src_log.status == SourceLogStatus.FAILED and comp == RunCompleteness.COMPLETE:
            comp = RunCompleteness.FAILED
        observed_ids = set(summary.observed_job_ids_by_source.get(src_log.source_name, set()))
        observed_at = (
            summary.observed_at_by_source.get(src_log.source_name)
            or src_log.end_timestamp
            or datetime.now(timezone.utc)
        )
        observations[src_log.source_name] = SourceObservation(
            source_name=src_log.source_name,
            completeness=comp,
            observed_job_ids=observed_ids,
            observed_at=observed_at,
        )
    return observations


def sync_in_memory_staging_to_core(
    staging_writer: InMemoryStagingWriter,
    core_repo: InMemoryCoreRepository,
) -> None:
    """Synchronize staged rows from InMemoryStagingWriter into InMemoryCoreRepository."""
    existing_idx = {
        (r.source_name, r.source_job_id): idx for idx, r in enumerate(core_repo.staging_rows)
    }
    next_id = max((r.stg_id for r in core_repo.staging_rows), default=0)
    for rec in staging_writer.staging_records:
        key = (rec.source_name, rec.source_job_id)
        if key in existing_idx:
            pos = existing_idx[key]
            prev = core_repo.staging_rows[pos]
            if rec.fetched_at >= prev.fetched_at:
                core_repo.staging_rows[pos] = StagingRowInput(
                    stg_id=prev.stg_id,
                    source_name=rec.source_name,
                    source_job_id=rec.source_job_id,
                    raw_payload=rec.raw_payload,
                    fetched_at=max(prev.fetched_at, rec.fetched_at),
                    status=rec.status.value,
                )
            continue
        next_id += 1
        existing_idx[key] = len(core_repo.staging_rows)
        core_repo.staging_rows.append(
            StagingRowInput(
                stg_id=next_id,
                source_name=rec.source_name,
                source_job_id=rec.source_job_id,
                raw_payload=rec.raw_payload,
                fetched_at=rec.fetched_at,
                status=rec.status.value,
            )
        )


def sync_in_memory_core_to_analytics(
    core_repo: InMemoryCoreRepository,
    analytics_repo: InMemoryAnalyticsRepository,
) -> None:
    """Synchronize core entities from InMemoryCoreRepository into InMemoryAnalyticsRepository."""
    loc_by_id = {loc.location_id: loc for loc in core_repo.locations.values()}
    core_jobs: list[CoreJobInput] = []
    for row in sorted(core_repo.job_postings.values(), key=lambda r: r["job_id"]):
        loc = loc_by_id.get(row["location_id"])
        core_jobs.append(
            CoreJobInput(
                job_id=row["job_id"],
                technology_role=row["technology_role"],
                employment_type=row["employment_type"],
                work_mode=row["work_mode"],
                country_code=(loc.country_code if loc and loc.country_code else "XX"),
                country_name=(loc.country_name if loc and loc.country_name else "Unknown / Global"),
                salary_min=row.get("salary_min"),
                salary_max=row.get("salary_max"),
                salary_currency=row.get("salary_currency"),
                salary_period=row.get("salary_period"),
                posted_date=row.get("posted_date"),
                is_active=bool(row.get("is_active", True)),
            )
        )
    analytics_repo.core_jobs = core_jobs
    analytics_repo.core_job_skills = [
        CoreJobSkillInput(job_id=jid, skill_id=sid, confidence=Decimal("1.00"))
        for jid, sid in sorted(core_repo.job_skills)
    ]
    analytics_repo.dim_skills = {s.skill_id for s in core_repo.skills.values()}


class ReadOnlyReconcilingCoreRepository(CoreRepository):
    """Read-only wrapper delegating existing state lookups to a backing CoreRepository,
    serving staged candidates from memory, and blocking all write operations."""

    def __init__(
        self,
        backing_repo: CoreRepository,
        staging_rows: list[StagingRowInput],
    ) -> None:
        self._backing = backing_repo
        self._staging_rows = list(staging_rows)

    def fetch_staging_rows(self, limit: int | None = None) -> list[StagingRowInput]:
        rows = sorted(self._staging_rows, key=lambda r: r.stg_id)
        return rows[:limit] if limit is not None else rows

    def fetch_existing_companies(self):
        return self._backing.fetch_existing_companies()

    def fetch_existing_locations(self):
        return self._backing.fetch_existing_locations()

    def fetch_existing_skills(self):
        return self._backing.fetch_existing_skills()

    def fetch_existing_job_keys(self):
        return self._backing.fetch_existing_job_keys()

    def fetch_existing_dedup_hashes(self):
        return self._backing.fetch_existing_dedup_hashes()

    def supports_job_url_column(self) -> bool:
        return self._backing.supports_job_url_column()

    def supports_lifecycle_columns(self) -> bool:
        return self._backing.supports_lifecycle_columns()

    def get_missing_experience_columns(self) -> tuple[str, ...]:
        return self._backing.get_missing_experience_columns()

    def supports_experience_columns(self) -> bool:
        return self._backing.supports_experience_columns()

    def fetch_existing_job_states(self):
        return self._backing.fetch_existing_job_states()

    def update_existing_jobs_batch(self, updates: list[dict[str, Any]], *, batch_size: int = 250) -> None:
        raise RuntimeError("Write operation update_existing_jobs_batch blocked in read-only dry-run")

    def increment_missing_runs_batch(self, updates: list[tuple[int, int, datetime]], *, batch_size: int = 500) -> None:
        raise RuntimeError("Write operation increment_missing_runs_batch blocked in read-only dry-run")

    def insert_company(self, name: str, normalized_name: str, website_url: str | None = None) -> int:
        raise RuntimeError("Write operation insert_company blocked in read-only dry-run")

    def insert_location(self, *args: Any, **kwargs: Any) -> int:
        raise RuntimeError("Write operation insert_location blocked in read-only dry-run")

    def insert_skill(self, name: str, category: str | None = None) -> int:
        raise RuntimeError("Write operation insert_skill blocked in read-only dry-run")

    def insert_job_posting(self, payload: dict[str, Any]) -> int:
        raise RuntimeError("Write operation insert_job_posting blocked in read-only dry-run")

    def insert_job_skill(self, job_id: int, skill_id: int, confidence: Decimal) -> None:
        raise RuntimeError("Write operation insert_job_skill blocked in read-only dry-run")

    def insert_job_postings_batch(self, payloads: list[dict[str, Any]], *, batch_size: int = 250) -> dict[tuple[str, str], int]:
        raise RuntimeError("Write operation insert_job_postings_batch blocked in read-only dry-run")

    def insert_job_skills_bulk(self, rows: list[tuple[int, int, Decimal]], *, batch_size: int = 1000) -> None:
        raise RuntimeError("Write operation insert_job_skills_bulk blocked in read-only dry-run")

    def refresh_job_observations_batch(self, updates: list[tuple[int, datetime, bool]]) -> None:
        raise RuntimeError("Write operation refresh_job_observations_batch blocked in read-only dry-run")

    def expire_jobs_batch(self, job_ids: list[int]) -> int:
        raise RuntimeError("Write operation expire_jobs_batch blocked in read-only dry-run")


class IntegratedPipelineRunner:
    """Bridges ETLOrchestrator -> CoreLoader -> DailySnapshotRunner with lifecycle safety."""

    def __init__(
        self,
        *,
        staging_writer: StagingWriter,
        core_repo: CoreRepository,
        analytics_repo: AnalyticsRepository | None = None,
        orchestrator: ETLOrchestrator | None = None,
        core_loader: CoreLoader | None = None,
        conn: Any | None = None,
    ) -> None:
        self._staging_writer = staging_writer
        self._core_repo = core_repo
        self._analytics_repo = analytics_repo
        self._orchestrator = orchestrator or ETLOrchestrator(staging_writer=staging_writer)
        self._core_loader = core_loader or CoreLoader(repository=core_repo, conn=conn)
        self._conn = conn
        self._logger = get_etl_logger("etl.integrated_runner")

    def run(
        self,
        connectors: list[SourceConnector],
        *,
        pipeline_name: str = "job_ingestion",
        dry_run: bool = True,
        core_limit: int | None = None,
        core_batch_size: int = 250,
        lifecycle_config: LifecycleConfig | None = None,
        extract_skills_from_description: bool = True,
        supplement_skills_from_description: bool = False,
        normalize_roles: bool = True,
        include_non_technical: bool = True,
        include_unknown_roles: bool = True,
        skip_same_source_duplicate_hashes: bool = False,
        skip_cross_source_duplicates: bool = False,
        prefer_ats_precedence: bool = False,
        update_existing_changed_fields: bool = False,
        availability_checker: Callable[[str | None], bool | None] | None = None,
        run_snapshot: bool = False,
        snapshot_date: date | str | None = None,
        analytics_batch_size: int = 250,
    ) -> FullPipelineResult:
        """Execute ingestion, staging, core loading, and optional daily analytics snapshot."""
        # Safety: during dry_run=True, never write to any external/DB StagingWriter.
        if dry_run and not isinstance(self._staging_writer, InMemoryStagingWriter):
            isolated_staging = InMemoryStagingWriter()
            orch = ETLOrchestrator(
                staging_writer=isolated_staging,
                normalizer=self._orchestrator._normalizer,
                validator=self._orchestrator._validator,
                batch_size=self._orchestrator._batch_size,
                max_records_per_source=self._orchestrator._max_records_per_source,
            )
            active_staging_writer: InMemoryStagingWriter = isolated_staging
        else:
            orch = self._orchestrator
            active_staging_writer = self._staging_writer  # type: ignore[assignment]

        summary = orch.run(connectors, pipeline_name=pipeline_name)
        observations = build_source_observations(summary)

        if isinstance(active_staging_writer, InMemoryStagingWriter):
            if isinstance(self._core_repo, InMemoryCoreRepository):
                sync_in_memory_staging_to_core(active_staging_writer, self._core_repo)
                effective_core_loader = self._core_loader
            elif dry_run:
                # Reconcile in-memory fetched rows against read-only backing CoreRepository
                staged_inputs = [
                    StagingRowInput(
                        stg_id=idx,
                        source_name=rec.source_name,
                        source_job_id=rec.source_job_id,
                        raw_payload=rec.raw_payload,
                        fetched_at=rec.fetched_at,
                        status=rec.status.value,
                    )
                    for idx, rec in enumerate(active_staging_writer.staging_records, start=1)
                ]
                ro_repo = ReadOnlyReconcilingCoreRepository(self._core_repo, staged_inputs)
                effective_core_loader = CoreLoader(repository=ro_repo, conn=None)
            else:
                effective_core_loader = self._core_loader
        else:
            effective_core_loader = self._core_loader

        base_cfg = lifecycle_config or LifecycleConfig()
        expiry_protected_reason: str | None = None
        if dry_run:
            effective_cfg = LifecycleConfig(
                reactivate_inactive=base_cfg.reactivate_inactive,
                enable_expiry=False,
                expiry_after_days=base_cfg.expiry_after_days,
                require_complete_run=True,
                consecutive_missing_threshold=base_cfg.consecutive_missing_threshold,
                verify_before_expiry=base_cfg.verify_before_expiry,
            )
            expiry_protected_reason = "dry_run=True disables lifecycle expiry"
        elif core_limit is not None:
            effective_cfg = LifecycleConfig(
                reactivate_inactive=base_cfg.reactivate_inactive,
                enable_expiry=False,
                expiry_after_days=base_cfg.expiry_after_days,
                require_complete_run=True,
                consecutive_missing_threshold=base_cfg.consecutive_missing_threshold,
                verify_before_expiry=base_cfg.verify_before_expiry,
            )
            expiry_protected_reason = "core_limit is set; limited runs cannot trigger expiry"
        elif summary.max_records_per_source is not None:
            effective_cfg = LifecycleConfig(
                reactivate_inactive=base_cfg.reactivate_inactive,
                enable_expiry=False,
                expiry_after_days=base_cfg.expiry_after_days,
                require_complete_run=True,
                consecutive_missing_threshold=base_cfg.consecutive_missing_threshold,
                verify_before_expiry=base_cfg.verify_before_expiry,
            )
            expiry_protected_reason = (
                "max_records_per_source is set; capped sampling cannot trigger expiry"
            )
        else:
            effective_cfg = base_cfg

        core_report = effective_core_loader.run(
            dry_run=dry_run,
            limit=core_limit,
            source_observations=observations,
            lifecycle_config=effective_cfg,
            extract_skills_from_description=extract_skills_from_description,
            supplement_skills_from_description=supplement_skills_from_description,
            batch_size=core_batch_size,
            normalize_roles=normalize_roles,
            include_non_technical=include_non_technical,
            include_unknown_roles=include_unknown_roles,
            skip_same_source_duplicate_hashes=skip_same_source_duplicate_hashes,
            skip_cross_source_duplicates=skip_cross_source_duplicates,
            prefer_ats_precedence=prefer_ats_precedence,
            update_existing_changed_fields=update_existing_changed_fields,
            availability_checker=availability_checker,
        )

        analytics_report: AnalyticsLoadReport | None = None
        if run_snapshot:
            if self._analytics_repo is None:
                raise ValueError("analytics_repo must be configured when run_snapshot=True")
            if isinstance(self._core_repo, InMemoryCoreRepository) and isinstance(
                self._analytics_repo, InMemoryAnalyticsRepository
            ):
                sync_in_memory_core_to_analytics(self._core_repo, self._analytics_repo)
            snap_runner = DailySnapshotRunner(self._analytics_repo, conn=self._conn)
            analytics_report = snap_runner.run(
                snapshot_date=snapshot_date,
                config=DailySnapshotConfig(
                    batch_size=analytics_batch_size,
                    ensure_date_in_dim_date=True,
                    dry_run=dry_run,
                ),
            )

        self._logger.info(
            "IntegratedPipelineRunner completed (dry_run=%s, core_ins=%d, snapshot=%s)",
            dry_run,
            len(core_report.job_postings_inserted),
            analytics_report.snapshot_date.isoformat() if analytics_report else "skipped",
        )
        return FullPipelineResult(
            ingestion=summary,
            source_observations=observations,
            core=core_report,
            analytics=analytics_report,
            expiry_protected_reason=expiry_protected_reason,
        )

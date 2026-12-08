"""ETL pipeline orchestrator managing run lifecycle, batching, and source failure isolation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.connectors.base import SourceConnector
from app.connectors.http_client import ConnectorHttpError
from app.core.logging import get_etl_logger
from app.deduplication.detector import DeduplicationDetector
from app.models.canonical import CanonicalJobRecord
from app.models.enums import ETLRunStatus, RunCompleteness, SourceLogStatus, StagingStatus
from app.models.staging import (
    ETLRunRecord,
    ETLSourceLogRecord,
    RejectedJobRecord,
    StagingJobRecord,
)
from app.staging.writer import StagingMapper, StagingWriter
from app.transformers.normalizer import JobNormalizer
from app.validators.job_validator import JobValidator


@dataclass
class PipelineExecutionSummary:
    run: ETLRunRecord
    rejected_records: list[RejectedJobRecord] = field(default_factory=list)
    valid_records: list[CanonicalJobRecord] = field(default_factory=list)
    cross_source_candidates: list[str] = field(default_factory=list)
    observed_job_ids_by_source: dict[str, set[str]] = field(default_factory=dict)
    observed_at_by_source: dict[str, datetime] = field(default_factory=dict)
    max_records_per_source: int | None = None
    raw_returned_by_source: dict[str, int] = field(default_factory=dict)
    retained_by_source: dict[str, int] = field(default_factory=dict)


class ETLOrchestrator:
    """Coordinates extract -> normalize -> validate -> deduplicate -> stage."""

    def __init__(
        self,
        staging_writer: StagingWriter,
        normalizer: JobNormalizer | None = None,
        validator: JobValidator | None = None,
        batch_size: int = 100,
        max_records_per_source: int | None = None,
    ) -> None:
        if batch_size < 1:
            raise ValueError("batch_size must be >= 1")
        if max_records_per_source is not None and max_records_per_source < 1:
            raise ValueError("max_records_per_source must be >= 1")
        self._writer = staging_writer
        self._normalizer = normalizer or JobNormalizer()
        self._validator = validator or JobValidator()
        self._batch_size = batch_size
        self._max_records_per_source = max_records_per_source
        self._logger = get_etl_logger("etl.orchestrator")

    def run(
        self,
        connectors: list[SourceConnector],
        pipeline_name: str = "job_ingestion",
    ) -> PipelineExecutionSummary:
        run_record = ETLRunRecord(pipeline_name=pipeline_name)
        dedup = DeduplicationDetector()
        valid_records: list[CanonicalJobRecord] = []
        all_rejected: list[RejectedJobRecord] = []
        candidates: list[str] = []
        observed_ids_by_source: dict[str, set[str]] = {}
        observed_at_by_source: dict[str, datetime] = {}
        raw_returned_by_source: dict[str, int] = {}
        retained_by_source: dict[str, int] = {}

        self._logger.info("ETL run started", extra={"status": run_record.status.value})

        for connector in connectors:
            src_log = ETLSourceLogRecord(source_name=connector.source_name)
            staging_batch: list[StagingJobRecord] = []
            rejected_batch: list[RejectedJobRecord] = []
            observed_ids: set[str] = set()
            source_observed_at = datetime.now(timezone.utc)

            try:
                raw_items = list(connector.fetch_raw_jobs())
                raw_total = len(raw_items)
                connector_raw_returned = getattr(
                    connector, "last_raw_returned_count", raw_total
                )
                was_capped = False
                if self._max_records_per_source is not None and raw_total > self._max_records_per_source:
                    raw_items = raw_items[: self._max_records_per_source]
                    was_capped = True
                raw_returned_by_source[connector.source_name] = int(connector_raw_returned)
                retained_by_source[connector.source_name] = len(raw_items)
                src_log.records_extracted = len(raw_items)
                run_record.records_extracted += len(raw_items)

                for raw in raw_items:
                    if raw.source_job_id and raw.source_job_id.strip():
                        observed_ids.add(raw.source_job_id.strip())
                    source_observed_at = max(source_observed_at, raw.fetched_at)
                    try:
                        canonical = self._normalizer.normalize(raw)
                        validation = self._validator.validate(canonical)
                    except Exception as exc:
                        reason = f"Normalization error: {type(exc).__name__}"
                        src_log.records_rejected += 1
                        run_record.records_rejected += 1
                        rej = StagingMapper.to_rejected_record(raw, reason)
                        rejected_batch.append(rej)
                        all_rejected.append(rej)
                        continue

                    if not validation.is_valid:
                        reason = "; ".join(validation.reasons)
                        src_log.records_rejected += 1
                        run_record.records_rejected += 1
                        rej = StagingMapper.to_rejected_record(raw, reason)
                        rejected_batch.append(rej)
                        all_rejected.append(rej)
                    else:
                        outcome = dedup.evaluate(canonical)
                        if outcome.is_source_duplicate:
                            reason = "Duplicate source_name + source_job_id within run"
                            src_log.records_rejected += 1
                            run_record.records_rejected += 1
                            rej = StagingMapper.to_rejected_record(raw, reason)
                            rejected_batch.append(rej)
                            all_rejected.append(rej)
                        else:
                            if outcome.is_cross_source_candidate:
                                candidates.append(
                                    f"{canonical.source_name}:{canonical.source_job_id}"
                                )
                            run_record.records_validated += 1
                            valid_records.append(canonical)
                            staging_batch.append(
                                StagingMapper.to_staging_record(raw, StagingStatus.VALIDATED)
                            )

                    if len(staging_batch) >= self._batch_size:
                        inserted = self._writer.write_batch(staging_batch, rejected_batch)
                        run_record.records_inserted += inserted
                        staging_batch.clear()
                        rejected_batch.clear()

                if staging_batch or rejected_batch:
                    inserted = self._writer.write_batch(staging_batch, rejected_batch)
                    run_record.records_inserted += inserted

                src_log.status = SourceLogStatus.SUCCESS
                src_log.retry_count = int(getattr(connector, "last_retry_count", 0))
                connector_comp = getattr(connector, "last_fetch_completeness", None)
                if connector_comp is not None and connector_comp != RunCompleteness.COMPLETE:
                    src_log.completeness = connector_comp
                elif len(raw_items) == 0:
                    src_log.completeness = RunCompleteness.EMPTY
                elif was_capped:
                    src_log.completeness = RunCompleteness.CAPPED
                else:
                    src_log.completeness = RunCompleteness.COMPLETE
                observed_ids_by_source[connector.source_name] = observed_ids
                observed_at_by_source[connector.source_name] = source_observed_at
                src_log.end_timestamp = datetime.now(timezone.utc)
            except Exception as exc:
                src_log.status = SourceLogStatus.FAILED
                src_log.retry_count = int(getattr(connector, "last_retry_count", 0))
                if isinstance(exc, ConnectorHttpError) and exc.status_code == 429:
                    src_log.completeness = RunCompleteness.RATE_LIMITED
                else:
                    src_log.completeness = RunCompleteness.FAILED
                observed_ids_by_source[connector.source_name] = set()
                observed_at_by_source[connector.source_name] = source_observed_at
                src_log.error_message = str(exc)
                src_log.end_timestamp = datetime.now(timezone.utc)
                self._logger.error(
                    "Source processing failed: %s",
                    exc,
                    extra={"source_name": connector.source_name, "status": "failed"},
                )

            run_record.source_logs.append(src_log)

        failed_sources = sum(1 for s in run_record.source_logs if s.status == SourceLogStatus.FAILED)
        if not run_record.source_logs or failed_sources == len(run_record.source_logs):
            run_record.status = ETLRunStatus.FAILED
            run_record.error_message = "All source connectors failed or no connectors configured."
        elif failed_sources > 0:
            run_record.status = ETLRunStatus.PARTIAL_SUCCESS
        else:
            run_record.status = ETLRunStatus.SUCCESS

        run_record.end_timestamp = datetime.now(timezone.utc)
        self._writer.record_run(run_record)

        return PipelineExecutionSummary(
            run=run_record,
            valid_records=valid_records,
            rejected_records=all_rejected,
            cross_source_candidates=candidates,
            observed_job_ids_by_source=observed_ids_by_source,
            observed_at_by_source=observed_at_by_source,
            max_records_per_source=self._max_records_per_source,
            raw_returned_by_source=raw_returned_by_source,
            retained_by_source=retained_by_source,
        )

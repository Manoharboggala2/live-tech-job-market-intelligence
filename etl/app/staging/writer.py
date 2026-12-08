"""Staging table mapping and transactional writer interfaces."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.models.enums import StagingStatus
from app.models.raw import RawJobRecord
from app.models.staging import ETLRunRecord, RejectedJobRecord, StagingJobRecord


class StagingMapper:
    """Maps RawJobRecord and validation outcomes to PostgreSQL `stg_job_postings` rows."""

    @staticmethod
    def to_staging_record(
        raw: RawJobRecord,
        status: StagingStatus,
        rejection_reason: str | None = None,
    ) -> StagingJobRecord:
        return StagingJobRecord(
            source_name=raw.source_name,
            source_job_id=raw.source_job_id,
            raw_payload=raw.raw_payload,
            fetched_at=raw.fetched_at,
            status=status,
            rejection_reason=rejection_reason,
        )

    @staticmethod
    def to_rejected_record(
        raw: RawJobRecord,
        rejection_reason: str,
    ) -> RejectedJobRecord:
        return RejectedJobRecord(
            source_name=raw.source_name,
            source_job_id=raw.source_job_id,
            rejection_reason=rejection_reason,
        )


class StagingWriter(ABC):
    """Abstract writer interface for staging batches and ETL run metadata."""

    @abstractmethod
    def write_batch(
        self,
        staging_records: list[StagingJobRecord],
        rejected_records: list[RejectedJobRecord],
    ) -> int:
        """Persist a batch of staging and rejected records atomically."""

    @abstractmethod
    def record_run(self, run: ETLRunRecord) -> None:
        """Persist ETL run and source log metadata."""


class InMemoryStagingWriter(StagingWriter):
    """In-memory staging writer for isolated unit tests and dry runs."""

    def __init__(self) -> None:
        self.staging_records: list[StagingJobRecord] = []
        self.rejected_records: list[RejectedJobRecord] = []
        self.runs: list[ETLRunRecord] = []
        self._seen_keys: set[tuple[str, str]] = set()

    def write_batch(
        self,
        staging_records: list[StagingJobRecord],
        rejected_records: list[RejectedJobRecord],
    ) -> int:
        inserted = 0
        for rec in staging_records:
            key = (rec.source_name, rec.source_job_id)
            if key in self._seen_keys:
                continue
            self._seen_keys.add(key)
            self.staging_records.append(rec)
            inserted += 1
        self.rejected_records.extend(rejected_records)
        return inserted

    def record_run(self, run: ETLRunRecord) -> None:
        self.runs.append(run.model_copy(deep=True))


class PsycopgStagingWriter(StagingWriter):
    """PostgreSQL staging writer using psycopg3 transactions and JSONB adaptation.

    Prepared for Phase 9+ execution; not invoked against Neon in Phase 8.
    """

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def write_batch(
        self,
        staging_records: list[StagingJobRecord],
        rejected_records: list[RejectedJobRecord],
    ) -> int:
        valid_records = [r for r in staging_records if r.status != StagingStatus.REJECTED]
        if not valid_records:
            return 0

        from psycopg.types.json import Jsonb

        inserted = 0
        with self._conn.transaction():
            with self._conn.cursor() as cur:
                for rec in valid_records:
                    cur.execute(
                        """
                        UPDATE stg_job_postings
                        SET raw_payload = %s,
                            fetched_at = GREATEST(fetched_at, %s),
                            status = %s,
                            rejection_reason = %s
                        WHERE source_name = %s AND source_job_id = %s
                        """,
                        (
                            Jsonb(rec.raw_payload),
                            rec.fetched_at,
                            rec.status.value,
                            rec.rejection_reason,
                            rec.source_name,
                            rec.source_job_id,
                        ),
                    )
                    if cur.rowcount == 0:
                        cur.execute(
                            """
                            INSERT INTO stg_job_postings (
                                source_name, source_job_id, raw_payload, fetched_at, status, rejection_reason
                            )
                            VALUES (%s, %s, %s, %s, %s, %s)
                            """,
                            (
                                rec.source_name,
                                rec.source_job_id,
                                Jsonb(rec.raw_payload),
                                rec.fetched_at,
                                rec.status.value,
                                rec.rejection_reason,
                            ),
                        )
                    inserted += cur.rowcount
        return inserted

    def record_run(self, run: ETLRunRecord) -> None:
        with self._conn.transaction():
            with self._conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO etl_runs (
                        pipeline_name, start_timestamp, end_timestamp, status,
                        records_extracted, records_validated, records_inserted,
                        records_updated, records_rejected, error_message
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING run_id
                    """,
                    (
                        run.pipeline_name,
                        run.start_timestamp,
                        run.end_timestamp,
                        run.status.value,
                        run.records_extracted,
                        run.records_validated,
                        run.records_inserted,
                        run.records_updated,
                        run.records_rejected,
                        run.error_message,
                    ),
                )
                run_id = cur.fetchone()[0]
                for src in run.source_logs:
                    cur.execute(
                        """
                        INSERT INTO etl_source_logs (
                            run_id, source_name, start_timestamp, end_timestamp,
                            status, records_extracted, records_rejected, error_message
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            run_id,
                            src.source_name,
                            src.start_timestamp,
                            src.end_timestamp,
                            src.status.value,
                            src.records_extracted,
                            src.records_rejected,
                            src.error_message,
                        ),
                    )

"""Staging and ETL operational tracking models matching PostgreSQL `01_staging`."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import ETLRunStatus, RunCompleteness, SourceLogStatus, StagingStatus


class StagingJobRecord(BaseModel):
    """Maps to `stg_job_postings`."""

    source_name: str
    source_job_id: str
    raw_payload: dict[str, Any]
    fetched_at: datetime
    status: StagingStatus = StagingStatus.RAW
    rejection_reason: str | None = None


class RejectedJobRecord(BaseModel):
    """Maps to `etl_rejected_records` (and tracks source identity before DB stg_id assignment)."""

    source_name: str
    source_job_id: str
    rejection_reason: str
    rejected_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ETLSourceLogRecord(BaseModel):
    """Maps to `etl_source_logs`."""

    source_name: str
    start_timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    end_timestamp: datetime | None = None
    status: SourceLogStatus = SourceLogStatus.RUNNING
    records_extracted: int = 0
    records_rejected: int = 0
    retry_count: int = 0
    error_message: str | None = None
    completeness: RunCompleteness = RunCompleteness.COMPLETE


class ETLRunRecord(BaseModel):
    """Maps to `etl_runs`."""

    pipeline_name: str = "job_ingestion"
    start_timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    end_timestamp: datetime | None = None
    status: ETLRunStatus = ETLRunStatus.RUNNING
    records_extracted: int = 0
    records_validated: int = 0
    records_inserted: int = 0
    records_updated: int = 0
    records_rejected: int = 0
    error_message: str | None = None
    source_logs: list[ETLSourceLogRecord] = Field(default_factory=list)

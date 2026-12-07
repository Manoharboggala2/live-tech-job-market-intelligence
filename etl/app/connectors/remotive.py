"""Remotive public remote jobs API connector."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable

from app.connectors.base import SourceConnector
from app.connectors.config import RemotiveConfig
from app.connectors.http_client import ConnectorHttpError, PoliteHttpClient
from app.core.logging import get_etl_logger
from app.models.enums import RunCompleteness
from app.models.raw import RawJobRecord


class RemotiveConnector(SourceConnector):
    """Fetches remote tech job postings from Remotive's official public API."""

    source_name = "remotive"

    def __init__(
        self,
        config: RemotiveConfig | None = None,
        http_client: PoliteHttpClient | None = None,
    ) -> None:
        self._config = config or RemotiveConfig()
        self._http_client = http_client
        self._logger = get_etl_logger("etl.connectors.remotive")
        self.last_raw_returned_count: int = 0
        self.last_retained_count: int = 0

    def _build_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if self._config.category:
            params["category"] = self._config.category
        if self._config.search:
            params["search"] = self._config.search
        if self._config.company_name:
            params["company_name"] = self._config.company_name
        if self._config.limit is not None:
            params["limit"] = self._config.limit
        return params

    def fetch_raw_jobs(self) -> Iterable[RawJobRecord]:
        if not self._config.enabled:
            self._logger.info("Remotive connector disabled; skipping")
            return []

        owns_client = self._http_client is None
        client = self._http_client or PoliteHttpClient(
            timeout_seconds=self._config.timeout_seconds,
            max_retries=self._config.max_retries,
            backoff_base_seconds=self._config.backoff_base_seconds,
            min_request_interval_seconds=self._config.min_request_interval_seconds,
        )

        try:
            payload = client.get_json(self._config.base_url, params=self._build_params())
        finally:
            if owns_client:
                client.close()

        jobs = payload.get("jobs")
        if jobs is None:
            raise ConnectorHttpError("Remotive response missing 'jobs' key")
        if not isinstance(jobs, list):
            raise ConnectorHttpError("Remotive 'jobs' field must be a list")

        fetched_at = datetime.now(timezone.utc)
        records: list[RawJobRecord] = []
        for item in jobs:
            if not isinstance(item, dict):
                continue
            job_id = item.get("id")
            if job_id is None or str(job_id).strip() == "":
                continue
            records.append(
                RawJobRecord(
                    source_name=self.source_name,
                    source_job_id=str(job_id).strip(),
                    raw_payload=item,
                    fetched_at=fetched_at,
                )
            )

        self.last_raw_returned_count = len(records)
        was_truncated = False
        if self._config.limit is not None and len(records) > self._config.limit:
            records = records[: self._config.limit]
            was_truncated = True
        self.last_retained_count = len(records)

        is_capped = was_truncated or (
            self._config.limit is not None and len(jobs) >= self._config.limit
        )
        self.last_fetch_completeness = (
            RunCompleteness.CAPPED
            if is_capped
            else (RunCompleteness.EMPTY if not records else RunCompleteness.COMPLETE)
        )

        self._logger.info(
            "Fetched %d raw jobs from Remotive (retained=%d, capped=%s)",
            self.last_raw_returned_count,
            self.last_retained_count,
            is_capped,
            extra={"source_name": self.source_name},
        )
        return records

"""Greenhouse public Job Board API connector using a curated board_token allowlist."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

from app.connectors.base import SourceConnector
from app.connectors.config import GreenhouseConfig
from app.connectors.http_client import ConnectorHttpError, PoliteHttpClient
from app.connectors.id_utils import BoardFetchReport, normalize_source_job_id
from app.core.logging import get_etl_logger
from app.models.enums import RunCompleteness
from app.models.raw import RawJobRecord


class GreenhouseConnector(SourceConnector):
    """Fetches public job postings from Greenhouse Job Board API per configured board_token."""

    source_name = "greenhouse"

    def __init__(
        self,
        config: GreenhouseConfig | None = None,
        http_client: PoliteHttpClient | None = None,
    ) -> None:
        self._config = config or GreenhouseConfig()
        self._http_client = http_client
        self._logger = get_etl_logger("etl.connectors.greenhouse")
        self.last_board_reports: list[BoardFetchReport] = []

    def fetch_raw_jobs(self) -> Iterable[RawJobRecord]:
        self.last_board_reports = []
        if not self._config.enabled:
            self._logger.info("Greenhouse connector disabled; skipping")
            return []

        all_tokens = [t.strip() for t in self._config.board_tokens if t and t.strip()]
        was_capped = len(all_tokens) > self._config.max_boards_per_run
        tokens = all_tokens[: self._config.max_boards_per_run]
        if not tokens:
            self.last_fetch_completeness = RunCompleteness.EMPTY
            self._logger.info("Greenhouse allowlist is empty; skipping")
            return []

        owns_client = self._http_client is None
        client = self._http_client or PoliteHttpClient(
            timeout_seconds=self._config.timeout_seconds,
            max_retries=self._config.max_retries,
            backoff_base_seconds=self._config.backoff_base_seconds,
            min_request_interval_seconds=self._config.min_request_interval_seconds,
            jitter_ratio=0.1,
        )

        fetched_at = datetime.now(timezone.utc)
        records: list[RawJobRecord] = []
        succeeded_boards = 0
        consecutive_failures = 0
        circuit_open = False
        last_error: Exception | None = None

        try:
            for token in tokens:
                if circuit_open:
                    self.last_board_reports.append(
                        BoardFetchReport(
                            source_name=self.source_name,
                            board_token=token,
                            status="skipped_circuit_breaker",
                            raw_count=0,
                            pages_fetched=0,
                            error="Aborted after consecutive upstream failures",
                        )
                    )
                    continue

                url = f"{self._config.base_url.rstrip('/')}/{token}/jobs"
                params = {"content": "true"} if self._config.include_content else None
                try:
                    payload = client.get_json(url, params=params)
                    jobs = payload.get("jobs")
                    if jobs is None or not isinstance(jobs, list):
                        raise ConnectorHttpError(
                            f"Greenhouse board '{token}' response missing valid 'jobs' list"
                        )
                    board_raw_count = 0
                    for item in jobs:
                        if not isinstance(item, dict):
                            continue
                        job_id = item.get("id")
                        if job_id is None or str(job_id).strip() == "":
                            continue
                        source_job_id = normalize_source_job_id(f"{token}:{str(job_id).strip()}")
                        records.append(
                            RawJobRecord(
                                source_name=self.source_name,
                                source_job_id=source_job_id,
                                raw_payload={**item, "_board_token": token},
                                fetched_at=fetched_at,
                            )
                        )
                        board_raw_count += 1
                    succeeded_boards += 1
                    consecutive_failures = 0
                    self.last_board_reports.append(
                        BoardFetchReport(
                            source_name=self.source_name,
                            board_token=token,
                            status="success" if board_raw_count > 0 else "empty",
                            raw_count=board_raw_count,
                            pages_fetched=1,
                            http_status=200,
                        )
                    )
                except ConnectorHttpError as exc:
                    last_error = exc
                    consecutive_failures += 1
                    self.last_board_reports.append(
                        BoardFetchReport(
                            source_name=self.source_name,
                            board_token=token,
                            status="error",
                            raw_count=0,
                            pages_fetched=1,
                            http_status=exc.status_code,
                            error=str(exc),
                        )
                    )
                    self._logger.warning(
                        "Greenhouse board '%s' failed (%s); continuing remaining boards",
                        token,
                        exc,
                        extra={"source_name": self.source_name},
                    )
                    if consecutive_failures >= self._config.max_consecutive_failures:
                        circuit_open = True
        finally:
            self.last_retry_count = int(getattr(client, "retry_count", 0))
            if owns_client:
                client.close()

        if succeeded_boards == 0 and last_error is not None:
            self.last_fetch_completeness = RunCompleteness.FAILED
            raise last_error

        if succeeded_boards < len(tokens):
            self.last_fetch_completeness = RunCompleteness.PARTIAL
        elif was_capped:
            self.last_fetch_completeness = RunCompleteness.CAPPED
        elif not records:
            self.last_fetch_completeness = RunCompleteness.EMPTY
        else:
            self.last_fetch_completeness = RunCompleteness.COMPLETE

        self._logger.info(
            "Fetched %d raw jobs across %d/%d Greenhouse boards",
            len(records),
            succeeded_boards,
            len(tokens),
            extra={"source_name": self.source_name},
        )
        return records

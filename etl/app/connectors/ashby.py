"""Ashby public Job Board API connector with compensation metadata and pagination safety."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

from app.connectors.base import SourceConnector
from app.connectors.config import AshbyConfig
from app.connectors.http_client import ConnectorHttpError, PoliteHttpClient
from app.connectors.id_utils import BoardFetchReport, normalize_source_job_id
from app.core.logging import get_etl_logger
from app.models.enums import RunCompleteness
from app.models.raw import RawJobRecord


class AshbyConnector(SourceConnector):
    """Fetches public job postings from Ashby's Posting API per configured board_name."""

    source_name = "ashby"

    def __init__(
        self,
        config: AshbyConfig | None = None,
        http_client: PoliteHttpClient | None = None,
    ) -> None:
        self._config = config or AshbyConfig()
        self._http_client = http_client
        self._logger = get_etl_logger("etl.connectors.ashby")
        self.last_board_reports: list[BoardFetchReport] = []

    def fetch_raw_jobs(self) -> Iterable[RawJobRecord]:
        self.last_board_reports = []
        if not self._config.enabled:
            self._logger.info("Ashby connector disabled; skipping")
            return []

        all_boards = [b.strip() for b in self._config.board_names if b and b.strip()]
        was_capped = len(all_boards) > self._config.max_boards_per_run
        boards = all_boards[: self._config.max_boards_per_run]
        if not boards:
            self.last_fetch_completeness = RunCompleteness.EMPTY
            self._logger.info("Ashby allowlist is empty; skipping")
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
            for board in boards:
                if circuit_open:
                    self.last_board_reports.append(
                        BoardFetchReport(
                            source_name=self.source_name,
                            board_token=board,
                            status="skipped_circuit_breaker",
                            raw_count=0,
                            pages_fetched=0,
                            error="Aborted after consecutive upstream failures",
                        )
                    )
                    continue

                url = f"{self._config.base_url.rstrip('/')}/{board}"
                base_params: dict[str, str] = (
                    {"includeCompensation": "true"} if self._config.include_compensation else {}
                )
                board_raw_count = 0
                pages_fetched = 0
                seen_cursors: set[str] = set()
                cursor: str | None = None

                try:
                    for page_idx in range(self._config.max_pages_per_board):
                        params = dict(base_params)
                        if cursor:
                            params["cursor"] = cursor
                        payload = client.get_json(url, params=params or None)
                        pages_fetched += 1
                        jobs = payload.get("jobs")
                        if jobs is None or not isinstance(jobs, list):
                            raise ConnectorHttpError(
                                f"Ashby board '{board}' response missing valid 'jobs' list"
                            )

                        for item in jobs:
                            if not isinstance(item, dict):
                                continue
                            if not self._config.include_unlisted and item.get("isListed") is False:
                                continue
                            job_id = item.get("id")
                            if job_id is None or str(job_id).strip() == "":
                                continue
                            source_job_id = normalize_source_job_id(f"{board}:{str(job_id).strip()}")
                            records.append(
                                RawJobRecord(
                                    source_name=self.source_name,
                                    source_job_id=source_job_id,
                                    raw_payload={**item, "_board_name": board},
                                    fetched_at=fetched_at,
                                )
                            )
                            board_raw_count += 1

                        next_cursor = payload.get("nextCursor") or payload.get("cursor")
                        more_data = bool(payload.get("moreDataAvailable")) and bool(next_cursor)
                        if not next_cursor and not more_data:
                            break
                        next_cursor_str = str(next_cursor).strip()
                        if not next_cursor_str or next_cursor_str in seen_cursors:
                            break
                        if page_idx == self._config.max_pages_per_board - 1:
                            was_capped = True
                            break
                        seen_cursors.add(next_cursor_str)
                        cursor = next_cursor_str

                    succeeded_boards += 1
                    consecutive_failures = 0
                    self.last_board_reports.append(
                        BoardFetchReport(
                            source_name=self.source_name,
                            board_token=board,
                            status="success" if board_raw_count > 0 else "empty",
                            raw_count=board_raw_count,
                            pages_fetched=pages_fetched,
                            http_status=200,
                        )
                    )
                except ConnectorHttpError as exc:
                    last_error = exc
                    consecutive_failures += 1
                    self.last_board_reports.append(
                        BoardFetchReport(
                            source_name=self.source_name,
                            board_token=board,
                            status="error",
                            raw_count=0,
                            pages_fetched=pages_fetched,
                            http_status=exc.status_code,
                            error=str(exc),
                        )
                    )
                    self._logger.warning(
                        "Ashby board '%s' failed (%s); continuing remaining boards",
                        board,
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

        if succeeded_boards < len(boards):
            self.last_fetch_completeness = RunCompleteness.PARTIAL
        elif was_capped:
            self.last_fetch_completeness = RunCompleteness.CAPPED
        elif not records:
            self.last_fetch_completeness = RunCompleteness.EMPTY
        else:
            self.last_fetch_completeness = RunCompleteness.COMPLETE

        self._logger.info(
            "Fetched %d raw jobs across %d/%d Ashby boards",
            len(records),
            succeeded_boards,
            len(boards),
            extra={"source_name": self.source_name},
        )
        return records

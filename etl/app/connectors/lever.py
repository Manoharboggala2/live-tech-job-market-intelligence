"""Lever public Postings API (v0) connector supporting US and EU endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

from app.connectors.base import SourceConnector
from app.connectors.config import LeverConfig
from app.connectors.http_client import ConnectorHttpError, PoliteHttpClient
from app.connectors.id_utils import BoardFetchReport, normalize_source_job_id
from app.core.logging import get_etl_logger
from app.models.enums import RunCompleteness
from app.models.raw import RawJobRecord


class LeverConnector(SourceConnector):
    """Fetches public job postings from Lever Postings API v0 per configured company slug."""

    source_name = "lever"

    def __init__(
        self,
        config: LeverConfig | None = None,
        http_client: PoliteHttpClient | None = None,
    ) -> None:
        self._config = config or LeverConfig()
        self._http_client = http_client
        self._logger = get_etl_logger("etl.connectors.lever")
        self.last_company_reports: list[BoardFetchReport] = []

    def fetch_raw_jobs(self) -> Iterable[RawJobRecord]:
        self.last_company_reports = []
        if not self._config.enabled:
            self._logger.info("Lever connector disabled; skipping")
            return []

        us_targets = [
            ("us", self._config.base_url.rstrip("/"), s.strip())
            for s in self._config.company_slugs
            if s and s.strip()
        ]
        eu_targets = [
            ("eu", self._config.eu_base_url.rstrip("/"), s.strip())
            for s in self._config.eu_company_slugs
            if s and s.strip()
        ]
        all_targets = us_targets + eu_targets
        was_capped = len(all_targets) > self._config.max_companies_per_run
        targets = all_targets[: self._config.max_companies_per_run]
        if not targets:
            self.last_fetch_completeness = RunCompleteness.EMPTY
            self._logger.info("Lever allowlist is empty; skipping")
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
        succeeded_companies = 0
        consecutive_failures = 0
        circuit_open = False
        last_error: Exception | None = None

        try:
            for region, host_url, slug in targets:
                if circuit_open:
                    self.last_company_reports.append(
                        BoardFetchReport(
                            source_name=self.source_name,
                            board_token=slug,
                            status="skipped_circuit_breaker",
                            raw_count=0,
                            pages_fetched=0,
                            error="Aborted after consecutive upstream failures",
                        )
                    )
                    continue

                url = f"{host_url}/{slug}"
                company_raw_count = 0
                pages_fetched = 0
                seen_ids: set[str] = set()

                try:
                    for page_idx in range(self._config.max_pages_per_company):
                        skip = page_idx * self._config.page_size
                        params = {
                            "mode": "json",
                            "limit": self._config.page_size,
                            "skip": skip,
                        }
                        payload = client.get_json_any(url, params=params)
                        pages_fetched += 1
                        if not isinstance(payload, list):
                            raise ConnectorHttpError(
                                f"Lever company '{slug}' expected JSON array response"
                            )
                        if not payload:
                            break

                        new_in_page = 0
                        for item in payload:
                            if not isinstance(item, dict):
                                continue
                            posting_id = item.get("id")
                            if posting_id is None or str(posting_id).strip() == "":
                                continue
                            pid_str = str(posting_id).strip()
                            if pid_str in seen_ids:
                                continue
                            seen_ids.add(pid_str)
                            new_in_page += 1
                            source_job_id = normalize_source_job_id(f"{slug}:{pid_str}")
                            records.append(
                                RawJobRecord(
                                    source_name=self.source_name,
                                    source_job_id=source_job_id,
                                    raw_payload={
                                        **item,
                                        "_company_slug": slug,
                                        "_lever_region": region,
                                    },
                                    fetched_at=fetched_at,
                                )
                            )
                            company_raw_count += 1

                        if new_in_page == 0 or len(payload) < self._config.page_size:
                            break
                        if page_idx == self._config.max_pages_per_company - 1:
                            was_capped = True

                    succeeded_companies += 1
                    consecutive_failures = 0
                    self.last_company_reports.append(
                        BoardFetchReport(
                            source_name=self.source_name,
                            board_token=slug,
                            status="success" if company_raw_count > 0 else "empty",
                            raw_count=company_raw_count,
                            pages_fetched=pages_fetched,
                            http_status=200,
                        )
                    )
                except ConnectorHttpError as exc:
                    last_error = exc
                    consecutive_failures += 1
                    self.last_company_reports.append(
                        BoardFetchReport(
                            source_name=self.source_name,
                            board_token=slug,
                            status="error",
                            raw_count=0,
                            pages_fetched=pages_fetched,
                            http_status=exc.status_code,
                            error=str(exc),
                        )
                    )
                    self._logger.warning(
                        "Lever company '%s' (%s) failed (%s); continuing remaining companies",
                        slug,
                        region,
                        exc,
                        extra={"source_name": self.source_name},
                    )
                    if consecutive_failures >= self._config.max_consecutive_failures:
                        circuit_open = True
        finally:
            self.last_retry_count = int(getattr(client, "retry_count", 0))
            if owns_client:
                client.close()

        if succeeded_companies == 0 and last_error is not None:
            self.last_fetch_completeness = RunCompleteness.FAILED
            raise last_error

        if succeeded_companies < len(targets):
            self.last_fetch_completeness = RunCompleteness.PARTIAL
        elif was_capped:
            self.last_fetch_completeness = RunCompleteness.CAPPED
        elif not records:
            self.last_fetch_completeness = RunCompleteness.EMPTY
        else:
            self.last_fetch_completeness = RunCompleteness.COMPLETE

        self._logger.info(
            "Fetched %d raw jobs across %d/%d Lever companies",
            len(records),
            succeeded_companies,
            len(targets),
            extra={"source_name": self.source_name},
        )
        return records

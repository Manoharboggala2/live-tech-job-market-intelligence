"""Lever public Postings API (v0) connector using a curated company_slug allowlist."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

from app.connectors.base import SourceConnector
from app.connectors.config import LeverConfig
from app.connectors.http_client import ConnectorHttpError, PoliteHttpClient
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

    def fetch_raw_jobs(self) -> Iterable[RawJobRecord]:
        if not self._config.enabled:
            self._logger.info("Lever connector disabled; skipping")
            return []

        all_slugs = [s.strip() for s in self._config.company_slugs if s and s.strip()]
        was_capped = len(all_slugs) > self._config.max_companies_per_run
        slugs = all_slugs[: self._config.max_companies_per_run]
        if not slugs:
            self.last_fetch_completeness = RunCompleteness.EMPTY
            self._logger.info("Lever allowlist is empty; skipping")
            return []

        owns_client = self._http_client is None
        client = self._http_client or PoliteHttpClient(
            timeout_seconds=self._config.timeout_seconds,
            max_retries=self._config.max_retries,
            backoff_base_seconds=self._config.backoff_base_seconds,
            min_request_interval_seconds=self._config.min_request_interval_seconds,
        )

        fetched_at = datetime.now(timezone.utc)
        records: list[RawJobRecord] = []
        succeeded_companies = 0
        last_error: Exception | None = None

        try:
            for slug in slugs:
                url = f"{self._config.base_url.rstrip('/')}/{slug}"
                try:
                    for page_idx in range(self._config.max_pages_per_company):
                        skip = page_idx * self._config.page_size
                        params = {
                            "mode": "json",
                            "limit": self._config.page_size,
                            "skip": skip,
                        }
                        payload = client.get_json_any(url, params=params)
                        if not isinstance(payload, list):
                            raise ConnectorHttpError(
                                f"Lever company '{slug}' expected JSON array response"
                            )
                        if not payload:
                            break

                        for item in payload:
                            if not isinstance(item, dict):
                                continue
                            posting_id = item.get("id")
                            if posting_id is None or str(posting_id).strip() == "":
                                continue
                            records.append(
                                RawJobRecord(
                                    source_name=self.source_name,
                                    source_job_id=f"{slug}:{str(posting_id).strip()}",
                                    raw_payload={**item, "_company_slug": slug},
                                    fetched_at=fetched_at,
                                )
                            )

                        if len(payload) < self._config.page_size:
                            break
                        if page_idx == self._config.max_pages_per_company - 1:
                            was_capped = True

                    succeeded_companies += 1
                except ConnectorHttpError as exc:
                    last_error = exc
                    self._logger.warning(
                        "Lever company '%s' failed (%s); continuing remaining companies",
                        slug,
                        exc,
                        extra={"source_name": self.source_name},
                    )
        finally:
            if owns_client:
                client.close()

        if succeeded_companies == 0 and last_error is not None:
            self.last_fetch_completeness = RunCompleteness.FAILED
            raise last_error

        if succeeded_companies < len(slugs):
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
            len(slugs),
            extra={"source_name": self.source_name},
        )
        return records

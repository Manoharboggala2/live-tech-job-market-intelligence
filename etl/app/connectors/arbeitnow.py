"""Arbeitnow public job board API connector with pagination and ID safety."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable

from app.connectors.base import SourceConnector
from app.connectors.config import ArbeitnowConfig
from app.connectors.http_client import ConnectorHttpError, PoliteHttpClient
from app.connectors.id_utils import normalize_source_job_id
from app.core.logging import get_etl_logger
from app.models.enums import RunCompleteness
from app.models.raw import RawJobRecord


class ArbeitnowConnector(SourceConnector):
    """Fetches job postings from Arbeitnow's official public JSON API with page limits."""

    source_name = "arbeitnow"

    def __init__(
        self,
        config: ArbeitnowConfig | None = None,
        http_client: PoliteHttpClient | None = None,
    ) -> None:
        self._config = config or ArbeitnowConfig()
        self._http_client = http_client
        self._logger = get_etl_logger("etl.connectors.arbeitnow")
        self.last_pages_fetched: int = 0

    def _build_params(self, page: int) -> dict[str, Any]:
        params: dict[str, Any] = {"page": page}
        if self._config.visa_sponsorship is not None:
            params["visa_sponsorship"] = str(self._config.visa_sponsorship).lower()
        return params

    def fetch_raw_jobs(self) -> Iterable[RawJobRecord]:
        self.last_pages_fetched = 0
        if not self._config.enabled:
            self._logger.info("Arbeitnow connector disabled; skipping")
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
        seen_ids: set[str] = set()
        was_capped = False

        try:
            for page in range(1, self._config.max_pages + 1):
                payload = client.get_json(self._config.base_url, params=self._build_params(page))
                self.last_pages_fetched += 1
                jobs = payload.get("data")
                if jobs is None:
                    raise ConnectorHttpError("Arbeitnow response missing 'data' key")
                if not isinstance(jobs, list):
                    raise ConnectorHttpError("Arbeitnow 'data' field must be a list")

                if not jobs:
                    break

                page_added = 0
                for item in jobs:
                    if not isinstance(item, dict):
                        continue
                    source_id = item.get("slug") or item.get("url")
                    if source_id is None or str(source_id).strip() == "":
                        continue
                    source_id_str = normalize_source_job_id(str(source_id).strip())
                    if source_id_str in seen_ids:
                        continue
                    seen_ids.add(source_id_str)
                    page_added += 1
                    records.append(
                        RawJobRecord(
                            source_name=self.source_name,
                            source_job_id=source_id_str,
                            raw_payload=item,
                            fetched_at=fetched_at,
                        )
                    )

                if page_added == 0:
                    break

                links = payload.get("links")
                if isinstance(links, dict) and not links.get("next"):
                    break
                if page == self._config.max_pages and isinstance(links, dict) and links.get("next"):
                    was_capped = True
        finally:
            self.last_retry_count = int(getattr(client, "retry_count", 0))
            if owns_client:
                client.close()

        self.last_fetch_completeness = (
            RunCompleteness.CAPPED
            if was_capped
            else (RunCompleteness.EMPTY if not records else RunCompleteness.COMPLETE)
        )

        self._logger.info(
            "Fetched %d raw jobs from Arbeitnow (%d pages)",
            len(records),
            self.last_pages_fetched,
            extra={"source_name": self.source_name},
        )
        return records

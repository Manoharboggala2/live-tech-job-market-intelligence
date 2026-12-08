"""Remotive public remote jobs API connector with multi-category support and 35s spacing."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable

from app.connectors.base import SourceConnector
from app.connectors.config import RemotiveConfig
from app.connectors.http_client import ConnectorHttpError, PoliteHttpClient
from app.connectors.id_utils import BoardFetchReport, normalize_source_job_id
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
        self.last_category_reports: list[BoardFetchReport] = []

    def _resolve_categories(self) -> list[str | None]:
        if self._config.categories is not None:
            cats = [c.strip() for c in self._config.categories if c and c.strip()]
            return list(dict.fromkeys(cats)) or [None]
        return [self._config.category]

    def _build_params(self, category: str | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if category:
            params["category"] = category
        if self._config.search:
            params["search"] = self._config.search
        if self._config.company_name:
            params["company_name"] = self._config.company_name
        if self._config.limit is not None:
            params["limit"] = self._config.limit
        return params

    def fetch_raw_jobs(self) -> Iterable[RawJobRecord]:
        self.last_category_reports = []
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

        categories = self._resolve_categories()
        fetched_at = datetime.now(timezone.utc)
        records: list[RawJobRecord] = []
        seen_in_prior_categories: set[str] = set()
        total_raw_items = 0
        any_category_capped = False
        succeeded_categories = 0
        last_error: Exception | None = None

        try:
            for cat in categories:
                try:
                    payload = client.get_json(self._config.base_url, params=self._build_params(cat))
                except ConnectorHttpError as exc:
                    last_error = exc
                    self.last_category_reports.append(
                        BoardFetchReport(
                            source_name=self.source_name,
                            board_token=cat or "all",
                            status="error",
                            http_status=exc.status_code,
                            error=str(exc),
                        )
                    )
                    if len(categories) == 1:
                        raise
                    self._logger.warning(
                        "Remotive category '%s' failed (%s); continuing",
                        cat,
                        exc,
                        extra={"source_name": self.source_name},
                    )
                    continue

                jobs = payload.get("jobs")
                if jobs is None:
                    raise ConnectorHttpError("Remotive response missing 'jobs' key")
                if not isinstance(jobs, list):
                    raise ConnectorHttpError("Remotive 'jobs' field must be a list")

                total_raw_items += len(jobs)
                if self._config.limit is not None and len(jobs) >= self._config.limit:
                    any_category_capped = True

                cat_added = 0
                current_cat_ids: set[str] = set()
                for item in jobs:
                    if not isinstance(item, dict):
                        continue
                    job_id = item.get("id")
                    if job_id is None or str(job_id).strip() == "":
                        continue
                    sid = normalize_source_job_id(str(job_id).strip())
                    if len(categories) > 1 and sid in seen_in_prior_categories:
                        continue
                    current_cat_ids.add(sid)
                    records.append(
                        RawJobRecord(
                            source_name=self.source_name,
                            source_job_id=sid,
                            raw_payload=item,
                            fetched_at=fetched_at,
                        )
                    )
                    cat_added += 1

                seen_in_prior_categories.update(current_cat_ids)
                succeeded_categories += 1
                self.last_category_reports.append(
                    BoardFetchReport(
                        source_name=self.source_name,
                        board_token=cat or "all",
                        status="success" if cat_added > 0 else "empty",
                        raw_count=cat_added,
                        http_status=200,
                    )
                )
        finally:
            self.last_retry_count = int(getattr(client, "retry_count", 0))
            if owns_client:
                client.close()

        if succeeded_categories == 0 and last_error is not None:
            self.last_fetch_completeness = RunCompleteness.FAILED
            raise last_error

        self.last_raw_returned_count = total_raw_items or len(records)
        was_truncated = False
        if self._config.limit is not None and len(records) > self._config.limit:
            records = records[: self._config.limit]
            was_truncated = True
        self.last_retained_count = len(records)

        is_capped = was_truncated or any_category_capped
        if succeeded_categories < len(categories):
            self.last_fetch_completeness = RunCompleteness.PARTIAL
        elif is_capped:
            self.last_fetch_completeness = RunCompleteness.CAPPED
        elif not records:
            self.last_fetch_completeness = RunCompleteness.EMPTY
        else:
            self.last_fetch_completeness = RunCompleteness.COMPLETE

        self._logger.info(
            "Fetched %d raw jobs from Remotive across %d/%d categories (retained=%d, capped=%s)",
            self.last_raw_returned_count,
            succeeded_categories,
            len(categories),
            self.last_retained_count,
            is_capped,
            extra={"source_name": self.source_name},
        )
        return records

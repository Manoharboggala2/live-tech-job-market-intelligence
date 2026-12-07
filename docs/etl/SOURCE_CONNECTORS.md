# External Job Source Connectors

This document covers the Phase 9 job source connectors implemented under `etl/app/connectors/`.

## 1. Approved Sources

### Remotive (`RemotiveConnector`)
- **Official Endpoint:** `GET https://remotive.com/api/remote-jobs`
- **Authentication:** None required (public endpoint).
- **Parameters:** `category`, `search`, `company_name`, `limit`
- **Pagination:** Single response payload (`jobs` array); controlled via `limit`.
- **Rate Limits:** Hard limit of **2 requests/minute**; recommended sync frequency **<= 4 times/day** (default `min_request_interval_seconds = 35.0`).
- **Attribution & Terms:** Must link back to the original Remotive job `url` and attribute Remotive as the source. Republishing to third-party job aggregators (e.g., LinkedIn, Google Jobs, Jooble) or email harvesting is prohibited.

### Arbeitnow (`ArbeitnowConnector`)
- **Official Endpoint:** `GET https://www.arbeitnow.com/api/job-board-api`
- **Authentication:** None required (public endpoint).
- **Parameters:** `page`, `visa_sponsorship` (`true` / `false`)
- **Pagination:** Page-based (`?page=1..N`), stopping early when `data` is empty or `links.next` is null; capped by `max_pages` (default `3`).
- **Rate Limits & Terms:** Free for light/side-project use; aggressive polling or commercial redistribution without agreement is prohibited (default `min_request_interval_seconds = 2.0`).

### Adzuna (Deferred)
- Deferred until API app credentials, rate limits, and usage terms are reviewed in a future phase.

## 2. Connector Architecture & Resilience

- **Config (`etl/app/connectors/config.py`):** `RemotiveConfig`, `ArbeitnowConfig`, `ETLSourceSettings` control `enabled`, URLs, timeouts (`15s`), retry limits (`2`), backoff, rate-limit intervals, and `max_pages` / `limit`.
- **HTTP Client (`etl/app/connectors/http_client.py`):** `PoliteHttpClient` wraps `httpx.Client` with context-manager cleanup, `min_request_interval_seconds` throttling, exponential backoff retries on transient failures (`TimeoutException`, `TransportError`, HTTP `429`/`5xx`), and immediate failure on permanent `4xx` responses or malformed JSON.
- **Mapping:** Connectors preserve the unmodified source JSON in `RawJobRecord.raw_payload` and original `source_job_id`; `JobNormalizer` maps source-specific keys (`candidate_required_location`, `job_type`/`job_types`, `publication_date`/`created_at`, `tags`, `remote`).

## 3. Offline Testing Strategy

`etl/tests/test_connectors.py` uses `httpx.MockTransport` and injected `sleep_fn`/`monotonic_fn` clocks with synthetic payloads—no live API calls, no real job data, and no Neon database writes are performed.

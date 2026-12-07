# Job Source Audit (Phase 19 — Existing Data Collection & Pipeline)

**Scope:** Read-only code and baseline architecture audit. Zero Neon database modifications, zero live ETL runs, zero workflow changes, and zero code edits performed.

---

## 1. Current Inventory & Why Only ~20 Core Postings Exist

Baseline state documented in [PHASE_20_CONTROLLED_STAGING_WRITE_REPORT.md](PHASE_20_CONTROLLED_STAGING_WRITE_REPORT.md) and [DATA_COVERAGE_AND_EXPANSION_ASSESSMENT.md](etl/DATA_COVERAGE_AND_EXPANSION_ASSESSMENT.md):

- **Core (`job_postings`) & Analytics (`fact_job_postings`):** **`20`** active postings (`10` Remotive, `10` Arbeitnow; single snapshot `2026-11-30`).
- **Staging (`stg_job_postings`):** **`90`** validated rows (`11` Remotive, `20` Arbeitnow, `29` Greenhouse, `30` Lever) — `+70` rows staged in Phase 20 remain pending Phase 21 core write authorization.

### Five Root Causes of the ~20-Posting Ceiling

1. **Controlled Pilot Cap (`max_records_per_source = 10`):** The initial end-to-end pilot ingested only 10 records from Remotive and 10 from Arbeitnow into `job_postings` and `fact_job_postings`.
2. **Empty Default ATS Allowlists:** Both `GreenhouseConfig.board_tokens` and `LeverConfig.company_slugs` in [etl/app/connectors/config.py](../etl/app/connectors/config.py#L36-L48) default to `[]`. Because [build_enabled_connectors()](../etl/app/connectors/factory.py#L21-L24) skips connectors with empty token lists, default `ETLSourceSettings()` disables both ATS sources automatically.
3. **Phase 20/21 Approval Gate:** Phase 20 staged `79` capped rows (`+70` new), including `29` Greenhouse and `30` Lever postings (out of `1,522` raw fetched), but core loading (`job_postings`) was intentionally paused pending Phase 21.6 pre-approval verification.
4. **Single-Category Remotive Filter:** `RemotiveConfig` restricts extraction to `category="software-dev"` and `limit=100` (`max 500`), missing `data`, `devops`, `qa`, and `product` postings.
5. **Conservative `max_pages` & `max_boards_per_run` Defaults:** `ArbeitnowConfig.max_pages=3` caps extraction at ~300 rows (`links.next` still present), and `CURATED_GREENHOUSE_BOARD_TOKENS` (`24` boards) exceeds `max_boards_per_run=20`, forcing `RunCompleteness.CAPPED` even before full extraction.

---

## 2. Connector-by-Connector Audit

| Connector | Endpoint & Auth | Pagination & Request Limits | Source ID Strategy | Readiness & Gaps |
|---|---|---|---|---|
| **Remotive** ([remotive.py](../etl/app/connectors/remotive.py)) | `GET https://remotive.com/api/remote-jobs` (Keyless) | **No page/cursor pagination**; `limit=100` (`le=500`), `min_request_interval_seconds=35.0` (blocks >2 req/min) | `str(item["id"]).strip()` (numeric, <=10 chars) | **Production-ready** for low-frequency remote feed; `limit` cap always sets `RunCompleteness.CAPPED` when truncated, disabling expiry. |
| **Arbeitnow** ([arbeitnow.py](../etl/app/connectors/arbeitnow.py)) | `GET https://www.arbeitnow.com/api/job-board-api` (Keyless) | `?page=1..max_pages` (`default=3`, `le=20`), stops on empty `data` or null `links.next`; `min_request_interval_seconds=2.0` | `slug` or `url`; if `>100` chars, deterministic `slug[:67]-{sha256[:32]}` (`100` chars) | **Working after Phase 12 fix**; EU/German heavy; contains German non-technical listings requiring title/role filtering; `max_pages=3` keeps status `CAPPED`. |
| **Greenhouse** ([greenhouse.py](../etl/app/connectors/greenhouse.py)) | `GET https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` (Keyless) | **Single unpaginated list per board**; `max_boards_per_run=20` (`le=200`); `min_request_interval_seconds=1.0`; per-board fault isolation | `f"{token}:{job_id}"` | **Implemented & Phase 20-verified** (`1,176` raw jobs across `groww`, `databricks`, `toast`). Gaps: default `board_tokens=[]`; curated tuple has `24` tokens vs cap `20`; lacks `100`-char ID guard if a long token + ID exceeds `100`. |
| **Lever** ([lever.py](../etl/app/connectors/lever.py)) | `GET https://api.lever.co/v0/postings/{company}` (Keyless) | `?mode=json&limit={page_size}&skip={offset}`; `page_size=50` (`le=100`), `max_pages_per_company=5` (250/company), `max_companies_per_run=20`, `1.0s` interval | `f"{slug}:{posting_id}"` (UUID ~36 chars + slug) | **Implemented & Phase 20-verified** (`30` capped jobs across `meesho`, `cred`, `zeta`). Gaps: default `company_slugs=[]`; no `api.eu.lever.co` host support for EU-hosted Lever companies; `page_size=50` wastes 2x HTTP calls vs max `100`. |

### HTTP Client & Failure Isolation Audit ([http_client.py](../etl/app/connectors/http_client.py), [orchestrator.py](../etl/app/pipeline/orchestrator.py))
- `PoliteHttpClient`: `15.0s` timeout, `max_retries=2`, exponential backoff (`1.0s * 2**attempt`), retries `{429, 500, 502, 503, 504}` + transport timeouts, honors `Retry-After` capped at `120.0s`. Permanent `4xx` errors (`404`, `403`, `401`) fail fast without retry.
- `ETLOrchestrator`: Isolates connector-level exceptions (`ConnectorHttpError` / `Exception`), logs `SourceLogStatus.FAILED`, marks `ETLRunStatus.PARTIAL_SUCCESS` when >=1 source succeeds, and inside Greenhouse/Lever skips individual failed boards (`PARTIAL`) without aborting sibling boards.

---

## 3. Arbeitnow `source_job_id` >100-Character Failure Analysis

- **Failure Cause:** In early runs, Arbeitnow's `slug` field (derived from verbose multi-clause German job titles + company names + numeric suffixes) exceeded `100` characters, violating `RawJobRecord.source_job_id` (`Field(..., min_length=1, max_length=100)` in [etl/app/models/raw.py](../etl/app/models/raw.py#L15)) and matching `VARCHAR(100)` in `stg_job_postings` ([create_staging.sql](../sql/postgresql/01_staging/create_staging.sql#L23)) and `job_postings` ([create_core.sql](../sql/postgresql/02_core/create_core.sql#L39)).
- **Current Fix Status:** [arbeitnow.py](../etl/app/connectors/arbeitnow.py#L73-L75) deterministically compacts IDs longer than 100 chars into `f"{source_id_str[:67]}-{sha256[:32]}"` (`100` chars exact), preserving uniqueness and original `slug`/`url` inside `raw_payload`.
- **Remaining Systemic Gap:** The compaction helper is embedded inline in `ArbeitnowConnector` rather than shared across connectors. `GreenhouseConnector`, `LeverConnector`, and future connectors (Ashby/SmartRecruiters) lack this helper, risking `RawJobRecord` validation failures if a composite `{token}:{id}` exceeds 100 chars.

---

## 4. Deduplication & Source Mapping Audit

- **Staging Uniqueness ([etl/app/staging/writer.py](../etl/app/staging/writer.py)):** Uses `DeduplicationDetector` within-run + `WHERE NOT EXISTS` against `stg_job_postings(source_name, source_job_id)`. Note: `stg_job_postings` lacks a database-level `UNIQUE (source_name, source_job_id)` constraint, relying on application checks.
- **Core Uniqueness ([create_core.sql](../sql/postgresql/02_core/create_core.sql#L59)):** Enforces `CONSTRAINT uq_job_source UNIQUE (source_name, source_job_id)`. Existing keys refresh `last_seen_at`, update mutable attributes, and reactivate `is_active = TRUE`.
- **Cross-Source & Within-Source Semantic Deduplication ([detector.py](../etl/app/deduplication/detector.py)):**
  - `compute_dedup_hash()` hashes `title.lower() | company_normalized_name.lower() | country_code.upper() | city.lower()`.
  - **Audit Findings:**
    1. **Same-source multi-ID duplicates:** Proven in [PHASE_21_FINAL_PRE_APPROVAL_AUDIT.md](PHASE_21_FINAL_PRE_APPROVAL_AUDIT.md#L7-L15) — Toast posted identical Dublin Android jobs under two Greenhouse IDs (`toast:8333416` and `toast:8038744`). `uq_job_source` treated them as separate jobs; `CoreLoader` flagged `toast:8038744` in `cross_source_duplicate_candidates` yet still planned insertion for both unless `skip_same_source_duplicate_hashes` is enabled.
    2. **Cross-source double-counting:** When a Greenhouse/Lever role is syndicated to Remotive or Arbeitnow, both records remain `is_active = TRUE` in `job_postings` and `fact_job_postings`. No canonical source precedence (`ATS > aggregator`) suppresses duplicates in analytics counts.
    3. **Hash brittleness:** Minor punctuation, remote tags (`"(Remote)"`), or city alias differences (`Bengaluru` vs `Bangalore`) yield different `dedup_hash` values.

---

## 5. Multi-Snapshot Job Count Inflation Audit

Verified across [etl/app/analytics_loader/loader.py](../etl/app/analytics_loader/loader.py), [sql/postgresql/03_analytics/create_analytics.sql](../sql/postgresql/03_analytics/create_analytics.sql), and [backend/app/repositories/analytics.py](../backend/app/repositories/analytics.py):

- **Do multiple daily snapshots inflate `GET /api/analytics/*` counts?** **No — for single-day snapshots.**
  - `fact_job_postings` enforces `CONSTRAINT uq_fact_job_date UNIQUE (job_id, date_key)` (idempotent re-runs on the same `date_key`).
  - All snapshot endpoints (`/overview`, `/skills`, `/skills/{id}`, `/locations`, `/companies`) resolve one `snapshot_date` (`MAX(date_key)` by default) and filter `WHERE f.date_key = %s AND f.is_active = TRUE`.
- **Where count distortion STILL occurs if improperly operated:**
  1. **Capped Runs Disable Expiry (`enable_expiry` safety gate):** Because Remotive (`limit=100`), Arbeitnow (`max_pages=3`), and Greenhouse (`max_boards=20/24`) return `RunCompleteness.CAPPED`, `CoreLoader` refuses to mark missing jobs `is_active = FALSE`. Dead jobs stay `is_active = TRUE` across future daily snapshots, causing stale active counts to accumulate monotonically over time.
  2. **Fact Table Growth with Inactive Rows:** `AnalyticsLoader` copies every row in `job_postings` (including `is_active = FALSE` rows) into `fact_job_postings` on every `date_key`, creating `O(total_historical_jobs × days)` storage growth on Neon free tier (`0.5 GB`).
  3. **`/api/analytics/data-quality` vs `/overview` Population:** `get_data_quality_metrics()` counts all rows in `job_postings` (active + inactive), whereas `/overview` counts `fact_job_postings` where `is_active = TRUE` for `snapshot_date`.

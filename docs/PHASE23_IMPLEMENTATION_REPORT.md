# Phase 23 — Implementation Report (Phase 1 Collection Expansion)

**Date:** `2026-12-07`  
**Status:** Implemented locally, offline test suite green (`160` ETL tests + `29` Backend tests), Neon dry-run verified (`transaction_read_only = on`). **Zero Neon bulk writes, zero workflow activations, and zero Git commits/pushes performed.**

---

## 1. Source Connectors & Shared Reliability Changes

| Area | Files Changed / Added | Summary of Changes |
|---|---|---|
| **Shared ID & Reporting Utilities** | [id_utils.py](../etl/app/connectors/id_utils.py) | Added `normalize_source_job_id(raw_id, max_len=100)` using deterministic `prefix[:67]-{sha256[:32]}` compaction when length exceeds `100` chars, plus `BoardFetchReport` for uniform per-board/company reporting across Greenhouse, Lever, Ashby, and Remotive. |
| **HTTP Client Resilience** | [http_client.py](../etl/app/connectors/http_client.py) | Added bounded `jitter_ratio` (`±10%` enabled on ATS/Arbeitnow connectors; deterministic `rand_fn` injection for tests) while preserving `Retry-After` honoring (max `120s`), exponential backoff, and fail-fast on non-retryable `4xx` responses. |
| **Connector Config & Profiles** | [config.py](../etl/app/connectors/config.py) | • Raised `GreenhouseConfig.max_boards_per_run` default to `30` (resolving the `20 < 24` truncation of `CURATED_GREENHOUSE_BOARD_TOKENS`).<br>• Raised `LeverConfig.page_size` to `100` and `max_companies_per_run` to `30`; added `eu_company_slugs` + `eu_base_url` (`https://api.eu.lever.co/v0/postings`).<br>• Added `AshbyConfig` + curated `CURATED_ASHBY_BOARD_NAMES` (`linear`, `ramp`, `notion`, `perplexity`, `supabase`, `posthog`).<br>• Added `RemotiveConfig.categories` (`PHASE1_REMOTIVE_CATEGORIES = ["software-dev", "data", "devops", "qa"]`) and `ArbeitnowConfig.max_pages = 5`.<br>• Added `build_phase1_expansion_settings()` enabling all 5 sources while preserving backwards compatibility in `build_curated_source_settings()`. |
| **Greenhouse Connector** | [greenhouse.py](../etl/app/connectors/greenhouse.py) | Integrated all 24 curated tokens cleanly without truncation, added `BoardFetchReport` telemetry (`last_board_reports`), bounded source IDs via `normalize_source_job_id`, and added a consecutive-failure circuit breaker (`max_consecutive_failures=3`). |
| **Lever Connector** | [lever.py](../etl/app/connectors/lever.py) | Default `page_size=100` pagination with seen-ID loop guard, EU host (`api.eu.lever.co`) support alongside US (`api.lever.co`), `normalize_source_job_id` 100-char enforcement, `last_company_reports`, and circuit breaker. |
| **Ashby Connector** | [ashby.py](../etl/app/connectors/ashby.py) *(New)* | Dedicated `AshbyConnector` calling `GET https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true`, supporting cursor pagination (`nextCursor`/`moreDataAvailable`), filtering `isListed == False` roles, compacting IDs <= 100 chars, preserving `_board_name`, and emitting `last_board_reports`. |
| **Remotive Connector** | [remotive.py](../etl/app/connectors/remotive.py) | Added sequential multi-category collection (`last_category_reports`) deduplicated across categories, strictly obeying `min_request_interval_seconds=35.0` between requests and configured `limit` bounds. |
| **Arbeitnow Connector** | [arbeitnow.py](../etl/app/connectors/arbeitnow.py) | Preserved deterministic 100-char ID compaction (`normalize_source_job_id`), added loop-guard termination when repeated pages yield zero unseen IDs, and exposed `last_pages_fetched`. |
| **Connector Factory** | [factory.py](../etl/app/connectors/factory.py) | Updated `build_enabled_connectors()` to instantiate `AshbyConnector` when `cfg.ashby.enabled` and `board_names` are configured, and support Lever `eu_company_slugs`. |

---

## 2. Normalization, Compensation, Deduplication & Remediation Modules

| Module | Summary of Changes |
|---|---|
| **Compensation & Employment** ([salary.py](../etl/app/transformers/salary.py), [employment.py](../etl/app/transformers/employment.py)) | Added `parse_ashby_compensation()` extracting structured `Salary` components (`compensationType == "Salary"`, `minValue`, `maxValue`, `currencyCode`, `interval="1 YEAR"`) only when `shouldDisplayCompensationOnJobPostings` is not false; added `"1 year"`, `"1 month"`, `"1 hour"` periods and Ashby PascalCase employment (`FullTime`, `PartTime`) + `"hybrid"` location hint handling. |
| **Main Job Normalizer** ([normalizer.py](../etl/app/transformers/normalizer.py)) | Added HTML entity unescaping (`html.unescape`) inside `_extract_description()` (fixing `&lt;p&gt;` in Arbeitnow pilot/live payloads), `descriptionHtml` fallback, and Ashby field mapping (`_board_name`, `department`/`team`, `publishedAt`, `jobUrl`, `secondaryLocations`, `address`, `isRemote`, `workplaceType`, `compensation`). |
| **Deduplication & ATS Precedence** ([detector.py](../etl/app/deduplication/detector.py), [loader.py](../etl/app/core_loader/loader.py), [models.py](../etl/app/core_loader/models.py)) | Added `normalize_dedup_title()` (strips `(m/w/d)`, `(Remote)`, `(Hybrid)` suffixes), `normalize_dedup_city()` (`Bangalore` ↔ `Bengaluru`, German umlauts), and `source_priority()` (`ATS = 1` > `Aggregator = 2`). Added opt-in `prefer_ats_precedence=True` and `skip_cross_source_duplicates=True` flags in `CoreLoader.run()`. |
| **Legacy Pilot Remediation** ([remediation.py](../etl/app/core_loader/remediation.py) *(New)*) | Added read-only `LegacyCoreJobRow`, `LiveAvailabilityResult`, and `evaluate_legacy_job()` analyzer evaluating role classification, skill re-extraction, location/URL validation, live availability, and cross-source ATS overlap without modifying DB rows. |

---

## 3. Offline & Dry-Run Verification Results

- **ETL Test Suite (`pytest etl/tests -v`):** **`160 passed, 0 failed, 0 skipped`** (includes 7 new Phase 23 unit/integration tests in [test_phase23_expansion.py](../etl/tests/test_phase23_expansion.py)).
- **Backend Test Suite (`pytest tests -v` in `backend/`):** **`29 passed, 0 failed, 0 skipped`**.
- **Neon Read-Only Dry-Run (`BEGIN READ ONLY` + `ROLLBACK`):** Executed [phase23_dryrun_and_remediation.py](file:///C:/Users/manoh/.gemini/antigravity/brain/a5ceeb0a-ac75-4792-9180-b4782f288ea8/scratch/phase23_dryrun_and_remediation.py) cleanly (`exit 0`); archived results in [phase23_dryrun_and_remediation.json](file:///C:/Users/manoh/.gemini/antigravity/brain/a5ceeb0a-ac75-4792-9180-b4782f288ea8/scratch/phase23_dryrun_and_remediation.json).

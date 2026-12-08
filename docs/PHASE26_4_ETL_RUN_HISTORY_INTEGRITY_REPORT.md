# Phase 26.4 — ETL Run-History Integrity Report

**Generated:** 2026-12-08  
**Scope:** Run-history transaction ordering in `daily_collection.py`, failure-path rollback semantics, and per-source freshness aggregation in `backend/app/repositories/analytics.py`.  
**Strict Boundaries Observed:** Zero Neon production writes, zero migrations, zero live runs, zero workflow edits, zero Git commits/pushes.

---

## 1. Audited Execution Sequence & Root Cause Found

Tracing the live Phase 26 path across [daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/daily_collection.py), [orchestrator.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/orchestrator.py), [writer.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/staging/writer.py), and [loader.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/loader.py) confirmed a transaction-ordering gap:

1. **Before Phase 26.4:**
   `main()` in `daily_collection.py` executed:
   `staging_writer.write_batch(...)` → `staging_writer.record_run(ingestion_summary.run)` (committed `'success'`/`'partial_success'` to `etl_runs` and `etl_source_logs`) → `CoreLoader(...).run(...)`.
   If `CoreLoader` raised an exception and rolled back core tables (`job_postings`, `job_skills`), `etl_runs` still retained a committed `'success'` row, causing `/api/analytics/overview` freshness to report a failed promotion as a fresh update.

2. **Per-Source Freshness Query in Backend ([repositories/analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/repositories/analytics.py#L101-L111)):**
   `source_freshness` previously ran `SELECT source_name, MAX(end_timestamp) AS last_success_at, COALESCE(SUM(records_extracted), 0)::int AS records_extracted FROM etl_source_logs WHERE status = 'success' GROUP BY source_name`, which summed historical `records_extracted` across all past runs rather than reporting the latest successful run's count, and did not verify the parent `etl_runs.status`.

---

## 2. Changes Implemented

| File | Change |
|---|---|
| [etl/app/pipeline/daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/daily_collection.py#L254-L333) | Extracted `_persist_live_run(...)` and `_build_failed_promotion_run(...)`: `CoreLoader` now executes **before** `staging_writer.record_run(...)`. On promotion success, `ingestion_summary.run.end_timestamp` advances to promotion completion and `etl_runs` + `etl_source_logs` record the true run status (`'success'`, `'partial_success'`, or `'failed'`). On `CoreLoader` failure, `conn.rollback()` clears any aborted state, `record_run(...)` writes `status = 'failed'`, `records_inserted = 0`, `records_updated = 0`, `error_message = redact_secrets("core_promotion_failed: ...")`, and marks all `source_logs` as `SourceLogStatus.FAILED`, then re-raises the exception. |
| [backend/app/repositories/analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/repositories/analytics.py#L101-L111) | Updated `source_freshness` to `SELECT DISTINCT ON (s.source_name) s.source_name, s.end_timestamp AS last_success_at, COALESCE(s.records_extracted, 0)::int AS records_extracted FROM etl_source_logs s JOIN etl_runs r ON r.run_id = s.run_id WHERE s.status = 'success' AND r.status IN ('success', 'partial_success') AND s.end_timestamp IS NOT NULL ORDER BY s.source_name ASC, s.end_timestamp DESC, s.log_id DESC`. Preserves `SourceFreshnessItem` API contract 100%. |
| [etl/tests/test_phase26_daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_phase26_daily_collection.py#L374-L558) | Added `_RecordingStagingWriter`, `_FailingCoreRepo`, and tests for promotion-before-run-history ordering, `CoreLoader` failure rollback + secret redaction + `FAILED` `source_logs`, retry without duplicate job records, partial success, and total collection failure. |
| [backend/tests/test_analytics_api.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/tests/test_analytics_api.py#L216-L273) | Updated and added unit tests verifying `DISTINCT ON (s.source_name)`, `JOIN etl_runs`, exclusion of failed runs, partial-success runs, missing source history, and latest per-source `records_extracted`. |

---

## 3. Run-History Semantics Matrix

| Collection Outcome | Promotion Outcome | Recorded `etl_runs.status` | `etl_source_logs.status` | Advances `latest_etl_run_at`? |
|---|---|---|---|---|
| `success` (all sources OK) | `success` (`CoreLoader` commits) | `success` | `success` per source | **Yes** |
| `partial_success` (≥1 source OK, ≥1 failed) | `success` (`CoreLoader` commits) | `partial_success` | `success` / `failed` per source | **Yes** (with `latest_etl_status='partial_success'`) |
| `success` or `partial_success` | **Failed (`CoreLoader` raises & rolls back)** | **`failed`** (`records_inserted=0`) | **`failed`** across all sources | **No** (previous success preserved or `None`) |
| `failed` (all sources failed) | `0` eligible jobs | `failed` | `failed` per source | **No** |

Historical records (`etl_runs` `1..3` and Dec 7 `1,036` `job_postings`) remain untouched; no synthetic December 7 `etl_runs` row was fabricated.

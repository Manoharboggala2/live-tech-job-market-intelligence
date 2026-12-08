# Phase 26 — Automated Test & Verification Report

**Generated:** 2026-12-08  
**New Test Suite:** [test_phase26_daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_phase26_daily_collection.py) (`7` comprehensive test cases)  
**Test Totals:** **240 ETL tests passed** + **29 Backend API tests passed** (`269 passed, 0 failed`)

---

## 1. Test Execution Commands & Observed Results

| Suite | Command | Outcome | Notes |
|---|---|---|---|
| Compile Check | `python -m compileall etl\app backend\app -q` | **Exit 0** | Clean bytecode compile across all ETL & backend modules |
| Full ETL Suite | `python -m pytest etl\tests -q` | **240 passed, 0 failed** (`7.92s`, 1 AnyIO warning) | Includes all connector, validator, dedup, core loader, snapshot, scalability, Phase 19–24 quality, and Phase 26 suites |
| Full Backend Suite | `python -m pytest backend\tests -v` | **29 passed, 0 failed** (`6.70s`, 2 deprecation warnings) | Includes AsyncConnectionPool `_configure_connection` INTRANS regression, config, health, caching, and analytics API suites |
| Live Dry-Run Integration | `python -m app.pipeline.daily_collection --verify-url-sample 15` | **Exit 0** (`396.27s`, `status=success`) | Live 5-source extraction (`8,722` raw) + Neon `BEGIN READ ONLY` + `ROLLBACK` (`15/15` URL checks `verified_open`) |

---

## 2. Phase 26 Coverage Matrix (`Task 7`)

| Requirement | Verified By | Observed Assertion Coverage |
|---|---|---|
| New job insertion & skill linking | `test_incremental_insert_update_idempotency_and_missing_field_protection`, [test_core_loader.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_core_loader.py) | Verifies `first_seen_at`, `last_seen_at`, `job_skills` insertion, and count accounting (`new_jobs_inserted == 1`). |
| Existing job updates | `test_incremental_insert_update_idempotency_and_missing_field_protection` | Verifies changed title updates in place while preserving original `first_seen_at` and advancing `last_seen_at`. |
| Idempotency across re-runs | `test_incremental_insert_update_idempotency_and_missing_field_protection` | Re-running identical payload yields `0` duplicates, `0` unintended updates, `1` refresh, and unchanged `first_seen_at`. |
| Missing-field protection | `test_incremental_insert_update_idempotency_and_missing_field_protection` | Re-sending empty description, missing salary, empty location, `unknown` work mode, and empty employment type protects populated DB fields and appends new skills without erasing prior skills. |
| Source pagination | [test_connectors.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_connectors.py), [test_greenhouse_and_lever.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_greenhouse_and_lever.py), [test_phase23_expansion.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_phase23_expansion.py) | Covers Arbeitnow `max_pages` cap & loop termination, Lever `page_size=100` & EU host, Ashby cursor pagination, Remotive multi-category spacing. |
| Partial source failures | `test_failed_and_partial_runs_do_not_increment_missing_or_expire`, [test_staging_and_orchestrator.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_staging_and_orchestrator.py) | One broken connector returns `partial_success` while healthy sources complete cleanly. |
| Retry behavior (backoff + jitter + counter) | `test_http_client_bounded_backoff_jitter_and_retry_count_tracking` | Verifies `max_backoff_seconds` bound, deterministic `jitter_ratio=0.2` sleep calculation `[12.0, 18.0]`, and `retry_count == 2`. |
| Concurrent execution protection | `test_cli_safety_gates_and_advisory_lock_concurrency_protection`, `test_daily_collection_github_workflow_safety_contract` | Mocked `pg_try_advisory_lock` returning `False` cleanly aborts with exit code `3`; workflow YAML asserts `concurrency.group: daily-job-collection` & `cancel-in-progress: false`. |
| Lifecycle expiry thresholds & URL verification | `test_consecutive_missing_run_threshold_and_live_verification_protection` | Missing 1 and 2 runs increments `consecutive_missing_runs` (`1`, `2`) without expiring; run 3 (`>= 3` & `>= 14d`) verifies URLs, keeping live URLs active and expiring closed jobs (`expired_at` set). |
| Failed / incomplete source safety | `test_failed_and_partial_runs_do_not_increment_missing_or_expire`, [test_lifecycle_tracking.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_lifecycle_tracking.py) | `FAILED`, `PARTIAL`, `CAPPED`, `RATE_LIMITED`, `TRUNCATED`, and `EMPTY` runs never increment `consecutive_missing_runs` or deactivate postings. |
| Collection report accuracy & credential redaction | `test_collection_report_contains_all_required_fields_and_redacts_secrets`, `test_cli_safety_gates_and_advisory_lock_concurrency_protection` | Verifies all Task 5 fields, password masking (`***`), `--live` requiring `--confirm-live`, scheduled dry-run rejection, and GitHub Actions gate contract. |

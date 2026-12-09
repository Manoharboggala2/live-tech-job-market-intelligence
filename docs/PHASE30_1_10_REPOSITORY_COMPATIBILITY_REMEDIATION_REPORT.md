# Phase 30.1.10 — Repository Schema Compatibility Remediation Report

**Date:** 2026-12-09  
**Strict Scope Preserved:** Local source-code modifications and offline tests only. Zero Neon writes, zero production ETL runs, zero migrations/deployments, zero classifier rule changes, zero frontend changes, zero Git commits/pushes, and Phase 30.1.7 recovery snapshot untouched.

---

## 1. Three Original Defects Remediated

1. **Defect 1 — Incomplete Experience Column Detection:** `PsycopgCoreRepository.supports_experience_columns()` previously checked only `experience_level` (1 of 7 columns).
2. **Defect 2 — Silent Degradation on Incomplete Schema:** `CoreLoader.run()` silently skipped experience classification when `supports_experience_columns()` returned `False`.
3. **Defect 3 — Singular `insert_job_posting()` Omission:** `PsycopgCoreRepository.insert_job_posting()` did not persist the 7 experience columns, unlike `insert_job_postings_batch()`.

---

## 2. Files Modified

| File | Summary of Remediation |
|---|---|
| [etl/app/core_loader/repository.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/repository.py) | Defined `EXPECTED_EXPERIENCE_COLUMNS` (all 7 columns); implemented `get_missing_experience_columns()` & `supports_experience_columns()` on `CoreRepository`, `InMemoryCoreRepository`, and `PsycopgCoreRepository`; extracted shared `_build_job_insert_columns_and_params()` used by both `insert_job_posting()` and `insert_job_postings_batch()`. |
| [etl/app/core_loader/loader.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/loader.py) | Added `require_experience_classification: bool = True` to `CoreLoader.run()`; raises an actionable `RuntimeError` listing exact missing columns on incomplete schemas unless `require_experience_classification=False` is explicitly passed. |
| [etl/app/pipeline/runner.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/runner.py) | Added `get_missing_experience_columns()` delegation on `ReadOnlyReconcilingCoreRepository`. |
| [etl/tests/test_etl_experience_classification.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_etl_experience_classification.py) | Added Stage 2 schema-detection, incomplete-schema `CoreLoader`, and singular/batch insertion parity tests. |

---

## 3. Implementation Decisions & Before/After Behavior

- **Authoritative 7-Column Detection (`get_missing_experience_columns`):** Queries `information_schema.columns` with `column_name = ANY(%s)` for `EXPECTED_EXPERIENCE_COLUMNS`, caches the missing tuple per `PsycopgCoreRepository` instance (`_missing_experience_cached`), and propagates permission/connection errors without masking them as missing columns.
- **Before vs. After:**
  - *Partial schema (1–6 columns present):* Previously returned `True` and crashed later with `UndefinedColumn`. Now returns `False` and reports the exact missing columns.
  - *Incomplete schema in `CoreLoader`:* Previously silently skipped classification. Now raises `RuntimeError` naming the missing columns by default (`require_experience_classification=True`), with explicit opt-out (`require_experience_classification=False`) for legacy schemas.
  - *Singular `insert_job_posting()`:* Previously omitted all 7 experience fields. Now shares `_build_job_insert_columns_and_params()` with `insert_job_postings_batch()`, preserving exact column/parameter order and `NULL`s, and raising `RuntimeError` if experience fields are passed on an incomplete schema.

---

## 4. New Regression Tests Added ([test_etl_experience_classification.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_etl_experience_classification.py))

1. `test_schema_detection_all_seven_partial_missing_errors_and_caching` — tests all 7 present + cached (1 query), only `experience_level` present (6 missing), 6 present (1 missing), all 7 missing, and `PermissionError` / `ConnectionError` propagation.
2. `test_core_loader_incomplete_schema_raises_actionable_error_and_allows_explicit_legacy` — verifies actionable `RuntimeError` naming missing columns and explicit legacy mode (`require_experience_classification=False`).
3. `test_psycopg_repository_persists_experience_columns_when_supported` — verifies identical column/parameter mapping and `NULL` preservation across both `insert_job_postings_batch()` and singular `insert_job_posting()`.
4. `test_singular_insert_rejects_experience_fields_on_incomplete_schema_and_supports_legacy_payload` — verifies singular insert rejects incomplete schemas when experience fields are present and handles legacy payloads cleanly.

---

## 5. Full Regression Test Results

| Check | Command | Result |
|---|---|---|
| **ETL Compilation** | `python -m compileall etl\app -q` | **Exit `0`** |
| **Full ETL Suite** | `pytest tests -v` (in `etl/`, includes `test_core_loader.py`, `test_etl_experience_classification.py`, `test_scalability_batching.py`, `test_phase26_daily_collection.py`) | **254 passed, 0 failed** (`2.82s`, 1 `anyio` deprecation warning) |
| **Backend Compilation** | `python -m compileall backend\app -q` | **Exit `0`** |
| **Backend Suite** | `pytest backend\tests -v` | **42 passed, 0 failed** (`2.59s`, 3 deprecation warnings) |

---

## 6. Performance Impact, Remaining Risks & Deployment Requirements

- **Performance Impact:** Zero additional round-trips (`get_missing_experience_columns()` executes a single `information_schema.columns` query cached per repository instance, and is skipped on batch inserts without experience payloads).
- **Remaining Risks:** None.
- **Production Deployment Requirements:** Migration `004` is already applied in production Neon (`7/7` columns present); deploying the updated `etl/` code requires no additional database migration.

# Phase 30.1.9 — Database Compatibility & Existing-Job Update Path Audit

**Date:** 2026-12-09  
**Mode:** Strictly Read-Only Audit (Zero source code modifications, zero Neon writes, zero ETL runs, zero migrations/deployments/Git operations).  
**Final Assessment:** **READY WITH CONDITIONS** *(Production Neon already has all 7 Migration `004` columns, so normal `CoreLoader` batch operations are compatible today; however, 3 confirmed compatibility defects in `PsycopgCoreRepository` should be remediated before relying on `supports_experience_columns()` for partial/legacy schemas.)*

---

## 1. Database Schema Detection & All Seven Column Compatibility

Inspected `PsycopgCoreRepository.supports_experience_columns()` in [etl/app/core_loader/repository.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/repository.py):

- **Verified Behavior:** Queries `information_schema.columns` for `table_schema = current_schema() AND table_name = 'job_postings' AND column_name = 'experience_level'`.
- **Confirmed Defect 1 (Incomplete 7-Column Check):** `supports_experience_columns()` checks **only 1 column (`experience_level`)**, not all 7 Migration `004` columns (`experience_classification_status`, `experience_required_years_min`, `experience_required_years_max`, `experience_classification_reason`, `experience_evidence`, `experience_classifier_version`).
  - *Impact:* In Scenario 2 (incomplete/partial migration where `experience_level` exists but another experience column is missing), `supports_experience_columns()` returns `True`, causing `fetch_existing_job_states`, `insert_job_postings_batch`, and `update_existing_jobs_batch` to fail with `UndefinedColumn`.
- **Confirmed Defect 2 (Silent Degradation on Missing Schema):** When `supports_experience_columns()` returns `False`, `CoreLoader` sets `exp_cls = None` and omits all 7 experience columns from `INSERT` and `UPDATE` without raising an explicit error. While safe against SQL crashes on legacy schemas, it silently discards classification data if a target schema is un-migrated.
- **Confirmed Defect 3 (`insert_job_posting` Singular Method Omission):** `PsycopgCoreRepository.insert_job_posting()` (lines 516–567) only checks `supports_job_url_column()` and omits the 7 experience columns. (`CoreLoader` uses `insert_job_postings_batch()`, so normal `CoreLoader` runs are unaffected.)

---

## 2. Cache & Error Handling Behavior

- **Cache Behavior (Verified):** `self._supports_experience_cached` caches the `bool` per `PsycopgCoreRepository` instance (`mock_cur_1.execute.call_count == 1` across 2 calls in Scenario 1). Because each ETL run instantiates a fresh `PsycopgCoreRepository`, cross-run staleness does not occur; mid-run DDL changes would only affect a long-lived instance.
- **Error Handling (Verified):** In Scenario 3 (`PermissionError` / DB inspection failure on `information_schema.columns`), `supports_experience_columns()` does **not** catch or mask the exception as `False`; the exception propagates cleanly and aborts persistence before any corrupted/unclassified write can occur.

---

## 3. SQL Mapping Verification (`PsycopgCoreRepository`)

| Method | Verified Findings |
|---|---|
| `supports_experience_columns()` | Parameter-free `SELECT EXISTS(...)` on `information_schema.columns` (`current_schema()`). |
| `fetch_existing_job_states()` | Selects all 7 experience columns in exact order (`r[22]..r[28]`) when `supports_experience_columns()` is `True`, or `NULL` casts when `False`. |
| `insert_job_postings_batch()` | Calls `supports_experience_columns()` only when `any("experience_level" in p for p in payloads)`; appends all 7 columns and `%s` parameters in matching order. |
| `update_existing_jobs_batch()` | Appends all 7 `SET col = %s` clauses and parameters in matching order when `has_exp and "experience_level" in u`. |

---

## 4. `CoreLoader.run()` Call Sites & `update_existing_changed_fields`

*(Note: the method name is `CoreLoader.run(...)`; there is no `CoreLoader.load(...)`.)*

| Call Site | File & Line | `update_existing_changed_fields` Value |
|---|---|---|
| `_persist_live_run()` *(live production collection)* | [daily_collection.py#L311-L326](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/daily_collection.py#L311-L326) | **`True`** |
| `execute_daily_collection()` → `IntegratedPipelineRunner.run()` | [daily_collection.py#L368-L392](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/daily_collection.py#L368-L392) | **`True`** |
| `IntegratedPipelineRunner.run()` *(default parameter)* | [runner.py#L247](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/runner.py#L247) | `False` *(overridden to `True` by `daily_collection.py`)* |
| `CoreLoader.run()` *(default parameter)* | [loader.py#L64](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/loader.py#L64) | `False` *(overridden to `True` by `daily_collection.py`)* |

**Verified:** Normal production execution (`daily_collection.py` → `CoreLoader.run`) reaches experience classification on **both** new-job inserts and existing-job updates (`update_existing_changed_fields=True`).

---

## 5. Offline Schema & Existing-Job Update Test Results

Executed `scratch/audit_30_1_9_verify.py` and the ETL test subset (`24 passed, 0 failed` in `4.13s`):

- **Schema Scenarios (`PsycopgCoreRepository` mocks):**
  - Scenario 1 (Complete): `supports_experience_columns()` returns `True`, cached on 2nd call (`1` SQL call).
  - Scenario 2 (Incomplete): Returns `True` when only `experience_level` exists (**Confirmed Defect 1**).
  - Scenario 3 (DB error): `PermissionError` propagates cleanly (**Verified**).
- **10 Existing-Job Update Scenarios (`InMemoryCoreRepository` + `CoreLoader`):**
  1. Unchanged title/desc + matching version (`s1`) → `refreshed` (no `UPDATE`, classification preserved).
  2. Changed title (`s2`) → `updated` (recalculated to `internship`).
  3. Changed description (`s3`) → `updated` (recalculated to `junior`).
  4. Both fields changed (`s4`) → `updated` (recalculated to `senior`).
  5. Classifier version `NULL` (`s5`) → `updated` (recalculated to `senior`, `v1.0.0`).
  6. Older classifier version `'v0.9.0'` (`s6`) → `updated` (recalculated to `senior`, `v1.0.0`).
  7. Valid current classification (`s7`) → `refreshed` (preserved).
  8. Description changed, same output (`s8`) → `updated` (`description` updated, `mid` preserved idempotently).
  9. Description changed, different output (`s9`) → `updated` (`mid` → `senior`).
  10. Observation-refresh path (`update_existing_changed_fields=False`, `s10`) → `refreshed` (experience preserved).
- **Deduplication & Idempotency (Verified):** Verified by `test_end_to_end_staging_to_core_classifies_all_categories_and_handles_duplicates`, `test_update_paths_recalculate_on_title_desc_or_version_change_and_protect_unchanged`, `test_core_loader_is_idempotent_and_flags_cross_source_duplicates`, and `test_incremental_insert_update_idempotency_and_missing_field_protection`.

---

## 6. Recommended Corrections (For a Separate Remediation Phase)

1. Update `PsycopgCoreRepository.supports_experience_columns()` to verify **all 7** Migration `004` columns (`COUNT(DISTINCT column_name) = 7`), and raise an explicit `RuntimeError` if `1..6` columns exist (partial migration) rather than returning `True` or silently skipping.
2. Decide whether `supports_experience_columns() == False` in production should fail fast instead of silently skipping classification.
3. Add the 7 experience columns to `PsycopgCoreRepository.insert_job_posting()` (singular) for parity with `insert_job_postings_batch()`.

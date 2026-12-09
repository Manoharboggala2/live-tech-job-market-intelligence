# Phase 30.1.8 — ETL Experience Classification Implementation Report

**Date:** 2026-12-09  
**Strict Scope Preserved:** Local source-code changes and offline tests only. Zero production Neon writes, zero production ETL runs, zero migrations applied, zero classifier rule changes, zero frontend changes, zero deployments, zero Git commits/pushes, and Phase 30.1.7 recovery snapshot untouched.

---

## 1. Original ETL Architecture & Selected Integration Point

- **Original Flow:** `SourceConnector` → `ETLOrchestrator` (`JobNormalizer` → `JobValidator` → `DeduplicationDetector` → `StagingMapper` → `StagingWriter` into `stg_job_postings`) → `CoreLoader` (normalizes `stg_job_postings.raw_payload`, classifies roles & skills, maps companies/locations, and inserts/updates `job_postings`).
- **Selected Integration Point:** **`CoreLoader` ([loader.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/loader.py)) + `CoreRepository` ([repository.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/repository.py))** via the thin bridge [etl/app/transformers/experience.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/transformers/experience.py).
- **Why:**
  1. `CoreLoader` already owns canonical `title`/`description` merging on existing-job updates (`merged_title`, `merged_desc`), guaranteeing classification uses the exact values persisted to `job_postings`.
  2. `stg_job_postings` (`raw_payload JSONB`) remains untouched—no staging schema changes required.
  3. `importlib.util.spec_from_file_location` avoids `app.*` namespace collisions between `backend/` and `etl/` while reusing [experience_classifier.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/experience_classifier.py) (`v1.0.0`) as the single source of truth.

---

## 2. Files Modified & Created

| File | Change Summary |
|---|---|
| [etl/app/transformers/experience.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/transformers/experience.py) *(new)* | Loads `backend/app/services/experience_classifier.py` via `importlib.util.spec_from_file_location`; exposes `classify_experience`, `CLASSIFIER_VERSION`, and `validate_experience_classification` enforcing Migration `004` `CHECK` constraints. |
| [etl/app/core_loader/models.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/models.py) | Added the 7 optional experience fields to `ExistingJobState`. |
| [etl/app/core_loader/repository.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/repository.py) | Added `supports_experience_columns()` (cached `information_schema.columns` check on `PsycopgCoreRepository`; `True` on `InMemoryCoreRepository`), extended `fetch_existing_job_states`, `insert_job_postings_batch`, and `update_existing_jobs_batch`. |
| [etl/app/core_loader/loader.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/loader.py) | Integrated `classify_experience` into both new-job insertion and `update_existing_changed_fields` update paths. |
| [etl/app/pipeline/runner.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/runner.py) | Added `supports_experience_columns()` delegation on `ReadOnlyReconcilingCoreRepository`. |
| [etl/tests/test_etl_experience_classification.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_etl_experience_classification.py) *(new)* | Added offline unit, repository, and end-to-end staging-to-core integration tests. |

---

## 3. Insert & Update Behavior and Existing-Record Protection

- **New Job Insertion:** Inside `CoreLoader`'s per-record `try ... except`, `classify_experience(canonical.title, canonical.description)` computes and validates all 7 experience fields and attaches them to `job_payload` for `insert_job_postings_batch`.
- **Existing Job Refresh (`refresh_job_observations_batch`):** Never modifies any experience column.
- **Existing Job Update (`update_existing_changed_fields=True`):**
  - Computes `exp_source_changed = (merged_title != state.title or merged_desc != state.description or state.experience_classifier_version != EXPERIENCE_CLASSIFIER_VERSION)`.
  - Recalculates **only** when `merged_title` changes, `merged_desc` changes, or the stored `experience_classifier_version` differs from `"v1.0.0"` (including `None`).
  - Unchanged records with matching `"v1.0.0"` skip recalculation completely and preserve their stored classifications.

---

## 4. Error Handling

- `validate_experience_classification` validates `experience_level`, `classification_status`, non-empty `classifier_version`, and non-negative `required_years_min`/`required_years_max` (`max >= min`) before persistence.
- Any exception raised during classification or validation is caught by `CoreLoader`'s existing `try ... except` block, recorded as a `CoreExclusion` in `report.mapping_errors`, and prevents inserting/updating an improperly classified record.

---

## 5. Offline Verification & Regression Results

| Suite | Command | Result |
|---|---|---|
| **ETL Compilation** | `python -m compileall etl\app -q` | **Exit `0`** |
| **ETL Pytest Suite** | `pytest tests -v` (in `etl/`) | **251 passed, 0 failed** (`12.44s`, 1 deprecation warning) |
| **Backend Compilation** | `python -m compileall backend\app -q` | **Exit `0`** |
| **Backend Pytest Suite** | `pytest backend\tests -v` | **42 passed, 0 failed** (`7.66s`, 3 deprecation warnings) |

- **New ETL Coverage ([test_etl_experience_classification.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_etl_experience_classification.py)):** Verified bridge loading & constraint validation, all 5 confirmed levels (`fresher`, `internship`, `junior`, `mid`, `senior`) + `ambiguous` (`3+`) + `not_specified` (title-only & `None`), within-run duplicate rejection, idempotent reprocessing (`0` updates), `title`/`description`/version-mismatch recalculation, error isolation (`mapping_errors`), and `PsycopgCoreRepository` SQL parameterization.
- **Performance Impact:** Zero additional DB round-trips (`supports_experience_columns()` is cached once per repository instance and skipped when payloads omit `experience_level`); classification runs in-memory inside the existing `batch_size=250` loop (`test_offline_scalability_benchmarks_100_and_1000_jobs` passed).

---

## 6. Deployment & Migration Requirements & Risks

- **Migration Requirements:** None — Migration `004` (`sql/postgresql/09_migrations/004_add_experience_classification.sql`) is already applied to production Neon, and `stg_job_postings` requires no changes.
- **Deployment Requirement:** When deploying ETL updates (or running GitHub Actions `daily-job-collection.yml`), ensure both `etl/` and `backend/app/services/experience_classifier.py` are present in the checkout (already true in the monorepo).
- **Risks / Unresolved Issues:** None.

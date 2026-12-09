# Phase 30.1.8 — ETL Experience Classification Architecture Audit & Implementation Plan

**Date:** 2026-12-09  
**Mode:** Strictly Read-Only Audit & Planning (Stages 1–3). Zero code modifications, zero database writes, zero ETL executions.

---

## Stage 1 — Read-Only Architecture Audit

### 1.1 Complete ETL Data Flow

```text
SourceConnector.fetch_raw_jobs() -> RawJobRecord
  └─> ETLOrchestrator.run()
        ├─ JobNormalizer.normalize(raw) -> CanonicalJobRecord
        ├─ JobValidator.validate(canonical) -> ValidationResult
        ├─ DeduplicationDetector.evaluate(canonical) -> DedupOutcome
        └─ StagingMapper -> StagingWriter.write_batch() -> public.stg_job_postings (raw_payload JSONB)
  └─> CoreLoader.run()
        ├─ Reads validated rows from stg_job_postings (StagingRowInput)
        ├─ Existing (source_name, source_job_id) in existing_job_states:
        │    ├─ If update_existing_changed_fields: re-normalizes -> merges fields -> pending_updates -> update_existing_jobs_batch()
        │    └─ Else if newer fetched_at / reactivate: pending_refreshes -> refresh_job_observations_batch()
        └─ New (source_name, source_job_id):
             ├─ JobNormalizer.normalize(raw) -> CanonicalJobRecord
             ├─ classify_role(...) & _extract_canonical_skills(...)
             ├─ JobValidator.validate(canonical) & dedup_hash check
             └─ pending_job_buffer -> insert_job_postings_batch() -> public.job_postings
```

### 1.2 Required Audit Findings

- **ETL Entry Points:**
  1. [daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/daily_collection.py) (`python -m app.pipeline.daily_collection`, invoked by `.github/workflows/daily-job-collection.yml`).
  2. [runner.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/runner.py) (`IntegratedPipelineRunner` bridging `ETLOrchestrator` → `CoreLoader` → optional `DailySnapshotRunner`).
  3. [orchestrator.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/orchestrator.py) (`ETLOrchestrator`, stage 1 ingestion into `stg_job_postings`).
  4. [core_loader/loader.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/loader.py) (`CoreLoader`, stage 2 promotion/upsert from `stg_job_postings` into `job_postings`).
- **Enabled Source Connectors ([factory.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/connectors/factory.py), [config.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/connectors/config.py)):**
  - `RemotiveConnector` (`enabled=True`)
  - `ArbeitnowConnector` (`enabled=True`)
  - `GreenhouseConnector` (`enabled=True`, requires `board_tokens`, e.g. `CURATED_GREENHOUSE_BOARD_TOKENS`)
  - `LeverConnector` (`enabled=True`, requires `company_slugs` / `eu_company_slugs`, e.g. `CURATED_LEVER_COMPANY_SLUGS`)
  - `AshbyConnector` (`enabled=True`, requires `board_names`)
- **Where Normalized Records Are Created:** `JobNormalizer.normalize(raw)` in [normalizer.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/transformers/normalizer.py) creates `CanonicalJobRecord` ([canonical.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/models/canonical.py)). It is invoked **both** in `ETLOrchestrator` (for validation & dedup) and in `CoreLoader` (for core mapping/insertion/updating).
- **Where Experience-Related Source Info Is Retained or Lost:**
  - `title` (`clean_text`) and `description` (`_extract_description` decoding HTML entities and Lever `lists` sections) are retained cleanly on `CanonicalJobRecord` and persisted to `job_postings`.
  - No separate experience column existed prior to Migration `004`, so `JobNormalizer` and `CoreLoader` currently drop/omit experience classification.
- **Staging Schema vs. Final Schema ([create_staging.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/01_staging/create_staging.sql)):**
  - `stg_job_postings` stores only `(stg_id, source_name, source_job_id, raw_payload JSONB, fetched_at, status, rejection_reason)`. The 7 experience fields **do not exist in staging** and are **not needed in staging** because `CoreLoader` re-normalizes `raw_payload` directly into `CanonicalJobRecord` before inserting/updating `job_postings`.
- **Staging-to-Final Promotion & Deduplication / Update Behavior:**
  - `PsycopgCoreRepository.insert_job_postings_batch` inserts new `(source_name, source_job_id)` rows with `ON CONFLICT (source_name, source_job_id) DO NOTHING`.
  - `CoreLoader` distinguishes **new** vs **existing** jobs via `existing_job_states` (keyed by `(source_name, source_job_id)`).
  - For existing jobs, `refresh_job_observations_batch` only updates `last_seen_at` and lifecycle columns (never touching experience fields).
  - When `update_existing_changed_fields=True`, `CoreLoader` merges `merged_title` / `merged_desc` (falling back to `state.title` / `state.description` when omitted) and updates `job_postings` via `update_existing_jobs_batch` **only if `field_changed` is True**.
- **Risk of Overwriting Previously Classified Records:**
  - Currently, `PsycopgCoreRepository.insert_job_postings_batch` omits the 7 experience columns (leaving new jobs at `'not_specified'`), while `refresh_job_observations_batch` preserves existing classifications.
  - On `update_existing_changed_fields=True`, recalculating experience **only** when `merged_title != state.title or merged_desc != state.description` (or when `state.experience_classifier_version is None` for unclassified legacy rows) protects existing valid classifications from unnecessary overwrites while keeping changed descriptions accurate.

### 1.3 Recommended Integration Point

**Recommended Location:** **`CoreLoader` ([etl/app/core_loader/loader.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/loader.py)) + `PsycopgCoreRepository` / `InMemoryCoreRepository` ([etl/app/core_loader/repository.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/repository.py))**, supported by a thin bridge module `etl/app/transformers/experience.py`.

**Why `CoreLoader` (matching `classify_role` and `extract_skills`) instead of `StagingMapper` or `ETLOrchestrator`:**
1. **Exact persisted inputs:** On the update path, `CoreLoader` computes `merged_title` and `merged_desc` (with fallback to `state.title` / `state.description`). Classifying in `CoreLoader` guarantees `classify_experience(title, description)` always runs on the **exact** canonical `title` and `description` persisted to `job_postings`.
2. **Zero staging schema migration needed:** `stg_job_postings` remains untouched (`raw_payload JSONB`).
3. **Zero `app.*` package collision:** Both `backend/` and `etl/` use `app` as their top-level package. A tiny bridge (`etl/app/transformers/experience.py`) using `importlib.util.spec_from_file_location` loads `backend/app/services/experience_classifier.py` directly as the **single source of truth** without duplicating a single line of classifier logic.
4. **Optional `CanonicalJobRecord` fields:** Adding optional default experience fields on `CanonicalJobRecord` keeps `JobNormalizer` and `JobValidator` clean and lets `CoreLoader` / `JobValidator` validate experience invariants before DB persistence.

---

## Stage 2 — Implementation Plan

### A. Classifier Reuse (`etl/app/transformers/experience.py`)
- Load [experience_classifier.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/experience_classifier.py) via `importlib.util.spec_from_file_location` (pure stdlib, zero duplication) and expose `classify_experience(title, description)`, `ExperienceClassification`, and `CLASSIFIER_VERSION` (`"v1.0.0"`).
- Store all 7 output fields:
  - `experience_level`
  - `experience_classification_status`
  - `experience_required_years_min`
  - `experience_required_years_max`
  - `experience_classification_reason`
  - `experience_evidence`
  - `experience_classifier_version`

### B. Classification Timing
- **New-job insert path (`CoreLoader`):** After `JobNormalizer.normalize(raw)`, `classify_role(...)`, `_extract_canonical_skills(...)`, and `JobValidator.validate(canonical)`, compute `exp = classify_experience(canonical.title, canonical.description)` and attach all 7 fields to `job_payload` (before `insert_job_postings_batch`).
- **Existing-job update path (`CoreLoader`):** After `merged_title` and `merged_desc` are resolved, check `exp_source_changed = (merged_title != state.title or merged_desc != state.description or state.experience_classifier_version is None)`. Only when `exp_source_changed` is `True` (and `supports_experience_columns()`), recompute `classify_experience(merged_title, merged_desc)` and include the 7 fields in `pending_updates[state.job_id]`.

### C. Validation & Schema Compatibility
- Add `supports_experience_columns()` on `CoreRepository` (cached `information_schema.columns` check on `PsycopgCoreRepository`; `True` on `InMemoryCoreRepository`), matching `supports_job_url_column()` and `supports_lifecycle_columns()`.
- Validate in `CoreLoader` / `JobValidator` that:
  - `experience_level in {'fresher', 'internship', 'junior', 'mid', 'senior', 'not_specified'}`
  - `experience_classification_status in {'confirmed', 'ambiguous', 'not_specified'}`
  - `required_years_min` / `required_years_max` are `None` or non-negative `int` (with `max >= min` when both present)
  - `experience_classifier_version` is non-empty (`"v1.0.0"`).

### D. Existing-Record Protection
- `refresh_job_observations_batch` (normal re-observation without field changes) never touches any of the 7 experience columns.
- `update_existing_jobs_batch` updates experience columns **only** when `exp_source_changed` is `True` (`title` changed, `description` changed, or legacy `experience_classifier_version IS NULL`). Unchanged jobs keep their existing classifications untouched.
- `ExistingJobState` in `etl/app/core_loader/models.py` and `fetch_existing_job_states` in `PsycopgCoreRepository` will include `experience_level`, `experience_classification_status`, and `experience_classifier_version` (when `supports_experience_columns()` is `True`).

### E. Error Handling
- `classify_experience` runs inside `CoreLoader`'s existing per-record `try ... except Exception as exc:` blocks (insert and update paths).
- Any unexpected classification or validation error records a `CoreExclusion` in `report.mapping_errors` / `report.excluded_records` and skips persisting that record—never silently inserting an invalid or misclassified row.

### F. Performance
- Pure in-memory regex classification (~0.1 ms/record) executed inside the existing `batch_size=250` loop (`insert_job_postings_batch` and `update_existing_jobs_batch`), adding **zero** extra database round-trips.

---

## Stage 3 — Comprehensive Test Plan

Add unit & integration tests (e.g. `etl/tests/test_etl_experience_classification.py`) covering all 19 scenarios using `InMemoryStagingWriter`, `InMemoryCoreRepository`, and `IntegratedPipelineRunner` (100% offline, zero Neon connection):
1. Confirmed `fresher` (`0–1 years`, `no experience required`).
2. Confirmed `internship` (title/description).
3. Confirmed `junior` (`1–2 years`).
4. Confirmed `mid` (bounded `3–5 years`).
5. Confirmed `senior` (`5+ years`, `6+ years`).
6. Ambiguous requirements (`2–4 years`).
7. Missing experience information (`not_specified`).
8. Open-ended `3+ years` (`ambiguous`).
9. Open-ended `4+ years` (`ambiguous`).
10. Open-ended `5+ years` (`senior`).
11. Bounded `3–5 years` (`mid`).
12. Conflicting requirements (`0 years` + `5+ years` → `ambiguous`).
13. `NULL` / empty description handling (`not_specified`).
14. Duplicate job ingestion within a run (suppressed cleanly).
15. Repeated ingestion of unchanged jobs (`refresh` preserves existing classification without overwrite).
16. Updated job description triggering recalculation (`update_existing_changed_fields=True`).
17. Protection of existing valid classifications when `title`/`description` are unchanged.
18. End-to-end `ETLOrchestrator` → `CoreLoader` persistence into `job_postings`.
19. Batch failure / validation rejection isolation (malformed/error record excluded via `mapping_errors`, valid records in batch still succeed).

---

**STOPPED AT MANDATORY APPROVAL GATE.** Please review this architecture audit, implementation plan, and test plan, and confirm if you approve proceeding to **Stage 4–6 (Local Implementation, Testing, and Readiness Report)**.

# Phase 30.1.11 — Final Production ETL Readiness Audit Report

**Date:** 2026-12-09  
**Mode:** Strictly Read-Only Audit (Zero source changes, zero Neon writes, zero ETL runs, zero workflow triggers, zero deployments, zero Git commits/pushes, recovery snapshot intact).  
**Final Readiness Status:** **READY WITH CONDITIONS**

> The local ETL experience-classification pipeline (Phase 30.1.8 + Phase 30.1.10), production Neon schema (`neondb.public.job_postings`), and recovery snapshot are all verified and ready for a **controlled limited-batch production test**, conditioned on: (1) explicit approval before execution, and (2) committing/pushing the local `etl/` changes if the controlled test is run via GitHub Actions rather than locally.

---

## 1. Executive Summary & Readiness Status

- **Implementation:** Single canonical classifier ([experience_classifier.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/experience_classifier.py), `v1.0.0`) is bridged into `etl/` via [etl/app/transformers/experience.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/transformers/experience.py) and integrated into `CoreLoader` + `PsycopgCoreRepository`.
- **Production Neon Schema:** All `7/7` Migration `004` columns, both validated `CHECK` constraints, and valid partial index `idx_job_postings_experience_active` are verified present on `neondb.public.job_postings`.
- **Production Baseline Parity:** All `4,241` active jobs match the Phase 30.1.7 backfill distribution (`0` `NULL`s, `4,241` at `v1.0.0`).
- **Offline Regression:** `254 passed, 0 failed` (`etl/tests`, `8.64s`) and `42 passed, 0 failed` (`backend/tests`, `6.60s`).

---

## 2. Combined Implementation Audit (Stage 1)

| Requirement | Status | Verified Evidence |
|---|---|---|
| Single classifier implementation | Verified | Only [experience_classifier.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/experience_classifier.py) (`v1.0.0`) exists; bridged via `importlib.util.spec_from_file_location`. |
| Exact persisted title/description | Verified | `CoreLoader` classifies `canonical.title`/`canonical.description` on inserts and `merged_title`/`merged_desc` on updates. |
| All 7 fields validated | Verified | `validate_experience_classification()` enforces `CHECK` constraints before persistence. |
| Insert & update paths | Verified | `insert_job_postings_batch()`, `insert_job_posting()`, and `update_existing_jobs_batch()` all persist the 7 columns; updates recalculate only on `title`/`description` change or version mismatch (`!= 'v1.0.0'`). |
| Unchanged & refresh protection | Verified | Unchanged `v1.0.0` rows skip updates; `refresh_job_observations_batch()` never touches experience columns. |
| Schema detection & errors | Verified | `get_missing_experience_columns()` checks all 7 columns (`EXPECTED_EXPERIENCE_COLUMNS`), caches per repository instance, propagates DB/permission errors, and `CoreLoader` raises `RuntimeError` by default (`require_experience_classification=True`). |
| Bypass check | Verified | All normal ETL ingestion flows through `CoreLoader.run()`; only explicit `require_experience_classification=False` (legacy opt-out) or `update_existing_changed_fields=False` (no metadata updates) skips classification. |

---

## 3. Production Neon Schema & Distribution Verification (Stage 2, Read-Only)

- **Host / DB / Engine:** `ep-super-star-bbv1snip-pooler.c-15.us-east-1.aws.neon.tech` / `neondb` (`public` schema, `neondb_owner`, `PostgreSQL 18.7`).
- **Columns (`7/7` verified):** `experience_level`, `experience_classification_status`, `experience_required_years_min`, `experience_required_years_max`, `experience_classification_reason`, `experience_evidence`, `experience_classifier_version`.
- **Constraints:** `ck_job_postings_experience_level` (`convalidated=True`), `ck_job_postings_experience_status` (`convalidated=True`).
- **Index:** `idx_job_postings_experience_active` (`indisvalid=True`, `indisready=True`, `WHERE (is_active = true)`).
- **Live Distribution (`4,241` total / `4,241` active jobs):**
  - `senior` (`confirmed`): `1,341`
  - `internship` (`confirmed`): `127`
  - `mid` (`confirmed`): `107`
  - `junior` (`confirmed`): `103`
  - `fresher` (`confirmed`): `6` (`CONFIRMED_FRESHER_COUNT: 6`)
  - `not_specified` (`ambiguous`): `504`
  - `not_specified` (`not_specified`): `2,053`
  - `VERSION_DISTRIBUTION`: `[('v1.0.0', 4241)]` | `NULL_EXP_COUNT: 0` (100% match to Phase 30.1.7 baseline).

---

## 4. Production Runner Verification (Stage 3)

| Caller | `update_existing_changed_fields` | `require_experience_classification` | Classification Executes? |
|---|---|---|---|
| `daily_collection._persist_live_run()` | **`True`** | **`True`** *(default)* | **Yes** (inserts + changed/version-mismatched updates) |
| `daily_collection.execute_daily_collection()` → `IntegratedPipelineRunner.run()` | **`True`** | **`True`** *(default)* | **Yes** (dry-run or live) |
| `CoreLoader.run()` *(default)* | `False` | `True` | Inserts yes; updates only if `True` |

---

## 5. GitHub Actions & Runtime Compatibility (Stage 4)

Inspected [.github/workflows/daily-job-collection.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-job-collection.yml):
- Uses `actions/checkout@v4` (checks out full repo so both `etl/` and `backend/app/services/experience_classifier.py` exist), `actions/setup-python@v5` (`python-version: "3.10"`), `working-directory: etl`, `pip install -r requirements.txt`, `NEON_DATABASE_URL` secret (never logged), and explicit `ENABLE_DAILY_JOB_COLLECTION` / `ALLOW_MANUAL_LIVE_COLLECTION` / `LIVE_COLLECTION_CONFIRMED` gates.
- **Bridge Runtime Test (from `cwd = etl/`):** `from app.transformers.experience import CLASSIFIER_VERSION, classify_experience` succeeded → `ETL_BRIDGE_OK: v1.0.0 fresher confirmed`.
- **Condition Noted:** Local Phase 30.1.8/30.1.10 edits are not yet committed/pushed to GitHub; remote GitHub Actions runs will use the updated `CoreLoader` only after an approved commit/push.

---

## 6. Recovery & Operational Safety Review (Stage 5)

- **Phase 30.1.7 Recovery Snapshot:** Verified intact at `C:\Users\manoh\.gemini\antigravity\brain\a5ceeb0a-ac75-4792-9180-b4782f288ea8\scratch\phase30_1_7_backfill_snapshot.jsonl` (`4,241` lines, `3,639,542` bytes, `4,241/4,241` SHA-256 checksums valid).
- **Operational Guarantees:** Duplicate within-run jobs are rejected by `DeduplicationDetector`; unchanged jobs only refresh `last_seen_at` (`refresh_job_observations_batch`); future `CLASSIFIER_VERSION` bumps trigger automatic recalculation via `state.experience_classifier_version != EXPERIENCE_CLASSIFIER_VERSION`; `_persist_live_run` wraps promotion + `etl_runs` inside a single `conn.transaction()` with rollback on failure.

---

## 7. Full Offline Regression Test Results (Stage 6)

| Check | Command | Result |
|---|---|---|
| **ETL Compilation** | `python -m compileall etl\app -q` | **Exit `0`** |
| **ETL Test Suite** | `pytest tests -v` (`etl/`) | **254 passed, 0 failed** (`8.64s`, 1 `anyio` deprecation warning) |
| **Backend Compilation** | `python -m compileall backend\app -q` | **Exit `0`** |
| **Backend Test Suite** | `pytest backend\tests -v` | **42 passed, 0 failed** (`6.60s`, 3 deprecation warnings) |

---

## 8. Controlled Production Execution Plan (Stage 7 — Do Not Execute Without Approval)

1. **Entry Point:** Local/controlled invocation via `IntegratedPipelineRunner` / `execute_daily_collection` (with `max_records_per_source=25` capped sampling, `--enable-expiry` **disabled**) OR approved `daily_collection.py --live --confirm-live` after commit/push.
2. **Enabled Data Sources:** Existing enabled connectors (`Remotive`, `Arbeitnow`, `Greenhouse`, `Lever`, `Ashby`) capped at `max_records_per_source = 25` (max `125` raw records total across 5 sources; `enable_expiry = False` automatically protected by `IntegratedPipelineRunner` when `max_records_per_source` is set).
3. **Batch Size:** `250` rows/batch.
4. **Tables & Columns Modified:** `stg_job_postings`, `etl_runs`, `etl_source_logs`, `etl_rejected_records`, `companies`, `locations`, `skills`, `job_skills`, and `job_postings` (including the 7 experience columns on newly inserted or title/desc-changed rows).
5. **Behavior by Record Outcome:**
   - *New jobs:* Inserted with all 7 experience fields (`experience_classifier_version = 'v1.0.0'`).
   - *Existing unchanged jobs:* `last_seen_at` refreshed; existing 7 experience fields preserved untouched.
   - *Existing changed jobs (`title`/`description`):* Experience recalculated and updated atomically.
   - *Duplicate / invalid jobs:* Rejected/excluded without touching `job_postings`.
   - *Failed jobs:* Recorded in `mapping_errors` or triggers full transaction rollback on DB failure.
6. **Pre-Execution Checks:** Confirm `neondb`/`public`, `7/7` columns, `indisvalid=True`, and `4,241` baseline counts.
7. **Post-Execution SQL:** Re-run `EXP_DISTRIBUTION`, `VERSION_DISTRIBUTION`, `NULL_EXP_COUNT` (`= 0`), and verify `total_active >= 4,241` (no unintended expirations).
8. **API Verification:** `GET /healthz`, `GET /healthz/db`, `GET /api/jobs?page=1`, and `?experience_level=fresher|internship|junior|mid|senior`.
9. **Rollback & Stop Conditions:** Stop immediately on any DB error, `NULL_EXP_COUNT > 0`, or unexpected count drop; `_persist_live_run` rolls back `conn.transaction()` automatically on failure, and `phase30_1_7_backfill_snapshot.jsonl` remains available for conditional pre-image restoration of the original `4,241` rows.

---

## 9. Confirmed Defects, Risks & Recommended Next Action

- **Confirmed Defects:** `0` remaining (all 3 Phase 30.1.9 defects remediated in Phase 30.1.10).
- **Unresolved Risks:** Remote GitHub Actions will not run the Phase 30.1.8/30.1.10 ETL code until local changes are committed and pushed under separate approval.
- **Recommended Next Action:** Review this report and approve either (a) a controlled local limited-batch production test (`max_records_per_source=25`, `enable_expiry=False`), or (b) committing/pushing the local changes before running via GitHub Actions.

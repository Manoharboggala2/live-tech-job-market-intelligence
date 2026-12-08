# Phase 26 — Daily Collection Dry-Run & Reporting Specification

**Generated:** 2026-12-08  
**Dry-Run Execution Timestamp:** `2026-12-08T04:42:08.133272+00:00` → `2026-12-08T04:48:44.398485+00:00`  
**Run ID:** `e88a8ed28a8d49a6`  
**Mode:** Strictly Read-Only Dry-Run (`dry_run=true`, `BEGIN READ ONLY` + `ROLLBACK` on Neon, `1,036` active jobs untouched)

---

## 1. Structured Report Schema (Task 5)

`build_daily_collection_report()` in [daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/daily_collection.py) emits a credential-redacted JSON report containing every required operational metric at both top-level totals and per-source granularity:
- `run_id`, `pipeline_name`, `execution_timestamp`, `completed_at`, `duration_seconds`, `dry_run`, `run_status`, `expiry_enabled`, `expiry_protected_reason`
- Per-source (`remotive`, `arbeitnow`, `greenhouse`, `lever`, `ashby`):
  - `source_name`, `fetch_status`, `completeness`
  - `raw_postings_fetched`, `schema_validation_count`, `schema_rejected_count`
  - `new_jobs_inserted`, `existing_jobs_updated`, `existing_jobs_refreshed`, `reactivated_jobs`
  - `same_source_duplicates`, `cross_source_duplicates`
  - `non_technical_exclusions`, `unknown_role_exclusions`
  - `expired_jobs_detected`, `jobs_deactivated`
  - `url_verification`, `errors` (`redact_secrets` applied), `retry_count`

Zero raw personal data or database credentials are stored in reports or workflow artifacts.

---

## 2. Live 5-Source Dry-Run Verification Results

Executed `python -m app.pipeline.daily_collection --verify-url-sample 15` against live APIs and Neon PostgreSQL (`1,036` committed active postings):
- **Status:** `success` | **Duration:** `396.265s` (~6.6 min across all 5 sources incl. Remotive 35s spacing)
- **URL Verification Sample (`--verify-url-sample 15`, round-robin across active insert sources):** **`15 / 15` `verified_open`** (`arbeitnow: 4`, `greenhouse: 4`, `ashby: 4`, `lever: 3`), `0` closed/invalid, `0` inconclusive.
- **Retries / Errors:** `total_retry_count = 0`, `errors = []` across all 5 sources.

| Source | Fetch Status | Completeness | Raw Fetched | Schema Validated | New Inserted (Dry-Run) | Existing Updated | Existing Refreshed | Same-Src Dups | Cross-Src Dups | Non-Tech Excl | Unknown Excl | Expired / Deactivated | Retries |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `remotive` | `success` | `complete` | 14 | 14 | 0 | 10 | 1 | 0 | 0 | 1 | 2 | 0 / 0 | 0 |
| `arbeitnow` | `success` | `capped` | 1,419 | 1,419 | 290 | 98 | 88 | 9 | 5 | 361 | 568 | 0 / 0 | 0 |
| `greenhouse` | `success` | `complete` | 5,618 | 5,618 | 1,932 | 21 | 727 | 93 | 0 | 2,191 | 654 | 0 / 0 | 0 |
| `lever` | `success` | `complete` | 1,045 | 1,045 | 478 | 6 | 13 | 2 | 0 | 277 | 269 | 0 / 0 | 0 |
| `ashby` | `success` | `complete` | 626 | 626 | 235 | 0 | 5 | 0 | 0 | 309 | 77 | 0 / 0 | 0 |
| **Total** | **`success`** | — | **8,722** | **8,722** | **2,935** | **135** | **834** | **104** | **5** | **3,139** | **1,570** | **0 / 0** | **0** |

---

## 3. Reconciliation Against the 1,036 Neon Baseline

- Out of `1,036` active baseline rows (`arbeitnow: 241, greenhouse: 759, lever: 20, remotive: 11, ashby: 5`), **`969`** were re-observed directly in this live snapshot (`135` metadata updates + `834` unchanged timestamp refreshes).
- The remaining `67` baseline jobs (`1,036 - 969`) not in this snapshot were either beyond Arbeitnow's `max_pages=5` window or closed/rotated on source boards — and **`0` were expired or modified** because `dry_run=True` disables expiry cleanly (`expiry_protected_reason: "dry_run=True disables lifecycle expiry"`).
- Note on `remotive` (`existing_jobs_updated: 10`): legacy pilot rows `job_id` 11–20 carry pre-Phase-19 raw Remotive category names (such as `"Software Development"`, `"Marketing"`, `"Sales"`). In dry-run, `CoreLoader`'s field-comparison detects updated normalized roles/skills without touching Neon. All `1,036` Neon rows remain untouched.

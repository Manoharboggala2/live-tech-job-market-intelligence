# Phase 27 — Analytics Snapshot Reconciliation Report (Pre-Execution)

**Generated:** 2026-12-08  
**Target Snapshot Date:** `2026-12-08`  
**Status:** **Read-Only Audit & Dry-Run Complete — Awaiting Explicit Approval for Phase 5 Execution**

---

## 1. Root Cause Analysis (Phases 1 & 2)

1. **Why the dashboard displays `Total Jobs: 1,036` & `Latest Snapshot Date: 2026-12-07`:**
   - The first controlled live collection (`Run ID` `4`, `daily_job_collection`, `2026-12-08T06:53:49Z → 06:59:12Z`) succeeded and grew `job_postings` from `1,036` to **`3,997`** active rows (`+2,961` inserted).
   - `daily_collection.py` intentionally runs with `run_snapshot=False` so collection remains independent of analytics snapshot generation, and `.github/workflows/daily-analytics-snapshot.yml` remains inactive (`ENABLE_DAILY_SNAPSHOT` not `'true'`).
   - Consequently, **`2026-12-08` does not exist in `fact_job_postings`** (`0` rows). `/api/analytics/overview` (along with `/skills`, `/locations`, `/companies`, `/filters`) queries `SELECT MAX(date_key) FROM fact_job_postings`, resolving to `2026-12-07` (`1,036` jobs).
2. **Why `Salary Coverage` already displays `262 / 3997`:**
   - [MarketOverview.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/pages/MarketOverview.tsx#L146-L151) computes `Salary Data Coverage` from `/api/analytics/data-quality`, which queries `job_postings` directly (`262` jobs with salary out of `3,997` core jobs), whereas `Total Jobs` comes from `/api/analytics/overview` (`fact_job_postings`).
3. **Summary:** No snapshot failure occurred and no jobs were excluded; the `2026-12-08` snapshot simply has not been generated yet.

---

## 2. Read-Only Neon Database Audit Results

Executed via `BEGIN READ ONLY` + `ROLLBACK` on `neondb` (`ep-super-star-bbv1snip-pooler.c-15.us-east-1.aws.neon.tech`):

### A. Core Tables (`job_postings`, `job_skills`, `etl_runs`, `etl_source_logs`)
- **Total / Active `job_postings`:** **`3,997` / `3,997`** (`0` inactive)
- **Jobs with valid `http(s)://` URL:** **`3,997`** (`100%`)
- **Jobs missing `location_id` FK:** **`0`** (`647` mapped to `country_code = 'XX'`)
- **Jobs with `>= 1` skill in `job_skills`:** **`3,359`** (`84.0%`)
- **Salary coverage (`salary_min IS NOT NULL OR salary_max IS NOT NULL`):** **`262`** (`6.55%`)
- **By source (`total / active`):**
  - `greenhouse`: `2,693 / 2,693`
  - `arbeitnow`: `555 / 555`
  - `lever`: `498 / 498`
  - `ashby`: `240 / 240`
  - `remotive`: `11 / 11`
- **Latest `etl_runs` row:** `run_id = 4`, `pipeline_name = 'daily_job_collection'`, `status = 'success'`, `end_timestamp = 2026-12-08 06:59:12.930248+00`, `records_extracted = 8,803`, `records_validated = 8,803`.
- **Latest `etl_source_logs` (`run_id = 4`):** All 5 sources `status = 'success'` (`greenhouse: 5619`, `arbeitnow: 1500`, `lever: 1044`, `ashby: 626`, `remotive: 14`).

### B. Existing Snapshot Tables (`fact_job_postings`, `bridge_job_skill`, `dim_date`)
- **`2026-11-30`:** `20` facts (`is_active = 20`, `fact_id` `1..20`), `144` `bridge_job_skill` rows.
- **`2026-12-07`:** `1,036` facts (`is_active = 1,036`, `fact_id` `21..1092`), `6,445` `bridge_job_skill` rows.
- **`2026-12-08`:** **`0` facts** (`dim_date` entry `'2026-12-08'` already exists).
- **Integrity checks:** `0` duplicate `(job_id, date_key)` groups; `0` orphan `bridge_job_skill` rows.

---

## 3. Snapshot Generation Safety Review (Phase 3)

Inspected [snapshot.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/analytics_loader/snapshot.py), [loader.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/analytics_loader/loader.py), and [repository.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/analytics_loader/repository.py):

- **Idempotency & `fact_id` preservation:** `upsert_fact_job_postings_batch()` uses `ON CONFLICT (job_id, date_key) DO UPDATE ... RETURNING job_id, fact_id`, and `upsert_bridge_job_skills_bulk()` uses `ON CONFLICT (fact_id, skill_id) DO UPDATE SET confidence = EXCLUDED.confidence`.
- **Historical isolation:** Operations for `2026-12-08` only insert/update `(job_id, '2026-12-08')`; `2026-11-30` and `2026-12-07` remain untouched.
- **Transaction atomicity:** `DailySnapshotRunner.run()` wraps dimension upserts, `fact_job_postings`, and `bridge_job_skill` inside one `with self._conn.transaction():`, preventing partial snapshot commits on failure.
- **Code changes required:** **None** (`0` bugs found in `DailySnapshotRunner` / `AnalyticsLoader`).

---

## 4. Dry-Run Reconciliation & Expected `2026-12-08` Metrics (Phase 4)

Executed `DailySnapshotRunner.run('2026-12-08', dry_run=True)` inside `BEGIN READ ONLY` + `ROLLBACK` against live Neon:

| Metric | Observed Dry-Run Value |
|---|---|
| `snapshot_date` | `2026-12-08` |
| `core_jobs_scanned` | `3,997` |
| `eligible_jobs` | `3,997` (`invalid_jobs: 0`) |
| `facts_inserted` | **`3,997`** |
| `facts_updated` | `0` |
| `bridges_planned` | **`18,218`** |
| `roles_inserted` (`dim_role`) | `['Non-Technical']` (`1` dimension row) |
| `employment_types_inserted` (`dim_employment_type`) | `[]` (`0` new rows) |
| `countries_inserted` (`dim_country`) | `['FI', 'TW', 'KW', 'QA', 'PT', 'AE', 'LU', 'RO']` (`8` rows) |
| `errors` | `[]` |

### Expected `/api/analytics/overview` Totals After `2026-12-08` Snapshot
- `snapshot_date`: `2026-12-08`
- `total_jobs`: **`3,997`**
- `by_source`: `greenhouse: 2,693`, `arbeitnow: 555`, `lever: 498`, `ashby: 240`, `remotive: 11`
- `by_work_mode`: `unknown: 1,954`, `remote: 724`, `on_site: 692`, `hybrid: 627`
- Distinct active countries: **`35`** (`27` existing + `8` new)
- Distinct active companies: **`352`** (Overview `by_company` returns top `25`)
- `freshness.snapshot_dates_available`: **`3`** (`2026-11-30`, `2026-12-07`, `2026-12-08`)

---

## 5. Proposed SQL Operations, Tests, Risks & Rollback

- **Proposed Live Command (Phase 5 — Pending Approval):**  
  `PYTHONPATH=. python -m app.analytics_loader.snapshot --date 2026-12-08 --live --confirm-live` (`APP_ENV=production`)
- **SQL Operations Executed by Runner (inside single PostgreSQL transaction):**
  1. `INSERT INTO dim_date ... ON CONFLICT (date_key) DO NOTHING` (no-op; `2026-12-08` exists)
  2. `INSERT INTO dim_country ... ON CONFLICT (country_code) DO NOTHING` (`8` new codes)
  3. `INSERT INTO dim_role ... ON CONFLICT (role_name) ...` (`Non-Technical`)
  4. Batch `INSERT INTO fact_job_postings (...) VALUES ... ON CONFLICT (job_id, date_key) DO UPDATE ...` (`3,997` rows)
  5. Batch `INSERT INTO bridge_job_skill (fact_id, skill_id, confidence) VALUES ... ON CONFLICT (fact_id, skill_id) DO UPDATE ...` (`18,218` rows)
- **Tests Verified:** `pytest tests/test_daily_snapshots.py -v` → **5 passed, 0 failed** (`0.09s`).
- **Risks & Rollback:** Single `conn.transaction()` guarantees all-or-nothing commit; historical snapshots `2026-11-30` and `2026-12-07` are never touched. If needed after commit, deleting `WHERE date_key = '2026-12-08'` cleanly restores the pre-Phase-27 snapshot state (`ON DELETE CASCADE` cleans `2026-12-08` `bridge_job_skill` rows).

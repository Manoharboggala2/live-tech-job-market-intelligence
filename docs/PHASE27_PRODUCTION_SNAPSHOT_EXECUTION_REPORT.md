# Phase 27.1 — Production Analytics Snapshot Execution Report

**Execution Timestamp (UTC):** `2026-12-08T07:18:44Z`  
**Command Executed:** `python -m app.analytics_loader.snapshot --date 2026-12-08 --live --confirm-live` (`APP_ENV=production`)  
**Target Snapshot Date:** `2026-12-08`  
**Target Database:** `neondb` on `ep-super-star-bbv1snip-pooler.c-15.us-east-1.aws.neon.tech`  
**Transaction Outcome:** **COMMITTED & VERIFIED (`0` errors, `0` warnings, exit `0`)**

---

## 1. Pre-Execution & Execution Summary

Pre-execution `BEGIN READ ONLY` checks confirmed `3,997` total / `3,997` active core rows in `job_postings`, `0` existing rows for `2026-12-08`, `0` concurrent snapshot queries, and historical snapshots intact (`2026-11-30`: `20`, `2026-12-07`: `1,036`).

Live snapshot execution (`DailySnapshotRunner`, `dry_run=False`):
- `core_jobs_scanned`: **`3,997`**
- `facts_inserted`: **`3,997`** (`facts_updated: 0`)
- `bridges_planned`: **`18,218`**
- Dimension changes:
  - `dim_role`: `15 → 16` (`+1`: `'Non-Technical'`)
  - `dim_country`: `27 → 35` (`+8`: `FI`, `TW`, `KW`, `QA`, `PT`, `AE`, `LU`, `RO`)
  - `dim_employment_type`: unchanged (`6`)

---

## 2. Post-Execution Neon Verification (`BEGIN READ ONLY`)

| Check | Observed Value | Expected / Status |
|---|---|---|
| `2026-12-08` `fact_job_postings` total / active | **`3,997 / 3,997`** | Matches `core_active_jobs = 3,997` |
| `2026-12-08` `bridge_job_skill` rows | **`18,218`** | Matches `bridges_planned = 18,218` |
| `2026-12-08` salary coverage (`salary_min` or `salary_max`) | **`262`** | Exact match (`262 / 3,997`, `6.55%`) |
| `2026-12-08` `work_mode` distribution | `unknown: 1,954`, `remote: 724`, `on_site: 692`, `hybrid: 627` | Sum = `3,997` |
| Duplicate `(job_id, date_key)` groups | **`0`** | Clean |
| Orphan `fact_job_postings` / `bridge_job_skill` rows | **`0 / 0`** | Clean |
| Historical `2026-11-30` snapshot (`facts / active / bridges`) | **`20 / 20 / 144`** | Preserved untouched |
| Historical `2026-12-07` snapshot (`facts / active / bridges`) | **`1,036 / 1,036 / 6,445`** | Preserved untouched |

---

## 3. Production FastAPI & Frontend Verification

Tested all endpoints via production-configured FastAPI ASGI `TestClient` (`APP_ENV=production`) connected directly to live Neon PostgreSQL:

| Endpoint | HTTP | Verified Payload Summary |
|---|---:|---|
| `/healthz` | `200` | `{"status": "ok"}` |
| `/healthz/db` | `200` | `{"status": "ok", "database": "connected"}` |
| `/api/analytics/overview` | `200` | `snapshot_date="2026-12-08"`, `total_jobs=3997`, `by_source` (`greenhouse: 2693`, `arbeitnow: 555`, `lever: 498`, `ashby: 240`, `remotive: 11`), `by_work_mode` (`unknown: 1954`, `remote: 724`, `on_site: 692`, `hybrid: 627`), `by_location_count=25` (top 25), `by_company_top_count=25`, `freshness.snapshot_dates_available=3`, `latest_etl_run_at="2026-12-08T06:59:12.930248Z"`, `latest_etl_status="success"`, all 5 per-source latest counts accurate |
| `/api/analytics/skills` | `200` | `snapshot_date="2026-12-08"`, `population_jobs=3997`, `total_skills=114`, top 3: `Python (1673)`, `AWS (1066)`, `GCP (820)` |
| `/api/analytics/locations` | `200` | `snapshot_date="2026-12-08"`, `countries_count=35` |
| `/api/analytics/companies` | `200` | `snapshot_date="2026-12-08"`, top 3: `Databricks (566)`, `Anthropic (331)`, `Stripe (280)` |
| `/api/analytics/data-quality` | `200` | `total_core_jobs=3997`, `jobs_with_valid_url=3997`, `jobs_missing_location=647`, `jobs_missing_skills=638`, `salary_coverage_count=262`, `snapshot_dates_count=3`, `latest_snapshot_date="2026-12-08"`, `latest_snapshot_jobs=3997` |
| `/api/analytics/filters` | `200` | `snapshot_dates=["2026-12-08", "2026-12-07", "2026-11-30"]`, `sources=5`, `countries_count=35` |

### Frontend Reconciliation Note
- [MarketOverview.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/pages/MarketOverview.tsx) renders directly from `/api/analytics/overview`, `/skills`, `/data-quality`, and `/filters`, so it reflects:
  - **Total Jobs:** `3,997`
  - **Total Skills:** `114`
  - **Total Companies:** `25` *(Overview `by_company` returns top 25; full `352` active companies reflected in `/companies` pagination)*
  - **Locations Represented:** `25` *(Overview `by_location` returns top 25; full `35` countries reflected in `/locations`)*
  - **Latest Snapshot Date:** `2026-12-08`
  - **Salary Data Coverage:** `262 / 3997 (7%)`
  - **Top Skills & Work Mode Distribution:** Served from `2026-12-08`
- **Operational Note:** Hosted Render backend caches responses for `300s` (`cache_ttl=300s`); reload the public Netlify dashboard after the 5-minute TTL expires (and ensure Render/Netlify have deployed the latest commit if checking `DataFreshnessIndicator`'s `latest_etl_status`). Hosted Netlify UI was not opened in a live browser during this local CLI verification.

---

**Boundaries Preserved:** Both scheduled GitHub Actions workflows (`ENABLE_DAILY_JOB_COLLECTION`, `ENABLE_DAILY_SNAPSHOT`) remain inactive, zero historical snapshots modified, zero jobs deactivated, zero Git commits/pushes made.

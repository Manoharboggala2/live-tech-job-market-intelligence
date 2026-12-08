# Phase 26.1 — Six-Hourly Automated Job Collection Report

**Generated:** 2026-12-08  
**Workflow File:** [.github/workflows/daily-job-collection.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-job-collection.yml)  
**Pipeline Entrypoint:** [daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/daily_collection.py)  
**Workflow Regression Test:** [test_phase26_daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_phase26_daily_collection.py)  
**Activation Status:** **INACTIVE** (`ENABLE_DAILY_JOB_COLLECTION` not enabled; zero live Neon writes executed)

---

## 1. Six-Hourly Schedule Update

[.github/workflows/daily-job-collection.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-job-collection.yml#L9-L13) was updated from daily execution (`0 2 * * *`) to six-hourly execution:

```yaml
on:
  schedule:
    # Every 6 hours: 00:00, 06:00, 12:00, 18:00 UTC (05:30, 11:30, 17:30, 23:30 IST)
    - cron: '0 */6 * * *'
```

| Scheduled Run | UTC Time | IST Equivalent (+05:30) | Notes |
|---|---|---|---|
| Run 1 | `00:00 UTC` | `05:30 AM IST` | Completes ~`00:07 UTC` (~6.6 min runtime), well ahead of `02:00 UTC` snapshot window |
| Run 2 | `06:00 UTC` | `11:30 AM IST` | Mid-day refresh |
| Run 3 | `12:00 UTC` | `05:30 PM IST` | Evening refresh |
| Run 4 | `18:00 UTC` | `11:30 PM IST` | Late-night refresh |

---

## 2. Preserved Safety Controls Verification

All Phase 26 operational safeguards remain completely intact in [.github/workflows/daily-job-collection.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-job-collection.yml) and [daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/daily_collection.py):

| Safety Control | Configured Implementation | Verified Status |
|---|---|---|
| Repository variable opt-in gate | Job-level `if: ${{ github.event_name == 'workflow_dispatch' \|\| vars.ENABLE_DAILY_JOB_COLLECTION == 'true' }}` plus explicit `exit 1` gate check | **Preserved** |
| Manual live confirmation gate | Live `workflow_dispatch` requires `dry_run == false`, `ENABLE_DAILY_JOB_COLLECTION == 'true'`, and `confirm_live_execution == 'LIVE_COLLECTION_CONFIRMED'` | **Preserved** |
| Scheduled dry-run prevention | Scheduled trigger invokes `--live --confirm-live --require-live-if-scheduled`; never silently falls back to dry-run | **Preserved** |
| Concurrent execution guard | Workflow `concurrency: { group: daily-job-collection, cancel-in-progress: false }` + PostgreSQL advisory lock `pg_try_advisory_lock(26002026)` (exits code `3` on contention) | **Preserved** |
| API rate limits & retry/backoff | `PoliteHttpClient` enforces per-source intervals, honors `429 Retry-After`, bounds backoff (`max_backoff_seconds=30.0`), and applies jitter | **Preserved** |
| Atomic database writes | Two-phase fetch-then-DB pattern: external fetches hold no Neon connection; writes execute inside a single `conn.transaction()` | **Preserved** |
| Credential-redacted logging & artifacts | `redact_secrets` masks DSNs/passwords; report JSON uploaded via `actions/upload-artifact@v4` (`retention-days: 30`) | **Preserved** |
| Lifecycle safeguards | Complete non-empty run check + 3-run consecutive threshold + 14-day age window + live URL check; `enable_expiry` defaults to `false` | **Preserved** |
| Analytics snapshot separation | `run_snapshot=False`; never calls `DailySnapshotRunner`; [daily-analytics-snapshot.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-analytics-snapshot.yml) remains separate and inactive | **Preserved** |

---

## 3. Source API Rate-Limit Assessment (Four Runs Per Day)

Connector settings in [config.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/connectors/config.py) were reviewed against `0 */6 * * *`:

| Connector | Request Pattern Per Run | Daily Volume (4 Runs/Day) | Rate-Limit & Safety Assessment |
|---|---|---|---|
| **Remotive** | 4 curated categories spaced `35.0s` apart (~`105s` minimum across categories) | **4 scheduled runs/day** (`16` category calls/day) | Matches Remotive's **4 runs/day** ceiling. `PoliteHttpClient` enforces `35s` spacing and `429 Retry-After` backoff. *Operator note:* avoid chaining extra manual Remotive runs on top of all 4 scheduled slots unless needed. |
| **Arbeitnow** | `max_pages=5`, `min_request_interval_seconds=2.0` | `20` page requests/day | Low API impact; `RunCompleteness.CAPPED` guarantees Arbeitnow's page cap never increments missing-run expiry counters. |
| **Greenhouse** | 24 curated board tokens, `min_request_interval_seconds=1.0` | `96` board JSON fetches/day | Public job-board endpoints handle 4 polls/day cleanly; average runtime remains well inside the 25-minute workflow timeout. |
| **Lever** | 13 company slugs (`api.lever.co` + EU fallback), `page_size=100`, `max_pages_per_company=5`, `1.0s` interval | Low (`~52–100` calls/day) | Cursor/offset pagination well within tolerances across 4 runs/day. |
| **Ashby** | 6 board names, `max_pages_per_board=20`, `min_request_interval_seconds=1.0` | Low (`~24–60` calls/day) | Public posting board endpoint handles 6-hourly polling comfortably. |

Observed live dry-run runtime across all 5 sources was **`396.265s` (~6.6 min)** (`retry_count=0`), leaving ample margin under the workflow's `timeout-minutes: 25` setting.

---

## 4. Website Freshness Visibility Audit & Minimal Implementation Plan

### A. Current Codebase Inspection Findings

1. **Backend Analytics API ([analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/repositories/analytics.py#L86-L112) & [services/analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/analytics.py#L77-L100)):**
   - `/api/analytics/overview` already populates `freshness.latest_etl_run_at` from:
     ```sql
     SELECT MAX(end_timestamp) FROM etl_runs WHERE status IN ('success', 'partial_success')
     ```
     Failed runs (`status = 'failed'`) are **already excluded** so failed runs cannot advance freshness timestamps.
   - `/api/analytics/overview` also populates per-source `freshness.sources` from `etl_source_logs WHERE status = 'success'`.
   - Current Neon state: `etl_runs` latest row is `run_id = 3` (`2026-12-01T12:12:36.734152Z`, `status = 'success'`), because Phase 25 promoted the `1,000`-job manifest directly without writing an `etl_runs` record. Once live `daily_collection.py` runs, `PsycopgStagingWriter` will insert real `etl_runs` and `etl_source_logs` rows automatically on every run.
   - **Architecture note (Collection vs. Analytics Snapshot Cadence):** Overview, Skills, Locations, and Companies endpoints read `fact_job_postings` for `MAX(date_key)` (`snapshot_date`), whereas `/api/analytics/data-quality` reads `job_postings` directly. Therefore, 6-hourly collection updates `job_postings`, `etl_runs.end_timestamp`, and Data Quality totals immediately on each 6-hour run, while snapshot-backed Overview KPIs refresh on the analytics snapshot cadence (`daily-analytics-snapshot.yml`, `0 2 * * *`).

2. **React Frontend ([analytics.ts](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/types/analytics.ts#L22-L43), [MarketOverview.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/pages/MarketOverview.tsx#L155-L204), [TopNav.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/components/layout/TopNav.tsx)):**
   - `OverviewResponse.freshness` (`latest_etl_run_at`, `sources`) is already typed in TypeScript (`FreshnessMetadata`) and fetched on Market Overview, **but is not currently displayed anywhere in the UI**.
   - Currently, the UI shows `Latest Snapshot Date` (`overview.snapshot_date`, date-only `YYYY-MM-DD`) in `MarketOverview.tsx` / `DataQuality.tsx` and `"Analytics engine connected."` in `TopNav.tsx`.

### B. Minimal Safe Implementation Plan (Deferred — Not Applied Here)

When ready to surface 6-hourly freshness publicly (with zero fabricated timestamps and no UI redesign):

1. **Backend API Extension (Small, Backward-Compatible):**
   - Extend `FreshnessMetadata` in [models/analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/models/analytics.py) and `get_overview_counts()` in [repositories/analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/repositories/analytics.py) with additive fields derived strictly from PostgreSQL:
     - `active_core_jobs`: `SELECT COUNT(*)::int FROM job_postings WHERE is_active = TRUE`
     - `newly_discovered_jobs`: `records_inserted` from the most recent `etl_runs` row where `status IN ('success', 'partial_success')` (NULL/0 if none)
     - `latest_etl_status`: `status` of that latest non-failed run (`success` vs `partial_success`), alongside existing `latest_etl_run_at`.
   - Keep `latest_etl_run_at` strictly gated on `status IN ('success', 'partial_success')` so failed runs never appear fresh.
2. **Frontend Freshness Badge (Minimal Text/Pill Addition):**
   - Render a compact status line directly beneath `PageHeader` or inside `MarketOverview.tsx` / `DataQuality.tsx` using `overview.freshness.latest_etl_run_at`:
     - Format real UTC/local timestamp as `Last updated: <formatted timestamp>` (or `"Last updated: Pending first automated collection"` if `null`).
     - Display `Active Jobs: <active_core_jobs>` and `Newly Discovered (Latest Run): +<newly_discovered_jobs>` plus `partial_success` / `stale` warning styling if age exceeds e.g. `> 8 hours`.
   - Add Vitest + FastAPI unit tests asserting null/stale/failed-run behavior never fabricates timestamps.

---

## 5. Six-Hourly Lifecycle Safety Verification

Running 4 collections per day does **not** permit premature deactivation under [DailyCollectionConfig](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/daily_collection.py#L54-L67) and [LifecycleConfig](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/models.py):

1. **Dual Time + Count Threshold Preserved:**
   - `consecutive_missing_threshold = 3` (at `0 */6 * * *`, 3 consecutive *complete* missing runs span ~18 hours), **AND**
   - `expiry_after_days = 14` (**both** conditions are evaluated together via `AND` — even if a job misses 3+ runs inside 18 hours, it stays `is_active = TRUE` for the full **14-day grace period** from `last_seen_at`).
2. **Strict Incomplete-Run Protection Preserved:**
   - Failed, timeout, `429`-throttled (`RATE_LIMITED`), truncated, empty (`len(observed) == 0`), or capped (`Arbeitnow` `CAPPED`) runs **never** increment `consecutive_missing_runs` and **never** deactivate postings.
3. **Live URL Verification + Default Off:**
   - `verify_before_expiry = True` requires dead/closed HTTP confirmation before setting `is_active = FALSE` (`expired_at` set, rows never deleted).
   - Workflow default `enable_expiry: false` disables all deactivation while Neon lacks [002_add_lifecycle_tracking_columns.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/002_add_lifecycle_tracking_columns.sql).

---

## 6. Verification & Test Results

Executed after updating [.github/workflows/daily-job-collection.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-job-collection.yml) and [test_phase26_daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_phase26_daily_collection.py):

| Check | Command | Observed Result |
|---|---|---|
| Bytecode Compile | `python -m compileall etl\app backend\app -q` | Exit `0` |
| ETL Pytest Suite | `python -m pytest etl\tests -q` | **240 passed, 0 failed** (`3.51s`, 1 AnyIO warning) — includes updated workflow schedule assertion (`cron == "0 */6 * * *"`) |
| Backend Pytest Suite | `python -m pytest backend\tests -v` | **29 passed, 0 failed** (`2.17s`, 2 deprecation warnings) |

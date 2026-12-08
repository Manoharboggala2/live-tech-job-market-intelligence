# Phase 26.2 — Frontend Data Freshness Visibility Report

**Generated:** 2026-12-08  
**Scope:** Compact data freshness indicator on Market Overview backed by `/api/analytics/overview`  
**Boundaries Preserved:** Zero Neon production writes, zero DB migrations applied, both GitHub Actions workflows remain inactive, six-hour schedule (`0 */6 * * *`) untouched, zero Git commits/pushes.

---

## 1. Backend `/api/analytics/overview` Inspection & Minimal Status Fix

Inspecting [backend/app/repositories/analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/repositories/analytics.py#L86-L115), [backend/app/models/analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/models/analytics.py#L20-L31), and [backend/app/services/analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/analytics.py#L90-L100) showed that `/api/analytics/overview` already queried `latest_etl_run_at` (`WHERE status IN ('success', 'partial_success')`) and per-source `last_success_at` (`WHERE status = 'success'`), **but omitted the ETL run status (`'success'` vs `'partial_success'`)** from `FreshnessMetadata`.

Without that field, a UI cannot distinguish partial success from full success without fabricating status labels. A minimal, backward-compatible field was added directly to the existing `/api/analytics/overview` contract (no duplicate endpoint):

- [backend/app/models/analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/models/analytics.py#L26-L30): Added `latest_etl_status: str | None = None` to `FreshnessMetadata`.
- [backend/app/repositories/analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/repositories/analytics.py#L89-L99): Replaced single-scalar `MAX(end_timestamp)` with:
  ```sql
  SELECT end_timestamp, status
  FROM etl_runs
  WHERE status IN ('success', 'partial_success')
    AND end_timestamp IS NOT NULL
  ORDER BY end_timestamp DESC, run_id DESC
  LIMIT 1
  ```
  guaranteeing `'failed'` and `'running'` ETL runs never advance `latest_etl_run_at` or appear as successful updates.
- [backend/app/services/analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/analytics.py#L93-L98): Passes `latest_etl_status=data.get("latest_etl_status")` safely.

---

## 2. Frontend Implementation

| File | Purpose |
|---|---|
| [frontend/src/types/analytics.ts](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/types/analytics.ts#L28-L33) | Added optional `latest_etl_status?: string \| null` on `FreshnessMetadata`. |
| [frontend/src/utils/freshness.ts](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/utils/freshness.ts) | Pure helper module providing `parseUtcTimestamp`, `formatRelativeTime`, `formatLocalTimestamp`, and `deriveFreshnessState`. |
| [frontend/src/components/common/DataFreshnessIndicator.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/components/common/DataFreshnessIndicator.tsx) | Compact, responsive badge showing status icon, relative time (`"Updated X hours ago"`, `"Partial update · X"`, `"Stale · ..."`, `"Last update unavailable"`), `<time>` local timestamp detail, and native tooltip with exact local date/time and per-source `last_success_at` timestamps. |
| [frontend/src/components/common/PageHeader.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/components/common/PageHeader.tsx) | Added optional `rightSlot` responsive flex container while preserving existing pages unchanged. |
| [frontend/src/pages/MarketOverview.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/pages/MarketOverview.tsx#L156-L163) | Mounted `<DataFreshnessIndicator freshness={overview.freshness} />` in `PageHeader` when overview data is loaded; refreshes automatically on overview refetch with zero polling or duplicate API requests. |

### Accuracy Guarantees Implemented

1. **No client clock substitution:** Browser `Date.now()` is never used as the update timestamp; missing or null backend timestamps render `Last update unavailable`.
2. **Failed runs blocked:** Backend query excludes `'failed'` rows, and frontend `deriveFreshnessState` also treats `latest_etl_status === 'failed'` as `unavailable`.
3. **Partial success distinct state:** `latest_etl_status === 'partial_success'` renders an amber warning badge (`Partial update · <relative>`) with `"Some sources incomplete"` detail instead of emerald `"Updated ..."`.
4. **Safe invalid-date handling:** `parseUtcTimestamp` validates strict ISO-8601 syntax and calendar validity (rejecting strings like `"not-a-timestamp"` or `"2026-02-30T10:00:00Z"`).
5. **Local timezone conversion:** UTC backend timestamps (and naive UTC ISO strings) are converted into the user's browser local timezone via `Intl.DateTimeFormat` (`year`, `month`, `day`, `hour`, `minute`, `timeZoneName: 'short'`).
6. **Stale threshold aligned to 6-hour cadence:** Updates older than **8 hours** (6-hour schedule plus 2-hour operational buffer) transition clearly to `Stale`.

*(Note: While inspecting `formatLocalTimestamp` during test execution, `dateStyle`/`timeStyle` combined with `timeZoneName` threw `TypeError: Invalid option : option` in Node/V8; replaced with explicit `year`/`month`/`day`/`hour`/`minute` + `timeZoneName: 'short'`.)*

---

## 3. Test & Build Verification

| Suite | Command | Result | Coverage Details |
|---|---|---|---|
| **Backend Compile + Tests** | `python -m compileall backend\app -q` + `python -m pytest backend\tests -v` | **Exit `0` — 31 passed, 0 failed** (`3.38s`, 2 warnings) | Added tests for `partial_success`, missing timestamps, and repository SQL exclusion of `'failed'` ETL runs in [test_analytics_api.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/tests/test_analytics_api.py). |
| **Frontend Vitest Suite** | `npm test` (`vitest run`) | **Exit `0` — 3 files, 22 passed, 0 failed** (`21.13s`) | 8 new tests in [DataFreshnessIndicator.test.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/components/common/DataFreshnessIndicator.test.tsx) covering valid success, partial success, failed run guard, missing timestamp, invalid/impossible date, stale (`> 8h`), UTC-to-local timezone (`Asia/Kolkata` & `America/New_York`), and `MarketOverview` refetch updates. |
| **Frontend Production Build** | `npm run build` (`tsc -b && vite build`) | **Exit `0`** (`built in 20.00s`, 2023 modules) | Clean strict TypeScript check and Vite production bundle (`dist/`). |

**Screenshots:** Not captured (UI behavior was verified via Vitest + React Testing Library DOM assertions and production Vite build; live production services were not deployed or modified).

---

## 4. Outstanding Issues & Operational Follow-Ups

1. **Backend deployment dependency:** Live Render backend should be deployed alongside this frontend change so `/api/analytics/overview` includes `freshness.latest_etl_status`. Until then, `latest_etl_status` defaults gracefully as optional on older responses.
2. **Initial live collection timestamp on Neon:** Production Neon `etl_runs` currently holds `run_id = 3` (`2026-12-01T12:12:36.734152Z`), so once deployed, the live dashboard will accurately show the existing timestamp as `Stale` until the operator runs or enables the Phase 26.1 collection workflow.
3. **Collection vs. snapshot lag:** Overview KPIs (`total_jobs`) reflect the latest analytics snapshot (`fact_job_postings`), while `freshness.latest_etl_run_at` reflects the latest successful `etl_runs` collection timestamp.

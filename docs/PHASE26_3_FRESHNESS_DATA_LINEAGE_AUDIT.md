# Phase 26.3 — Production Freshness Data-Lineage Audit

**Audit Date:** 2026-12-08  
**Scope:** Strictly read-only audit of Neon PostgreSQL data lineage, freshness semantics, backend `/api/analytics/overview`, frontend `DataFreshnessIndicator`, and GitHub Actions workflows.  
**Safety Compliance:** Zero DB writes, zero migrations, zero live runs, zero workflow edits, zero Git commits/pushes.

---

## Executive Summary & Verdict

| Verdict Question | Assessment | Summary |
|---|---|---|
| **1. Is freshness reporting trustworthy right now?** | **Partially — accurate for `etl_runs`, incomplete for Dec 7 history** | The UI accurately reports `2026-12-01T12:12:36.734152Z` (`Stale`) because that is genuinely the latest row in `etl_runs`. It appears discordant with `snapshot_date = 2026-12-07` because Phase 21 & Phase 25 (`+1,016` jobs on Dec 7) promoted core jobs directly via `CoreLoader` without writing an `etl_runs` record. |
| **2. Is the current code ready for deployment?** | **Yes (with two low-risk backend/ETL improvements recommended)** | Phase 26.2 backend (`latest_etl_status`) and frontend (`DataFreshnessIndicator`) pass all 31 backend tests, 22 frontend Vitest tests, and `vite build`. |
| **3. Is the six-hour collection workflow ready for activation?** | **Yes — ready for controlled staged activation (Stage C first)** | `.github/workflows/daily-job-collection.yml` (`0 */6 * * *`) enforces all safety gates, Remotive 4/day ceiling, advisory lock `26002026`, `cancel-in-progress: false`, and `enable_expiry: false`. |
| **4. What must be fixed before the first live collection?** | **No hard code blocker; 4 operational prerequisites** | (a) Push & deploy reviewed Phase 26–26.2 code to GitHub & Render/Netlify, (b) verify `NEON_DATABASE_URL` secret & `ENABLE_DAILY_JOB_COLLECTION` variable in GitHub UI, (c) run manual dry-run (`Stage C` pre-check), (d) run **one** manually confirmed live collection to write the first fresh `etl_runs` + `etl_source_logs` lineage records. *(Optional post-first-run hardening: wrap `staging_writer.record_run()` and `CoreLoader` in one commit boundary; fix `etl_source_logs` `SUM` aggregation.)* |

---

## 1. Production Ingestion History & Lineage Trace (Task 1)

### A. Read-Only Neon SQL Evidence (`neondb`, `BEGIN READ ONLY`)

1. **`etl_runs` (all rows):**
   ```
   run_id | pipeline_name               | status          | end_timestamp                  | extracted | inserted | updated
   -------+-----------------------------+-----------------+--------------------------------+-----------+----------+--------
   1      | phase12_controlled_staging  | partial_success | 2026-11-29 16:44:08.624502+00  | 10        | 10       | 0
   2      | phase12_1_arbeitnow_verify  | success         | 2026-11-29 16:52:47.676012+00  | 10        | 10       | 0
   3      | phase20_controlled_staging  | success         | 2026-12-01 12:12:36.734152+00  | 79        | 70       | 0
   ```
   `stg_job_postings` total count = **`90`** (unchanged since Phase 20).

2. **`etl_source_logs` summary:**
   ```
   source_name | status  | rows | max(end_timestamp)             | sum(records_extracted)
   ------------+---------+------+--------------------------------+-----------------------
   arbeitnow   | failed  | 1    | 2026-11-29 16:44:08.623848+00  | 0
   arbeitnow   | success | 2    | 2026-12-01 12:12:22.927611+00  | 20
   greenhouse  | success | 1    | 2026-12-01 12:12:31.563183+00  | 29
   lever       | success | 1    | 2026-12-01 12:12:36.734152+00  | 30
   remotive    | success | 2    | 2026-12-01 12:12:21.299431+00  | 20
   ```
   Notice **`ashby` has 0 rows** in `etl_source_logs`.

3. **`job_postings` by source:**
   ```
   source_name | total | active | min(first_seen_at)             | max(first_seen_at)             | max(last_seen_at)
   ------------+-------+--------+--------------------------------+--------------------------------+-------------------------------
   arbeitnow   | 241   | 241    | 2026-11-30 07:19:49.760930+00  | 2026-12-07 13:55:57.745362+00  | 2026-12-07 13:55:57.745362+00
   ashby       | 5     | 5      | 2026-12-07 13:55:57.745362+00  | 2026-12-07 13:55:57.745362+00  | 2026-12-07 13:55:57.745362+00
   greenhouse  | 759   | 759    | 2026-12-07 11:43:04.002084+00  | 2026-12-07 13:55:57.745362+00  | 2026-12-07 13:55:57.745362+00
   lever       | 20    | 20     | 2026-12-07 11:43:04.002084+00  | 2026-12-07 13:55:57.745362+00  | 2026-12-07 13:55:57.745362+00
   remotive    | 11    | 11     | 2026-11-30 07:19:49.760930+00  | 2026-12-07 11:43:04.002084+00  | 2026-12-07 11:43:04.002084+00
   ```
   `SELECT COUNT(*), MIN(job_id), MAX(job_id) FROM job_postings WHERE first_seen_at >= '2026-12-07T00:00:00Z'` → **`1,016` rows** (`job_id` `31..1046`).

4. **`fact_job_postings`:**
   - `2026-11-30`: `20` rows (`fact_id` `1..20`)
   - `2026-12-07`: `1,036` rows (`fact_id` `21..1092`)

### B. Exact Answers to Task 1 Questions

1. **How was the December 7 production ingestion executed?**  
   In two controlled manual core-promotion batches: Phase 21 (`2026-12-07T11:43:04Z`, `+16` jobs, `job_id` `31..46`) and Phase 25 ([PHASE25_PRODUCTION_EXECUTION_REPORT.md](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/docs/PHASE25_PRODUCTION_EXECUTION_REPORT.md), `2026-12-07T13:55:57.745362Z`, `+1,000` jobs from `phase24_1_manifest.json`, `job_id` `47..1046`) followed by `DailySnapshotRunner` inside the same transaction.
2. **Was an `etl_runs` record created?**  
   **No.** `etl_runs` has only 3 rows, ending at `run_id = 3` (`2026-12-01`).
3. **Were source-level run records created?**  
   **No.** `etl_source_logs` was not written on Dec 7; `ashby` has zero `etl_source_logs` rows.
4. **Why does the latest successful ETL timestamp show December 1?**  
   Because [AnalyticsRepository.get_overview_counts()](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/repositories/analytics.py#L89-L99) reads `MAX(end_timestamp)` from `etl_runs`, whose latest committed row is `run_id = 3` (`2026-12-01T12:12:36.734152Z`).
5. **Is `etl_runs` consistently updated by all ingestion entrypoints?**  
   **No historically, Yes going forward for automated collection:**  
   - [ETLOrchestrator.run()](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/orchestrator.py#L195) calls `self._writer.record_run(run_record)`.  
   - [daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/daily_collection.py#L476) explicitly calls `staging_writer.record_run(ingestion_summary.run)` in live mode.  
   - Direct manifest/core promotions (Phase 21 / Phase 25) bypassed `ETLOrchestrator` / `PsycopgStagingWriter` and wrote directly via `CoreLoader`.
6. **Can a production ingestion succeed without creating an `etl_runs` record?**  
   **Yes.** `job_postings` has no foreign-key dependency on `etl_runs` (only `stg_job_postings.run_id` references `etl_runs(run_id)`).
7. **Does the analytics snapshot workflow write to `etl_runs` or `etl_source_logs`?**  
   **No.** [DailySnapshotRunner.run()](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/analytics_loader/snapshot.py#L70-L105) writes only to `dim_date`, `dim_*`, `fact_job_postings`, and `bridge_job_skill`.

---

## 2. Recommended Freshness Semantics (Task 2)

| Concept | Authoritative Source | UI / API Rule |
|---|---|---|
| **Last successful job collection** | `etl_runs.end_timestamp` where `status = 'success'` (and Core commit succeeded) | Green `"Updated <relative>"` + exact local timestamp |
| **Last partially successful collection** | `etl_runs.end_timestamp` where `status = 'partial_success'` | Distinct amber `"Partial update · <relative>"` — never shown as full success |
| **Last failed collection** | `etl_runs` where `status = 'failed'` | **Never** replaces previous successful `latest_etl_run_at`; if no prior success exists, UI shows `"Last update unavailable"` |
| **Last analytics snapshot** | `MAX(fact_job_postings.date_key)` (`snapshot_date`) | Shown separately as `Latest Snapshot Date` (`YYYY-MM-DD`); never labeled as collection time |
| **Last public data publication** | Both `latest_etl_run_at` (core freshness) and `snapshot_date` (star-schema KPIs) | Keep both labels distinct so users know when core ingestion ran vs. which snapshot powers charts |

Historical limitation on Neon: Dec 7 manual promotions (`1,016` jobs) do not have an `etl_runs` row; we explicitly report this limitation and **do not** fabricate a backfill row. Running the first live `daily_collection.py` execution naturally records a genuine `etl_runs` + 5 `etl_source_logs` rows.

---

## 3. Backend Freshness Audit (Task 3)

Inspected [backend/app/models/analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/models/analytics.py), [backend/app/repositories/analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/repositories/analytics.py#L86-L115), [backend/app/services/analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/analytics.py#L93-L98), and [backend/tests/test_analytics_api.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/tests/test_analytics_api.py):

1. **Latest successful timestamp & failed run exclusion:** `SELECT end_timestamp, status FROM etl_runs WHERE status IN ('success', 'partial_success') AND end_timestamp IS NOT NULL ORDER BY end_timestamp DESC, run_id DESC LIMIT 1` excludes `'failed'` and `'running'` runs cleanly.
2. **Partial-success representation:** `FreshnessMetadata.latest_etl_status` (`'success' | 'partial_success' | None`) exposes run status backward-compatibly.
3. **Per-source freshness finding (`etl_source_logs`):**
   - `WHERE status = 'success' GROUP BY source_name` excludes failed source runs safely and omits missing sources (`ashby`) without crashing.
   - **Small SQL quirk identified (non-blocking):** `COALESCE(SUM(records_extracted), 0)::int` sums historical `records_extracted` across all past runs rather than returning the latest successful run's `records_extracted`. Recommended small future fix: `DISTINCT ON (source_name) ... ORDER BY source_name, end_timestamp DESC, log_id DESC`.
4. **Transaction atomicity finding in `daily_collection.py` (non-blocking):**  
   In [daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/daily_collection.py#L475-L493), `staging_writer.record_run(ingestion_summary.run)` commits its own transaction *before* `CoreLoader(...).run(...)` runs. If `CoreLoader` raised an error, `etl_runs` would still show `'success'` for that run. Recommended future hardening: record `etl_runs` after `CoreLoader` succeeds (or inside one unified transaction).
5. **Index audit (`pg_indexes`):**  
   `etl_runs` has only `etl_runs_pkey (run_id)`, and `etl_source_logs` has `etl_source_logs_pkey (log_id)` + `idx_etl_source_logs_run_id (run_id)`. At 4 runs/day (~1,460 rows/year), sequential scans are sub-millisecond; adding `(status, end_timestamp DESC)` on `etl_runs` is a low-priority optimization.
6. **Backward compatibility:** Verified — `latest_etl_status` is optional (`str | None = None`), preserving all existing consumers and tests.

---

## 4. Frontend Freshness UI Audit (Task 4)

Inspected [freshness.ts](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/utils/freshness.ts), [DataFreshnessIndicator.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/components/common/DataFreshnessIndicator.tsx), [MarketOverview.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/pages/MarketOverview.tsx), and [types/analytics.ts](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/types/analytics.ts):

- **Successful run:** Displays `Updated <relative>` (`fresh`), local time `<time>`, and per-source `last_success_at` in tooltip.
- **Partial success:** Distinct amber badge (`Partial update · <relative>` + `Some sources incomplete`).
- **Failed run:** Rejected (`Last update unavailable` if passed).
- **Stale data:** Threshold `> 8 hours` (matching `0 */6 * * *` + 2h buffer) shows orange `Stale · Updated <relative>`. Currently against Neon (`2026-12-01T12:12:36Z`), the UI honestly displays `Stale` until the first live collection runs.
- **Missing / invalid timestamps:** Strict ISO + calendar validation rejects invalid/missing dates and renders `Last update unavailable` without ever substituting `new Date()`.
- **Local timezone conversion:** `Intl.DateTimeFormat` with explicit `year`, `month`, `day`, `hour`, `minute`, `timeZoneName: 'short'` converts UTC timestamps to the user's browser timezone.
- **Refetch & traffic:** Indicator binds directly to `overview.freshness`; refetching Market Overview updates it automatically with **zero polling** and **zero extra API calls**.

---

## 5. GitHub Actions Workflows Audit (Task 5)

| Check | `.github/workflows/daily-job-collection.yml` | `.github/workflows/daily-analytics-snapshot.yml` |
|---|---|---|
| **Schedule** | `0 */6 * * *` (`00:00, 06:00, 12:00, 18:00` UTC — 4 runs/day) | `0 2 * * *` (`02:00` UTC daily; no overlap with `00:00` collection) |
| **Remotive rate limit** | 4 scheduled runs/day × 4 categories (`35s` spacing) = 16 calls/day (matches 4/day ceiling) | N/A |
| **Gate & confirmation** | `ENABLE_DAILY_JOB_COLLECTION == 'true'` for scheduled & live; manual live also requires `LIVE_COLLECTION_CONFIRMED`; `--require-live-if-scheduled` enforced | `if: ${{ vars.ENABLE_DAILY_SNAPSHOT == 'true' }}` blocks **both** scheduled and manual dispatch when disabled *(audit note: manual dry-run cannot run until enabled, unlike collection workflow)* |
| **Concurrency & Lock** | `concurrency.group: daily-job-collection`, `cancel-in-progress: false` + DB advisory lock `26002026` | `concurrency.group: daily-analytics-snapshot`, `cancel-in-progress: false` |
| **Lifecycle safety** | `enable_expiry` defaults `false`; incomplete/capped/failed runs never increment missing counters or expire jobs | Snapshots only; zero deletions |
| **Isolation** | `run_snapshot=False`; never calls `DailySnapshotRunner` | Separate workflow |

---

## 6. Verification Executed

- **Read-Only Neon SQL Audit:** `neondb` (`ep-super-star-bbv1snip-pooler.c-15.us-east-1.aws.neon.tech`) — verified `etl_runs` (3 rows), `etl_source_logs`, `job_postings` (`1,036` active), `fact_job_postings` (`20` + `1,036`), `pg_indexes`.
- **Previously verified in Phase 26.2 (no code modified since):** `backend\tests` (`31 passed`), `frontend` `npm test` (`22 passed`), `frontend` `npm run build` (exit `0`), `etl\tests` (`240 passed` in Phase 26.1).

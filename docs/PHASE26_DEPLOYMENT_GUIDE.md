# Phase 26 — Daily Job Collection Deployment & Operations Guide

**Generated:** 2026-12-08  
**Workflow File:** [.github/workflows/daily-job-collection.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-job-collection.yml)  
**Optional Lifecycle Migration:** [002_add_lifecycle_tracking_columns.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/002_add_lifecycle_tracking_columns.sql)  
**Current Activation Status:** **INACTIVE** (Scheduled collection disabled by default)

---

## 1. GitHub Actions Workflow Safety Controls (Task 6)

| Scenario | `ENABLE_DAILY_JOB_COLLECTION` Variable | Workflow Inputs | Behavior |
|---|---|---|---|
| **Scheduled Cron (`0 2 * * *` / 02:00 UTC / 07:30 IST)** | Unset or `'false'` | *(automatic)* | **Skipped automatically** (`if:` blocks job). Never silently defaults to dry-run. |
| **Manual Dispatch (Dry-Run)** | Unset or `'false'` | `dry_run: true` *(default)* | **Runs safely** in `BEGIN READ ONLY` + `ROLLBACK` mode and uploads JSON dry-run report artifact (`daily-collection-report-<run_id>.json`). |
| **Manual Dispatch (Live Attempt Without Gates)** | `'false'` or missing `LIVE_COLLECTION_CONFIRMED` | `dry_run: false` | **Blocked with exit code 1** at validation step; zero DB writes occur. |
| **Manual Dispatch (Approved Live)** | `'true'` | `dry_run: false`, `confirm_live_execution: LIVE_COLLECTION_CONFIRMED` | Executes live transactional staging + core incremental load + advisory lock protection. |
| **Scheduled Cron (Approved Live)** | `'true'` | *(automatic)* | Executes `--live --confirm-live --require-live-if-scheduled`; separate from daily analytics snapshot. |

---

## 2. Step-by-Step Activation Checklist (For Operator When Ready)

Do **not** enable scheduled execution until you have reviewed all Phase 26 diffs and dry-run reports:

1. **Confirm Repository Secret Exists:**
   - Verify GitHub Repository Secret `NEON_DATABASE_URL` points to production Neon PostgreSQL (`sslmode=require`).
2. **Optional — Apply Lifecycle Columns Before Enabling Expiry:**
   - Review [002_add_lifecycle_tracking_columns.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/002_add_lifecycle_tracking_columns.sql) and execute against Neon if you plan to enable `enable_expiry=true`.
   - Keep `enable_expiry` disabled initially (`false`) if you only want incremental collection first.
3. **Run Manual GitHub Actions Dry-Run Test First:**
   - Push changes after review, go to **Actions → Daily Job Collection → Run workflow**, leave `dry_run=true`, verify `0` errors and review the uploaded `daily-collection-report-<run_id>.json` artifact.
4. **Decide Initial Live Rollout Mode:**
   - Set GitHub Repository Variable `ENABLE_DAILY_JOB_COLLECTION = true` ONLY when ready for scheduled `02:00 UTC` live runs.
   - To run a one-time manual live collection while testing: select `dry_run: false` AND type exact confirmation `LIVE_COLLECTION_CONFIRMED`.
5. **Coordinate Schedule With Daily Analytics Snapshot:**
   - Notice [daily-analytics-snapshot.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-analytics-snapshot.yml) is currently also scheduled at `02:00 UTC` (if `ENABLE_DAILY_SNAPSHOT='true'`). Because daily collection takes ~6.5 minutes, if both schedules are enabled simultaneously, stagger `daily-analytics-snapshot.yml` to e.g. `0 3 * * *` (03:00 UTC) so newly collected core jobs appear in the day's analytics snapshot reliably.
6. **Emergency Kill Switch:**
   - Set repository variable `ENABLE_DAILY_JOB_COLLECTION = false` (or delete it) at any time to immediately halt scheduled runs without touching Git history.

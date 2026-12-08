# Phase 26.6 — Manual Live Approval & Variable Separation Report

**Generated:** 2026-12-08  
**Workflow Updated:** [.github/workflows/daily-job-collection.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-job-collection.yml)  
**Regression Suite:** [etl/tests/test_phase26_daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_phase26_daily_collection.py#L352-L508)

---

## 1. Permission Separation Summary

Previously, `ENABLE_DAILY_JOB_COLLECTION` controlled both scheduled cron runs (`0 */6 * * *`) and manual live `workflow_dispatch` runs. Phase 26.6 strictly separates them using a dedicated repository variable **`ALLOW_MANUAL_LIVE_COLLECTION`**:

| GitHub Repository Variable | Required Initial Value | Controlled Capability |
|---|---|---|
| `ENABLE_DAILY_JOB_COLLECTION` | `false` *(or unset)* | Automatic 6-hourly scheduled execution (`0 */6 * * *`) ONLY |
| `ALLOW_MANUAL_LIVE_COLLECTION` | `false` *(or unset)* | Manual `workflow_dispatch` live execution (`dry_run: false`) ONLY |
| `ENABLE_DAILY_SNAPSHOT` | `false` *(or unset)* | Separate [daily-analytics-snapshot.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-analytics-snapshot.yml) workflow ONLY |

---

## 2. Exact Execution Gate Matrix

| Trigger & Inputs | `ENABLE_DAILY_JOB_COLLECTION` | `ALLOW_MANUAL_LIVE_COLLECTION` | `confirm_live_execution` | Outcome |
|---|---|---|---|---|
| `schedule` (`0 */6 * * *`) | `false` / unset | `false` or `true` | *(n/a)* | **Blocked** (`if:` skips job) |
| `schedule` (`0 */6 * * *`) | `true` | `false` or `true` | *(n/a)* | **Runs live** (`--live --confirm-live --require-live-if-scheduled`) |
| `workflow_dispatch`, `dry_run: true` *(default)* | `false` | `false` | `""` | **Runs read-only dry-run** (`--verify-url-sample 25`, `BEGIN READ ONLY` + `ROLLBACK`) |
| `workflow_dispatch`, `dry_run: false` | `true` | `false` | `LIVE_COLLECTION_CONFIRMED` | **Blocked (`exit 1`)** — scheduled variable never grants manual live permission |
| `workflow_dispatch`, `dry_run: false` | `false` | `true` | `""` or wrong string | **Blocked (`exit 1`)** — exact confirmation required |
| `workflow_dispatch`, `dry_run: false` | `false` | `true` | `LIVE_COLLECTION_CONFIRMED` | **Runs single manual live collection** (`enable_expiry: false` by default); automatic schedule remains **OFF** |

---

## 3. Operator Runbooks (GitHub UI)

### A. Manual Dry-Run Instructions (Safe While Both Variables Are `false`)
1. Go to **GitHub → Actions → Daily Job Collection → Run workflow**.
2. Keep defaults: `dry_run: true`, `confirm_live_execution: ""`, `enable_expiry: false`.
3. Click **Run workflow**. Download `daily-collection-report-<run_id>.json` and confirm `dry_run: true` and `0` errors.

### B. First Controlled Manual Live Collection Instructions (Schedule Stays Disabled)
1. Confirm GitHub **Settings → Secrets and variables → Actions**:
   - Secret `NEON_DATABASE_URL` is configured.
   - Variable `ENABLE_DAILY_JOB_COLLECTION` = `false` (or unset).
   - Variable `ENABLE_DAILY_SNAPSHOT` = `false` (or unset).
   - Temporarily set variable `ALLOW_MANUAL_LIVE_COLLECTION` = `true`.
2. Go to **Actions → Daily Job Collection → Run workflow** with:
   - `dry_run: false`
   - `confirm_live_execution: LIVE_COLLECTION_CONFIRMED`
   - `enable_expiry: false`
3. Wait for completion (~6–8 min), download `daily-collection-report-<run_id>.json`, verify Neon `job_postings` / `etl_runs` and the public Market Overview `DataFreshnessIndicator`.
4. Immediately set `ALLOW_MANUAL_LIVE_COLLECTION` back to `false` afterward so ad-hoc clicks cannot write live.

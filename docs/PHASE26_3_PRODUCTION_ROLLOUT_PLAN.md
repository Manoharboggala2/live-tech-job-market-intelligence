# Phase 26.3 — Production Rollout Plan & GitHub Readiness Checklist

**Generated:** 2026-12-08  
**Status:** **Plan Only — Not Executed** (Workflows inactive, zero Neon changes, zero commits/pushes)

---

## 1. GitHub Repository Readiness Checklist (Task 6)

Because `gh` CLI is not installed on this workstation, verify the following manually in **GitHub → Repository → Settings → Secrets and variables → Actions** (`Manoharboggala2/live-tech-job-market-intelligence`) before Stage C:

### Secrets vs. Repository Variables

- **Secrets (`secrets.*`):** Encrypted, write-only values masked automatically in GitHub Actions logs; never readable after creation and never exposed to forked PRs. Use for credentials such as database DSNs.
- **Repository Variables (`vars.*`):** Plaintext configuration flags/toggles visible in workflow logs and `if:` expressions. Use for non-sensitive feature gates like `ENABLE_DAILY_JOB_COLLECTION`.

### Required Configuration Checklist

| Kind | Exact Name | Required Value Before Stage C | Notes |
|---|---|---|---|
| **Secret** | `NEON_DATABASE_URL` | Neon PostgreSQL DSN (`postgresql://...` with `sslmode=require`) | Verify it points to `ep-super-star-bbv1snip-pooler.c-15.us-east-1.aws.neon.tech/neondb`. **Never print or paste value in logs/issues.** |
| **Variable** | `ENABLE_DAILY_JOB_COLLECTION` | Leave unset or `'false'` during Stage A–B; set `'true'` only at Stage C/F | Controls scheduled `0 */6 * * *` runs and live `workflow_dispatch` permission. |
| **Variable** | `ENABLE_DAILY_SNAPSHOT` | Leave unset or `'false'` initially | Keeps `daily-analytics-snapshot.yml` inactive until intentionally enabled after collection stabilizes. |
| **Variable** *(optional)* | `APP_ENV` | `'production'` | Defaults to `'production'` in workflow YAML if omitted. |

---

## 2. Controlled Seven-Stage Production Rollout Plan (Task 7)

### Stage A: Deploy Reviewed Code
- **Action:** Review `git diff` / `git status`, commit Phase 26 / 26.1 / 26.2 changes, push to `main`, and let Render (backend) and Netlify (frontend) deploy.
- **Check:** Confirm Render & Netlify build logs succeed; verify `.github/workflows/daily-job-collection.yml` appears in GitHub **Actions** tab with `ENABLE_DAILY_JOB_COLLECTION` still `'false'`.
- **Failure / Rollback:** Revert commit or pause Render/Netlify deploy; zero DB state touched.

### Stage B: Verify Deployed API Freshness Response
- **Action:** Call deployed `/healthz`, `/healthz/db`, and `/api/analytics/overview`.
- **Expected Check:** HTTP `200`; `freshness.latest_etl_run_at == "2026-12-01T12:12:36.734152Z"`, `freshness.latest_etl_status == "success"`, `snapshot_date == "2026-12-07"`, `total_jobs == 1036`.
- **Failure / Rollback:** If `latest_etl_status` is absent or HTTP 500/503 occurs, check Render deploy commit & `DATABASE_URL`; halt before Stage C.

### Stage C: Execute One Manually Approved Live Collection
- **Pre-check (Dry-Run First):** Run **Actions → Daily Job Collection → Run workflow** with `dry_run: true`, `enable_expiry: false`; inspect `daily-collection-report-<run_id>.json` (`0` errors, credentials masked).
- **Action (Single Live Run):** Temporarily set `ENABLE_DAILY_JOB_COLLECTION = 'true'`, trigger **Run workflow** with:
  - `dry_run: false`
  - `confirm_live_execution: LIVE_COLLECTION_CONFIRMED`
  - `enable_expiry: false`
  *(Immediately set `ENABLE_DAILY_JOB_COLLECTION = 'false'` right after triggering if you want to verify Stage D–E before enabling the 6-hour schedule in Stage F.)*
- **Expected Check:** Workflow exits `0` in ~6–8 minutes; artifact shows `~2,935` new inserts, `~135` updates, `~834` refreshes, `0` expiries/deactivations.
- **Failure / Rollback:** If connector HTTP errors occur, `ETLOrchestrator` isolates the failed source (`partial_success`) and preserves all `1,036` existing jobs. Inspect artifact `errors` before retrying.

### Stage D: Verify Neon Records and Collection History (`BEGIN READ ONLY`)
- **Action:** Query `etl_runs`, `etl_source_logs`, `job_postings`, and `fact_job_postings` read-only.
- **Expected Check:**
  - New `etl_runs` row (`run_id = 4`, `pipeline_name = 'daily_job_collection'`, `status IN ('success', 'partial_success')`, `end_timestamp` current UTC).
  - 5 `etl_source_logs` rows (`remotive`, `arbeitnow`, `greenhouse`, `lever`, `ashby`).
  - Active `job_postings` increased cleanly (`1,036 + records_inserted`), `0` unintended deactivations (`expired_at`/inactive count unchanged).
  - Historical `fact_job_postings` (`2026-11-30`: `20`, `2026-12-07`: `1,036`) untouched.
- **Failure / Rollback:** Keep `ENABLE_DAILY_JOB_COLLECTION = 'false'`; do not enable Stage F until discrepancy is resolved.

### Stage E: Verify Public Market Overview Freshness Indicator
- **Action:** Open public Netlify Market Overview page in a browser.
- **Expected Check:**
  - `DataFreshnessIndicator` displays `"Updated <relative>"` (or `"Partial update · <relative>"` if a source skipped) with the **new Stage C timestamp** converted to the browser's local timezone.
  - Hover tooltip displays exact local timestamp + per-source `last_success_at` timestamps.
  - Reloading or changing snapshot filters refreshes indicator without polling loops.
- **Failure / Rollback:** Verify Render cache TTL (wait 5 min or check `/api/analytics/overview` directly) and browser network tab before proceeding.

### Stage F: Enable Six-Hour Scheduled Collection
- **Action:** Set GitHub Repository Variable `ENABLE_DAILY_JOB_COLLECTION = 'true'`. Keep `ENABLE_DAILY_SNAPSHOT = 'false'` unless analytics snapshot coordination is separately approved.
- **Expected Check:** Scheduled runs trigger automatically at `00:00`, `06:00`, `12:00`, and `18:00` UTC (`05:30`, `11:30`, `17:30`, `23:30` IST).
- **Emergency Kill Switch:** Set `ENABLE_DAILY_JOB_COLLECTION = 'false'` (or delete variable) in GitHub Settings at any moment to halt all scheduled runs immediately.

### Stage G: Monitor the First Four Scheduled Executions (24 Hours)
- **Action:** Inspect all 4 runs (`00:00`, `06:00`, `12:00`, `18:00` UTC) in GitHub Actions and download each `daily-collection-report-<run_id>.json` artifact.
- **Expected Check:**
  - All 4 runs complete within `< 15 min` (`timeout-minutes: 25`).
  - Zero `429` rate-limit failures on Remotive (`4/day` ceiling respected).
  - Subsequent runs show steady `existing_jobs_refreshed` counts, minimal duplicates, `0` secret leaks, and accurate `etl_runs` updates.
- **Failure / Rollback Condition:** If any run hits repeated `429` errors, advisory-lock contention, or unexpected failures, set `ENABLE_DAILY_JOB_COLLECTION = 'false'` immediately and inspect artifacts before re-enabling.

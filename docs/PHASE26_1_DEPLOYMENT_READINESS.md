# Phase 26.1 — Production Deployment Readiness Audit

**Generated:** 2026-12-08  
**Scope:** Pre-activation readiness audit for six-hourly automated job collection (`0 */6 * * *`)  
**Current Activation Status:** **BLOCKED FOR REVIEW — REMAINS INACTIVE** (`ENABLE_DAILY_JOB_COLLECTION` not enabled; zero live Neon writes performed)

---

## 1. Readiness Audit Checklist (All 10 Verification Items)

| # | Audit Item | Verification Method | Result & Observed Evidence |
|---|---|---|---|
| 1 | **Phase 26 documentation completeness** | Inspected all 5 Phase 26 deliverables | Verified present and accurate: [PHASE26_ARCHITECTURE_REPORT.md](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/docs/PHASE26_ARCHITECTURE_REPORT.md), [PHASE26_DAILY_COLLECTION_REPORT.md](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/docs/PHASE26_DAILY_COLLECTION_REPORT.md), [PHASE26_LIFECYCLE_MANAGEMENT_REPORT.md](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/docs/PHASE26_LIFECYCLE_MANAGEMENT_REPORT.md), [PHASE26_TEST_REPORT.md](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/docs/PHASE26_TEST_REPORT.md), and [PHASE26_DEPLOYMENT_GUIDE.md](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/docs/PHASE26_DEPLOYMENT_GUIDE.md). *(Note: Phase 26.1 supersedes the older `0 2 * * *` schedule references in those reports with `0 */6 * * *`.)* |
| 2 | **Workflow schedule & gates** | Inspected [.github/workflows/daily-job-collection.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-job-collection.yml) + PyYAML regression test | **Verified:** Schedule set to `cron: '0 */6 * * *'` (`00:00, 06:00, 12:00, 18:00 UTC` / `05:30, 11:30, 17:30, 23:30 IST`). Job `if:` blocks scheduled runs unless `vars.ENABLE_DAILY_JOB_COLLECTION == 'true'`; live `workflow_dispatch` also requires `dry_run == false` and exact `confirm_live_execution == 'LIVE_COLLECTION_CONFIRMED'`. |
| 3 | **GitHub Actions secrets & variables** | Inspected workflow references & checked local `gh` CLI availability | **Operator Check Required:** `gh` CLI is not installed on this workstation, so live GitHub settings on `Manoharboggala2/live-tech-job-market-intelligence` could not be queried remotely. Before enabling, confirm in GitHub UI (**Settings -> Secrets and variables -> Actions**): secret `NEON_DATABASE_URL` is set (`sslmode=require`), variable `ENABLE_DAILY_JOB_COLLECTION` is absent/`'false'` initially, optional variable `APP_ENV` = `'production'`. |
| 4 | **Manual dry-run works while disabled** | Inspected workflow `if:` + verified local read-only Neon dry-run | **Verified:** Workflow `if: ${{ github.event_name == 'workflow_dispatch' \|\| vars.ENABLE_DAILY_JOB_COLLECTION == 'true' }}` allows manual `workflow_dispatch` (`dry_run: true` default) while disabled. Locally, `python -m app.pipeline.daily_collection --verify-url-sample 15` completed cleanly (`status=success`, `duration=396.265s`) using `BEGIN READ ONLY` + `ROLLBACK`. |
| 5 | **Redacted collection report artifacts** | Inspected `daily-job-collection.yml` lines `122–129` + `daily_collection.py` + pytest | **Verified:** `actions/upload-artifact@v4` uploads `daily-collection-report-${{ github.run_id }}.json` (`if: always()`, `retention-days: 30`); `build_daily_collection_report()` applies `redact_secrets()` to errors, verified by `test_collection_report_contains_all_required_fields_and_redacts_secrets`. |
| 6 | **Failed / incomplete source cannot trigger expiry** | Inspected [daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/daily_collection.py) + Phase 26 lifecycle tests | **Verified:** `require_complete_run=True` ensures `FAILED`, `PARTIAL`, `CAPPED` (Arbeitnow 5p), `RATE_LIMITED`, `TRUNCATED`, and `EMPTY` fetches neither increment `consecutive_missing_runs` nor deactivate jobs. Furthermore `enable_expiry` defaults to `false` and `expiry_after_days=14` protects all jobs even across 6-hourly runs. |
| 7 | **Isolated from `DailySnapshotRunner`** | Inspected [.github/workflows/daily-job-collection.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-job-collection.yml) & [.github/workflows/daily-analytics-snapshot.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-analytics-snapshot.yml) | **Verified:** Collection workflow invokes only `app.pipeline.daily_collection` (`run_snapshot=False`) and never imports/calls `DailySnapshotRunner`. Analytics workflow (`0 2 * * *`, gated on `ENABLE_DAILY_SNAPSHOT == 'true'`) remains untouched and disabled. With 6-hourly collection at `00:00 UTC` (~7 min duration), a future `02:00 UTC` analytics snapshot has ~1h53m buffer without cron overlap. |
| 8 | **Concurrent execution protection** | Inspected workflow YAML + `daily_collection.py` + pytest | **Verified:** GitHub Actions queues rather than cancels (`concurrency.group: daily-job-collection`, `cancel-in-progress: false`), AND `daily_collection.py` acquires session advisory lock `pg_try_advisory_lock(26002026)`, aborting cleanly (`exit code 3`) if another writer holds the lock. |
| 9 | **Neon production DB & schema state verified** | Executed read-only (`BEGIN READ ONLY`) query against `.env` Neon connection | **Verified (Zero Modifications):** Host `ep-super-star-bbv1snip-pooler.c-15.us-east-1.aws.neon.tech`, database `neondb` (`PostgreSQL 18.7`), `job_postings`: **`1,036` total / `1,036` active**, `fact_job_postings`: `2026-11-30` (`20`) and `2026-12-07` (`1,036`), latest `etl_runs` row `run_id = 3` (`2026-12-01T12:12:36.734152Z`), present lifecycle column in `job_postings`: `['last_seen_at']` ([002_add_lifecycle_tracking_columns.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/002_add_lifecycle_tracking_columns.sql) not yet applied; `supports_lifecycle_columns()` safely handles backward compatibility). |
| 10 | **Current test & compile verification** | Re-ran post-edit verification suites | **Verified:** `compileall etl\app backend\app -q` (exit `0`), `pytest etl\tests -q` (**240 passed, 0 failed**), `pytest backend\tests -v` (**29 passed, 0 failed**). |

---

## 2. Projected First Live Run Volume (Baseline From Verified Dry-Run `e88a8ed28a8d49a6`)

Expect the first controlled live collection against `1,036` active Neon postings to yield metrics closely aligned with the live 5-source dry-run (subject to normal real-time ATS job-board churn between dry-run and execution):

| Metric | Remotive | Arbeitnow | Greenhouse | Lever | Ashby | **Total Projected** |
|---|---:|---:|---:|---:|---:|---:|
| Raw / Validated Fetched | `14` | `1,419` | `5,618` | `1,045` | `626` | **`8,722`** |
| **New Jobs Inserted** | `0` | `~290` | `~1,932` | `~478` | `~235` | **`~2,935`** |
| **Existing Jobs Updated** *(metadata/role/skill diff)* | `~10` | `~98` | `~21` | `~6` | `0` | **`~135`** |
| **Existing Jobs Refreshed** *(`last_seen_at` only)* | `~1` | `~88` | `~727` | `~13` | `~5` | **`~834`** |
| Same-Source Duplicates Excluded | `0` | `~9` | `~93` | `~2` | `0` | **`~104`** |
| Cross-Source Duplicates Excluded | `0` | `~5` | `0` | `0` | `0` | **`~5`** |
| Non-Technical Exclusions | `~1` | `~361` | `~2,191` | `~277` | `~309` | **`~3,139`** |
| Unvetted Unknown-Role Exclusions | `~2` | `~568` | `~654` | `~269` | `~77` | **`~1,570`** |
| Expired / Deactivated (`enable_expiry=false`) | `0 / 0` | `0 / 0` | `0 / 0` | `0 / 0` | `0 / 0` | **`0 / 0`** |

*(Active core count post-first-run is projected to grow safely from **`1,036`** to **`~3,971`** with zero deletions and zero deactivations.)*

---

## 3. Exact First-Run Execution Plan (For Operator Approval & Execution)

Nothing in GitHub Actions or Neon has been activated yet. Follow these steps in order only after approving the changes:

1. **Pre-Flight Check in GitHub Repository UI:**
   - Open GitHub **Settings -> Secrets and variables -> Actions** on `Manoharboggala2/live-tech-job-market-intelligence`.
   - Confirm secret `NEON_DATABASE_URL` is configured and points to `ep-super-star-bbv1snip-pooler.c-15.us-east-1.aws.neon.tech/neondb`.
   - Confirm `ENABLE_DAILY_JOB_COLLECTION` is **not** `'true'` yet (or delete/set `'false'` during Step 3).
   - Confirm `ENABLE_DAILY_SNAPSHOT` remains **not** `'true'`.
2. **Commit & Push Approved Changes (Operator Action):**
   - Review `git status` and `git diff`, commit Phase 26 / 26.1 changes, and push to the default branch.
3. **Run Safe Manual Dry-Run in GitHub Actions:**
   - Open **Actions -> Daily Job Collection -> Run workflow**.
   - Leave `dry_run: true`, `confirm_live_execution: ""`, `enable_expiry: false`.
   - Confirm the offline regression gate passes (`2` test modules), the dry-run finishes `success`, and download `daily-collection-report-<run_id>.json` to verify zero secret leakage and expected counts (`~2,935` new inserts, `0` expiries).
4. **Execute First Controlled Manual Live Collection (Expiry Disabled):**
   - Temporarily set repository variable `ENABLE_DAILY_JOB_COLLECTION = 'true'`.
   - Trigger **Actions -> Daily Job Collection -> Run workflow** with:
     - `dry_run: false`
     - `confirm_live_execution: LIVE_COLLECTION_CONFIRMED`
     - `enable_expiry: false`
   - Monitor logs to completion (~6–8 minutes) and download `daily-collection-report-<run_id>.json`.
5. **Post-First-Run Neon & API Verification:**
   - Confirm `job_postings` (`COUNT(*)`, `COUNT(*) FILTER (WHERE is_active)`) increased by the exact reported `new_jobs_inserted` (~`3,971` total active, `0` deactivated).
   - Confirm new row in `etl_runs` (`status = 'success'`) and 5 rows in `etl_source_logs`, and verify `/api/analytics/data-quality` reflects updated `total_core_jobs` while `/api/analytics/overview` returns real `freshness.latest_etl_run_at`.
6. **Leave Six-Hourly Schedule Active (or Pause) & Decide Follow-Ups Separately:**
   - Keep `ENABLE_DAILY_JOB_COLLECTION = 'true'` once Step 5 passes to begin the `0 */6 * * *` cadence (`00:00, 06:00, 12:00, 18:00 UTC`), or set back to `'false'` anytime as an instant kill switch.
   - Address separately with explicit approval: (a) applying [002_add_lifecycle_tracking_columns.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/002_add_lifecycle_tracking_columns.sql) before enabling `enable_expiry`, (b) enabling/coordinating `daily-analytics-snapshot.yml`, and (c) adding `"Last updated: ..."` UI visibility in the React dashboard.

---

**Audit Conclusion:** All implementation, safety gates, concurrency controls, Neon read-only baseline checks, and automated regression suites pass. **Stopped here for operator review — no live jobs modified, no workflows enabled, no Git commits performed.**

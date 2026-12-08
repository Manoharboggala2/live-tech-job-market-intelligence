# Phase 28 — Daily Analytics Snapshot Automation & Production Readiness Report

**Generated:** 2026-12-08  
**Workflow File:** [.github/workflows/daily-analytics-snapshot.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-analytics-snapshot.yml)  
**Snapshot Runner:** [etl/app/analytics_loader/snapshot.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/analytics_loader/snapshot.py)  
**Regression Tests:** [etl/tests/test_daily_snapshots.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_daily_snapshots.py)  
**Current Activation Status:** **INACTIVE** (`ENABLE_DAILY_SNAPSHOT` and `ALLOW_MANUAL_LIVE_SNAPSHOT` not enabled; zero production snapshot writes executed in Phase 28)

---

## 1. Phase A — Audit of Prior Snapshot Automation

Auditing the prior [.github/workflows/daily-analytics-snapshot.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-analytics-snapshot.yml) and [snapshot.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/analytics_loader/snapshot.py) revealed five gaps:

1. **Schedule timing:** Cron was `0 2 * * *` (`02:00 UTC` / `07:30 AM IST`), not aligned to run after the final six-hourly collection at `18:00 UTC` (`23:30 PM IST`).
2. **Manual dry-run blocked when disabled:** Job-level `if: ${{ vars.ENABLE_DAILY_SNAPSHOT == 'true' }}` blocked manual `workflow_dispatch` dry-runs whenever `ENABLE_DAILY_SNAPSHOT` was `false`.
3. **Missing separate manual live approval gate:** No `ALLOW_MANUAL_LIVE_SNAPSHOT` variable or confirmation input existed; manual live dispatch was not separated from scheduled activation.
4. **UTC vs. `Asia/Kolkata` date calculation:** `resolve_snapshot_date()` defaulted to `datetime.now(timezone.utc).date()`. At `19:30 UTC` (`01:00 AM IST`), UTC is still the previous calendar day (`Dec 8`) while India (`Asia/Kolkata`) is already `Dec 9`.
5. **Missing artifact report, advisory lock & `BEGIN READ ONLY` dry-run guard:** No `--report-path` JSON artifact was emitted/uploaded, no PostgreSQL advisory lock protected concurrent live runs, and CLI dry-run did not execute `BEGIN READ ONLY`.

---

## 2. Phase B & C — Schedule, Timezone & Permission Gates

### Schedule & Execution Window
- **Adopted Cron:** `30 19 * * *` (`19:30 UTC` = **`01:00 AM IST`** daily).
- **Window Safety:** Final six-hourly collection runs at `18:00 UTC` (`23:30 IST`), observes ~`6.6 min` runtime with `timeout-minutes: 25` (max `18:25 UTC` / `23:55 IST`). A `19:30 UTC` (`01:00 AM IST`) schedule leaves a **65–90 minute buffer** for GitHub Actions cron jitter.
- **Timezone Date Resolution:** Workflow passes `--timezone Asia/Kolkata`, computing the Indian calendar date via `ZoneInfo("Asia/Kolkata")` inside [snapshot.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/analytics_loader/snapshot.py#L60-L76). Delayed starts or same-day IST retries resolve to the exact same `date_key` and upsert idempotently (`ON CONFLICT (job_id, date_key) DO UPDATE`).

### Separated Permission Gates

| Trigger & Inputs | `ENABLE_DAILY_SNAPSHOT` | `ALLOW_MANUAL_LIVE_SNAPSHOT` | `confirm_live_snapshot` | Outcome |
|---|---|---|---|---|
| `schedule` (`30 19 * * *`) | `false` / unset | `false` or `true` | *(n/a)* | **Blocked** (`if:` skips job) |
| `schedule` (`30 19 * * *`) | `true` | `false` or `true` | *(n/a)* | **Runs live** (`--timezone Asia/Kolkata --live --confirm-live --require-live-if-scheduled`) |
| `workflow_dispatch`, `dry_run: true` *(default)* | `false` | `false` | `""` | **Runs `BEGIN READ ONLY` dry-run** + uploads JSON artifact |
| `workflow_dispatch`, `dry_run: false` | `true` | `false` | `LIVE_SNAPSHOT_CONFIRMED` | **Blocked (`exit 1`)** |
| `workflow_dispatch`, `dry_run: false` | `false` | `true` | wrong / `""` | **Blocked (`exit 1`)** |
| `workflow_dispatch`, `dry_run: false` | `false` | `true` | `LIVE_SNAPSHOT_CONFIRMED` | **Runs single manual live snapshot** (schedule remains **OFF**) |

`ALLOW_MANUAL_LIVE_COLLECTION` (job collection) is **never** referenced by `daily-analytics-snapshot.yml`.

---

## 3. Files Changed

| File | Summary |
|---|---|
| [etl/app/analytics_loader/snapshot.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/analytics_loader/snapshot.py) | Added `--timezone` (`ZoneInfo`), `--require-live-if-scheduled`, `--report-path`, `--step-summary-path`, `build_snapshot_report()` (with `redact_secrets`), `BEGIN READ ONLY` + `ROLLBACK` on dry-run, and PostgreSQL advisory lock `28002026` on live runs. Preserves `DailySnapshotRunner` / `AnalyticsLoader` SQL & transaction atomicity unchanged. |
| [.github/workflows/daily-analytics-snapshot.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-analytics-snapshot.yml) | Updated cron to `'30 19 * * *'` (`19:30 UTC` / `01:00 AM IST`), enabled manual dry-runs while disabled, added `ALLOW_MANUAL_LIVE_SNAPSHOT` + `confirm_live_snapshot` (`LIVE_SNAPSHOT_CONFIRMED`) gates, passed `--timezone Asia/Kolkata` + `--require-live-if-scheduled`, and uploaded `daily-snapshot-report-<run_id>.json` (`retention-days: 30`). |
| [etl/tests/test_daily_snapshots.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_daily_snapshots.py) | Added tests for `Asia/Kolkata` UTC boundary resolution (`19:30 UTC Dec 8` → `2026-12-09 IST`), workflow permission separation matrix, missing secret, `--require-live-if-scheduled`, advisory lock contention (`exit 3`), and redacted failure JSON report (`exit 1`). |

---

## 4. Verification & Phase F Neon Dry-Run Results

| Check | Command | Outcome |
|---|---|---|
| **Python Compile Check** | `python -m compileall etl\app backend\app -q` | **Exit `0`** |
| **Full ETL Suite** | `python -m pytest etl\tests -q` | **246 passed, 0 failed** (`10.55s`, 1 AnyIO warning) |
| **Full Backend Suite** | `python -m pytest backend\tests -v` | **32 passed, 0 failed** (`6.08s`, 2 deprecation warnings) |
| **Neon CLI Dry-Run (`Asia/Kolkata`)** | `python -m app.analytics_loader.snapshot --timezone Asia/Kolkata --report-path ...` | **Exit `0`** (`14.027s`, `BEGIN READ ONLY` + `ROLLBACK`) |

### Observed Dry-Run Artifact (`run_id: 76b26ef843ac42d9`)
- `snapshot_date`: `"2026-12-08"` (`timezone: "Asia/Kolkata"`), `dry_run: true`, `status: "success"`
- `core_jobs_scanned`: **`3,997`**, `eligible_jobs`: **`3,997`**, `invalid_jobs_count`: **`0`**
- `facts_inserted`: **`0`**, `facts_updated`: **`3,997`** *(idempotent reconciliation of existing `2026-12-08` snapshot)*
- `bridges_planned`: **`18,218`**, `errors`: **`[]`**
- Historical snapshots (`2026-11-30`: `20`, `2026-12-07`: `1,036`) untouched; `0` duplicate facts, `0` orphan rows.

---

## 5. Required GitHub Repository Variables & Readiness

| Variable / Secret | Current / Initial Value | Purpose |
|---|---|---|
| Secret `NEON_DATABASE_URL` | Already configured | Neon PostgreSQL DSN (`sslmode=require`) |
| Variable `ENABLE_DAILY_JOB_COLLECTION` | `true` *(unchanged)* | Six-hourly job collection schedule (`0 */6 * * *`) |
| Variable `ALLOW_MANUAL_LIVE_COLLECTION` | `false` *(unchanged)* | Manual live job collection approval |
| Variable `ENABLE_DAILY_SNAPSHOT` | **`false`** *(keep `false` until approved)* | Daily `19:30 UTC` (`01:00 AM IST`) snapshot schedule |
| Variable `ALLOW_MANUAL_LIVE_SNAPSHOT` | **`false`** *(new — set `true` only for manual live test)* | Separate manual live snapshot approval (`LIVE_SNAPSHOT_CONFIRMED`) |

**Readiness Verdict:** **Ready for review & dry-run push.** Stopped here — **awaiting explicit approval** before committing/pushing or enabling `ALLOW_MANUAL_LIVE_SNAPSHOT` / `ENABLE_DAILY_SNAPSHOT`.

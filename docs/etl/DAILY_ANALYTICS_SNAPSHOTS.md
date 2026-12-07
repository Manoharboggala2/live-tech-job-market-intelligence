# Daily Analytics Snapshots (Phase 17.5B)

## Architecture & Snapshot Grain
- **Grain**: `(job_id, date_key)` in `fact_job_postings` (`UNIQUE (job_id, date_key)`), with skill associations in `bridge_job_skill` (`UNIQUE (fact_id, skill_id)`).
- **Timezone**: Snapshot dates are resolved in **UTC** (`datetime.now(timezone.utc).date()`).
- **Historical Preservation**: Each daily run writes only for `snapshot_date = date_key`, preserving all prior `date_key` snapshots untouched.
- **Lifecycle Compatibility**: `fact_job_postings.is_active` mirrors `job_postings.is_active` at the snapshot date, allowing historical trend analysis across active and expired postings without mutating core lifecycle state.
- **Dimension Auto-Ensure**: `DailySnapshotRunner` ensures `dim_date` contains `target_date` (`ON CONFLICT (date_key) DO NOTHING`) before `AnalyticsLoader` runs, inside a single PostgreSQL transaction.

## Idempotency
Re-running `DailySnapshotRunner` for the same `date_key` uses `ON CONFLICT (job_id, date_key) DO UPDATE` on `fact_job_postings` and `ON CONFLICT (fact_id, skill_id) DO UPDATE` on `bridge_job_skill`. Repeated runs for the same day produce zero duplicate fact or bridge rows.

## GitHub Actions Scheduling
Workflow file: [daily-analytics-snapshot.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-analytics-snapshot.yml)

- **Schedule**: `0 2 * * *` (02:00 UTC daily).
- **Manual Trigger**: `workflow_dispatch` with `snapshot_date` (optional `YYYY-MM-DD`) and `dry_run` (defaults to `"true"`).
- **Activation Gate (Safety)**: Job is gated by `vars.ENABLE_DAILY_SNAPSHOT == 'true'`, so it remains inactive until explicitly enabled.
- **Required Secret**: `NEON_DATABASE_URL` (PostgreSQL connection string for Neon).
- **Failure Behavior**: Single transaction rolls back on error; workflow exits non-zero and logs structured JSON ETL status.
- **Monitoring**: GitHub Actions run history, `timeout-minutes: 15`, and `DailySnapshotRunner` structured log summary (`ins`, `upd`, `bridges`).

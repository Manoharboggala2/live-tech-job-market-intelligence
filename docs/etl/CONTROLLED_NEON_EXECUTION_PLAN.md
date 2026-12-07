# Controlled Neon Execution Plan (Phase 18.5 — Readiness Only)

> **Status**: Prepared & verified offline. **NOT executed.** Every write phase below requires explicit user approval prior to execution.

## 1. Preconditions & Environment Verification
- Confirm `APP_ENV=development` (or approved target environment) before running any command.
- Confirm `.env` contains a valid Neon PostgreSQL DSN (`sslmode=require`) and **never** print or log the connection string.
- Confirm local test suites pass (`etl/tests` and `backend/tests`).

## 2. Read-Only Preflight (Step 1 — No Approval Required for Read-Only Check, Approve Before Executing)
Run the strictly read-only preflight module (`etl/app/pipeline/preflight.py`) inside a `BEGIN READ ONLY` transaction to verify:
- **Database identity**: `current_database() = 'neondb'`, `current_schema() = 'public'`.
- **PostgreSQL version & connection health**: `version()` and `connect_timeout=15`.
- **Required tables (15)**:
  - Staging: `etl_runs`, `stg_job_postings`, `etl_source_logs`
  - Core: `companies`, `locations`, `skills`, `job_postings`, `job_skills`
  - Analytics: `dim_date`, `dim_country`, `dim_skill`, `dim_role`, `dim_employment_type`, `fact_job_postings`, `bridge_job_skill`
- **Column & trigger checks**: `job_postings.job_url` presence (`supports_job_url_column()`) and `trg_sync_dim_skill` trigger on `skills`.
- **Baseline counts**: Expected baseline `job_postings = 20`, `job_skills = 144`, `skills = 84`, `fact_job_postings = 20` (snapshot `2026-11-30`).

## 3. Required Constraints & Risks
- **Uniqueness constraints**:
  - `companies(normalized_name)`
  - `skills(name)`
  - `job_postings(source_name, source_job_id)` (`uq_job_source`)
  - `job_skills(job_id, skill_id)` (`uq_job_skill`)
  - `dim_role(role_name)`, `dim_employment_type(emp_type_name)`, `dim_country(country_code)`, `dim_date(date_key)`
  - `fact_job_postings(job_id, date_key)` (`uq_fact_job_date`)
  - `bridge_job_skill(fact_id, skill_id)` (`uq_bridge_fact_skill`)
- **Foreign keys**: `job_postings -> companies, locations`; `job_skills -> job_postings, skills`; `dim_skill -> skills`; `fact_job_postings -> job_postings, dim_date, dim_country, dim_role, dim_employment_type`; `bridge_job_skill -> fact_job_postings, dim_skill`.
- **Neon connection/timeout risks**: Serverless cold starts (~1–3s) and statement timeouts on large batches; mitigated via `connect_timeout=15` and `batch_size=250` chunking.
- **Lock/concurrency risks**: Mitigated by GitHub Actions `concurrency: group: daily-analytics-snapshot` and single-writer execution windows.
- **Lifecycle & duplicate risks**: Initial limited ingestion (`max_records_per_source` / subset of Greenhouse & Lever allowlists) **must** keep `enable_expiry=False` (`IntegratedPipelineRunner` enforces this automatically when `max_records_per_source` or `core_limit` is set).

## 4. Staged Execution Order (Each Write Step Requires Explicit Approval)
1. **Stage A — Read-Only Preflight**: Verify DB identity, schema, constraints, and baseline counts.
2. **Stage B — Limited Source Ingestion + Staging Dry-Run**: Fetch capped sample (e.g., `max_records_per_source=50`, 5 Greenhouse boards + 5 Lever companies) with `dry_run=True` for Core/Analytics.
3. **Stage C — Approved Staging Write** *(Approval Gate 1)*: Persist validated `stg_job_postings` rows and `etl_runs` / `etl_source_logs` inside `PsycopgStagingWriter` transactions.
4. **Stage D — Approved Core Write** *(Approval Gate 2)*: Run `CoreLoader(..., dry_run=False, batch_size=250)` inside a single `conn.transaction()` with `enable_expiry=False` (protected for capped initial load).
5. **Stage E — Approved Lifecycle Verification** *(Approval Gate 3)*: Only after a full, uncapped, `COMPLETE` source run may `enable_expiry=True` be approved.
6. **Stage F — Approved Analytics Snapshot Write** *(Approval Gate 4)*: Run `DailySnapshotRunner` for target UTC `snapshot_date` inside a single `conn.transaction()`, preserving historical `2026-11-30` facts.

## 5. Rollback, Stop Conditions & Post-Run Verification
- **Rollback**: Every write stage runs inside an explicit PostgreSQL `with conn.transaction():` block; any exception rolls back all inserts/updates atomically.
- **Stop Conditions**:
  - Wrong `current_database()` or `current_schema()`.
  - Any missing required table or unexpected baseline drift.
  - Any `CoreLoadReport.mapping_errors` or `AnalyticsLoadReport.errors`.
  - Unexpected lifecycle expiry during capped/partial runs.
- **Post-Run Verification**:
  - Re-run read-only preflight to verify exact before/after row deltas.
  - Confirm `SELECT COUNT(*) FROM fact_job_postings WHERE date_key = <target_date>` matches eligible core jobs and zero orphan bridges exist.

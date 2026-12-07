# Controlled Phase 19 Database Execution Plan

> **Status**: Prepared & pending explicit stage-by-stage user approval. **No write operations have been executed.**
> Supersedes/specializes the generic template in [CONTROLLED_NEON_EXECUTION_PLAN.md](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/docs/etl/CONTROLLED_NEON_EXECUTION_PLAN.md) using verified Phase 19.1–19.3 findings.

---

## A. Preconditions
- **Target Database**: `neondb.public` (`APP_ENV=development`, `sslmode=require`, `connect_timeout=15`).
- **Schema Readiness**: All 16 staging/core/analytics tables, constraints, indexes, and `job_postings.job_url` verified present in Phase 19.1.
- **Test Status**: Local ETL (`84/84`), Backend (`18/18`), and Frontend (`tsc -b && vite build`) suites passing.
- **Approval Requirement**: Every write stage (C, D, E, F) requires explicit user approval before execution.

## B. Verified Baseline (`neondb.public`)
- `stg_job_postings`: `20` (`validated=20`, `arbeitnow=10`, `remotive=10`)
- `job_postings`: `20` (`active=20`, `inactive=0`, `with_salary=0`, `with_job_url=20`)
- `companies`: `10` | `locations`: `7` | `skills`: `84` | `job_skills`: `144`
- `fact_job_postings`: `20` (`2026-11-30`) | `bridge_job_skill`: `144`

## C. Proposed Conservative First Write Run Limits & Quality Controls
Maintain the exact Phase 19.2/19.5.7 caps (`<= 100` raw jobs total) and Phase 19.5 quality controls:
- `remotive`: max `10` retained records (`1` request; excess sliced deterministically)
- `arbeitnow`: max `10` retained records (`1` page)
- `greenhouse`: max `3` boards (`groww`, `databricks`, `toast`), max `10` retained records/board (`<= 30`)
- `lever`: max `3` companies (`meesho`, `cred`, `zeta`), max `10` retained records/company (`<= 30`)
- **Role normalization & filtering (Stage D)**: `normalize_roles=True` is recommended to prevent raw ATS department proliferation in `dim_role`; explicitly confirm whether `include_non_technical=False` (excluding non-tech ATS roles, keeping `Unknown`) or `include_non_technical=True` is desired at Stage D approval.

## D. Separated Execution Stages

1. **Stage A — Read-Only Preflight** *(No writes)*: Re-run `etl/app/pipeline/preflight.py` (`BEGIN READ ONLY`) immediately before live stages to confirm unchanged baseline (`20` core jobs, `20` facts).
2. **Stage B — Bounded Source Retrieval** *(No DB writes)*: Fetch bounded API responses locally into memory and verify validation (`0` mapping errors, `<= 100` records).
3. **Stage C — Staging Writes** *(Approval Gate 1)*: Write validated rows + `etl_runs` + `etl_source_logs` via `PsycopgStagingWriter` inside `conn.transaction()`.
4. **Stage D — Core Writes** *(Approval Gate 2)*: Run `CoreLoader(..., dry_run=False, batch_size=250)` inside `conn.transaction()` with **`enable_expiry=False`** (mandatory because all 4 initial sources are capped).
5. **Stage E — Lifecycle Verification** *(Approval Gate 3)*: Separate future approval required; **only** allowed after an uncapped, full-allowlist `RunCompleteness.COMPLETE` source run.
6. **Stage F — Analytics Snapshot Write** *(Approval Gate 4)*: Run `DailySnapshotRunner` for target UTC `snapshot_date` inside `conn.transaction()`, preserving historical `2026-11-30` snapshot rows.

## E. Expected Changes (Estimated from Phase 19.2–19.3)
- `stg_job_postings`: approx `+70` new validated staging rows (plus `9` already-present keys skipped by `PsycopgStagingWriter`).
- `job_postings`: approx `+70` inserts (`9` existing active jobs refreshed for `last_seen_at`; `0` expired; `0` reactivated).
- `companies`: approx `+14`; `locations`: approx `+24`; `skills`: approx `+7`; `job_skills`: approx `+70`.
- `fact_job_postings`: approx `90` rows for the new target snapshot date (preserving `20` rows on `2026-11-30`).

## F. Post-Write Integrity Verification Queries (Read-Only)
- Source identity uniqueness: `SELECT source_name, source_job_id, COUNT(*) FROM job_postings GROUP BY 1, 2 HAVING COUNT(*) > 1;` (expect 0 rows)
- Duplicate hashes review: `SELECT dedup_hash, COUNT(*) FROM job_postings WHERE dedup_hash IS NOT NULL GROUP BY 1 HAVING COUNT(*) > 1;`
- Orphan checks:
  - `job_postings` missing valid `company_id` or `location_id`
  - `job_skills` referencing missing `job_id` or `skill_id`
  - `bridge_job_skill` referencing missing `fact_id` or `skill_id`
- Analytics grain & snapshot preservation:
  - `SELECT date_key, COUNT(*) FROM fact_job_postings GROUP BY date_key ORDER BY date_key;` (confirm `2026-11-30` still has `20` rows)
- Lifecycle check: Confirm `COUNT(*) FILTER (WHERE NOT is_active) = 0` after Stage D (`enable_expiry=False`).

## G. Rollback, Failure Handling & Stop Conditions
- **Transaction Boundaries**: Each write stage executes inside `with conn.transaction():`; any exception triggers automatic PostgreSQL `ROLLBACK` before exiting.
- **Stop Conditions (Halt Immediately)**:
  - `current_database() != 'neondb'` or `current_schema() != 'public'` or `APP_ENV != 'development'`.
  - Any missing table/constraint or baseline mismatch (`job_postings != 20` before Stage C).
  - Unexpected lifecycle expiry when `enable_expiry=False` or completeness != `complete`.
  - Mapping errors `> 0`, validation rejection spike (`> 20%`), or connection instability.

## H. Approval Gates
No write stage (C, D, E, or F) or GitHub Actions schedule activation (`ENABLE_DAILY_SNAPSHOT=true`) may proceed without explicit user sign-off for that specific stage.

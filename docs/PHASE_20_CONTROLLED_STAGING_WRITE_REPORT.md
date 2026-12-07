# Phase 20 — Controlled Staging Write Report

## 1. Executive Summary
Phase **20 (Controlled Staging Write)** executed against the development Neon database (`neondb.public`) under strict `<= 100` source limits, writing **only** to the staging tables (`etl_runs`, `stg_job_postings`, `etl_source_logs`) inside an atomic transaction while leaving all core and analytics tables completely unchanged.

**Verdict**: **ACCEPTED**

---

## 2. Database Identity & Pre-Write Baseline (Phase 20.1)
- **Target**: `neondb.public` (`current_user = neondb_owner`, `PostgreSQL 18.7`, `APP_ENV=development`)
- **Read-Only Preflight Enforcement**: `BEGIN READ ONLY`, `SHOW transaction_read_only = on`, terminated with `ROLLBACK`.
- **Pre-Write Table Counts**:
  - Staging: `etl_runs=2`, `stg_job_postings=20` (`validated=20`: `arbeitnow=10`, `remotive=10`), `etl_source_logs=3`, `etl_rejected_records=0`.
  - Core: `companies=10`, `locations=7`, `skills=84`, `job_postings=20` (`active=20`, `inactive=0`, `with_job_url=20`, `with_salary=0`), `job_skills=144`.
  - Analytics: `fact_job_postings=20` (`2026-11-30`), `bridge_job_skill=144`, `dim_date=4018`, `dim_country=14`, `dim_skill=84`, `dim_role=7`, `dim_employment_type=6`.

---

## 3. Source Retrieval & Reconciliation (Phases 20.2–20.3)

| Source | Status | Completeness | Raw Returned | Retained (Capped) | Validated | Rejected |
|---|---|---|---:|---:|---:|---:|
| `remotive` | `success` | `capped` | 16 | 10 | 10 | 0 |
| `arbeitnow` | `success` | `capped` | 300 | 10 | 10 | 0 |
| `greenhouse` (`groww`, `databricks`, `toast`) | `success` | `capped` | 1176 | 29 | 29 | 0 |
| `lever` (`meesho`, `cred`, `zeta`) | `success` | `capped` | 30 | 30 | 30 | 0 |
| **Total** | **`success`** | **All `capped`** | **1522** | **79** | **79** | **0** |

- **Pre-Write Reconciliation (`include_non_technical=False`, `normalize_roles=True`, `enable_expiry=False`)**:
  - Technical roles: `20` | Non-technical roles excluded: `37` | Unknown roles preserved: `13`
  - Existing same-source matches: `9` (Remotive IDs already in `job_postings`) | New jobs planned: `33` (`remotive=1`, `arbeitnow=8`, `greenhouse=8`, `lever=16`)
  - Cross-source / within-batch duplicate candidate: `1` (`greenhouse:toast:8038744`)
  - Skill metrics (across 33 planned tech/unknown jobs): `1` explicit-tag job (`11` skills), `12` description-fallback jobs (`41` skills), `20` zero-skill jobs, `+7` new canonical skills (`52` `job_skills` planned)
  - Location metrics: `33/33` URLs preserved, `7` `XX` country mappings (`6` manual review notes), `4` remote, `1` salary parsed
  - Mapping errors: `0`

---

## 4. Staging Write Execution & Integrity Verification (Phases 20.5–20.6)
- **Transaction**: Single outer `with conn.transaction():` wrapping `PsycopgStagingWriter.write_batch()` and `PsycopgStagingWriter.record_run()`.
- **Staging Write Results**:
  - `etl_runs`: `2 -> 3` (`run_id=3`, `pipeline_name='phase20_controlled_staging'`, `status='success'`, `records_extracted=79`, `records_validated=79`, `records_inserted=70`, `records_rejected=0`).
  - `stg_job_postings`: `20 -> 90` (`+70` inserted; `9` already-existing Remotive keys skipped cleanly by `WHERE NOT EXISTS`; `stg_id` range `1..90`).
    - Staging distribution by source: `arbeitnow=20`, `greenhouse=29`, `lever=30`, `remotive=11` (all `status='validated'`).
  - `etl_source_logs`: `3 -> 7` (`+4` source logs for `remotive`, `arbeitnow`, `greenhouse`, `lever`).
  - `etl_rejected_records`: `0 -> 0`.
- **Rollback Status**: Not triggered (write transaction committed cleanly).

---

## 5. Isolation, Safety & Risks
- **Core Isolation**: Verified `companies=10`, `locations=7`, `skills=84`, `job_postings=20`, `job_skills=144` — **0 changes**.
- **Analytics Isolation**: Verified `fact_job_postings=20`, `bridge_job_skill=144`, `dim_*` counts, and snapshot history (`2026-11-30`) — **0 changes**.
- **Lifecycle Safety**: `0` jobs expired, `0` deactivated, `0` reactivated.
- **API Safety**: Bounded GET-only requests (`79 <= 100` cap, zero 429s).
- **Git Safety**: Zero commits, zero pushes, working tree preserved.
- **Remaining Risks**: All 4 source runs were `CAPPED` (must keep `enable_expiry=False` in Phase 21); batch core writes await Phase 21 approval.

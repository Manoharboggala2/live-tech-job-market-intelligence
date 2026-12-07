# Phase 19 — Read-Only Neon Preflight, Capped Dry-Run & Reconciliation

## 1. Phase Overview
Phase 19.0 verified the live development Neon PostgreSQL database (`neondb.public`) and executed a bounded 4-source pipeline dry-run (`79` capped raw records) strictly without database writes, migrations, lifecycle expiry, or workflow activation.

## 2. Phase 19.1 — Read-Only Neon Preflight Findings

### Database Identity & Read-Only Enforcement
- **Target Database / Schema**: `neondb.public` (current user: `neondb_owner`)
- **PostgreSQL Version**: `PostgreSQL 18.7` (`aarch64-unknown-linux-gnu`)
- **Read-Only Transaction Proof**: Executed inside `BEGIN READ ONLY`, verified via `SHOW transaction_read_only = on`, terminated with `ROLLBACK`.

### Schema, Constraints & Indexes
- **Required Tables (16/16 present)**: `etl_runs`, `stg_job_postings`, `etl_source_logs`, `etl_rejected_records`, `companies`, `locations`, `skills`, `job_postings`, `job_skills`, `dim_date`, `dim_country`, `dim_skill`, `dim_role`, `dim_employment_type`, `fact_job_postings`, `bridge_job_skill`.
- **Optional Migration Column**: `job_postings.job_url` is **present** (`has_job_url_column = true`).
- **Constraints & Indexes**: All PK, FK, UNIQUE (`uq_job_source`, `uq_companies_norm_name`, `uq_skills_name`, `uq_job_skill`, `uq_fact_job_date`, `uq_bridge_fact_skill`), and CHECK constraints verified present (`job_postings`: 21 constraints, 8 indexes; `fact_job_postings`: 20 constraints, 6 indexes).

### Baseline Data (`neondb.public` as of 2026-12-01)
- **Staging**: `etl_runs=2`, `stg_job_postings=20` (`validated=20`, `arbeitnow=10`, `remotive=10`), `etl_source_logs=3`, `etl_rejected_records=0`.
- **Core Jobs**: `20` total (`20` active, `0` inactive; `10` arbeitnow, `10` remotive), `20` with `job_url`, `0` missing location, `0` missing description, `0` with salary, `7` missing skills, `0` duplicate `dedup_hash` values.
  - By country: `DE=11`, `CA=5`, `US=2`, `XX=2`.
  - By employment type: `Unknown=10`, `Full-time=7`, `Contract=2`, `Part-time=1`.
- **Entities**: `companies=10` (`10` referenced), `locations=7` (`7` referenced), `skills=84` (`77` referenced), `job_skills=144`.
- **Analytics**: `dim_date=4018`, `dim_country=14`, `dim_skill=84`, `dim_role=7`, `dim_employment_type=6`, `fact_job_postings=20` (snapshot `2026-11-30`), `bridge_job_skill=144`, `orphan_bridges=0`.
- **Lifecycle**: All `20` jobs active (`first_seen_at` & `last_seen_at` at `2026-11-30T07:19:49.760930+00:00`).

## 3. Phase 19.2 — Bounded Live Source Dry-Run Results

| Source | Status | Completeness | Raw API Returned | Capped Kept | Validated | Rejected | URLs | Salary | Desc | Loc Mapped | Tech Skills | Unknown EmpType |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `remotive` | `success` | `capped` | 16 | 10 | 10 | 0 | 10 | 7 | 10 | 10 | 1 | 0 |
| `arbeitnow` | `success` | `capped` | 300 | 10 | 10 | 0 | 10 | 0 | 10 | 5 | 2 | 10 |
| `greenhouse` (`groww`, `databricks`, `toast`) | `success` | `capped` | 1176 | 29 | 29 | 0 | 29 | 0 | 29 | 26 | 11 | 29 |
| `lever` (`meesho`, `cred`, `zeta`) | `success` | `capped` | 30 | 30 | 30 | 0 | 30 | 0 | 30 | 30 | 3 | 12 |
| **Total** | **`success`** | **All `capped`** | **1522** | **79** | **79** | **0** | **79** | **7** | **79** | **71** | **17** | **51** |

- **Expiry Eligibility**: Explicitly disabled (`enable_expiry=False`) and additionally blocked by `RunCompleteness.CAPPED`.

## 4. Phase 19.3 — Reconciliation, Lifecycle, Core & Analytics Impact

- **Reconciliation against Neon (`79` eligible candidates)**:
  - **New jobs planned**: `70`
  - **Existing same-source jobs skipped (re-observation)**: `9` (`9` eligible for `last_seen_at` refresh)
  - **Existing inactive reactivations**: `0`
  - **Cross-source / within-batch duplicate hash candidates**: `1` (`greenhouse` `toast:8038744`)
  - **Mapping errors**: `0`
- **Core Impact Simulation**:
  - Companies: `+14` new, `56` reused.
  - Locations: `+24` new, `46` reused (`18` manual review notes for `XX` locations).
  - Skills: `+7` new canonical skills (`Backend`, `CI/CD`, `Machine Learning`, `Pandas`, `Scikit-learn`, `GraphQL`, `Linux`), `63` reused, `70` planned `job_skills` associations.
- **Analytics Impact Simulation** (hypothetical for UTC date `2026-12-01` if loaded):
  - Projected facts per snapshot: `20` existing + `70` new = `90` facts (`+70` bridges).
  - New `dim_role` values: `30` (including non-engineering ATS departments such as `"Finance"`, `"Legal"`, `"Enterprise Sales"`).
  - New `dim_employment_type`: `0`; New `dim_country`: `0`.

## 5. Data Quality Findings & Risks (Sample-Based, N=79)
1. **Salary Parsing Works on Remotive**: `7/10` (`70%`) Remotive jobs yielded parsed salaries (vs `0/20` in current Neon baseline); Arbeitnow/Greenhouse/Lever provided `0` top-level/structured salaries (`0/69`).
2. **Skill Fallback Edge Case**: On Remotive/Arbeitnow jobs whose raw `tags` contained only generic/non-tech tags (e.g., `"Engineering"`, `"Management"`), `CoreLoader` skipped description extraction because `raw_skills` was non-empty even though `technical_skills` was empty.
3. **ATS Non-Tech Department Noise**: `groww`, `toast`, `meesho`, `cred`, and `zeta` include non-tech business postings (Sales, Legal, Finance, Wealth), producing 30 raw `dim_role` entries and zero-skill rows.
4. **Location `XX` Notes**: `18` sample jobs had unrecognized location strings resolved to `XX` (many Indian/regional formats).

## 6. Test Results & Execution Plan Reference
- Dry-run safety proved via `InMemoryStagingWriter` isolation and `ReadOnlyReconcilingCoreRepository` write-blocking (`test_dry_run_blocks_external_staging_writer_and_core_writes`).
- See [CONTROLLED_PHASE_19_EXECUTION_PLAN.md](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/docs/CONTROLLED_PHASE_19_EXECUTION_PLAN.md) for the staged approval-gated write plan.

## 7. Final Verdict
**ACCEPTED WITH CAUTION** — Neon read-only preflight, schema integrity, and bounded 4-source dry-run reconciliation succeeded with zero writes. Prior to live Core writes, consider enabling description skill fallback when explicit tags yield 0 technical skills and filtering/mapping ATS department roles conservatively.

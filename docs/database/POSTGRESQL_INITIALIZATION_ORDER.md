# PostgreSQL Initialization Order (Neon)

This document defines the exact execution order, dependencies, and read-only validation steps for initializing the Neon PostgreSQL schema in a future approved phase.

> **Important:** Do not execute these scripts until schema initialization is explicitly approved. All scripts are non-destructive and safe to re-run.

---

## 1. Execution Order

Execute the scripts in `sql/postgresql/` in the following strict order:

| Step | Script | Creates / Populates | Depends On |
|------|--------|---------------------|------------|
| 1 | `sql/postgresql/01_staging/create_staging.sql` | `etl_runs`, `stg_job_postings`, `etl_source_logs`, `etl_rejected_records` | None |
| 2 | `sql/postgresql/02_core/create_core.sql` | `companies`, `locations`, `skills`, `job_postings`, `job_skills` | None |
| 3 | `sql/postgresql/03_analytics/create_analytics.sql` | `dim_date`, `dim_country`, `dim_skill`, `dim_role`, `dim_employment_type`, `fact_job_postings`, `bridge_job_skill` | Step 2 (`skills`, `job_postings`) |
| 4 | `sql/postgresql/04_constraints/create_constraints.sql` | Cross-column `CHECK` constraints on `job_postings`, `fact_job_postings`, `etl_runs` | Steps 1, 2, 3 |
| 5 | `sql/postgresql/05_indexes/create_indexes.sql` | 15 non-redundant operational & analytical indexes | Steps 1, 2, 3 |
| 6a | `sql/postgresql/06_seed/seed_date_dimension.sql` | `dim_date` (2020-01-01 to 2030-12-31) | Step 3 |
| 6b | `sql/postgresql/06_seed/seed_employment_types.sql` | `dim_employment_type` (5 canonical types) | Step 3 |
| 6c | `sql/postgresql/06_seed/seed_countries.sql` | `dim_country` (14 baseline ISO-3166-1 alpha-2 rows) | Step 3 |
| 6d | `sql/postgresql/06_seed/seed_skills.sql` | `skills` & `dim_skill` (22 baseline canonical skills) | Steps 2, 3 |
| 7 | `sql/postgresql/07_views/create_analytics_views.sql` | `v_active_jobs`, `v_skill_demand`, `v_location_demand`, `v_salary_summary`, `v_remote_distribution` | Steps 2, 3 |
| 8 | `sql/postgresql/08_validation/validate_schema.sql` | Read-only verification (`SELECT` queries only) | Steps 1–7 |

---

## 2. Dependency Notes

- **Core before Analytics:** `dim_skill.skill_id` references `skills(skill_id)` and `fact_job_postings.job_id` references `job_postings(job_id)`, so `02_core` must run before `03_analytics`.
- **Seed before ETL Fact Loads:** `fact_job_postings` has `NOT NULL` foreign keys to `dim_date`, `dim_country`, `dim_role`, and `dim_employment_type`. Seed scripts (`06_seed/`) must run before any ETL analytics load.
- **Skills before `dim_skill`:** `seed_skills.sql` inserts into `skills` first and then copies `skill_id`, `name`, and `category` into `dim_skill`, keeping surrogate IDs synchronized.

---

## 3. Validation Process

After running Steps 1–7, execute `sql/postgresql/08_validation/validate_schema.sql` (read-only) and verify:

1. All **16** expected base tables report `exists_in_public = true`.
2. Primary keys, foreign keys, unique constraints, and check constraints are present in `information_schema.table_constraints`.
3. All **15** custom indexes (plus primary-key/unique indexes) appear in `pg_indexes`.
4. All **5** analytics views report `exists_in_public = true`.
5. Trigger `trg_sync_dim_skill` on `skills` (`sync_dim_skill_from_skills`) appears in `pg_trigger`.
6. Seed row counts match expected baselines (`dim_date`: 4,018 rows; `dim_country`: 14 rows; `dim_employment_type`: 5 rows; `skills` & `dim_skill`: 22 rows each).

---

## 4. Safety & Idempotency Notes

- Never run the legacy Oracle scripts (`sql/01_staging/` – `sql/05_indexes/`) against Neon PostgreSQL.
- `CREATE OR REPLACE VIEW` is idempotent when view column names, order, and types are unchanged; if a future change alters view columns, a controlled migration must drop/recreate dependent views explicitly.
- Never embed `DATABASE_URL` or credentials in SQL files or commit `.env` files.
- Always run initialization in a controlled, reviewed step rather than ad-hoc manual edits.

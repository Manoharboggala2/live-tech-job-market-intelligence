# Phase 21 — Controlled Core Write Execution Plan (Approval Gate)

> **Status**: Prepared & Dry-Run Verified. **DO NOT EXECUTE** without explicit user approval specifically authorizing the Phase 21 core database write.

---

## 1. Verified Baselines (`neondb.public`, `PostgreSQL 18.7`, `APP_ENV=development`)
- **Staging Baseline (Post-Phase 20)**:
  - `etl_runs=3` (latest `run_id=3`, `phase20_controlled_staging`, `success`)
  - `stg_job_postings=90` (`validated=90`: `arbeitnow=20`, `greenhouse=29`, `lever=30`, `remotive=11`; `stg_id` `1..90`)
  - `etl_source_logs=7`, `etl_rejected_records=0`
- **Core Baseline (Unchanged)**:
  - `companies=10`, `locations=7`, `skills=84`, `job_postings=20` (`active=20`, `inactive=0`, `with_job_url=20`), `job_skills=144`
- **Analytics Baseline (Unchanged)**:
  - `fact_job_postings=20` (`2026-11-30`), `bridge_job_skill=144`, `dim_date=4018`, `dim_country=14`, `dim_skill=84`, `dim_role=7`, `dim_employment_type=6`

---

## 2. Core Write Configuration & Authorized Scope
- **Authorized Tables**: `companies`, `locations`, `skills`, `job_postings`, `job_skills` (plus automatic PostgreSQL trigger `trg_sync_dim_skill` syncing new rows from `skills` → `dim_skill`).
- **Prohibited in Phase 21**: Staging modifications, `fact_job_postings` / `bridge_job_skill` / snapshot writes, `dim_role` / `dim_country` / `dim_employment_type` writes, lifecycle expiry (`enable_expiry=False`), reactivation/deactivation, migrations.
- **Loader Settings**:
  - `dry_run = False` (only after explicit approval)
  - `normalize_roles = True`
  - `include_non_technical = False` (excludes `Non-Technical`, preserves `Unknown` roles)
  - `enable_expiry = False`
  - `batch_size = 250`
  - Exact staging batch: `stg_job_postings` (`90` rows, `stg_id` `1..90`), zero live API calls.

---

## 3. CoreLoader & `PsycopgCoreRepository` SQL Audit (Phase 21.2)
Audited [loader.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/loader.py) and [repository.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/repository.py):
- `insert_company`: `INSERT INTO companies (name, normalized_name, website_url) ... ON CONFLICT (normalized_name) DO UPDATE SET name = companies.name RETURNING company_id`.
- `insert_location`: `INSERT INTO locations (...) VALUES (...) RETURNING location_id` (cached by `(country_code, country_name, city, region, classification)`).
- `insert_skill`: `INSERT INTO skills (name, category) VALUES (%s, %s) ON CONFLICT (name) DO UPDATE SET name = skills.name RETURNING skill_id` (triggers `trg_sync_dim_skill`).
- `insert_job_postings_batch`: Multi-row `INSERT INTO job_postings (..., job_url) VALUES ... ON CONFLICT (source_name, source_job_id) DO NOTHING RETURNING source_name, source_job_id, job_id`, with fallback `SELECT` for any conflicting rows.
- `insert_job_skills_bulk`: Multi-row `INSERT INTO job_skills (job_id, skill_id, confidence) VALUES ... ON CONFLICT (job_id, skill_id) DO NOTHING` (chunked by `1000`).
- **Transaction Boundary**: Single `with conn.transaction():` wraps all core inserts; any exception rolls back all core mutations atomically.

---

## 4. Exact Phase 21.3 Core Dry-Run Reconciliation (`stg_job_postings`, `90` rows)
Executed inside `BEGIN READ ONLY` (`SHOW transaction_read_only = on`, `ROLLBACK`):
- **Staging scanned**: `90` (`90` eligible `validated`)
- **Existing same-source jobs skipped**: `20` (`10` Remotive + `10` Arbeitnow from baseline; `0` refreshed, `0` reactivated, `0` expired)
- **Non-technical excluded (`include_non_technical=False`)**: `37`
- **New Core Jobs Planned**: **`33`** (`20` technical + `13` `Unknown` roles preserved):
  - `remotive`: `+1` | `arbeitnow`: `+8` | `greenhouse`: `+8` | `lever`: `+16`
- **Companies**: `+14` inserted (`fluence-international`, `drivar`, `farmconnect`, `evoila-frankfurt`, `fks-it-co-kg`, `br-ggen-engineering`, `stigrock-hiring`, `tipico`, `groww`, `databricks`, `toast`, `meesho`, `cred`, `zeta`), `19` reused → expected `10 -> 24`
- **Locations**: `+14` inserted, `19` reused (`7` `XX` mappings, `6` manual review notes) → expected `7 -> 21`
- **Skills**: `+7` inserted (`Datadog`, `CI/CD`, `Machine Learning`, `Pandas`, `Scikit-learn`, `GraphQL`, `Linux`), `45` reused → expected `84 -> 91`
- **`job_skills` bridges**: `+52` new associations (`11` explicit, `41` description fallback; `12` jobs via description fallback, `1` via explicit tags, `20` zero-skill jobs) → expected `144 -> 196`
- **`job_postings` total after load**: expected `20 -> 53` (all `active`, `33/33` new URLs preserved, `1` parsed salary, `4` remote)
- **Cross-source / within-batch duplicate candidate flagged**: `1` (`greenhouse:toast:8038744`)
- **Mapping errors**: `0`

---

## 5. Stop Conditions & Post-Write Integrity SQL
**Stop Immediately If**: `current_database() != 'neondb'`, `current_schema() != 'public'`, `APP_ENV != 'development'`, `stg_job_postings != 90`, `job_postings != 20`, `mapping_errors > 0`, or unexpected expiry occurs.

**Post-Write Verification SQL (Read-Only)**:
```sql
SELECT COUNT(*) AS core_jobs, COUNT(*) FILTER (WHERE is_active) AS active_jobs FROM job_postings;
SELECT source_name, COUNT(*) FROM job_postings GROUP BY source_name ORDER BY source_name;
SELECT source_name, source_job_id, COUNT(*) FROM job_postings GROUP BY 1, 2 HAVING COUNT(*) > 1;
SELECT COUNT(*) FROM job_skills;
SELECT COUNT(*) FROM job_postings jp LEFT JOIN companies c ON c.company_id = jp.company_id WHERE c.company_id IS NULL;
SELECT COUNT(*) FROM job_skills js LEFT JOIN job_postings jp ON jp.job_id = js.job_id WHERE jp.job_id IS NULL;
SELECT COUNT(*) FROM fact_job_postings; -- Must remain 20 (unchanged)
SELECT COUNT(*) FROM bridge_job_skill;  -- Must remain 144 (unchanged)
```

---

## 6. Approval Gate
**Phase 21 execution is paused at this gate.** Explicit user approval is required to run `CoreLoader` in controlled write mode against `neondb.public` for these `33` planned core job insertions (`+14` companies, `+14` locations, `+7` skills, `+52` `job_skills`).

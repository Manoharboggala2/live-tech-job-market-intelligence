# Phase 22 — Production Baseline Audit (`neondb.public`)

**Audit Date:** `2026-12-07`  
**Mode:** Strictly read-only inspection against committed Neon PostgreSQL (`transaction_read_only = on`) and live FastAPI analytics endpoints (`HTTP 200`).  
**Safety Compliance:** Zero database writes, zero job deactivations or deletions, zero ETL workflow activations, and zero Git commits or pushes performed.

---

## 1. Executive Summary & Verified Production Counts

Phase 21 live ingestion and the `2026-12-07` analytics snapshot are committed and serving cleanly in production:

| Domain | Metric | Verified Count | Verification Evidence |
|---|---|---:|---|
| Staging | `stg_job_postings` total (`validated`) | **90** (`90`) | `remotive: 11`, `arbeitnow: 20`, `greenhouse: 29`, `lever: 30` |
| Core Jobs | `job_postings` total / `is_active = TRUE` | **36** / **36** | `arbeitnow: 14`, `remotive: 11`, `lever: 7`, `greenhouse: 4` (`0` inactive) |
| Baseline Preservation | Original pilot postings (`job_id` 11–30) | **20** / **20** active | All `20` untouched (`last_seen_at = 2026-11-30T07:19:49.760930+00:00`) |
| Dimensions | `companies` / `locations` | **19** / **18** | Zero missing `company_id`; `3` jobs map country to `XX` |
| Skills Taxonomy | Core `skills` / Analytics `dim_skill` | **96** / **96** | Trigger `trg_sync_dim_skill` active (`1:1` parity) |
| Job–Skill Links | Core `job_skills` / Active `bridge_job_skill` (`2026-12-07`) | **213** / **213** | `0` orphaned rows; `92` distinct skills linked to active jobs |
| Analytics Snapshots | `fact_job_postings` total | **56** | `2026-11-30`: `20` rows; `2026-12-07`: `36` rows (`0` `(job_id, date_key)` duplicates) |
| Star Dimensions | `dim_role` / `dim_country` / `dim_employment_type` | **12** / **16** / **6** | `9` distinct countries active in `2026-12-07` snapshot |
| Backend API | `/healthz`, `/healthz/db`, `/api/analytics/*` (8 routes) | **HTTP 200** (`8/8`) | Reconciles `total_jobs = 36`, `latest_snapshot_date = 2026-12-07` |

---

## 2. Investigation: 96 Core Skills vs. 92 Analytics API Skills

### Verified Reconciliation
Direct inspection of Neon (`skills` vs. `dim_skill` vs. `job_skills`) and [AnalyticsRepository.get_skills_demand()](../backend/app/repositories/analytics.py#L140-L199) confirms that **the 96 vs. 92 difference is expected query semantics, not a sync or ETL failure**:

1. **Core ↔ Warehouse Dimension Sync Is Exact (`96 == 96`):**
   - `skills` contains `96` canonical skills (`84` baseline + `12` inserted in Phase 21).
   - `dim_skill` contains `96` rows, maintained automatically by the active PostgreSQL trigger `trg_sync_dim_skill`.
2. **Analytics API Counts Only Skills Linked to Active Snapshot Postings (`92`):**
   - `AnalyticsRepository.get_skills_demand()` computes `total_skills` via:
     ```sql
     SELECT COUNT(DISTINCT b.skill_id)::int
     FROM bridge_job_skill b
     JOIN fact_job_postings f ON f.fact_id = b.fact_id
     JOIN job_postings jp ON jp.job_id = f.job_id
     JOIN dim_employment_type e ON e.emp_type_id = f.employment_type_id
     WHERE f.date_key = '2026-12-07' AND f.is_active = TRUE
     ```
   - `COUNT(DISTINCT skill_id)` in `job_skills` is **`92`**.
3. **Exact 4 Seeded Skills with Zero Job Links (`96 - 92 = 4`):**

| `skill_id` | `skill_name` | `category` | `job_skills` Links | `2026-11-30` Snapshot | `2026-12-07` Snapshot |
|---:|---|---|---:|---:|---:|
| 8 | `Oracle` | `Database` | 0 | 0 | 0 |
| 11 | `FastAPI` | `Framework` | 0 | 0 | 0 |
| 20 | `TensorFlow` | `AI/ML` | 0 | 0 | 0 |
| 22 | `Kafka` | `Data Engineering` | 0 | 0 | 0 |

**Conclusion:** Those 4 skills are pre-seeded taxonomy terms ([seed_skills.sql](../sql/postgresql/04_seeds/seed_skills.sql)) that did not appear in any of the 36 active postings. Separately, note that `GET /api/analytics/skills` defaults to `page_size=20`, returning `items` of length `20` on page 1 alongside `total_skills=92`.

---

## 3. Audit of the 8 Jobs With Zero Extracted Skills

Querying `job_postings` where `NOT EXISTS (SELECT 1 FROM job_skills)` identifies **8** postings (`22.2%` of active core jobs): **7** from the initial `2026-11-29`/`2026-11-30` pilot ingestion and **1** from Phase 21.

| `job_id` | Source | Title (`Company`) | Legacy/Core Role | Desc Chars | Root Cause |
|---:|---|---|---|---:|---|
| 18 | `remotive` | `Customer Service Representative` (`ShyftOff`) | `Customer Service` | 5,059 | Non-technical support role ingested during early pilot; tags (`video`, `healthcare`, `retail`, `onboarding`, `financial services`, `insurance`) contain no tech skills. |
| 21 | `arbeitnow` | `Telecom Account Executive` (`Canonical_Managed_Posts`) | `Software Engineer` *(pilot label)* | 10,681 | Commercial/sales posting ingested during pre-filter pilot; no technical stack required. |
| 22 | `arbeitnow` | `Technical Author (multiple roles and seniority levels)` (`Canonical_Managed_Posts`) | `Software Engineer` *(pilot label)* | 8,990 | Documentation/editorial role (`Excellence Engineering`); no taxonomy skills extracted. |
| 23 | `arbeitnow` | `Software Alliances Director, EMEA` (`Canonical_Managed_Posts`) | `Software Engineer` *(pilot label)* | 6,459 | Partner/alliances role (`Alliances`); prose mentions `Ubuntu`/`AI` only generically. |
| 24 | `arbeitnow` | `Software Alliance Ecosystem Manager` (`Canonical_Managed_Posts`) | `Software Engineer` *(pilot label)* | 6,260 | Partner/ecosystem role (`Alliances`); no taxonomy stack keywords. |
| 26 | `arbeitnow` | `Senior/Staff/Principal Engineer` (`Canonical_Managed_Posts`) | `Software Engineer` | 7,800 | Ingested in pilot prior to description fallback extraction (`stg_tags=["Engineering Fast Track"]`), skipped by `CoreLoader` (`already in core`); also contains HTML-escaped entities (`&lt;p&gt;`). |
| 27 | `arbeitnow` | `Senior Software Engineer - Python/MongoDB` (`Canonical_Managed_Posts`) | `Software Engineer` | 3,040 | **Actionable gap:** `Python` and `MongoDB` appear in the title/body (`Charm Engineering` tag only), but `job_id=27` predates Phase 19.5 description fallback and was never backfilled when Phase 21 skipped existing baseline keys. |
| 44 | `lever` | `Director - Product and Solutions Engineering` (`zeta`) | `Technical Support` | 37,386 | **Only zero-skill job from Phase 21:** verified live `200` with 4 `lists` sections; uses executive banking-platform strategy language without specific stack tools matching the skill taxonomy. |

### Key Takeaways from Zero-Skill Audit
- Among the **16 Phase 21 jobs**, `15/16` (`93.8%`) have extracted technical skills (`69` new `job_skills` links); only `job_id=44` has 0 skills, and its prose genuinely lacks named implementation stack tokens.
- **Pilot Technical Debt Identified:**
  1. **Role taxonomy split (`12` labels in `dim_role`):** The `20` pilot rows still carry legacy strings (`Software Engineer` = `10`, `Software Development` = `3`, `Customer Service` = `2`, `Marketing` = `2`, `All others` = `1`, `Data and Analytics` = `1`, `Sales` = `1`), whereas Phase 21 rows use normalized categories (`Software Engineering` = `3`, `IT & Infrastructure` = `5`, `Data & Analytics` = `3`, `Technical Support` = `3`, `Cybersecurity` = `2`).
  2. **Legacy zero-skill tech rows & HTML entities:** Pilot Arbeitnow descriptions store escaped HTML (`&lt;p&gt;`), and `job_id=27` (`Python/MongoDB`) lacks its true `Python`/`MongoDB` links in `job_skills`.

---

## 4. Source-Level Job Counts, Attribute Coverage & Freshness

### Per-Source Staging vs. Core Coverage
| Source | Staging Rows | Active Core Jobs | Staging Rejection | Latest Staging Fetch (UTC) | `last_seen_at` Window (Core) |
|---|---:|---:|---:|---|---|
| `arbeitnow` | 20 | **14** (`10` pilot + `4` Phase 21) | 0 | `2026-12-01 12:12:21` | `2026-11-30` to `2026-12-07` |
| `remotive` | 11 | **11** (`10` pilot + `1` Phase 21) | 0 | `2026-12-01 12:12:21` | `2026-11-30` to `2026-12-07` |
| `greenhouse` | 29 | **4** (`4` Phase 21) | 0 | `2026-12-01 12:12:22` | `2026-12-07` |
| `lever` | 30 | **7** (`7` Phase 21) | 0 | `2026-12-01 12:12:31` | `2026-12-07` |
| **Total** | **90** | **36** | **0** | `2026-12-01 12:12:31` | `2026-11-30` to `2026-12-07` |

### Core Attribute Completeness by Source (`36` Active Jobs)
| Source | Jobs | Valid URL | Salary Populated | `work_mode = 'unknown'` | `employment_type = 'Unknown'` | `country = 'XX'` |
|---|---:|---:|---:|---:|---:|---:|
| `arbeitnow` | 14 | 14 (`100%`) | 0 (`0%`) | 0 | 14 (`100%`) | 0 |
| `remotive` | 11 | 11 (`100%`) | 1 (`9.1%`) | 0 | 0 | 3 (`27.3%`) |
| `greenhouse` | 4 | 4 (`100%`) | 0 (`0%`) | 4 (`100%`) | 4 (`100%`) | 0 |
| `lever` | 7 | 7 (`100%`) | 0 (`0%`) | 0 | 1 (`14.3%`) | 0 |
| **Total** | **36** | **36 (`100%`)** | **1 (`2.8%`)** | **4 (`11.1%`)** | **19 (`52.8%`)** | **3 (`8.3%`)** |

### Pipeline Freshness & `etl_runs` History
- `run_id = 1` (`2026-11-29 16:43:46Z`): `partial_success`, extracted `10`, validated `10`, rejected `0`.
- `run_id = 2` (`2026-11-29 16:52:21Z`): `success`, extracted `10`, validated `10`, rejected `0`.
- `run_id = 3` (`2026-12-01 12:12:20Z` – `12:12:36Z`): `success`, extracted `79`, validated `79`, rejected `0` (staged Phase 20 records across all 4 sources).
- **Freshness Gap:** Staging payloads are **6 days old** (`2026-12-01`), and [daily-analytics-snapshot.yml](../.github/workflows/daily-analytics-snapshot.yml) remains intentionally disabled (`vars.ENABLE_DAILY_SNAPSHOT != 'true'`) with no scheduled ingestion workflow configured yet.

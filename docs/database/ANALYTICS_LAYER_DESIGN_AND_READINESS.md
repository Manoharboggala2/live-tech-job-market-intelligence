# Phase 14.0 — Analytics Layer Design & Readiness Assessment

**Status:** Design, Review & Readiness Only — No database writes, migrations, or API calls performed.  
**Verified Baseline:** `stg_job_postings: 20`, `job_postings: 20`, `companies: 10`, `locations: 7`, `skills: 84`, `dim_skill: 84`, `job_skills: 144`, `fact_job_postings: 0`, `bridge_job_skill: 0`.

---

## 1. Fact & Bridge Readiness Report

### Existing Schema (`sql/postgresql/03_analytics/create_analytics.sql` & `07_views/`)
- **Fact Grain:** `fact_job_postings` has daily snapshot grain enforced by `CONSTRAINT uq_fact_job_date UNIQUE (job_id, date_key)` (one row per job posting per snapshot date `date_key`).
- **Bridge Grain:** `bridge_job_skill` links `(fact_id, skill_id)` with `CONSTRAINT uq_bridge_fact_skill UNIQUE (fact_id, skill_id)`.
- **Existing Views:** `v_active_jobs`, `v_skill_demand`, `v_location_demand`, `v_salary_summary`, `v_remote_distribution` (all currently query core tables directly).

### Readiness Gaps Identified (Verified Against Neon Pilot)
1. **`dim_employment_type` Missing `'Unknown'`:** `job_postings` contains `'Unknown'` (Arbeitnow rows with empty `job_types`), whereas `dim_employment_type` currently holds `['Contract', 'Freelance', 'Full-time', 'Internship', 'Part-time']`. The analytics loader must upsert `dim_employment_type` (`ON CONFLICT (emp_type_name) DO NOTHING`) before inserting `fact_job_postings`.
2. **`dim_role` Empty (`0` rows):** The analytics loader must upsert `job_postings.technology_role` into `dim_role` (`ON CONFLICT (role_name) DO UPDATE`) before inserting `fact_job_postings`.
3. **Zero Salary Rows in Pilot:** `0 / 20` pilot jobs have `salary_min` or `salary_max`; `v_salary_summary` returns `0` rows on the current dataset.
4. **Single-Snapshot Limitation:** `fact_job_postings` has `0` rows; historical trend / emerging-skill metrics require repeated daily snapshots over multiple days/weeks.
5. **Refresh & Incremental Loading Strategy:** On each ETL run for snapshot date `D` (`CURRENT_DATE` UTC):
   - Upsert `dim_country`, `dim_role`, `dim_employment_type` (`dim_skill` is already auto-synced by `trg_sync_dim_skill`; `dim_date` is pre-seeded `2020–2030`).
   - Upsert `fact_job_postings` using `ON CONFLICT (job_id, date_key) DO UPDATE` (idempotent on retries).
   - Upsert `bridge_job_skill` from `job_skills` using `ON CONFLICT (fact_id, skill_id) DO NOTHING`.

---

## 2. KPI Definitions

### A. Job Market Overview
| KPI | Business Definition | SQL / View Definition | Required Tables/Columns | Limitations / Pilot Computability |
|---|---|---|---|---|
| **Total Active Jobs** | Count of currently active canonical job postings | `SELECT COUNT(*) FROM job_postings WHERE is_active = TRUE` | `job_postings(is_active)` | **Immediately computable** (`20` in pilot) |
| **Jobs by Source** | Active job count per ingestion source | `SELECT source_name, COUNT(*) FROM job_postings WHERE is_active = TRUE GROUP BY source_name` | `job_postings(source_name, is_active)` | **Immediately computable** (`10` Remotive, `10` Arbeitnow) |
| **Jobs by Location** | Active job count & remote share per country | `SELECT * FROM v_location_demand` | `job_postings`, `locations` | **Immediately computable** (`US`, `CA`, `DE`, `XX`) |
| **Work Mode Distribution** | Count & share of `remote`, `hybrid`, `on_site`, `unknown` | `SELECT * FROM v_remote_distribution` | `job_postings(work_mode, employment_type, is_active)` | **Immediately computable** (`10` remote, `10` on_site) |
| **Jobs by Company** | Active job count per canonical company | `SELECT c.name, COUNT(*) FROM job_postings jp JOIN companies c ON c.company_id=jp.company_id WHERE jp.is_active GROUP BY c.name` | `job_postings`, `companies` | **Immediately computable** (`10` companies) |

### B. Skill Demand
| KPI | Business Definition | SQL / View Definition | Required Tables/Columns | Limitations / Pilot Computability |
|---|---|---|---|---|
| **Top Demanded Skills** | Distinct active jobs requiring each technical skill | `SELECT * FROM v_skill_demand ORDER BY active_job_count DESC` | `skills`, `job_skills`, `job_postings` | **Immediately computable** (`84` skills, `144` links) |
| **Skill Demand by Location** | Active job count per `(skill, country_code)` | `SELECT s.name, COALESCE(l.country_code,'XX'), COUNT(DISTINCT jp.job_id) FROM job_skills js JOIN job_postings jp ... LEFT JOIN locations l ...` | `skills`, `job_skills`, `job_postings`, `locations` | **Immediately computable** (small sample: 20 jobs) |
| **Skill Demand by Work Mode** | Active job count per `(skill, work_mode)` | `GROUP BY s.name, jp.work_mode` | `skills`, `job_skills`, `job_postings` | **Immediately computable** |
| **Skill Demand by Company** | Active job count per `(skill, company)` | `GROUP BY s.name, c.name` | `skills`, `job_skills`, `job_postings`, `companies` | **Immediately computable** |
| **Skill Demand by Source** | Active job count per `(skill, source_name)` | `GROUP BY s.name, jp.source_name` | `skills`, `job_skills`, `job_postings` | **Immediately computable** |

### C. Trends (Historical Snapshot Dependent)
| KPI | Business Definition | SQL / View Definition | Required Tables/Columns | Limitations / Pilot Computability |
|---|---|---|---|---|
| **Posting Volume by `posted_date`** | Jobs grouped by original `posted_date` | `SELECT posted_date, COUNT(*) FROM job_postings WHERE posted_date IS NOT NULL GROUP BY posted_date` | `job_postings(posted_date)` | Partially computable (22-day window, reflects scrape sample not full market volume) |
| **Job Volume Over Time (Snapshot)** | Daily active job count per `date_key` | `SELECT date_key, COUNT(*) FROM fact_job_postings WHERE is_active GROUP BY date_key` | `fact_job_postings(date_key, is_active)` | **Requires analytics load + multi-day snapshots** |
| **Skill Demand Over Time** | Daily job count per `(date_key, skill_id)` | `SELECT f.date_key, ds.skill_name, COUNT(DISTINCT f.job_id) FROM fact_job_postings f JOIN bridge_job_skill b ... JOIN dim_skill ds ... GROUP BY 1,2` | `fact_job_postings`, `bridge_job_skill`, `dim_skill` | **Requires analytics load + multi-day snapshots** |
| **Newly Appearing / Emerging Skills** | Skills whose `first_seen_at` or snapshot share rises significantly week-over-week | Compare `COUNT(DISTINCT job_id)` in window `T` vs `T-1` | `fact_job_postings`, `bridge_job_skill`, `dim_date` | **Not computable from 1 snapshot** (requires >= 14–30 days of history) |

### D. Quality & Coverage
| KPI | Business Definition | SQL / View Definition | Required Tables/Columns | Limitations / Pilot Computability |
|---|---|---|---|---|
| **Source Coverage & Freshness** | Latest successful run & extracted/rejected counts per source | `SELECT source_name, MAX(end_timestamp), SUM(records_extracted) FROM etl_source_logs WHERE status='success' GROUP BY source_name` | `etl_source_logs` | **Immediately computable** |
| **Missing URLs / Locations / Skills** | % of active jobs lacking `job_url`, `location_id` (or `country_code='XX'`), or any `job_skills` row | `COUNT(*) FILTER (WHERE job_url IS NULL)` / `LEFT JOIN job_skills` | `job_postings`, `locations`, `job_skills` | **Immediately computable** |
| **Cross-Source Duplicate Candidates** | Count of `dedup_hash` values shared across >1 `source_name` | `SELECT dedup_hash, COUNT(DISTINCT source_name) FROM job_postings GROUP BY dedup_hash HAVING COUNT(DISTINCT source_name) > 1` | `job_postings(dedup_hash, source_name)` | **Immediately computable** (`0` in 20-job pilot) |

---

## 3. Proposed SQL Design (Not Executed)

Analytical queries can be served cleanly using the existing 5 views (`v_active_jobs`, `v_skill_demand`, `v_location_demand`, `v_salary_summary`, `v_remote_distribution`) plus two future read-only views once `fact_job_postings` is populated:
- `v_daily_job_trends`: `SELECT d.date_key, d.year_num, d.month_num, COUNT(*) AS active_jobs, COUNT(*) FILTER (WHERE f.is_remote) AS remote_jobs FROM fact_job_postings f JOIN dim_date d ON d.date_key = f.date_key WHERE f.is_active GROUP BY 1, 2, 3;`
- `v_data_quality_summary`: aggregates missing URLs, `'XX'` country fallbacks, zero-skill postings, and latest `etl_source_logs` timestamps.

---

## 4. Dashboard & API Mapping (React Frontend)

| React Page | Cards / Charts | Filters & Drilldowns | Target FastAPI Endpoints (`API_DESIGN.md`) |
|---|---|---|---|
| **Market Overview** (`MarketOverview.tsx`) | Total Active Jobs, Remote Share %, Companies, Skills KPIs; Work Mode Donut; Country Bar; Latest Jobs Table | `country`, `role`, `work_mode`, `date_range` | `/api/v1/analytics/overview`, `/api/v1/analytics/countries`, `/api/v1/jobs` |
| **Skills Intelligence** (`SkillExplorer.tsx`) | Top Skills Horizontal Bar, Skill Demand by Country/Work Mode/Company | `search`, `country`, `role`, `work_mode` | `/api/v1/skills/demand`, `/api/v1/skills`, `/api/v1/skills/{id}/related` |
| **Location Intelligence** (`RemoteIntelligence.tsx`) | Country Distribution, Remote/Hybrid/On-site Donut, Top Roles & Skills per Country | `country` click drilldown, `skill`, `work_mode` | `/api/v1/locations/countries`, `/api/v1/locations/analytics`, `/api/v1/locations/skills` |
| **Job Trends** (Overview / Trends) | Daily Snapshot Trend Line, Emerging Skills *(gated on >=14d history)* | `start_date`, `end_date`, `role`, `country` | `/api/v1/analytics/trends`, `/api/v1/skills/trends` |
| **Data Quality** (Admin/Ops View) | Source Run Status, Missing URL/Location/Skill %, Cross-Source Duplicate Candidates | `source_name`, `run_id` | `/api/v1/ops/quality` *(proposed)* |

---

## 5. Data Sufficiency Classification

- **Immediately Computable (from current 20 core jobs):** Total active jobs, jobs by source/company/location/work mode, top skills, skill demand by location/work mode/company/source, and data quality/coverage metrics.
- **Computable After Analytics Loading (`fact_job_postings` + `bridge_job_skill`):** Star-schema sliced queries (`dim_date`, `dim_country`, `dim_role`, `dim_employment_type`, `dim_skill`).
- **Dependent on Historical Data (multi-day runs):** Daily job volume trends, skill demand over time, newly appearing/emerging skills.
- **Dependent on Additional Source Data:** Salary benchmarks (`0/20` pilot jobs have salary fields; requires Adzuna/Greenhouse/Lever salary-bearing postings).

---

## 6. Recommended Implementation Sequence

1. **Phase 14.1 — Analytics Loader Implementation & Dry-Run:** Implement `AnalyticsLoader` (`job_postings` + `job_skills` → `dim_role`, `dim_employment_type` upsert, `dim_country` upsert, `fact_job_postings`, `bridge_job_skill`) with offline tests and dry-run.
2. **Phase 14.2 — Controlled Analytics Load (20-Job Pilot):** Populate initial `date_key` snapshot in `fact_job_postings` and `bridge_job_skill`.
3. **Phase 15 — FastAPI Analytics Endpoints:** Expose read-only `/api/v1/analytics/*`, `/api/v1/skills/*`, `/api/v1/locations/*`, `/api/v1/jobs` querying PostgreSQL views/tables.
4. **Phase 16 — Frontend API Integration:** Gradually switch React pages from mock data to FastAPI endpoints while gating trend charts on sufficient historical snapshot depth.

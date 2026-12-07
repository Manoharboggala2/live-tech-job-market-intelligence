# FastAPI Analytics API (Phase 15.0)

Read-only analytics REST API serving snapshot-backed metrics from Neon PostgreSQL.

- **OpenAPI / Swagger UI:** `GET /docs` (and `GET /openapi.json`) when running `uvicorn app.main:app`.
- **Snapshot Selection:** All snapshot endpoints default to `MAX(date_key)` in `fact_job_postings` and accept an optional `snapshot_date=YYYY-MM-DD` query parameter (returning `404` if absent).

## Endpoints & KPI Definitions

| Endpoint | Purpose | Denominator / SQL Logic |
|---|---|---|
| `GET /api/analytics/overview` | Snapshot totals, source/work-mode/employment/location/company breakdowns, ETL freshness | `COUNT(*)` over `fact_job_postings` where `date_key = snapshot_date AND is_active = TRUE` |
| `GET /api/analytics/skills` | Paginated skill demand with optional `country`, `work_mode`, `source`, `employment_type` filters | `job_count = COUNT(DISTINCT f.job_id)` per skill; `demand_percentage = 100.0 * job_count / population_jobs` (`population_jobs = COUNT(DISTINCT f.job_id)` matching filters) |
| `GET /api/analytics/skills/{skill_id}` | Skill detail + bounded list of matching active jobs with `job_url` | `COUNT(DISTINCT f.job_id)` for `b.skill_id = skill_id` under active filters |
| `GET /api/analytics/locations` | Country breakdown with `remote`/`hybrid`/`on_site` counts | Grouped by `dim_country` (`'XX'` categorized as `Global / Unspecified`) |
| `GET /api/analytics/companies` | Top companies by job count + top 5 skills per company | Grouped by `companies`, enriched via `bridge_job_skill` + `dim_skill` |
| `GET /api/analytics/data-quality` | Core URL, location, skill, salary, duplicate, and snapshot coverage | Direct read-only inspection of the core `job_postings` population (`total_core_jobs`, currently matching `latest_snapshot_jobs`): `jobs_missing_location` counts core jobs where `location_id IS NULL` or `locations.country_code = 'XX'` (`Global / Unspecified`); `jobs_missing_skills` counts core jobs with 0 rows in `job_skills`. |
| `GET /api/analytics/filters` | Valid filter values (`sources`, `work_modes`, `employment_types`, `countries`, `snapshot_dates`, `skill_categories`) | Distinct values from core & dimension tables |

## Limitations
- Single snapshot (`2026-11-30`, 20 jobs) does not support longitudinal trend or emerging-skill claims.
- `0 / 20` pilot jobs include salary data (`salary_coverage_count = 0`).

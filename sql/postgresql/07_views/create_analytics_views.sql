-- sql/postgresql/07_views/create_analytics_views.sql
-- Read-only analytical views aligned with FastAPI endpoints in docs/architecture/API_DESIGN.md.

-- 1. Active canonical job postings enriched with company and location metadata
CREATE OR REPLACE VIEW v_active_jobs AS
SELECT
    jp.job_id,
    jp.source_name,
    jp.source_job_id,
    jp.title,
    c.name AS company_name,
    c.normalized_name AS company_normalized_name,
    l.country_code,
    l.country_name,
    l.city,
    jp.technology_role,
    jp.employment_type,
    jp.work_mode,
    jp.is_remote,
    jp.salary_min,
    jp.salary_max,
    jp.salary_currency,
    jp.salary_period,
    jp.posted_date,
    jp.first_seen_at,
    jp.last_seen_at
FROM job_postings jp
JOIN companies c ON c.company_id = jp.company_id
LEFT JOIN locations l ON l.location_id = jp.location_id
WHERE jp.is_active = TRUE;

-- 2. Job demand by skill across active job postings
CREATE OR REPLACE VIEW v_skill_demand AS
SELECT
    s.skill_id,
    s.name AS skill_name,
    s.category,
    COUNT(DISTINCT js.job_id) AS active_job_count,
    ROUND(AVG(js.confidence)::numeric, 2) AS avg_confidence
FROM skills s
JOIN job_skills js ON js.skill_id = s.skill_id
JOIN job_postings jp ON jp.job_id = js.job_id
WHERE s.is_active = TRUE
  AND jp.is_active = TRUE
GROUP BY s.skill_id, s.name, s.category;

-- 3. Job demand and remote share by country across active job postings
CREATE OR REPLACE VIEW v_location_demand AS
SELECT
    COALESCE(l.country_code, 'XX') AS country_code,
    COALESCE(l.country_name, 'Unknown / Global') AS country_name,
    COUNT(*) AS total_active_jobs,
    COUNT(*) FILTER (WHERE jp.is_remote = TRUE) AS remote_jobs,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE jp.is_remote = TRUE) / NULLIF(COUNT(*), 0),
        2
    ) AS remote_share_percent
FROM job_postings jp
LEFT JOIN locations l ON l.location_id = jp.location_id
WHERE jp.is_active = TRUE
GROUP BY COALESCE(l.country_code, 'XX'), COALESCE(l.country_name, 'Unknown / Global');

-- 4. Salary summary by technology role, currency, and period for active postings
-- Excludes missing currencies and unknown periods so hourly/monthly/annual figures are never mixed.
CREATE OR REPLACE VIEW v_salary_summary AS
SELECT
    jp.technology_role,
    jp.salary_currency,
    jp.salary_period,
    COUNT(*) AS sample_size,
    MIN(COALESCE(jp.salary_min, jp.salary_max)) AS min_salary,
    ROUND(
        AVG((COALESCE(jp.salary_min, jp.salary_max) + COALESCE(jp.salary_max, jp.salary_min)) / 2.0),
        2
    ) AS avg_midpoint_salary,
    ROUND(
        PERCENTILE_CONT(0.5) WITHIN GROUP (
            ORDER BY (COALESCE(jp.salary_min, jp.salary_max) + COALESCE(jp.salary_max, jp.salary_min)) / 2.0
        )::numeric,
        2
    ) AS median_midpoint_salary,
    MAX(COALESCE(jp.salary_max, jp.salary_min)) AS max_salary
FROM job_postings jp
WHERE jp.is_active = TRUE
  AND jp.salary_currency IS NOT NULL
  AND jp.salary_period IN ('hourly', 'monthly', 'annual')
  AND (jp.salary_min IS NOT NULL OR jp.salary_max IS NOT NULL)
GROUP BY jp.technology_role, jp.salary_currency, jp.salary_period;

-- 5. Remote, hybrid, on-site, and employment type distribution for active postings
CREATE OR REPLACE VIEW v_remote_distribution AS
SELECT
    jp.work_mode,
    jp.employment_type,
    COUNT(*) AS active_job_count,
    ROUND(
        100.0 * COUNT(*) / NULLIF(SUM(COUNT(*)) OVER (), 0),
        2
    ) AS share_percent
FROM job_postings jp
WHERE jp.is_active = TRUE
GROUP BY jp.work_mode, jp.employment_type;

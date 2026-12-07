-- sql/postgresql/05_indexes/create_indexes.sql
-- Justified PostgreSQL indexes for ETL operational queries, core lookups, and analytics filtering.
-- Redundant indexes already backed by UNIQUE constraints (e.g., uq_job_source, uq_job_skill,
-- uq_fact_job_date, uq_bridge_fact_skill) are intentionally omitted.

-- Staging & ETL operational indexes
CREATE INDEX IF NOT EXISTS idx_stg_job_postings_status
    ON stg_job_postings (status, fetched_at);

CREATE INDEX IF NOT EXISTS idx_etl_source_logs_run_id
    ON etl_source_logs (run_id);

CREATE INDEX IF NOT EXISTS idx_etl_rejected_records_run_id
    ON etl_rejected_records (run_id);

-- Core layer indexes
CREATE INDEX IF NOT EXISTS idx_job_postings_company_id
    ON job_postings (company_id);

CREATE INDEX IF NOT EXISTS idx_job_postings_location_id
    ON job_postings (location_id);

CREATE INDEX IF NOT EXISTS idx_job_postings_role
    ON job_postings (technology_role);

CREATE INDEX IF NOT EXISTS idx_job_postings_is_remote
    ON job_postings (is_remote);

CREATE INDEX IF NOT EXISTS idx_job_postings_active_posted
    ON job_postings (is_active, posted_date DESC);

CREATE INDEX IF NOT EXISTS idx_job_postings_dedup_hash
    ON job_postings (dedup_hash)
    WHERE dedup_hash IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_job_skills_skill_id
    ON job_skills (skill_id);

-- Analytics star schema indexes
CREATE INDEX IF NOT EXISTS idx_fact_job_postings_date_key
    ON fact_job_postings (date_key);

CREATE INDEX IF NOT EXISTS idx_fact_job_postings_country
    ON fact_job_postings (country_code);

CREATE INDEX IF NOT EXISTS idx_fact_job_postings_role
    ON fact_job_postings (role_id);

CREATE INDEX IF NOT EXISTS idx_fact_job_postings_emp_type
    ON fact_job_postings (employment_type_id);

CREATE INDEX IF NOT EXISTS idx_bridge_job_skill_skill_id
    ON bridge_job_skill (skill_id);

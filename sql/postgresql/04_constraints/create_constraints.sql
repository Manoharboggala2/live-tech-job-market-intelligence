-- sql/postgresql/04_constraints/create_constraints.sql
-- Additional cross-column and domain integrity constraints not expressed as single-column inline checks.
-- Safe & idempotent: checks pg_constraint scoped by conrelid before adding each constraint.

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_job_postings_salary_range'
          AND conrelid = 'job_postings'::regclass
    ) THEN
        ALTER TABLE job_postings
            ADD CONSTRAINT ck_job_postings_salary_range
            CHECK (salary_min IS NULL OR salary_max IS NULL OR salary_max >= salary_min);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_job_postings_salary_non_negative'
          AND conrelid = 'job_postings'::regclass
    ) THEN
        ALTER TABLE job_postings
            ADD CONSTRAINT ck_job_postings_salary_non_negative
            CHECK ((salary_min IS NULL OR salary_min >= 0) AND (salary_max IS NULL OR salary_max >= 0));
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_job_postings_salary_currency_upper'
          AND conrelid = 'job_postings'::regclass
    ) THEN
        ALTER TABLE job_postings
            ADD CONSTRAINT ck_job_postings_salary_currency_upper
            CHECK (salary_currency IS NULL OR salary_currency = UPPER(TRIM(salary_currency)));
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_fact_salary_range'
          AND conrelid = 'fact_job_postings'::regclass
    ) THEN
        ALTER TABLE fact_job_postings
            ADD CONSTRAINT ck_fact_salary_range
            CHECK (salary_min IS NULL OR salary_max IS NULL OR salary_max >= salary_min);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_fact_salary_non_negative'
          AND conrelid = 'fact_job_postings'::regclass
    ) THEN
        ALTER TABLE fact_job_postings
            ADD CONSTRAINT ck_fact_salary_non_negative
            CHECK ((salary_min IS NULL OR salary_min >= 0) AND (salary_max IS NULL OR salary_max >= 0));
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_fact_salary_currency_upper'
          AND conrelid = 'fact_job_postings'::regclass
    ) THEN
        ALTER TABLE fact_job_postings
            ADD CONSTRAINT ck_fact_salary_currency_upper
            CHECK (salary_currency IS NULL OR salary_currency = UPPER(TRIM(salary_currency)));
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_etl_runs_counts_non_negative'
          AND conrelid = 'etl_runs'::regclass
    ) THEN
        ALTER TABLE etl_runs
            ADD CONSTRAINT ck_etl_runs_counts_non_negative
            CHECK (
                records_extracted >= 0
                AND records_validated >= 0
                AND records_inserted >= 0
                AND records_updated >= 0
                AND records_rejected >= 0
            );
    END IF;
END
$$;

-- Phase 30.1.5: Structured, evidence-backed experience-level classification on job_postings.
-- NOTE: Local migration file prepared for review; NOT applied to production Neon.
-- EXECUTION REQUIREMENTS:
--   1. Run outside a transaction block (autocommit mode) because CREATE INDEX CONCURRENTLY
--      cannot execute inside BEGIN ... COMMIT.
--   2. Safe & idempotent: uses ADD COLUMN IF NOT EXISTS and CREATE INDEX CONCURRENTLY IF NOT EXISTS.
--   3. Must be applied (along with controlled backfill) before deploying Phase 30.1.5 backend code.

ALTER TABLE job_postings
    ADD COLUMN IF NOT EXISTS experience_level VARCHAR(20) NOT NULL DEFAULT 'not_specified';

ALTER TABLE job_postings
    ADD COLUMN IF NOT EXISTS experience_classification_status VARCHAR(20) NOT NULL DEFAULT 'not_specified';

ALTER TABLE job_postings
    ADD COLUMN IF NOT EXISTS experience_required_years_min SMALLINT;

ALTER TABLE job_postings
    ADD COLUMN IF NOT EXISTS experience_required_years_max SMALLINT;

ALTER TABLE job_postings
    ADD COLUMN IF NOT EXISTS experience_classification_reason TEXT;

ALTER TABLE job_postings
    ADD COLUMN IF NOT EXISTS experience_evidence TEXT;

ALTER TABLE job_postings
    ADD COLUMN IF NOT EXISTS experience_classifier_version VARCHAR(20);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_job_postings_experience_level'
          AND conrelid = 'job_postings'::regclass
    ) THEN
        ALTER TABLE job_postings
            ADD CONSTRAINT ck_job_postings_experience_level
            CHECK (experience_level IN ('fresher', 'internship', 'junior', 'mid', 'senior', 'not_specified'));
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_job_postings_experience_status'
          AND conrelid = 'job_postings'::regclass
    ) THEN
        ALTER TABLE job_postings
            ADD CONSTRAINT ck_job_postings_experience_status
            CHECK (experience_classification_status IN ('confirmed', 'ambiguous', 'not_specified'));
    END IF;
END $$;

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_job_postings_experience_active
    ON job_postings (experience_level, experience_classification_status)
    WHERE is_active = TRUE;

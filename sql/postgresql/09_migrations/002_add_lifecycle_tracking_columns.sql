-- sql/postgresql/09_migrations/002_add_lifecycle_tracking_columns.sql
-- Adds conservative multi-run lifecycle tracking columns to `job_postings`
-- while preserving all historical rows, first_seen_at timestamps, and analytics snapshots.
-- Safe & idempotent: uses ADD COLUMN IF NOT EXISTS.
--
-- Rollback instructions:
--   ALTER TABLE job_postings DROP CONSTRAINT IF EXISTS ck_job_postings_consecutive_missing_nonneg;
--   ALTER TABLE job_postings DROP COLUMN IF EXISTS last_lifecycle_at;
--   ALTER TABLE job_postings DROP COLUMN IF EXISTS last_lifecycle_event;
--   ALTER TABLE job_postings DROP COLUMN IF EXISTS expired_at;
--   ALTER TABLE job_postings DROP COLUMN IF EXISTS consecutive_missing_runs;

ALTER TABLE job_postings
    ADD COLUMN IF NOT EXISTS consecutive_missing_runs INTEGER DEFAULT 0 NOT NULL;

ALTER TABLE job_postings
    ADD COLUMN IF NOT EXISTS expired_at TIMESTAMPTZ;

ALTER TABLE job_postings
    ADD COLUMN IF NOT EXISTS last_lifecycle_event VARCHAR(40);

ALTER TABLE job_postings
    ADD COLUMN IF NOT EXISTS last_lifecycle_at TIMESTAMPTZ;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_job_postings_consecutive_missing_nonneg'
          AND conrelid = 'job_postings'::regclass
    ) THEN
        ALTER TABLE job_postings
            ADD CONSTRAINT ck_job_postings_consecutive_missing_nonneg
            CHECK (consecutive_missing_runs >= 0);
    END IF;
END $$;

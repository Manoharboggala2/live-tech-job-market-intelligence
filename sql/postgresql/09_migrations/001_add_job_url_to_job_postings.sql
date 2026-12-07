-- sql/postgresql/09_migrations/001_add_job_url_to_job_postings.sql
-- PROPOSED MIGRATION (DO NOT EXECUTE WITHOUT APPROVAL)
-- Adds a nullable canonical `job_url` column to `job_postings` so original source URLs
-- preserved in `stg_job_postings.raw_payload` can be persisted directly in the core layer.
--
-- Design Notes:
--   - Nullable `TEXT`: accommodates long query-parameterized URLs without truncation and avoids
--     blocking records from sources that omit a URL.
--   - No index added: lookups and idempotency rely on `uq_job_source (source_name, source_job_id)`.
--   - Non-destructive & idempotent: uses ADD COLUMN IF NOT EXISTS and pg_constraint check.
--
-- Rollback SQL (if needed after approval & execution):
--   ALTER TABLE job_postings DROP CONSTRAINT IF EXISTS ck_job_postings_job_url_scheme;
--   ALTER TABLE job_postings DROP COLUMN IF EXISTS job_url;

ALTER TABLE job_postings
    ADD COLUMN IF NOT EXISTS job_url TEXT;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'ck_job_postings_job_url_scheme'
          AND conrelid = 'job_postings'::regclass
    ) THEN
        ALTER TABLE job_postings
            ADD CONSTRAINT ck_job_postings_job_url_scheme
            CHECK (job_url IS NULL OR job_url ~* '^https?://');
    END IF;
END
$$;

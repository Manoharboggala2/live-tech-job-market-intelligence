-- Phase 30.1.3: Public Job Explorer hybrid search and filter performance indexes.
-- NOTE: Local migration file prepared for review; NOT applied to production Neon.
-- EXECUTION REQUIREMENTS:
--   1. Run outside a transaction block (autocommit mode) because CREATE INDEX CONCURRENTLY
--      cannot execute inside BEGIN ... COMMIT.
--   2. Requires database owner or extension-creation privileges for pg_trgm (verified: neondb_owner).

CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Partial trigram index for active job title ILIKE searches
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_job_postings_title_trgm
    ON job_postings
    USING GIN (title gin_trgm_ops)
    WHERE is_active = TRUE;

-- Trigram index for joined company name ILIKE searches
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_companies_name_trgm
    ON companies
    USING GIN (name gin_trgm_ops);

-- Partial GIN full-text index matching exact expression in JobsRepository deep description branch
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_job_postings_desc_fts
    ON job_postings
    USING GIN (to_tsvector('english', COALESCE(description, '')))
    WHERE is_active = TRUE;

-- Partial composite index for active job filtering and newest-first sorting
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_job_postings_explorer_active
    ON job_postings (technology_role, work_mode, posted_date DESC NULLS LAST, first_seen_at DESC, job_id DESC)
    WHERE is_active = TRUE;

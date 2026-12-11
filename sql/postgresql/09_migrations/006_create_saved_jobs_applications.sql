-- Phase 30.3: Saved Jobs & Application Tracking tables.
-- NOTE: Local migration file prepared for review; NOT applied to production Neon.
-- Safe & idempotent: uses CREATE TABLE IF NOT EXISTS and CREATE INDEX IF NOT EXISTS.

CREATE TABLE IF NOT EXISTS public.saved_jobs (
    saved_job_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id      UUID NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    job_id       BIGINT NOT NULL REFERENCES public.job_postings(job_id) ON DELETE CASCADE,
    saved_at     TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_saved_jobs_user_job UNIQUE (user_id, job_id)
);

CREATE INDEX IF NOT EXISTS idx_saved_jobs_user_saved_at
    ON public.saved_jobs (user_id, saved_at DESC);

CREATE TABLE IF NOT EXISTS public.job_applications (
    application_id     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id            UUID NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    job_id             BIGINT NOT NULL REFERENCES public.job_postings(job_id) ON DELETE CASCADE,
    application_status VARCHAR(20) NOT NULL DEFAULT 'interested',
    applied_at         TIMESTAMPTZ,
    notes              TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_job_applications_user_job UNIQUE (user_id, job_id),
    CONSTRAINT ck_job_applications_status CHECK (
        application_status IN (
            'interested',
            'applied',
            'interview',
            'assessment',
            'offer',
            'rejected',
            'withdrawn'
        )
    )
);

CREATE INDEX IF NOT EXISTS idx_job_applications_user_status
    ON public.job_applications (user_id, application_status, updated_at DESC);

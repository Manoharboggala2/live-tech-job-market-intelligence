-- Phase 30.6: Personalized Job Recommendation Feedback table.
-- NOTE: Local migration file prepared for review; NOT applied to production Neon.
-- Safe & idempotent: uses CREATE TABLE IF NOT EXISTS and CREATE INDEX IF NOT EXISTS.

CREATE TABLE IF NOT EXISTS public.job_recommendation_feedback (
    feedback_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    job_id      BIGINT NOT NULL REFERENCES public.job_postings(job_id) ON DELETE CASCADE,
    feedback    VARCHAR(20) NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_job_rec_feedback_user_job UNIQUE (user_id, job_id),
    CONSTRAINT ck_job_rec_feedback_value CHECK (
        feedback IN ('relevant', 'not_relevant', 'already_applied')
    )
);

CREATE INDEX IF NOT EXISTS idx_job_rec_feedback_user_feedback
    ON public.job_recommendation_feedback (user_id, feedback);

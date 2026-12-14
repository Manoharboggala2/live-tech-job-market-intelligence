-- Career Intelligence Backend Foundation (Missions, Readiness Snapshots, Weekly Reports).
-- NOTE: Local migration file prepared for review; NOT applied to production Neon.
-- Safe & idempotent: uses CREATE TABLE IF NOT EXISTS and CREATE INDEX IF NOT EXISTS.

CREATE TABLE IF NOT EXISTS public.career_missions (
    mission_id   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id      UUID NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    week_start   DATE NOT NULL,
    mission_code VARCHAR(64) NOT NULL,
    title        VARCHAR(160) NOT NULL,
    description  TEXT,
    target_value INTEGER NOT NULL,
    status       VARCHAR(20) NOT NULL DEFAULT 'active',
    completed_at TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_career_missions_user_week_code UNIQUE (user_id, week_start, mission_code),
    CONSTRAINT ck_career_missions_target_positive CHECK (target_value > 0),
    CONSTRAINT ck_career_missions_status CHECK (
        status IN ('active', 'completed', 'dismissed', 'expired')
    ),
    CONSTRAINT ck_career_missions_week_monday CHECK (EXTRACT(ISODOW FROM week_start) = 1)
);

CREATE INDEX IF NOT EXISTS idx_career_missions_user_week_status
    ON public.career_missions (user_id, week_start DESC, status);

CREATE TABLE IF NOT EXISTS public.career_readiness_snapshots (
    snapshot_id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                UUID NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    snapshot_date          DATE NOT NULL,
    overall_score          NUMERIC(5, 2),
    profile_score          NUMERIC(5, 2),
    skill_score            NUMERIC(5, 2),
    resume_score           NUMERIC(5, 2),
    market_score           NUMERIC(5, 2),
    momentum_score         NUMERIC(5, 2),
    confirmed_skills_count INTEGER NOT NULL DEFAULT 0,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_career_readiness_user_date UNIQUE (user_id, snapshot_date),
    CONSTRAINT ck_career_readiness_overall CHECK (
        overall_score IS NULL OR (overall_score >= 0 AND overall_score <= 100)
    ),
    CONSTRAINT ck_career_readiness_skills_nonneg CHECK (confirmed_skills_count >= 0)
);

CREATE INDEX IF NOT EXISTS idx_career_readiness_user_date
    ON public.career_readiness_snapshots (user_id, snapshot_date DESC);

CREATE TABLE IF NOT EXISTS public.weekly_career_reports (
    report_id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                  UUID NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    week_start               DATE NOT NULL,
    week_end                 DATE NOT NULL,
    readiness_score          NUMERIC(5, 2),
    readiness_delta          NUMERIC(5, 2),
    new_matching_jobs_count  INTEGER NOT NULL DEFAULT 0,
    applications_count       INTEGER NOT NULL DEFAULT 0,
    missions_completed_count INTEGER NOT NULL DEFAULT 0,
    report_payload           JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at               TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_weekly_career_reports_user_week UNIQUE (user_id, week_start),
    CONSTRAINT ck_weekly_career_reports_week_bounds CHECK (week_end = week_start + 6),
    CONSTRAINT ck_weekly_career_reports_counts_nonneg CHECK (
        new_matching_jobs_count >= 0
        AND applications_count >= 0
        AND missions_completed_count >= 0
    )
);

CREATE INDEX IF NOT EXISTS idx_weekly_career_reports_user_week
    ON public.weekly_career_reports (user_id, week_start DESC);

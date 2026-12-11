-- Phase 30.2.1: Users, Sessions, Profiles, Resumes, and User Skills foundation.
-- NOTE: Local migration file prepared for review; NOT applied to production Neon.
-- Safe & idempotent: uses CREATE TABLE IF NOT EXISTS and CREATE INDEX IF NOT EXISTS.

CREATE TABLE IF NOT EXISTS public.users (
    user_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email          VARCHAR(255) NOT NULL,
    password_hash  TEXT NOT NULL,
    full_name      VARCHAR(150),
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login_at  TIMESTAMPTZ,
    CONSTRAINT ck_users_email_nonempty CHECK (LENGTH(TRIM(email)) > 3)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email_lower
    ON public.users (LOWER(email));

CREATE TABLE IF NOT EXISTS public.user_sessions (
    session_id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                UUID NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    refresh_token_hash     CHAR(64) NOT NULL,
    expires_at             TIMESTAMPTZ NOT NULL,
    revoked_at             TIMESTAMPTZ,
    replaced_by_session_id UUID REFERENCES public.user_sessions(session_id) ON DELETE SET NULL,
    user_agent             VARCHAR(255),
    ip_address             VARCHAR(64),
    created_at             TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_user_sessions_token_hash UNIQUE (refresh_token_hash)
);

CREATE INDEX IF NOT EXISTS idx_user_sessions_user_active
    ON public.user_sessions (user_id, expires_at)
    WHERE revoked_at IS NULL;

CREATE TABLE IF NOT EXISTS public.user_profiles (
    profile_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id              UUID NOT NULL UNIQUE REFERENCES public.users(user_id) ON DELETE CASCADE,
    phone_number         VARCHAR(30),
    location             VARCHAR(150),
    country              VARCHAR(100),
    headline             VARCHAR(200),
    years_of_experience  NUMERIC(4, 1),
    experience_level     VARCHAR(20) NOT NULL DEFAULT 'not_specified',
    current_job_title    VARCHAR(150),
    preferred_role       VARCHAR(100),
    preferred_work_mode  VARCHAR(20) NOT NULL DEFAULT 'unknown',
    preferred_country    CHAR(2),
    preferred_city       VARCHAR(100),
    linkedin_url         VARCHAR(500),
    github_url           VARCHAR(500),
    portfolio_url        VARCHAR(500),
    bio                  TEXT,
    resume_consent_given BOOLEAN NOT NULL DEFAULT FALSE,
    resume_consent_at    TIMESTAMPTZ,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_user_profiles_experience_level CHECK (
        experience_level IN ('fresher', 'internship', 'junior', 'mid', 'senior', 'not_specified')
    ),
    CONSTRAINT ck_user_profiles_work_mode CHECK (
        preferred_work_mode IN ('remote', 'hybrid', 'on_site', 'unknown')
    ),
    CONSTRAINT ck_user_profiles_years_range CHECK (
        years_of_experience IS NULL OR (years_of_experience >= 0 AND years_of_experience <= 60)
    )
);

CREATE TABLE IF NOT EXISTS public.user_resumes (
    resume_id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                    UUID NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    original_filename          VARCHAR(255) NOT NULL,
    content_type               VARCHAR(100) NOT NULL,
    file_size_bytes            INTEGER NOT NULL,
    sha256_hash                CHAR(64) NOT NULL,
    storage_provider           VARCHAR(30) NOT NULL,
    storage_key                TEXT NOT NULL,
    processing_status          VARCHAR(20) NOT NULL DEFAULT 'pending',
    processing_error           TEXT,
    extracted_experience_years NUMERIC(4, 1),
    is_current                 BOOLEAN NOT NULL DEFAULT TRUE,
    created_at                 TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at                 TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at                 TIMESTAMPTZ,
    CONSTRAINT ck_user_resumes_size CHECK (file_size_bytes > 0 AND file_size_bytes <= 5242880),
    CONSTRAINT ck_user_resumes_status CHECK (
        processing_status IN ('pending', 'processing', 'completed', 'failed')
    )
);

CREATE INDEX IF NOT EXISTS idx_user_resumes_user_current
    ON public.user_resumes (user_id, created_at DESC)
    WHERE deleted_at IS NULL;

CREATE TABLE IF NOT EXISTS public.user_skills (
    user_skill_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id       UUID NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    skill_id      BIGINT NOT NULL REFERENCES public.skills(skill_id) ON DELETE RESTRICT,
    source        VARCHAR(20) NOT NULL,
    status        VARCHAR(20) NOT NULL DEFAULT 'pending_review',
    confidence    NUMERIC(3, 2),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_user_skills_user_skill UNIQUE (user_id, skill_id),
    CONSTRAINT ck_user_skills_source CHECK (source IN ('resume_extracted', 'user_added')),
    CONSTRAINT ck_user_skills_status CHECK (status IN ('pending_review', 'confirmed', 'rejected')),
    CONSTRAINT ck_user_skills_confidence CHECK (
        confidence IS NULL OR (confidence >= 0 AND confidence <= 1)
    )
);

CREATE INDEX IF NOT EXISTS idx_user_skills_user_status
    ON public.user_skills (user_id, status);

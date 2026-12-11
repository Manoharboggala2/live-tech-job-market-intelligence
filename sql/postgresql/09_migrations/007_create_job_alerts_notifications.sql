-- Phase 30.5: Job Alerts, User Notifications, and Alert Delivery Tracking.
-- NOTE: Local migration file prepared for review; NOT applied to production Neon.
-- Safe & idempotent: uses CREATE TABLE IF NOT EXISTS and CREATE INDEX IF NOT EXISTS.

CREATE TABLE IF NOT EXISTS public.job_alerts (
    alert_id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id              UUID NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    alert_name           VARCHAR(120) NOT NULL,
    is_active            BOOLEAN NOT NULL DEFAULT TRUE,
    keywords             TEXT[] NOT NULL DEFAULT '{}'::TEXT[],
    countries            CHAR(2)[] NOT NULL DEFAULT '{}'::CHAR(2)[],
    locations            TEXT[] NOT NULL DEFAULT '{}'::TEXT[],
    experience_levels    VARCHAR(20)[] NOT NULL DEFAULT '{}'::VARCHAR(20)[],
    required_skill_ids   BIGINT[] NOT NULL DEFAULT '{}'::BIGINT[],
    min_match_percentage NUMERIC(5, 2),
    notify_in_app        BOOLEAN NOT NULL DEFAULT TRUE,
    notify_email         BOOLEAN NOT NULL DEFAULT FALSE,
    last_evaluated_at    TIMESTAMPTZ,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_job_alerts_name_nonempty CHECK (LENGTH(TRIM(alert_name)) >= 1),
    CONSTRAINT ck_job_alerts_min_match_range CHECK (
        min_match_percentage IS NULL OR (min_match_percentage >= 0 AND min_match_percentage <= 100)
    )
);

CREATE INDEX IF NOT EXISTS idx_job_alerts_user_active
    ON public.job_alerts (user_id, is_active, updated_at DESC);

CREATE TABLE IF NOT EXISTS public.user_notifications (
    notification_id  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id          UUID NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    alert_id         UUID REFERENCES public.job_alerts(alert_id) ON DELETE SET NULL,
    job_id           BIGINT NOT NULL REFERENCES public.job_postings(job_id) ON DELETE CASCADE,
    title            VARCHAR(255) NOT NULL,
    message          TEXT NOT NULL,
    match_percentage NUMERIC(5, 2),
    is_read          BOOLEAN NOT NULL DEFAULT FALSE,
    read_at          TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_user_notifications_user_alert_job UNIQUE (user_id, alert_id, job_id)
);

CREATE INDEX IF NOT EXISTS idx_user_notifications_user_unread
    ON public.user_notifications (user_id, is_read, created_at DESC);

CREATE TABLE IF NOT EXISTS public.job_alert_deliveries (
    delivery_id     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    alert_id        UUID NOT NULL REFERENCES public.job_alerts(alert_id) ON DELETE CASCADE,
    user_id         UUID NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    job_id          BIGINT NOT NULL REFERENCES public.job_postings(job_id) ON DELETE CASCADE,
    channel         VARCHAR(20) NOT NULL,
    delivery_status VARCHAR(20) NOT NULL DEFAULT 'pending',
    attempt_count   INTEGER NOT NULL DEFAULT 1,
    error_message   TEXT,
    delivered_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_job_alert_deliveries_unique UNIQUE (alert_id, job_id, channel),
    CONSTRAINT ck_job_alert_deliveries_channel CHECK (channel IN ('in_app', 'email')),
    CONSTRAINT ck_job_alert_deliveries_status CHECK (
        delivery_status IN ('pending', 'sent', 'failed', 'skipped')
    )
);

CREATE INDEX IF NOT EXISTS idx_job_alert_deliveries_user
    ON public.job_alert_deliveries (user_id, created_at DESC);

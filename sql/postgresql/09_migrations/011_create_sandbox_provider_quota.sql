-- Migration 011: Durable global SandboxAPI quota ledger and shared circuit breaker
BEGIN;

CREATE TABLE IF NOT EXISTS public.sandbox_provider_quota_counters (
    provider_name VARCHAR(64) NOT NULL,
    period_type   VARCHAR(16) NOT NULL,
    period_key    VARCHAR(32) NOT NULL,
    used_count    INTEGER     NOT NULL DEFAULT 0,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_sandbox_provider_quota_counters
        PRIMARY KEY (provider_name, period_key),
    CONSTRAINT ck_sandbox_quota_period_type
        CHECK (period_type IN ('daily', 'monthly')),
    CONSTRAINT ck_sandbox_quota_used_nonnegative
        CHECK (used_count >= 0)
);

CREATE TABLE IF NOT EXISTS public.sandbox_provider_circuit_state (
    provider_name      VARCHAR(64) PRIMARY KEY,
    circuit_open_until TIMESTAMPTZ NULL,
    last_tripped_reason TEXT       NULL,
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS public.sandbox_provider_reservations (
    reservation_id  VARCHAR(128) PRIMARY KEY,
    provider_name   VARCHAR(64)  NOT NULL,
    day_key         VARCHAR(32)  NOT NULL,
    month_key       VARCHAR(32)  NOT NULL,
    status          VARCHAR(32)  NOT NULL,
    provider_job_id VARCHAR(128) NULL,
    http_status     INTEGER      NULL,
    error_detail    TEXT         NULL,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_sandbox_reservation_status
        CHECK (status IN ('reserved', 'consumed', 'released', 'uncertain'))
);

CREATE INDEX IF NOT EXISTS idx_sandbox_reservations_provider_status
    ON public.sandbox_provider_reservations (provider_name, status, created_at DESC);

COMMIT;

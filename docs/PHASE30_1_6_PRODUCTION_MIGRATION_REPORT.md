# Phase 30.1.6 — Production Neon Migration 004 Execution Report

**Date:** 2026-12-09  
**Target Database:** `neondb` (`public` schema, `PostgreSQL 18.7`, host `ep-super-star-bbv1snip-pooler.c-15.us-east-1.aws.neon.tech`, user `neondb_owner`)  
**Migration Applied:** [004_add_experience_classification.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/004_add_experience_classification.sql)  
**Strict Scope Preserved:** Zero backfill executed, zero existing job records modified, zero ETL/workflow/Netlify/Render/env changes, zero other migrations applied, zero Git commits/pushes.

---

## 1. Pre-Migration Schema & API Findings

- **Neon Pre-Check (Read-Only):** `job_postings` contained `4,241` total / `4,241` active rows, `0` of the 7 experience-classification columns (`EXISTING_EXP_COLUMNS: []`), `0` target `CHECK` constraints, `0` `idx_job_postings_experience_active` indexes (valid or invalid), and `0` competing active sessions.
- **Deployed Render API Pre-Check:**
  - `GET /healthz` → `200` (`{"status":"ok"}`)
  - `GET /healthz/db` → `200` (`{"status":"ok","database":"connected"}`)
  - `GET /api/jobs?page=1` → `503` (`{"detail":"Job Explorer service temporarily unavailable."}`) — confirmed caused by the deployed backend querying Migration `004` columns not yet present in Neon.

---

## 2. Migration SQL Review & Approval

- All statements in [004_add_experience_classification.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/004_add_experience_classification.sql) use idempotent `ADD COLUMN IF NOT EXISTS`, guarded `DO $$ ... END $$;` constraint creation, and `CREATE INDEX CONCURRENTLY IF NOT EXISTS`.
- **Approval Received:** User explicitly approved applying Migration `004` statement-by-statement in `autocommit=True` mode (with `CREATE INDEX CONCURRENTLY` outside a transaction block).

---

## 3. Exact Statements Executed & Timestamps

Executed individually in `autocommit=True` mode on `2026-12-09`:

| # | Step | Execution Timestamp (UTC) | Duration | Result |
|---|---|---|---:|---|
| 1 | `ALTER TABLE job_postings ADD COLUMN IF NOT EXISTS experience_level VARCHAR(20) NOT NULL DEFAULT 'not_specified';` | `2026-12-09T08:22:17.645195+00:00` | `328.9 ms` | OK |
| 2 | `ALTER TABLE job_postings ADD COLUMN IF NOT EXISTS experience_classification_status VARCHAR(20) NOT NULL DEFAULT 'not_specified';` | `2026-12-09T08:22:17.977637+00:00` | `269.5 ms` | OK |
| 3 | `ALTER TABLE job_postings ADD COLUMN IF NOT EXISTS experience_required_years_min SMALLINT;` | `2026-12-09T08:22:18.246799+00:00` | `376.3 ms` | OK |
| 4 | `ALTER TABLE job_postings ADD COLUMN IF NOT EXISTS experience_required_years_max SMALLINT;` | `2026-12-09T08:22:18.623043+00:00` | `327.4 ms` | OK |
| 5 | `ALTER TABLE job_postings ADD COLUMN IF NOT EXISTS experience_classification_reason TEXT;` | `2026-12-09T08:22:18.950394+00:00` | `342.2 ms` | OK |
| 6 | `ALTER TABLE job_postings ADD COLUMN IF NOT EXISTS experience_evidence TEXT;` | `2026-12-09T08:22:19.292711+00:00` | `333.4 ms` | OK |
| 7 | `ALTER TABLE job_postings ADD COLUMN IF NOT EXISTS experience_classifier_version VARCHAR(20);` | `2026-12-09T08:22:19.626215+00:00` | `335.3 ms` | OK |
| 8 | `DO $$ ... END $$;` (add `ck_job_postings_experience_level` and `ck_job_postings_experience_status`) | `2026-12-09T08:22:19.961546+00:00` | `328.3 ms` | OK |
| 9 | `CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_job_postings_experience_active ON job_postings (experience_level, experience_classification_status) WHERE is_active = TRUE;` | `2026-12-09T08:22:20.289768+00:00` | `529.3 ms` | OK |

- **Errors & Recovery Actions:** None (`0` errors).

---

## 4. Post-Migration Database Verification

### Seven Columns Verified (`information_schema.columns`)
| Column Name | Data Type | Nullable | Default |
|---|---|---|---|
| `experience_classification_reason` | `text` | `YES` | `None` |
| `experience_classification_status` | `character varying` | `NO` | `'not_specified'::character varying` |
| `experience_classifier_version` | `character varying` | `YES` | `None` |
| `experience_evidence` | `text` | `YES` | `None` |
| `experience_level` | `character varying` | `NO` | `'not_specified'::character varying` |
| `experience_required_years_max` | `smallint` | `YES` | `None` |
| `experience_required_years_min` | `smallint` | `YES` | `None` |

### Constraints Verified (`pg_constraint`)
- `ck_job_postings_experience_level`: `CHECK (((experience_level)::text = ANY ((ARRAY['fresher'::character varying, 'internship'::character varying, 'junior'::character varying, 'mid'::character varying, 'senior'::character varying, 'not_specified'::character varying])::text[])))`
- `ck_job_postings_experience_status`: `CHECK (((experience_classification_status)::text = ANY ((ARRAY['confirmed'::character varying, 'ambiguous'::character varying, 'not_specified'::character varying])::text[])))`

### Index Validity Verified (`pg_index`)
- **Index Name:** `idx_job_postings_experience_active`
- **`indisvalid`:** `True`
- **`indisready`:** `True`
- **Definition:** `CREATE INDEX idx_job_postings_experience_active ON public.job_postings USING btree (experience_level, experience_classification_status) WHERE (is_active = true)`

### Row Distribution
- `('not_specified', 'not_specified', 4241)` — all `4,241` existing rows remain untouched at their default values.

---

## 5. Production API Verification (`https://live-tech-job-market-intelligence.onrender.com`)

| Endpoint | HTTP Status | Verified Response |
|---|---:|---|
| `GET /healthz` | `200` | `{"status":"ok"}` |
| `GET /healthz/db` | `200` | `{"status":"ok","database":"connected"}` |
| `GET /api/jobs?page=1` | `200` | Returns live paginated active jobs (`job_id: 4240`, etc.) — `503` resolved |
| `GET /api/jobs?experience_level=fresher` | `200` | `{"items":[],"total_count":0,"page":1,"page_size":20,"total_pages":0}` |
| `GET /api/jobs?experience_level=internship` | `200` | `{"items":[],"total_count":0,"page":1,"page_size":20,"total_pages":0}` |
| `GET /api/jobs?experience_level=invalid_xyz` | `422` | FastAPI validation error (`literal_error` on `experience_level`) |

---

## 6. Remaining Work (Requires Separate Approval)

1. Run a controlled, one-time backfill script using `classify_experience` to populate the 7 experience-classification columns for the `4,241` existing `job_postings` rows (so `experience_level=fresher`, `internship`, etc. return populated results).
2. Integrate `classify_experience` into the ETL pipeline for newly collected jobs.

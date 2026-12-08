# PHASE 30.0 — JOB EXPLORER: Full Architecture Audit & Production Implementation Blueprint

**Generated:** 2026-12-08  
**Repository:** `Manoharboggala2/live-tech-job-market-intelligence`  
**Mode:** Strictly Read-Only Audit & Planning (zero code, schema, workflow, or production changes made)

**Evidence Tag Legend:**  
- `[Verified existing capability]` — directly observed in repo files or read-only Neon queries  
- `[Observed limitation]` — directly observed architectural, schema, or UX gap  
- `[Proposed design]` — recommended architecture for Phase 30.1–30.7  
- `[Unverified assumption]` — external/hosting detail not directly verifiable from local files  
- `[Decision requiring approval]` — product, vendor, legal, or cost choice needing explicit sign-off

---

## 1. Executive Summary

- `[Verified existing capability]` The platform currently operates a clean decoupled stack: React/TypeScript/Vite (Netlify), FastAPI/async psycopg3 pool (Render), Neon PostgreSQL (`3,997` active jobs, `352` companies, `287` locations, `114` active skills, `18,218` `job_skills`), and automated 6-hourly ETL + daily IST snapshot GitHub Actions workflows.
- `[Observed limitation]` There is **zero** user/authentication infrastructure (`backend/requirements.txt` has no auth/JWT/OAuth/multipart/PDF/DOCX libraries; Neon has no `users` or user-workspace tables), **no** `experience_level` column on `job_postings`, **no** full-text or trigram search indexes (`GIN` / `pg_trgm`), and **no** private object storage or transactional email provider configured.
- `[Proposed design]` Evolve incrementally in 7 dependency-ordered sub-phases (**30.1 Public Job Explorer → 30.2 Auth & Profiles → 30.3 Private Resume Storage & Extraction → 30.4 Saved Jobs & Application Tracker → 30.5 Deterministic Skill Matching → 30.6 Alerts & Notifications → 30.7 Explainable Recommendations**), querying `job_postings WHERE is_active = TRUE` (never historical `fact_job_postings` snapshots) for live openings.

---

## 2. Verified Current Architecture

- `[Verified existing capability]` **Frontend:** React `18.3.1`, TypeScript `~5.6.2`, Vite `6.0.0`, Tailwind CSS `3.4.19`, `react-router-dom 6.30.6`, `lucide-react`, `recharts` (`frontend/package.json`).
- `[Verified existing capability]` **Backend:** FastAPI `>=0.115.0`, Uvicorn, Pydantic `>=2.9.0`, `pydantic-settings`, `psycopg[binary,pool]>=3.2.0`, `httpx>=0.27.0` (`backend/requirements.txt`). Pool bounds: `min=1`, `max=5`, `statement_timeout=15000ms` (`backend/app/core/config.py`).
- `[Verified existing capability]` **Database:** Neon PostgreSQL `18.7` (`neondb`, `ep-super-star-bbv1snip-pooler.c-15.us-east-1.aws.neon.tech`).
- `[Verified existing capability]` **Automation:** `.github/workflows/daily-job-collection.yml` (`0 */6 * * *`) + `.github/workflows/daily-analytics-snapshot.yml` (`30 19 * * *` / `01:00 IST`).
- `[Unverified assumption]` Render Free/Starter memory (~512 MB RAM) and Netlify static hosting tiers constrain heavy in-process ML/OCR libraries.

---

## 3. Repository Structure

`[Verified existing capability]` Top-level directories:
- `frontend/` — React SPA (`src/pages/`, `src/components/`, `src/context/`, `src/services/`, `src/utils/`, `src/types/`)
- `backend/` — FastAPI read-only analytics API (`app/api/`, `app/core/`, `app/models/`, `app/repositories/`, `app/services/`, `tests/`)
- `etl/` — Modular ingestion, validation, deduplication, `CoreLoader`, and `DailySnapshotRunner`
- `sql/postgresql/` — DDL (`01_staging`..`08_validation`, `09_migrations/`)
- `.github/workflows/` — GitHub Actions CI/CD & scheduled pipelines
- `docs/` — Phase reports and blueprints

---

## 4. Frontend Audit

- `[Verified existing capability]` **Entry & Providers:** [frontend/src/App.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/App.tsx) wraps `<Routes>` in `BackendStatusProvider` (handles Render cold-start wake-up UX) and `FiltersProvider`.
- `[Verified existing capability]` **Navigation & Layout:** [Sidebar.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/components/layout/Sidebar.tsx) links 5 pages (`/market-overview`, `/skill-explorer`, `/remote-intelligence`, `/company-intelligence`, `/data-quality`). [App.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/App.tsx#L26-L28) also defines 3 unlinked placeholder/legacy routes (`/salary-intelligence`, `/ai-career-assistant`, `/skill-gap-analyzer`).
- `[Verified existing capability]` **API Client & Resilience:** [analyticsApi.ts](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/services/analyticsApi.ts) provides `fetchJson` with cold-start timeouts (`70s`/`90s`/`100s`), idempotent GET retries (`[2000, 5000, 10000]` on `502/503/504`), in-flight deduplication, and `AbortController` support.
- `[Verified existing capability]` **Reusable UI:** `PageHeader`, `KPICard`, `ChartCard`, `DataTable`, `SearchInput`, `SkillBadge`, `FilterBar`, `GlobalFilterBar`, `LoadingState`, `ErrorState`, `EmptyState`, `DataFreshnessIndicator`.
- `[Observed limitation]` No authentication context, login/register modals or pages, protected route guards, file upload widgets, toast/notification drawer, or non-GET CSRF/credentialed request helpers exist.

### Proposed Information Architecture (Future)
- **Public Discovery (No Login):** `/jobs` (`Job Explorer`), `/jobs/:jobId` (`Job Details`), alongside existing 5 analytics pages.
- **Authenticated Workspace (`/workspace/*` or sidebar section):** `/profile` (`My Profile`), `/resume` (`My Resume`), `/saved-jobs` (`Saved Jobs`), `/applications` (`My Applications`), `/alerts` (`Job Alerts`), `/recommendations` (`Recommended Jobs`), `/settings` (`Account Settings`), `/notifications` (in-app drawer/page).

---

## 5. Backend Audit

- `[Verified existing capability]` **App & Middleware:** [backend/app/main.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/main.py) configures `CORSMiddleware` (`allow_credentials=True`, `allow_origins` from `CORS_ORIGINS`), `X-Request-ID` observability middleware, `DatabaseManager` async pool lifecycle, and `AnalyticsTTLCache` (`300s` TTL).
- `[Verified existing capability]` **Database Pattern:** `BaseRepository` (`fetch_val`, `fetch_one`, `fetch_all`, `execute`) uses parameterized raw SQL (`psycopg` `%s`), no ORM. Lazy connection provider ([analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/api/analytics.py#L37-L95)) avoids DB checkout on cache hits.
- `[Observed limitation]`
  - `allow_methods=["*"]` and `allow_headers=["*"]` with `allow_credentials=True` should be tightened before cookie-based auth.
  - No write transaction helper / unit-of-work dependency for user mutations, no rate-limiting middleware (e.g., `slowapi`/Redis/DB token bucket), no auth dependencies (`Depends(get_current_user)`), no `python-multipart` or document parsing libraries, no email SDK, and no background job worker.

---

## 6. Database Audit (Read-Only Neon Inspection)

`[Verified existing capability]` Inspected `public` schema in `neondb`:
- **Existing tables (22 objects incl. views):** `job_postings`, `companies`, `locations`, `skills`, `job_skills`, `fact_job_postings`, `bridge_job_skill`, `dim_country`, `dim_date`, `dim_employment_type`, `dim_role`, `dim_skill`, `stg_job_postings`, `etl_runs`, `etl_source_logs`, `etl_rejected_records`, `playing_with_neon`, plus 5 views (`v_active_jobs`, etc.). **Zero** user/auth/alert/bookmark tables exist.
- **Current verified counts (`job_postings`):**
  - Total / Active: **`3,997 / 3,997`** (`100%` active)
  - Non-empty `description`: **`3,997`** (`100%`)
  - Non-null `posted_date`: **`3,997`** (`100%`)
  - Non-`'Unknown'` `technology_role`: **`3,997`** (`100%`)
  - Valid `http(s)://` `job_url`: **`3,997`** (`100%`)
  - Structured salary (`salary_min` or `salary_max`): **`262`** (`6.55%`)
  - `companies`: **`352`**, `locations`: **`287`**, `skills`: **`114`**, `job_skills`: **`18,218`**
- **Existing `job_postings` constraints:** `uq_job_source (source_name, source_job_id)`, `ck_job_postings_work_mode`, `ck_job_postings_salary_*`, `ck_job_postings_job_url_scheme`, FKs to `companies(company_id)` and `locations(location_id)`.
- **Existing `job_postings` indexes:** `job_postings_pkey`, `uq_job_source`, `idx_job_postings_active_posted (is_active, posted_date DESC)`, `idx_job_postings_company_id`, `idx_job_postings_dedup_hash`, `idx_job_postings_is_remote`, `idx_job_postings_location_id`, `idx_job_postings_role`.
- `[Observed limitation]`
  1. **No `experience_level` or `min_years_experience` column** exists on `job_postings`.
  2. **No full-text (`GIN` `tsvector`) or trigram (`pg_trgm`) indexes** exist for keyword/title/company search.
  3. **No `002_add_lifecycle_tracking_columns.sql` applied yet** (`last_seen_at` exists; `consecutive_missing_runs` / `expired_at` not yet on Neon).

---

## 7. ETL & Lifecycle Integration

- `[Verified existing capability]` `daily_collection.py` runs 6-hourly (`0 */6 * * *`), deduplicates same-source (`uq_job_source`) and cross-source (`dedup_hash` with ATS precedence), preserves `first_seen_at`, updates `last_seen_at`, protects populated fields against missing incoming values, and runs with `enable_expiry=false` initially.
- `[Observed limitation]`
  - **Job Explorer MUST query `job_postings WHERE is_active = TRUE`** joined to `companies`, `locations`, `job_skills`, `skills` — **never** `fact_job_postings`, so newly collected 6-hourly jobs appear immediately and expired jobs (`is_active = FALSE`) disappear cleanly from public search while remaining intact in user `saved_jobs` / `job_applications` (marked `"Posting closed"`).
  - Job alerts evaluating "newly observed eligible jobs" should key off `job_postings.first_seen_at` (or post-collection hook/watermark cursor) so updates (`last_seen_at` refreshes) do not re-trigger alerts.

---

## 8. Existing Reusable Capabilities

`[Verified existing capability]` Directly reusable without duplication:
- **Backend:** `Settings` (`SecretStr`), `DatabaseManager` pool, `BaseRepository`, `AnalyticsTTLCache`, `request_observability_middleware`, `redact_secrets` pattern, `AnalyticsRepository.get_filters_metadata()` (sources, work modes, employment types, countries, roles).
- **Frontend:** `fetchJson` resilience/retry layer, `GlobalFilterBar` patterns, `SkillBadge`, `SearchInput`, `LoadingState`/`ErrorState`/`EmptyState`, `DataFreshnessIndicator`.
- **Database:** Canonical `job_postings`, `companies`, `locations`, `skills` (with `aliases` JSONB!), `job_skills`.

---

## 9. Product Requirements Summary

`[Proposed design]`
- **Public (no login):** Search, multi-facet filter, sort, server-side pagination, job detail view, outbound `Apply` link (`rel="noopener noreferrer"`).
- **Authenticated:** Email+password & Google OAuth, private resume upload (PDF/DOCX), review-before-confirm extraction, transparent deterministic skill match %, saved jobs & 6-stage application tracker (`Saved`, `Interested`, `Applied`, `Interviewing`, `Rejected`, `Offer received`), email + in-app job alerts (new jobs only, deduplicated), explainable recommendations.

---

## 10. Public Job Explorer UX (`Phase 30.1`)

`[Proposed design]`
- **Search (`q`):** Keyword search across `title`, `companies.name`, `skills.name`, `locations`, and `description`.
- **Filters:** `country`, `city`, `skills` (multi-select AND/OR), `company_id`, `role`, `employment_type`, `work_mode`, `posted_within_days` (`1`, `3`, `7`, `14`, `30`), `source`, `salary_min`/`salary_currency` (only matching structured salary rows; never fabricate salary), `experience_level` *(deferred or labeled "Derived from title" only if/when reliable extraction is added)*.
- **Sorting:** `newest` (`posted_date DESC NULLS LAST, first_seen_at DESC`), `oldest`, `title_asc`, `company_asc`, `salary_desc` (`NULLS LAST`, scoped to valid structured salary).
- **Pagination & Controls:** Server-side `page` + `page_size` (default `20`, max `50`), `total_count`, `total_pages`, removable active filter chips, `Clear all`, responsive cards, detail drawer/route `/jobs/:jobId` with full description, skills, metadata, and verified outbound URL.

---

## 11. Authentication Architecture (`Phase 30.2`)

`[Proposed design]`
- **Password Hashing:** `argon2-cffi` (Argon2id) via `pwdlib` or `passlib`.
- **Sessions / Tokens:** Short-lived JWT access token (`15 min`, HS256/EdDSA) + **opaque rotating refresh token** stored as SHA-256 hash in `user_sessions` inside an **`HttpOnly`, `Secure`, `SameSite=Lax` (or `None` if cross-site Netlify↔Render with CSRF double-submit header!)** cookie.
  - `[Decision requiring approval]` Because Netlify (`netlify.app`) and Render (`onrender.com`) are different eTLD+1 domains, `SameSite=None; Secure` cookies + `X-CSRF-Token` header OR `Authorization: Bearer` with `sessionStorage`/in-memory access token + custom domain (`api.domain.com` + `domain.com`) is required. Using a custom domain or `SameSite=None; Secure` + CSRF token avoids `localStorage` JWT XSS risks.
- **Google Sign-In:** Authorization Code Flow with PKCE (`authlib` / `httpx` verifying Google OAuth `state`, `nonce`, and `id_token` via Google JWKS; links safely to existing `email` only when `email_verified == true` or via explicit user confirmation to prevent account takeover).
- **Flows & Protections:** Email verification tokens (24h TTL, hashed in DB), password reset tokens (1h TTL, single-use hashed), rate limiting on `/auth/*` (e.g., 5–10 req/min/IP+email), and locked `CORSMiddleware` methods/headers.

---

## 12. Resume Processing & Storage Architecture (`Phase 30.3`)

`[Proposed design]`
- **Storage Evaluation:** Render Free/Starter has ephemeral local disks — local disk is unsafe. Neon is unsuitable for binary blobs. Recommended private object storage: **Cloudflare R2** (S3-compatible, **10 GB/month free tier, \$0 egress fees**, private bucket, IAM-scoped presigned URLs never exposed publicly) or **AWS S3** / **Supabase Storage**. `[Decision requiring approval]` Choose R2 (lowest cost) vs S3.
- **Validation & Security:** Client consent checkbox (`consent_given_at`) required before upload/processing; max file size `5 MB`; verify MIME **and** magic bytes (`%PDF-` for PDF, `PK\x03\x04` + DOCX zip structure check); reject macros/links/encrypted/corrupt PDFs; strip EXIF/metadata on response; never log resume text or filenames with PII.
- **Extraction Pipeline:**
  - Libraries: `pypdf` / `pdfplumber` (PDF), `python-docx` (DOCX). No OCR initially (`pytesseract`/cloud OCR deferred due to Render RAM & cost; scanned image PDFs return explicit `scanned_pdf_unsupported` status asking user for text-based PDF/DOCX).
  - Normalize extracted skills directly against `skills` (`name` + `aliases` JSONB) so profile skills share the exact canonical vocabulary as `job_skills`!
  - Persist extraction to `resume_extraction_draft` JSONB (`status = 'pending_review'`); user **must review and confirm/edit** skills, titles, and `years_experience` before updating authoritative `user_profiles` / `user_skills`.
- **Lifecycle:** Replacement marks old object key for immediate deletion from R2; account/resume deletion hard-deletes R2 object + DB metadata.

---

## 13. Skill Matching Design (`Phase 30.5`)

`[Proposed design]`
- **Deterministic, Explainable Model (No black-box ML, NOT a hiring probability):**
  - **Skill normalization:** Exact canonical `skill_id` match via `skills` + `aliases`. Related skills (e.g., `SQL` vs `PostgreSQL`, `Java` vs `JavaScript`) remain **distinct `skill_id`s**; optional future `skill_relationships` table can surface `"Related: PostgreSQL"` as informational context without giving full exact-match credit.
  - **Required vs. Preferred Separation:** Currently `job_skills` stores `(job_id, skill_id, confidence)` without `is_required` vs `is_preferred`. Initially compute against extracted job skills (weight `0.75` skill overlap + `0.15` role/title match + `0.10` work_mode/location compatibility; optional experience check when both user and job have reliable experience data), and display:
    - `match_score` (labeled `"Profile Fit Score"`, never `"Hiring Probability"`)
    - `matching_skills[]`, `missing_skills[]`, `experience_compatibility` (`match` / `stretch` / `not_specified`), and human-readable `explanation`.

---

## 14. Saved Jobs & Application Tracking (`Phase 30.4`)

`[Proposed design]`
- Tables `saved_jobs` and `job_applications` scoped strictly by `WHERE user_id = :current_user_id`.
- Allowed statuses (`CHECK` constraint): `'saved'`, `'interested'`, `'applied'`, `'interviewing'`, `'rejected'`, `'offer_received'`.
- Preserves job title/company snapshot (`job_id` FK `ON DELETE RESTRICT` or `SET NULL` with cached fallback) so users never lose application history if an external posting expires (`is_active = FALSE`).

---

## 15. Job Alerts & Notifications (`Phase 30.6`)

`[Proposed design]`
- **Criteria:** Saved filter JSON (`roles`, `skill_ids`, `country_codes`, `work_modes`, `keywords`, `min_salary`), `frequency` (`'immediate'`, `'daily'`, `'weekly'`), `channel_email`, `channel_in_app`, `is_active`.
- **New-Job Detection & Deduplication:** Alert evaluator runs **after** each successful 6-hourly collection (`first_seen_at > alert.last_evaluated_at`), inserts `(alert_id, job_id)` into `notification_deliveries` (`UNIQUE (alert_id, job_id)` prevents duplicate notifications even on retries!).
- **Email Provider:** `[Decision requiring approval]` **Resend** (3,000 emails/month free, simple REST API via `httpx`, one-click `List-Unsubscribe` header) or **Amazon SES** / **Postmark**. Retry failed deliveries up to 3 attempts with exponential backoff; store in-app notifications in `notifications` table regardless of email status.

---

## 16. Personalized Recommendations (`Phase 30.7`)

`[Proposed design]`
Deterministic weighted ranking over `job_postings WHERE is_active = TRUE`, excluding already-dismissed/applied/rejected jobs:
- Canonical `user_skills` overlap (`0..50` pts)
- Preferred `technology_role` match (`0..20` pts)
- Preferred `country_code` / `work_mode` match (`0..15` pts)
- Recency decay (`posted_date`, `0..15` pts)
- Implicit boost from `saved_jobs` skill/company affinity + negative weight from explicit `"Not interested"` feedback. Every recommendation returns top `reasons[]` (`"Matches Python, PostgreSQL + Remote preference"`).

---

## 17. Proposed Database Schema Additions

`[Proposed design]` (All additive; zero changes to existing `job_postings` uniqueness/FKs):

| Table | PK | Key Columns & Constraints | Key Indexes | Retention / Ownership |
|---|---|---|---|---|
| `users` | `user_id` (UUID/BIGSERIAL) | `email` (`UNIQUE`), `password_hash` (nullable for OAuth), `google_sub` (`UNIQUE`), `email_verified_at`, `is_active`, `created_at` | `uq_users_email`, `uq_users_google_sub` | User-owned; cascade delete on account deletion |
| `user_sessions` | `session_id` (UUID) | `user_id` FK → `users(id) ON DELETE CASCADE`, `refresh_token_hash` (`UNIQUE`), `expires_at`, `revoked_at` | `idx_sessions_user_expires` | Auto-purge expired > 30d |
| `auth_tokens` | `token_id` | `user_id` FK, `token_type` (`verify_email`/`reset_password`), `token_hash` (`UNIQUE`), `expires_at`, `used_at` | `idx_auth_tokens_hash` | Single-use; purge expired |
| `user_profiles` | `user_id` (PK/FK → `users`) | `full_name`, `headline`, `years_experience`, `preferred_roles` (JSONB), `preferred_countries` (JSONB), `preferred_work_modes` (JSONB), `updated_at` | — | 1:1 with `users` |
| `user_skills` | `user_skill_id` | `user_id` FK → `users`, `skill_id` FK → `skills`, `proficiency`, `source` (`resume_confirmed`/`manual`), `UNIQUE(user_id, skill_id)` | `idx_user_skills_user` | User-owned |
| `user_resumes` | `resume_id` | `user_id` FK → `users`, `object_key` (`UNIQUE`), `original_filename`, `mime_type`, `size_bytes`, `sha256_hash`, `processing_status` (`uploaded`/`extracting`/`pending_review`/`confirmed`/`failed`), `error_code`, `extracted_draft` (JSONB), `consent_at`, `deleted_at` | `idx_resumes_user_active` | Max 1 active per user; delete R2 object on replace/delete |
| `saved_jobs` | `saved_job_id` | `user_id` FK → `users`, `job_id` FK → `job_postings`, `created_at`, `UNIQUE(user_id, job_id)` | `idx_saved_jobs_user_created` | User-owned |
| `job_applications` | `application_id` | `user_id` FK → `users`, `job_id` FK → `job_postings`, `status` (`CHECK` 6 values), `notes`, `applied_at`, `updated_at`, `UNIQUE(user_id, job_id)` | `idx_apps_user_status` | User-owned |
| `job_alerts` | `alert_id` | `user_id` FK → `users`, `name`, `criteria` (JSONB), `frequency`, `email_enabled`, `in_app_enabled`, `is_active`, `last_evaluated_at` | `idx_alerts_active` | User-owned |
| `notifications` | `notification_id` | `user_id` FK → `users`, `alert_id` FK (nullable), `title`, `body`, `payload` (JSONB), `read_at`, `created_at` | `idx_notif_user_unread` | Purge read > 90d |
| `notification_deliveries` | `delivery_id` | `alert_id` FK → `job_alerts`, `job_id` FK → `job_postings`, `channel` (`email`/`in_app`), `status` (`pending`/`sent`/`failed`), `attempts`, `sent_at`, `UNIQUE(alert_id, job_id, channel)` | `idx_deliveries_status` | Deduplication guard |
| `job_match_snapshots` *(optional cache)* | `match_id` | `user_id` FK, `job_id` FK, `score`, `explanation` (JSONB), `computed_at`, `UNIQUE(user_id, job_id)` | `idx_matches_user_score` | Recomputed on profile change |

**Required Index Additions on Existing `job_postings` / `companies`:**
- `CREATE EXTENSION IF NOT EXISTS pg_trgm;`
- Stored generated `tsvector` + `GIN` index on `job_postings` (`title`, `description`)
- `GIN (title gin_trgm_ops)` on `job_postings` and `GIN (name gin_trgm_ops)` on `companies`
- Composite `(is_active, technology_role, work_mode, posted_date DESC)` on `job_postings`

---

## 18. Proposed API Contracts

`[Proposed design]` Reuse `/api/analytics/filters` metadata where helpful; add clean domain routers:

| Group | Method & URL | Auth | Purpose & Key Schemas | Errors |
|---|---|---|---|---|
| **Public** | `GET /api/jobs` | Public | Paginated search (`q`, `country`, `city`, `skills[]`, `company_id`, `role`, `work_mode`, `employment_type`, `posted_within_days`, `salary_min`, `sort`, `page`, `page_size`) → `items`, `total_count`, `page`, `total_pages` | `422` invalid params, `503` DB |
| **Public** | `GET /api/jobs/{job_id}` | Public | Full job detail + skills + company + location + `is_active` + `job_url` | `404` not found |
| **Public** | `GET /api/jobs/filters` | Public | Active core filter counts (`job_postings WHERE is_active = TRUE`) | `503` DB |
| **Auth** | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/google`, `POST /api/auth/refresh`, `POST /api/auth/logout`, `POST /api/auth/verify-email`, `POST /api/auth/forgot-password`, `POST /api/auth/reset-password` | Public / Refresh Cookie | Argon2id + rotating refresh cookie + CSRF + Google PKCE ID token verification | `400/401/403/409/429` |
| **User** | `GET/PUT /api/me/profile`, `PUT /api/me/skills` | Required | Authoritative profile + confirmed canonical skills | `401/422` |
| **Resume** | `POST /api/me/resume`, `GET /api/me/resume`, `POST /api/me/resume/confirm`, `DELETE /api/me/resume` | Required | `multipart/form-data` (<=5MB PDF/DOCX + consent), status polling, user review confirmation, R2 + DB delete | `400/413/415/422` |
| **Saved/Apps** | `GET/POST/DELETE /api/me/saved-jobs/{job_id}`, `GET/PUT/DELETE /api/me/applications/{job_id}` | Required | Idempotent bookmark & 6-status tracker (`user_id` scoped) | `401/404/409` |
| **Matching** | `GET /api/me/jobs/{job_id}/match`, `POST /api/me/jobs/match-batch` | Required | Deterministic `score`, `matching_skills`, `missing_skills`, `explanation` | `401/404` |
| **Alerts** | `GET/POST/PATCH/DELETE /api/me/alerts`, `GET/POST /api/me/notifications/read` | Required | Alert CRUD + in-app notification inbox & read receipts | `401/404/422` |
| **Recs** | `GET /api/me/recommendations` | Required | Explainable ranked jobs + `reasons[]` | `401` |

---

## 19. Security & Privacy Review

- **Isolation:** Every `/api/me/*` query enforces `WHERE user_id = %s` from verified session principal — never trust client-supplied `user_id`.
- **Auth & Rate Limiting:** Argon2id passwords, CSRF protection, strict `CORS` origins/headers, per-IP + per-account rate limiting on `/auth/*`, `/me/resume`, and `/me/alerts`.
- **Resume Privacy:** Private R2 bucket (zero public ACLs), no presigned URLs unless explicitly requested by authenticated owner, magic-byte + zip-bomb inspection, never log extracted text, filenames, or email PII.
- **SQL Injection:** Strict parameterized `%s` queries across all `psycopg` repositories; whitelisted `ORDER BY` mapping.
- **Indian Data Protection Obligations (DPDP Act, 2023):** *(Informational engineering guidance, not formal legal advice — `[Decision requiring approval]` legal review recommended before launch)*:
  - Resumes, names, emails, and job-application history constitute personal data.
  - Design requires explicit, itemized **consent** before resume parsing (`consent_at` timestamp), purpose limitation (career matching/alerts only), **right to correction** (user review UI), **right to erasure** (`DELETE /api/me/resume` & account deletion removing R2 + DB rows), and clear privacy notice + data-principal grievance contact.

---

## 20. Performance Strategy

- **Search & Pagination:** `GIN` `tsvector` + `pg_trgm` indexes keep `3,997–50,000+` active job queries under `< 30 ms` on Neon; use `COUNT(*) OVER()` or cached facet counts; avoid `N+1` by fetching `job_skills` in batch (`ANY(%s::bigint[])`).
- **Resume Parsing:** FastAPI `BackgroundTasks` (for `< 5 MB` text PDF/DOCX parsing takes `< 300 ms`) or lightweight worker queue if volume grows; enforce memory-bounded streaming.
- **Alert Evaluation:** Scheduled GitHub Action / Render Cron triggering authenticated internal alert-dispatch job after 6-hourly collection (`notification_deliveries` unique constraint prevents duplicate sends).

---

## 21. Testing Strategy

`[Proposed design]` Coverage matrix:
- **Public Search (`30.1`):** Keyword relevance, multi-filter combinations, SQL-injection rejection (`422`), sort orders (`NULLS LAST` salary), pagination bounds, missing fields, invalid URLs, inactive jobs excluded.
- **Auth (`30.2`):** Register, duplicate email `409`, Argon2id verify, Google PKCE mock, unverified email account-linking block, refresh rotation & reuse revocation, CSRF failure `403`, rate limit `429`.
- **Resumes (`30.3`):** Valid PDF/DOCX extraction, >5MB `413`, spoofed extension magic-byte rejection `415`, corrupt/encrypted/scanned PDF error status, consent check, review-before-confirm isolation, R2 mock delete on replace/delete.
- **Saved/Apps/Match/Alerts/Recs (`30.4–30.7`):** Cross-user IDOR `404/403` isolation, status transitions, `PostgreSQL` vs `SQL` non-equivalence assertion, duplicate alert delivery prevention, email retry + failure isolation, existing analytics regression (`32` backend + `22` frontend + `246` ETL tests).

---

## 22. File-by-File Implementation Plan

`[Proposed design]`
- **SQL (`sql/postgresql/09_migrations/`):** `003_job_explorer_search_indexes.sql` (`30.1`), `004_auth_and_profiles.sql` (`30.2`), `005_resumes.sql` (`30.3`), `006_saved_and_applications.sql` (`30.4`), `007_alerts_and_notifications.sql` (`30.6`).
- **Backend (`backend/app/`):** `api/jobs.py`, `api/auth.py`, `api/profile.py`, `api/resumes.py`, `api/workspace.py`, `api/alerts.py`, `repositories/jobs.py`, `repositories/users.py`, `services/auth.py`, `services/resume_parser.py`, `services/matching.py`, `services/alerts.py`, `services/storage.py`, `services/email.py`.
- **Frontend (`frontend/src/`):** `context/AuthContext.tsx`, `services/jobsApi.ts`, `services/authApi.ts`, `services/workspaceApi.ts`, `pages/JobExplorer.tsx`, `pages/JobDetails.tsx`, `pages/Login.tsx`, `pages/Register.tsx`, `pages/ProfilePage.tsx`, `pages/ResumePage.tsx`, `pages/SavedJobsPage.tsx`, `pages/ApplicationsPage.tsx`, `pages/AlertsPage.tsx`, `pages/RecommendationsPage.tsx`, `components/jobs/*`.

---

## 23. Sub-Phase Dependency Map & Recommended Sequencing

```
30.1 Public Job Explorer (GIN/trgm indexes, /api/jobs, /jobs UI)
  └─> 30.2 Auth & User Profiles (users, sessions, Google OAuth, /me/profile)
        ├─> 30.3 Private Resume Storage & Extraction (R2, PDF/DOCX, review UI)
        │     └─> 30.5 Deterministic Skill Matching (uses confirmed user_skills)
        ├─> 30.4 Saved Jobs & Application Tracker (uses user_id + job_id)
        │     └─> 30.7 Personalized Recommendations (uses 30.2 + 30.4 + 30.5)
        └─> 30.6 Job Alerts & Notifications (uses 30.1 filters + 30.2 users + Resend)
```

`[Proposed design]` Keep the exact 30.1 → 30.7 order (`30.4` Saved Jobs can optionally run in parallel with `30.3` once `30.2` completes).

---

## 24. Deployment & Cost Considerations

| Component | Recommended Option | Free / Low-Cost Tier | Paid Scaling Path |
|---|---|---|---|
| **Database** | Existing Neon PostgreSQL | Free tier (`0.5 GB` storage; watch `GIN` index size + `user_sessions` cleanup) | Neon Launch (~$19/mo) if >0.5 GB |
| **Object Storage** | Cloudflare R2 | **10 GB/mo free, $0 egress** | $0.015/GB-mo |
| **Email Delivery** | Resend (or AWS SES) | **3,000 emails/mo free (100/day)** | $20/mo (50k emails) or SES $0.10/1k |
| **Compute** | Existing Render + Netlify | Existing tier (lightweight `pypdf`/`python-docx`, no heavy OCR/ML) | Render Starter ($7/mo) for always-on alert worker |

---

## 25. Risks & Open Decisions Requiring Approval

1. `[Decision requiring approval]` **Auth domain / cookie strategy:** Cross-site Netlify↔Render (`SameSite=None; Secure` + CSRF) vs custom shared parent domain.
2. `[Decision requiring approval]` **Object storage vendor:** Cloudflare R2 vs AWS S3.
3. `[Decision requiring approval]` **Transactional email provider:** Resend vs Amazon SES.
4. `[Decision requiring approval]` **Experience level filtering:** Omit from `30.1` until ETL extracts reliable structured seniority/years, or expose `"Derived from title"` explicitly.
5. `[Decision requiring approval]` **Legacy unlinked frontend routes:** Deprecate/replace `/ai-career-assistant` and `/skill-gap-analyzer` in `App.tsx` with Phase 30 workspace routes.
6. `[Decision requiring approval]` **DPDP Act privacy notice & legal sign-off** before enabling resume uploads (`30.3`).

---

## 26. Acceptance Criteria

- **30.1:** Public `/jobs` returns active `job_postings` (`3,997+`) with server-side pagination, search, filters, sorting, detail view, and zero auth required; existing analytics tests remain 100% green.
- **30.2:** Email + Google Sign-In works end-to-end with Argon2id, verified emails, CSRF, and rate limiting.
- **30.3:** Private PDF/DOCX upload to R2, zero public URLs, user review required before profile confirmation, clean hard deletion.
- **30.4–30.7:** User-isolated bookmarks & 6-stage tracker, transparent deterministic match score (`SQL != PostgreSQL`), deduplicated email + in-app alerts on new jobs only, explainable recommendations.

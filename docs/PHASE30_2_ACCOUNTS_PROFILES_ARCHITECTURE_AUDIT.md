# Phase 30.2 — Accounts & Profiles: Architecture Audit & Design Blueprint

**Date:** 2026-12-09  
**Mode:** Strictly Read-Only Architecture Audit (Zero file modifications, zero migrations, zero Neon writes, zero deployments, zero Git operations).  
**Scope:** User registration, secure login/logout, user dashboard, profile management, private resume upload, text extraction, and skill review/confirmation — preserving the public Job Explorer without authentication.

---

## 1. Executive Summary & Current Baseline

- **Current Codebase Audit:**
  - **Backend ([backend/app/main.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/main.py), [requirements.txt](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/requirements.txt)):** FastAPI + `psycopg[binary,pool]` + `pydantic-settings`. Zero authentication, password hashing, JWT/session, or file-upload dependencies exist today.
  - **Frontend ([frontend/src/App.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/App.tsx)):** React 18 + TypeScript + Vite + React Router 6. All routes (`/market-overview`, `/jobs`, `/jobs/:jobId`, etc.) are public; no auth context or user workspace exists.
  - **Database (`neondb.public`, 17 tables verified read-only):** `job_postings`, `skills` (`114` active canonical skills with `aliases` JSONB), `companies`, `locations`, `job_skills`, analytics star schema, and ETL staging/log tables. **Zero** user/profile/resume tables exist.
- **Key Architectural Decisions:**
  1. **Public Job Explorer stays 100% unauthenticated** (`/jobs`, `/jobs/:jobId`, `/api/jobs*`).
  2. **Auth:** Argon2id password hashing + short-lived JWT access token (`15 min`, in-memory on frontend) + rotated `HttpOnly` refresh session stored hashed (`SHA-256`) in `user_sessions`.
  3. **Private Resume Storage:** **Cloudflare R2** (S3-compatible, 10 GB free tier, $0 egress) instead of Render local disk (Render containers are ephemeral and wiped on deploy).
  4. **Skill Reuse:** Reuse canonical `public.skills` (`114` skills + aliases) so user skills are immediately compatible with `job_skills` for Phase 30.3–30.6 matching/alerts/recommendations.

---

## 2. Architecture Diagram

```mermaid
flowchart LR
    U[Browser / React 18 SPA<br/>Netlify] -->|Public: /api/jobs*| API[FastAPI Backend<br/>Render]
    U -->|Bearer JWT + Refresh Cookie<br/>/api/auth, /api/profile, /api/resumes| API
    API -->|psycopg3 Pool| DB[(Neon PostgreSQL<br/>users, user_sessions,<br/>user_profiles, user_resumes,<br/>user_skills, skills)]
    API -->|Private S3 API<br/>No Public URLs| R2[(Cloudflare R2<br/>Private Bucket)]
    API -->|In-Memory Parse<br/>pypdf / python-docx| EXT[Text + Canonical Skill<br/>Extractor]
    EXT -->|pending_review skills| DB
```

---

## 3. Authentication Architecture

- **Cross-Origin Reality (`netlify.app` ↔ `onrender.com`):** Because frontend and backend are on different eTLD+1 domains, browsers may block third-party cookies. Using an **in-memory short-lived JWT access token (`15 min`, HS256)** in `Authorization: Bearer <token>` paired with a **`user_sessions` refresh token** (rotated on every `/api/auth/refresh`, stored as `SHA-256` hash in PostgreSQL for instant logout/revocation) ensures reliable auth and immediate session invalidation.
- **Password Security:** `argon2-cffi` (Argon2id), minimum 8-character password, never logged or returned.
- **Rate Limiting:** Per-IP & per-email sliding-window throttling on `/api/auth/register` and `/api/auth/login` (e.g. 10 requests/min).
- **Future Google OAuth (Phase 30.2.1 / 30.3):** `users.auth_provider` / `user_identities` can link Google `sub` without changing `user_id` foreign keys.

---

## 4. Proposed Database Schema (Future Migration `005`)

| Table | Purpose & Key Columns | Constraints & Indexes |
|---|---|---|
| `users` | `user_id BIGSERIAL PK`, `email VARCHAR(255) NOT NULL`, `password_hash TEXT NOT NULL`, `full_name VARCHAR(150)`, `is_active BOOLEAN DEFAULT TRUE`, `email_verified BOOLEAN DEFAULT FALSE`, `created_at`, `updated_at`, `last_login_at` | `UNIQUE (LOWER(email))` |
| `user_sessions` | `session_id UUID PK`, `user_id BIGINT FK -> users ON DELETE CASCADE`, `refresh_token_hash CHAR(64) NOT NULL`, `expires_at TIMESTAMPTZ NOT NULL`, `revoked_at TIMESTAMPTZ`, `user_agent VARCHAR(255)`, `created_at` | `UNIQUE (refresh_token_hash)`, `INDEX (user_id)` |
| `user_profiles` | `user_id BIGINT PK FK -> users ON DELETE CASCADE`, `headline VARCHAR(200)`, `years_of_experience NUMERIC(4,1)`, `experience_level VARCHAR(20)`, `preferred_role VARCHAR(100)`, `preferred_work_mode VARCHAR(20)`, `preferred_country CHAR(2)`, `preferred_city VARCHAR(100)`, `bio TEXT`, `resume_consent_given BOOLEAN DEFAULT FALSE`, `resume_consent_at TIMESTAMPTZ`, `updated_at` | `CHECK (experience_level IN ('fresher','internship','junior','mid','senior','not_specified'))`, `CHECK (years_of_experience >= 0 AND years_of_experience <= 60)` |
| `user_resumes` | `resume_id UUID PK`, `user_id BIGINT FK -> users ON DELETE CASCADE`, `original_filename VARCHAR(255)`, `content_type VARCHAR(100)`, `file_size_bytes INTEGER`, `sha256_hash CHAR(64)`, `storage_key TEXT NOT NULL`, `processing_status VARCHAR(20)`, `processing_error TEXT`, `extracted_experience_years NUMERIC(4,1)`, `is_current BOOLEAN DEFAULT TRUE`, `created_at`, `deleted_at` | `CHECK (file_size_bytes > 0 AND file_size_bytes <= 5242880)`, `CHECK (processing_status IN ('pending','processing','completed','failed'))`, `INDEX (user_id, is_current)` |
| `user_skills` | `user_skill_id BIGSERIAL PK`, `user_id BIGINT FK -> users ON DELETE CASCADE`, `skill_id BIGINT FK -> skills(skill_id)`, `source VARCHAR(20)`, `status VARCHAR(20)`, `confidence NUMERIC(3,2)`, `created_at`, `updated_at` | `UNIQUE (user_id, skill_id)`, `CHECK (source IN ('resume_extracted','user_added'))`, `CHECK (status IN ('pending_review','confirmed','rejected'))` |

---

## 5. Secure Resume Upload, Storage & Extraction Workflow

1. **Consent Gate:** User must explicitly accept resume-processing consent (`resume_consent_given = TRUE`) before upload/extraction runs.
2. **Upload Validation:** Max `5 MB`, allow-list `application/pdf` and `application/vnd.openxmlformats-officedocument.wordprocessingml.document`, verify **magic bytes** (`%PDF-` for PDF; `PK\x03\x04` containing `word/document.xml` for DOCX), sanitize filename, never trust client MIME alone.
3. **Private Object Storage (Cloudflare R2):** Store under `resumes/{user_id}/{resume_id}.{ext}` in a private bucket with **no public URLs**. Deletion marks `deleted_at` and deletes the R2 object.
4. **Safe Text Extraction:** Parse in-memory using `pypdf` / `python-docx` with size/page limits (`<= 20` pages). Encrypted, corrupt, or image-only (scanned) PDFs transition cleanly to `processing_status = 'failed'` with a clear user message (no paid OCR in Phase 30.2). **Never log raw resume text.**
5. **Skill Review & Confirmation:** Match extracted text against canonical `public.skills` (`114` skills + `aliases`) and insert as `status = 'pending_review'`. Users review, add/remove, and confirm (`status = 'confirmed'`) before Phase 30.3–30.6 features consume them.

---

## 6. Proposed API Contracts

| Group | Endpoint | Auth | Purpose |
|---|---|---|---|
| **Auth** | `POST /api/auth/register` | Public | Create user + empty `user_profiles` row, return tokens |
| | `POST /api/auth/login` | Public | Verify Argon2id hash, create `user_sessions` row, return tokens |
| | `POST /api/auth/refresh` | Refresh Token | Rotate refresh token, issue new 15-min access JWT |
| | `POST /api/auth/logout` | Bearer | Revoke current `user_sessions` row |
| | `GET /api/auth/me` | Bearer | Return current user identity |
| **Profile & Dashboard** | `GET /api/profile` | Bearer | Return profile, completeness score, confirmed/pending skills |
| | `PUT /api/profile` | Bearer | Update headline, years/level, preferences, consent |
| | `PUT /api/profile/skills` | Bearer | Confirm, reject, or manually add canonical `skill_id`s |
| | `GET /api/dashboard/summary` | Bearer | Profile completeness, resume status, skill counts |
| **Resumes** | `POST /api/resumes/upload` | Bearer | Multipart upload (`consent=true`), validate, store in R2, extract skills |
| | `GET /api/resumes/current` | Bearer | Metadata + `processing_status` + `pending_review` skills (never public URL) |
| | `DELETE /api/resumes/{resume_id}` | Bearer | Ownership check (`user_id`), delete R2 object + soft/hard delete metadata |

---

## 7. Security, Privacy & Data-Retention Requirements

- **User Isolation:** Every query on `user_profiles`, `user_resumes`, `user_skills`, `user_sessions` MUST filter `WHERE user_id = <authenticated_user_id>`.
- **Zero Plaintext Secrets/PII in Logs:** Existing `SecretRedactingFilter` + explicit rule forbidding logging passwords, tokens, or resume text.
- **Retention & Deletion:** Replacing a resume deletes the prior R2 object; account deletion cascades (`ON DELETE CASCADE`) and purges R2 objects.
- **Compliance Note (Not Legal Advice):** Explicit consent, purpose limitation, and user-initiated deletion align with India's DPDP Act principles.

---

## 8. Dependencies & Integrations with Phases 30.3–30.6

- **New Backend Packages:** `argon2-cffi>=23.1.0`, `pyjwt>=2.9.0`, `python-multipart>=0.0.12`, `pypdf>=5.0.0`, `python-docx>=1.1.2`, `boto3>=1.35.0`.
- **Frontend:** Zero new packages required (React 18, React Router 6, Tailwind, Lucide).
- **Downstream Integrations:**
  - **Phase 30.3 (Saved Jobs & Applications):** `saved_jobs(user_id, job_id)` & `job_applications(user_id, job_id, status)`.
  - **Phase 30.4 (Skill Matching):** Deterministic comparison of `user_skills (status='confirmed')` vs `job_skills` (`skill_id` FK).
  - **Phase 30.5 (Job Alerts):** Uses `user_profiles` preferences + `users.email`.
  - **Phase 30.6 (Recommendations):** Uses confirmed `user_skills`, `experience_level`, and `preferred_*` fields.

---

## 9. Practical Implementation Sequence

1. **Phase 30.2.1:** Migration `005` (`users`, `user_sessions`, `user_profiles`, `user_resumes`, `user_skills`) + Auth endpoints (`/register`, `/login`, `/refresh`, `/logout`, `/me`) + Argon2id/JWT tests.
2. **Phase 30.2.2:** Profile & Skill Review APIs (`/api/profile`, `/api/profile/skills`, `/api/dashboard/summary`) + Frontend AuthContext, Login/Register pages, Profile & Dashboard UI.
3. **Phase 30.2.3:** Private R2 resume storage + `pypdf`/`python-docx` extraction + canonical skill extraction + Resume upload & skill-confirmation UI.

---

## 10. Risks & Recommendations

- **Risk 1 (Render Ephemeral Disk):** Mitigated by using Cloudflare R2 free tier (`10 GB`) rather than local container disk.
- **Risk 2 (Cross-Origin Cookies):** Mitigated by using in-memory `Authorization: Bearer` JWT + rotated refresh token.
- **Risk 3 (Scanned PDFs):** Documented cleanly as `processing_status='failed'` with user prompt to upload text-based PDF/DOCX; avoids paid OCR infrastructure.

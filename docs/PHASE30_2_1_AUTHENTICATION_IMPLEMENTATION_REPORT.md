# Phase 30.2.1 — Authentication & Database Foundation Implementation Report

**Status:** Local implementation complete and verified offline (no production Neon migration, no deployment, no Git push).

---

## 1. Files Created & Modified

### Database Migration (Local Only — Not Applied to Neon)
- `sql/postgresql/09_migrations/005_create_users_profiles_resumes.sql`

### Backend
- `backend/requirements.txt` — added `argon2-cffi>=23.1.0` and `pyjwt>=2.9.0`.
- `backend/app/core/config.py` — added JWT and cookie/rate-limit settings (`jwt_secret_key`, `jwt_access_ttl_minutes`, `jwt_refresh_ttl_days`, `auth_cookie_name`, `auth_cookie_samesite`, `auth_cookie_secure`, `auth_rate_limit_max_attempts`, `auth_rate_limit_window_seconds`).
- `backend/app/core/security.py` — Argon2id password hashing/verification, PyJWT HS256 access tokens, `generate_refresh_token` / `hash_refresh_token` (SHA-256), and `SlidingWindowRateLimiter` (`auth_rate_limiter`).
- `backend/app/models/auth.py` — Pydantic request/response schemas (`RegisterRequest`, `LoginRequest`, `RefreshRequest`, `UserResponse`, `AuthTokenResponse`, `LogoutResponse`).
- `backend/app/repositories/auth.py` — `AuthRepository` with parameterized psycopg 3 SQL for users, profiles, and refresh-token sessions.
- `backend/app/services/auth.py` — `AuthService` implementing registration, login, token refresh with rotation & replay detection, logout, and `get_current_user`.
- `backend/app/api/auth.py` — FastAPI `/api/auth` router (`register`, `login`, `refresh`, `logout`, `me`), `HttpOnly` cookie helpers, rate limiting, and `get_current_user` dependency.
- `backend/app/main.py` — registered `auth_router`.
- `backend/tests/test_auth_api.py` — offline unit and API tests for Argon2id, registration, duplicate email, login, expired access token, refresh rotation, replay detection, logout, and CORS credentials.

### Frontend
- `frontend/src/types/auth.ts` — TypeScript auth types.
- `frontend/src/services/authApi.ts` — Axios/fetch client using `withCredentials: true` and in-memory bearer tokens (never `localStorage`).
- `frontend/src/context/AuthContext.tsx` — `AuthProvider`, `useAuth`, `useOptionalAuth` with in-memory access token storage and silent session restoration via `/api/auth/refresh`.
- `frontend/src/components/auth/ProtectedRoute.tsx` — route guard redirecting unauthenticated users to `/login`.
- `frontend/src/pages/LoginPage.tsx` — sign-in form with generic error handling.
- `frontend/src/pages/RegisterPage.tsx` — registration form.
- `frontend/src/App.tsx` — wrapped application in `AuthProvider` and registered `/login` and `/register` while keeping `/jobs` and `/jobs/:jobId` public.
- `frontend/src/components/layout/TopNav.tsx` — displays authenticated user / Sign out or Sign in link via `useOptionalAuth()`.
- `frontend/src/context/AuthContext.test.tsx` — Vitest integration tests for `AuthContext`, `ProtectedRoute`, and `LoginPage`.

---

## 2. Database Migration 005 Design

`sql/postgresql/09_migrations/005_create_users_profiles_resumes.sql` prepares five tables for Phase 30.2:

1. `public.users` — UUID PK, unique normalized email, `password_hash` (no plaintext passwords), `full_name`, `is_active`, `email_verified`, `created_at`, `updated_at`, `last_login_at`.
2. `public.user_sessions` — UUID PK, FK to `users`, `refresh_token_hash` (SHA-256), `expires_at`, `revoked_at`, `replaced_by_session_id`, `user_agent`, `ip_address`, `created_at`.
3. `public.user_profiles` — UUID PK, 1:1 FK to `users`, profile metadata and timestamps.
4. `public.user_resumes` — UUID PK, FK to `users`, private storage key metadata, file validation fields, consent/extraction status, and timestamps.
5. `public.user_skills` — UUID PK, FK to `users` and `BIGINT` FK to `public.skills(skill_id)` (matching the verified Neon `BIGINT` primary key on `public.skills`), supporting `pending_review`, `confirmed`, and `rejected` skill states.

> **Production status:** Migration `005` has **not** been executed against Neon PostgreSQL.

---

## 3. API Contracts

| Endpoint | Auth Required | Behavior |
|---|---|---|
| `POST /api/auth/register` | Public (rate-limited) | Validates email/password, hashes password with Argon2id, creates user + profile + session, sets `HttpOnly` refresh cookie, returns `201` with `AuthTokenResponse`. Returns `409` on duplicate email. |
| `POST /api/auth/login` | Public (rate-limited) | Verifies Argon2id password hash, updates `last_login_at`, creates session, sets `HttpOnly` refresh cookie, returns `200` with `AuthTokenResponse`. Returns generic `401` (`"Invalid email or password."`) on failure. |
| `POST /api/auth/refresh` | Refresh cookie or body fallback | Reads `ltj_refresh_token` cookie (or `RefreshRequest.refresh_token` fallback), validates non-revoked/unexpired session, rotates refresh token (`rotate_session`), returns new access token & rotated cookie. On reuse of a revoked token, revokes **all** sessions for that user and returns `401`. |
| `POST /api/auth/logout` | Refresh cookie or body fallback | Revokes the matching session in `user_sessions` and clears the refresh cookie. |
| `GET /api/auth/me` | `Authorization: Bearer <access_token>` | Decodes HS256 JWT access token and returns the active `UserResponse`, or `401` if missing/expired/invalid. |

---

## 4. Cross-Origin Security (Netlify Frontend ↔ Render Backend)

- **CORS:** Configured with explicit allowed origins and `allow_credentials=True` (`test_cors_allows_credentials_for_configured_origin` verified `access-control-allow-origin: http://localhost:5173` and `access-control-allow-credentials: true`).
- **Refresh Cookies:** `HttpOnly` cookie (`ltj_refresh_token`) uses `SameSite=None; Secure` when `secure=True` (production HTTPS across `*.netlify.app` and `onrender.com`), falling back to `SameSite=Lax` for local HTTP development (`secure=False`).
- **Third-Party Cookie Fallback:** Because strict browser privacy modes (e.g., Safari ITP or Chrome third-party cookie blocking) can block cross-site cookies between Netlify and Render, `RefreshRequest` also supports an explicit `refresh_token` body fallback when the cookie is absent.
- **No `localStorage` Refresh/Access Persistence:** Access tokens are kept strictly in React memory (`AuthContext`), never written to `localStorage`.
- **Replay Detection & Rate Limiting:** Reusing a rotated/revoked refresh token immediately revokes all active sessions for the user (`revoke_all_user_sessions`). `SlidingWindowRateLimiter` protects `/register` and `/login` in-memory per process.

---

## 5. Verification Results

- **Backend (`python -m compileall backend\app -q` + `pytest backend\tests -v`):**
  - `46 passed` in `2.45s` (`test_auth_api.py` + all existing analytics, jobs, database config, experience classifier, health, and resilience tests).
- **Frontend (`npm test` via Vitest):**
  - `5 passed (5)` test files, `28 passed (28)` tests in `18.02s` (`AuthContext.test.tsx`, `analyticsApi.test.ts`, `BackendStatusContext.test.tsx`, `JobExplorer.test.tsx`, `DataFreshnessIndicator.test.tsx`).
- **Frontend Build (`npm run build` via `tsc -b && vite build`):**
  - Succeeded in `23.87s` (`2031 modules transformed`, `dist/assets/index-DVhupjfk.js 735.09 kB | gzip: 204.10 kB`).

---

## 6. Known Limitations & Next Steps (Phases 30.2.2 / 30.2.3)

1. **In-Memory Rate Limiter:** `SlidingWindowRateLimiter` is per-instance in-memory; multi-worker Render deployments should back rate limiting with Redis or an edge WAF if scaled horizontally.
2. **Migration 005 Not Applied:** `005_create_users_profiles_resumes.sql` must be reviewed and applied to Neon before deploying Phase 30.2 backend routes to Render.
3. **Production JWT Secret:** Configure a strong, unique `JWT_SECRET_KEY` environment variable on Render before production deployment.
4. **Phase 30.2.2 / 30.2.3:** Implement user profile CRUD endpoints, private resume upload (Cloudflare R2 / private storage), text extraction, and user skill review (`pending_review` → `confirmed` / `rejected`).

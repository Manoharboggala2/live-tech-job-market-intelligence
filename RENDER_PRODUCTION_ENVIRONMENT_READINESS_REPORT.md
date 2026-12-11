# Render Production Environment Readiness Report

**Status:** Configuration audited; ready for operator review before updating Render environment variables and deploying Releases 30.2–30.6.  
**Restrictions Honored:** No secret values printed, no Render settings modified, no deployments or Git pushes performed.

---

## 1. Key Findings Summary

1. **Exact JWT Signing Secret Variable:** `JWT_SECRET_KEY` (`Settings.jwt_secret_key: SecretStr | None`). When `APP_ENV=production`, `backend/app/core/security.py` raises `RuntimeError("JWT_SECRET_KEY must be configured in production.")` if `JWT_SECRET_KEY` is missing or empty.
2. **Hardcoded / Committed Secrets Check:** Zero production secrets are hardcoded in `backend/app/` or committed in Git (`git ls-files` includes `.env.example` and `frontend/.env.example` with placeholders only).
3. **Generating a Strong Unique JWT Secret:** Generate directly on the operator's secure workstation or Render shell using Python's CSPRNG without logging or committing the output:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
4. **Resume Storage Configuration:** Currently uses `LocalResumeStorage` (`backend/app/services/resume_storage.py`), storing private files in `RESUME_STORAGE_DIR` (defaulting to `<system_temp>/ltj_private_resumes`). Cloudflare R2 integration is **not** implemented in code yet, so no `R2_*` variables are currently required or read. Note that Render's container filesystem is ephemeral across redeploys/restarts until a persistent `CloudflareR2ResumeStorage` adapter is added.
5. **Email Notifications:** Email delivery is controlled by `ALERT_SMTP_HOST` (in `etl/app/pipeline/alert_hook.py`). Leaving `ALERT_SMTP_HOST` unset safely disables live SMTP email sending and uses `MockEmailProvider` while keeping all in-app notifications (`user_notifications`) fully operational.
6. **CORS & Refresh Cookies:**
   - Live Render currently serves `access-control-allow-origin: https://live-tech-job-market-intelligence.netlify.app` with `access-control-allow-credentials: true`.
   - When `APP_ENV=production`, `_set_refresh_cookie()` defaults `Secure=True` and `SameSite=None` (`HttpOnly=True`, `path=/api/auth`) for cross-origin Netlify ↔ Render cookies, with body `refresh_token` fallback for browsers blocking third-party cookies.
7. **Render Dependencies (`backend/requirements.txt`):** All Releases 30.1–30.6 packages (`fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `python-dotenv`, `psycopg[binary,pool]`, `argon2-cffi`, `pyjwt`, `pypdf`, `python-docx`, `python-multipart`, `httpx`) are declared.

---

## 2. Render Environment Variable Checklist

| Variable Name | Required / Optional | Purpose | Currently Configured (Verifiable?) | Recommended Production Configuration |
|---|---|---|---|---|
| `APP_ENV` | **Required** | Enables production cookie (`Secure=True`) & strict `JWT_SECRET_KEY` enforcement | Yes (live Render running in production) | `production` |
| `DATABASE_URL` | **Required** | Neon PostgreSQL connection string (`neondb`) | Yes (`/healthz/db` returns `200`) | Existing Neon pooled URL (`sslmode=require`) |
| `CORS_ORIGINS` | **Required** | Comma-separated allowed frontend origins for credentialed CORS | Yes (verified `https://live-tech-job-market-intelligence.netlify.app`) | `https://live-tech-job-market-intelligence.netlify.app` |
| `JWT_SECRET_KEY` | **Required (New)** | HS256 signing secret for access tokens | Not verifiable externally (must be added before deploying 30.2+) | 64+ char CSPRNG value from `secrets.token_urlsafe(48)` |
| `JWT_ACCESS_TTL_MINUTES` | Optional | Access token lifetime in minutes | Default `15` | `15` (default) |
| `JWT_REFRESH_TTL_DAYS` | Optional | Refresh token & session lifetime in days | Default `14` | `14` (default) |
| `AUTH_COOKIE_NAME` | Optional | Refresh cookie name | Default `ltj_refresh_token` | `ltj_refresh_token` (default) |
| `AUTH_COOKIE_SAMESITE` | Optional | Cross-origin cookie SameSite policy | Default `none` | `none` (default for Netlify ↔ Render) |
| `AUTH_COOKIE_SECURE` | Optional | Force `Secure` cookie flag | Default `None` (auto `True` in `production`) | Leave unset or `true` |
| `AUTH_RATE_LIMIT_MAX_ATTEMPTS` | Optional | Per-IP auth attempts per window | Default `10` | `10` (default) |
| `AUTH_RATE_LIMIT_WINDOW_SECONDS` | Optional | Auth rate-limit sliding window (seconds) | Default `60` | `60` (default) |
| `RESUME_STORAGE_DIR` | Optional | Private local directory for uploaded resumes | Default `""` (`<temp>/ltj_private_resumes`) | Leave unset (ephemeral) or mount Render disk path |
| `RESUME_MAX_BYTES` | Optional | Max resume upload size in bytes | Default `5242880` (5 MB) | `5242880` (default) |
| `RESUME_MAX_PAGES` | Optional | Max PDF pages extracted | Default `25` | `25` (default) |
| `RESUME_MAX_TEXT_CHARS` | Optional | Max extracted characters | Default `200000` | `200000` (default) |
| `ALERT_SMTP_HOST` | Optional (ETL) | SMTP host for optional email alerts; unset = disabled safely | Unset (disabled) | Leave unset until live email alerts are desired |
| `ALERT_SMTP_PORT` | Optional (ETL) | SMTP port | Default `587` | `587` (only if `ALERT_SMTP_HOST` set) |
| `ALERT_SMTP_USER` | Optional (ETL) | SMTP username | Unset | Only if `ALERT_SMTP_HOST` set |
| `ALERT_SMTP_PASSWORD` | Optional (ETL) | SMTP password | Unset | Only if `ALERT_SMTP_HOST` set |
| `ALERT_FROM_EMAIL` | Optional (ETL) | Sender email address | Default `no-reply@techjobmarket.local` | Only if `ALERT_SMTP_HOST` set |
| `LOG_LEVEL` | Optional | Application log verbosity | Default `INFO` | `INFO` |

---

## 3. Next Action (Awaiting Approval)

Configure **`JWT_SECRET_KEY`** in the Render dashboard environment variables, then proceed with committing/pushing Releases 30.2–30.6 to `origin/main` to trigger Render and Netlify deployments.

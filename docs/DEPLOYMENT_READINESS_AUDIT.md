# Deployment Readiness Audit — Live Tech Job Market & Skill-Gap Intelligence Hub

**Audit Date:** 2026-12-07  
**Scope:** Read-only deployment readiness inspection (no application files modified, no deployment executed, no secrets exposed).  
**Primary Deployment Target:** Render Web Service (FastAPI backend) + Render Static Site (Vite React frontend) backed by Neon PostgreSQL.

---

## Executive Summary

The FastAPI backend in `backend/` is **deployable to Render without mandatory code changes**, provided Render is configured with the correct Root Directory (or `--app-dir backend`), `$PORT` binding, `DATABASE_URL`, and `CORS_ORIGINS`.

Key operational takeaways:
- **Zero cross-folder code coupling:** `backend/app/` has **no** imports from `etl/`, `sql/`, or `frontend/`, and needs neither `sql/` files nor `etl/` Python modules at runtime.
- **Root-directory nuance:** Because `backend/app/main.py` and submodules import from `app.*` (not `backend.app.*`), running `uvicorn backend.app.main:app` from the repository root **fails** (`ModuleNotFoundError: No module named 'app'`). You must either set Render's **Root Directory** to `backend` or pass `--app-dir backend` (or `PYTHONPATH=backend`) from the repository root.
- **Frontend Root Directory nuance:** Repository root contains a separate [package.json](../package.json) (`@neon/config`, `@neon/env`) with no Vite build script. If deploying the React UI on Render as a Static Site, Render's **Root Directory** must be set to `frontend`, with a SPA rewrite rule (`/* -> /index.html`) because [frontend/src/main.tsx](../frontend/src/main.tsx) uses `BrowserRouter`.
- **Legacy docs drift:** Root [README.md](../README.md), [backend/README.md](../backend/README.md), and [docs/architecture/DEPLOYMENT_ARCHITECTURE.md](architecture/DEPLOYMENT_ARCHITECTURE.md) still reference Oracle Autonomous Database (`python-oracledb`) and OCI/Netlify; the live codebase uses **Neon PostgreSQL (`psycopg` v3)** and **FastAPI**.

---

## 1. Exact FastAPI Application Entry Point

- **File:** [backend/app/main.py](../backend/app/main.py)
- **Module Path (with `backend/` on `sys.path` or as working directory):** `app.main`
- **Factory Function:** `create_app()` (lines 31–50), which:
  1. Loads cached `Settings` via `get_settings()`.
  2. Instantiates `FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)`.
  3. Opens and closes the async PostgreSQL pool cleanly via `lifespan` (`await db_manager.open()` / `await db_manager.close()`).
  4. Attaches `CORSMiddleware`.
  5. Registers `health_router` ([backend/app/api/health.py](../backend/app/api/health.py)) and `analytics_router` ([backend/app/api/analytics.py](../backend/app/api/analytics.py), prefix `/api/analytics`).
- **Windows vs. Linux event loop guard:** Lines 9–10 apply `WindowsSelectorEventLoopPolicy` only when `sys.platform == "win32"`, so Linux containers on Render use the default asyncio loop cleanly.

---

## 2. FastAPI Application Instance Name

- **Module-level ASGI object:** `app` ([backend/app/main.py](../backend/app/main.py#L53): `app = create_app()`)
- **Application title & version:** `"Live Tech Job Market & Skill-Gap Intelligence API"`, version `"0.1.0"`
- **ASGI target string:** `app.main:app`

---

## 3. Backend `requirements.txt` and `pyproject.toml`

Inspected [backend/requirements.txt](../backend/requirements.txt) and [backend/pyproject.toml](../backend/pyproject.toml):

| Package | `backend/requirements.txt` | `backend/pyproject.toml` | Role |
|---|---|---|---|
| `fastapi` | `>=0.115.0` | `>=0.115.0` (`dependencies`) | Web framework / OpenAPI |
| `uvicorn[standard]` | `>=0.32.0` | `>=0.32.0` (`dependencies`) | ASGI server (`uvloop`, `httptools`) |
| `pydantic` | `>=2.9.0` | `>=2.9.0` (`dependencies`) | Data validation & response schemas |
| `pydantic-settings` | `>=2.6.0` | `>=2.6.0` (`dependencies`) | Env / `.env` config loading |
| `python-dotenv` | `>=1.0.1` | `>=1.0.1` (`dependencies`) | `.env` file support |
| `psycopg[binary,pool]` | `>=3.2.0` | `>=3.2.0` (`dependencies`) | PostgreSQL async driver, prebuilt libpq binary, `AsyncConnectionPool` |
| `pytest` | `>=7.1.0` | `>=7.1.0` (`[project.optional-dependencies].dev`) | Test runner (not needed in prod runtime) |
| `httpx` | `>=0.27.0` | `>=0.27.0` (`[project.optional-dependencies].dev`) | FastAPI `TestClient` transport (not needed in prod runtime) |

**Observations:**
1. `backend/pyproject.toml` (`name = "live-tech-job-market-backend"`, `version = "0.1.0"`, `build-backend = "setuptools.build_meta"`) cleanly separates `dependencies` from `dev` optional dependencies, whereas `backend/requirements.txt` includes `pytest` and `httpx` directly.
2. Neither file uses exact `==` version pins or a lockfile (`requirements.lock` / `uv.lock`); Render builds resolve the newest compatible releases at build time.
3. `backend/pyproject.toml` does not define `[tool.setuptools.packages.find]` to explicitly scope `app*` (and `backend/requirements.txt` installs dependencies directly without `-e .` / `pip install .`), so `app` is resolved via working directory / `--app-dir backend` / `PYTHONPATH=backend` rather than as an installed site-package.

---

## 4. Python Version Compatibility

- **Declared constraint:** `requires-python = ">=3.10"` in [backend/pyproject.toml](../backend/pyproject.toml#L9).
- **Verified local runtime:** `Python 3.10.4` (all 18 backend tests pass).
- **CI baseline:** `.github/workflows/daily-analytics-snapshot.yml` targets Python `"3.10"`.
- **Syntax floor:** [backend/app/core/config.py](../backend/app/core/config.py), [backend/app/models/analytics.py](../backend/app/models/analytics.py), and [backend/app/services/analytics.py](../backend/app/services/analytics.py) use PEP 604 union syntax (`SecretStr | None`, `date | None`, `str | None`) without `from __future__ import annotations`, so **Python 3.10 or newer is strictly required** (Python 3.9 and older will fail at import time).
- **Render runtime pinning gap:** The repository has **no** `.python-version` or `runtime.txt` file at either repo root or `backend/`. On Render, explicitly set the `PYTHON_VERSION` environment variable (e.g., `3.10.14` or `3.11.11`) rather than relying on Render's shifting default Python version.

---

## 5. Database Connection Configuration

Inspected [backend/app/core/database.py](../backend/app/core/database.py) and [backend/app/core/config.py](../backend/app/core/config.py):

- **Driver & pooling:** Uses `psycopg` (v3) with `psycopg_pool.AsyncConnectionPool` managed by `DatabaseManager` (`db_manager` singleton).
- **Accepted URL schemes:** `postgresql://`, `postgres://`, `postgresql+psycopg://`. `Settings.get_normalized_database_url()` automatically rewrites `postgres://` and `postgresql+psycopg://` to `postgresql://` for `psycopg`.
- **TLS / SSL enforcement:** For any host other than `localhost`, `127.0.0.1`, or `::1`, `get_normalized_database_url()` automatically injects `sslmode=require` if not already present in the query string (compatible with Neon PostgreSQL).
- **Secret handling:** `DATABASE_URL` is stored as `pydantic.SecretStr | None` and masked via `Settings.redacted_database_url` (`postgresql://user:***@host/db`) in logs.
- **Startup resilience:** If `DATABASE_URL` is unset, `db_manager.open()` logs a warning and starts the ASGI server cleanly without opening a pool (`/healthz` stays `200`; `/healthz/db` and `/api/analytics/*` return `503`).
- **Pool sizing defaults:** `min_size=1`, `max_size=5`, `connect_timeout=10` seconds — appropriate for Neon serverless connection limits on a single Render web worker.
- **Read-only access pattern:** All 7 analytics routes in [backend/app/repositories/analytics.py](../backend/app/repositories/analytics.py) execute parameterized `SELECT` queries via `BaseRepository` (`dict_row` / scalar fetch helpers) with no ORM overhead.

---

## 6. Environment Variables Required by the Backend

From `Settings` in [backend/app/core/config.py](../backend/app/core/config.py) and [.env.example](../.env.example):

| Variable | Required in Production? | Default | Purpose / Production Notes |
|---|---|---|---|
| `DATABASE_URL` | **Yes** | `None` | Neon PostgreSQL connection string (`postgresql://...`). Required for `/healthz/db` and all `/api/analytics/*` routes. |
| `CORS_ORIGINS` | **Yes** | `http://localhost:5173` | Comma-separated list of allowed frontend origins (e.g., `https://your-frontend.onrender.com`). Default blocks deployed browsers. |
| `APP_ENV` | Recommended | `development` | Set to `production` on Render. |
| `DB_POOL_MIN_SIZE` | Optional | `1` | Minimum pooled DB connections (`1..20`). |
| `DB_POOL_MAX_SIZE` | Optional | `5` | Maximum pooled DB connections (`1..50`). |
| `DB_CONNECT_TIMEOUT_SECONDS` | Optional | `10` | PostgreSQL connect timeout in seconds (`1..60`). Consider `15`–`20` if Neon free-tier compute auto-suspends and needs cold wakeup time. |
| `APP_NAME` | Optional | `Live Tech Job Market & Skill-Gap Intelligence API` | FastAPI OpenAPI title. |
| `API_HOST` | Optional (local only) | `0.0.0.0` | Settings field only; Render uses `--host 0.0.0.0` in the start command. |
| `API_PORT` | Optional (local only) | `8000` | Settings field only; Render injects `$PORT`, which must be passed to `--port $PORT`. |
| `PYTHON_VERSION` | Recommended (Render platform var) | Render default | Not read by Python code; pins Render's Python build version (e.g., `3.10.14` or `3.11.11`). |

**`.env` loading behavior:** `SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore", case_sensitive=False)` reads `.env` from CWD or parent directory when present (local dev) and silently relies on OS environment variables in Render where `.env` is absent. `.gitignore` excludes `.env` and `.env.*` while keeping `.env.example`.

---

## 7. CORS Configuration

Implemented in [backend/app/main.py](../backend/app/main.py#L40-L46):

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

- `cors_origin_list` splits `CORS_ORIGINS` on `,` and strips whitespace.
- **Audit findings:**
  1. The default `http://localhost:5173` only works locally. In production, `CORS_ORIGINS` **must** match the exact deployed frontend origin(s) with scheme and **no trailing slash** (e.g., `https://live-tech-job-market.onrender.com`).
  2. Because `allow_credentials=True` is set, **do not** set `CORS_ORIGINS=*` (browsers reject wildcard `Access-Control-Allow-Origin: *` when credentials are allowed).
  3. `allow_origin_regex` is not configured, so dynamic preview subdomains (e.g., Render PR previews or Vercel preview URLs) are blocked unless explicitly listed in `CORS_ORIGINS`.

---

## 8. Health-Check Endpoints

Implemented in [backend/app/api/health.py](../backend/app/api/health.py):

| Endpoint | Behavior | HTTP Status Codes | Suitable Render Role |
|---|---|---|---|
| `GET /healthz` | Returns `{"status": "ok"}` immediately without querying PostgreSQL. | `200` always | **Recommended for Render `Health Check Path`** (avoids failing health probes during transient Neon cold starts/auto-suspend wakeups). |
| `GET /healthz/db` | Runs `SELECT 1` via `db_manager.check_connectivity()` without exposing secrets or tracebacks. | `200` (`{"status": "ok", "database": "connected"}`) or `503` (`not_configured` / `pool_not_initialized` / `connection_failed`) | Post-deploy DB readiness smoke test & uptime monitor. |

**Important:** There is **no `GET /` root route** in the FastAPI app (`GET /` returns `404 Not Found`). Render's Health Check Path must be set explicitly to `/healthz`.

---

## 9. Independent Execution from the Repository Root

Tested directly from the repository root (`c:\Users\manoh\OneDrive\Desktop\live-tech-job-market-intelligence`):

1. **Direct package path import (`backend.app.main`) — FAILS:**
   - Verified command: `python -c "import backend.app.main"`
   - Observed error: `ModuleNotFoundError: No module named 'app'` at [backend/app/main.py](../backend/app/main.py#L15) (`from app.api.analytics import router as analytics_router`).
   - Therefore `uvicorn backend.app.main:app` **will fail**.
2. **With `--app-dir backend` or `PYTHONPATH=backend` — SUCCEEDS:**
   - Verified `sys.path.insert(0, 'backend'); from app.main import app` -> loads `Live Tech Job Market & Skill-Gap Intelligence API` (`0.1.0`).
   - Verified `uvicorn.importer.import_from_string('app.main:app')` with `backend/` on `sys.path` -> succeeds.
   - `uvicorn --help` confirms `--app-dir backend` adds `backend` to the module search path (`uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT`).

---

## 10. Backend Import Dependencies Outside `backend/`

- **None.** Audited every Python module under `backend/app/`:
  - `backend/app/main.py`
  - `backend/app/api/analytics.py`, `backend/app/api/health.py`
  - `backend/app/core/config.py`, `backend/app/core/database.py`
  - `backend/app/models/analytics.py`
  - `backend/app/repositories/base.py`, `backend/app/repositories/analytics.py`
  - `backend/app/services/analytics.py`
  - All `__init__.py` package files
- Every internal import resolves strictly within `app.*`. There are **zero** imports from `etl/`, `sql/`, `frontend/`, or root files (`neon.ts`, `package.json`).

---

## 11. Runtime Dependency on `sql/` Files or `etl/` Modules

- **SQL files (`sql/`):** **Not required at runtime.** FastAPI executes embedded parameterized SQL strings in `backend/app/repositories/analytics.py` and `backend/app/core/database.py`. (`sql/` scripts are schema/seed DDL applied to Neon ahead of time, outside the API runtime.)
- **ETL Python modules (`etl/`):** **Not required at runtime** by the backend service.
- **Database-level dependency on prior ETL execution:** While the FastAPI server does not import `etl/`, its analytics SQL queries read Neon tables populated by the ETL pipeline (`fact_job_postings`, `bridge_job_skill`, `dim_skill`, `dim_country`, `dim_employment_type`, `job_postings`, `companies`, `locations`, `job_skills`, `etl_runs`, `etl_source_logs`).
  - If `fact_job_postings` has no rows, `/api/analytics/overview`, `/api/analytics/skills`, `/api/analytics/skills/{skill_id}`, `/api/analytics/locations`, and `/api/analytics/companies` return HTTP `404` (`"No analytics snapshot available."`).
  - `/healthz`, `/healthz/db`, `/api/analytics/data-quality`, and `/api/analytics/filters` still return `200` when the schema exists.

---

## 12. Exact Render Build and Start Commands

### Backend Web Service (FastAPI on Render)

Choose **one** of the two layouts below depending on how you configure Render's **Root Directory**:

#### Option A — Recommended (Render **Root Directory** = `backend`)
- **Language / Runtime:** Python 3 (`PYTHON_VERSION=3.10.14` or `3.11.11`)
- **Root Directory:** `backend`
- **Build Command:**
  ```bash
  pip install --upgrade pip && pip install -r requirements.txt
  ```
- **Start Command:**
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers
  ```
- **Health Check Path:** `/healthz`

#### Option B — Repository Root (Render **Root Directory** = blank / `.`)
- **Language / Runtime:** Python 3 (`PYTHON_VERSION=3.10.14` or `3.11.11`)
- **Root Directory:** *(leave empty)*
- **Build Command:**
  ```bash
  pip install --upgrade pip && pip install -r backend/requirements.txt
  ```
- **Start Command:**
  ```bash
  uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT --proxy-headers
  ```
- **Health Check Path:** `/healthz`

> **Do NOT run** `uvicorn backend.app.main:app` from repo root — it fails with `ModuleNotFoundError: No module named 'app'`.  
> Keep worker count at default (`1` worker) on Render Free/Starter instances alongside `DB_POOL_MAX_SIZE=5` to respect Neon connection limits and container RAM.

---

### Accompanying Frontend Static Site Notes (if deploying `frontend/` on Render)

Inspected [frontend/package.json](../frontend/package.json), [frontend/vite.config.ts](../frontend/vite.config.ts), [frontend/src/main.tsx](../frontend/src/main.tsx), and [frontend/src/services/analyticsApi.ts](../frontend/src/services/analyticsApi.ts):
- **Root Directory:** `frontend` *(mandatory — repo root [package.json](../package.json) only has `@neon/config` and `@neon/env`, no Vite `build` script)*
- **Build Command:** `npm ci && npm run build` *(executes `tsc -b && vite build`)*
- **Publish Directory:** `dist`
- **Build-Time Env Var:** `VITE_API_BASE_URL=https://<your-render-backend>.onrender.com` *(inlined into the static bundle by Vite during build, no trailing slash)*
- **Redirect / Rewrite Rule:** Source `/*` -> Destination `/index.html` (`Rewrite`), required because `frontend/src/main.tsx` uses `BrowserRouter`.

---

## 13. Missing Production Dependencies & Packaging Audit

All packages imported by `backend/app/**/*.py` were cross-checked against `backend/requirements.txt` and `backend/pyproject.toml`:

- **Missing runtime packages for current code:** **None.** Every imported third-party package (`fastapi`, `uvicorn`, `pydantic`, `pydantic_settings`, `dotenv`, `psycopg`, `psycopg_pool`) is satisfied by `backend/requirements.txt` and `backend/pyproject.toml`, and `psycopg[binary,pool]` includes prebuilt `psycopg-binary` wheels so Render does not require system `libpq-dev` / C compilation.
- **Non-blocking packaging & production hardening gaps to keep in mind:**
  1. **No `gunicorn` in `requirements.txt`:** Not needed for single-worker `uvicorn app.main:app` (recommended for Render Free/Starter), only needed if scaling to multi-process `gunicorn -k uvicorn.workers.UvicornWorker`.
  2. **No `.python-version` or `runtime.txt`:** Pin `PYTHON_VERSION` in Render dashboard (or add `.python-version` later) to prevent surprises when Render changes its default Python version.
  3. **Unpinned dependency ranges (`>=`):** `backend/requirements.txt` allows floating upgrades across builds (for example, local Python currently resolves `fastapi==0.162.5` while `requirements.txt` specifies `fastapi>=0.115.0`). Consider generating pinned production constraints once stabilized.
  4. **Dev dependencies in `requirements.txt`:** `pytest` and `httpx` are installed in production if building from `backend/requirements.txt` (harmless, slightly larger slug; alternatively `pip install .` from `backend/pyproject.toml` installs only runtime deps if `[tool.setuptools.packages.find]` is added later).
  5. **No `email-validator` or `python-multipart`:** Not needed today because the backend exposes read-only `GET` JSON endpoints with no `EmailStr` fields or form/file uploads.

---

## Verification Evidence (Offline Checks Executed During Audit)

- `backend` test suite (`python -m pytest -v` inside `backend/`, mocked DB/repo): **18 passed** in `4.23s` (`test_analytics_api.py`, `test_database_config.py`, `test_health_and_dependencies.py`).
- Root import test (`python -c "import backend.app.main"` from repo root): failed as expected with `ModuleNotFoundError: No module named 'app'`.
- App-dir import test (`sys.path.insert(0, 'backend'); from uvicorn.importer import import_from_string; import_from_string('app.main:app')`): succeeded, loaded `Live Tech Job Market & Skill-Gap Intelligence API`.
- Exposed routes verified in source:
  - Health: `GET /healthz`, `GET /healthz/db`
  - Analytics: `GET /api/analytics/overview`, `GET /api/analytics/skills`, `GET /api/analytics/skills/{skill_id}`, `GET /api/analytics/locations`, `GET /api/analytics/companies`, `GET /api/analytics/data-quality`, `GET /api/analytics/filters`
  - OpenAPI: `/docs`, `/redoc`, `/openapi.json`

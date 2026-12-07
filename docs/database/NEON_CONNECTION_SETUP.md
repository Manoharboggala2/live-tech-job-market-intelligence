# Neon PostgreSQL Connection Setup

This guide describes how the FastAPI backend connects securely to **Neon PostgreSQL** using environment variables.

## 1. Environment Configuration

All database credentials are loaded at runtime from environment variables via `pydantic-settings` in [backend/app/core/config.py](../../backend/app/core/config.py). Never hardcode credentials or commit `.env` files.

1. Copy the root template to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Set `DATABASE_URL` in `.env` using your Neon PostgreSQL connection string:
   ```env
   DATABASE_URL=postgresql://USER:PASSWORD@HOST.neon.tech/DBNAME?sslmode=require
   ```
3. Confirm `.env` is ignored by Git (`.gitignore` excludes `.env` and `.env.*`, while allowing `.env.example`).

## 2. Required & Optional Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DATABASE_URL` | Yes (for DB connectivity) | `None` | Neon PostgreSQL connection URI (`postgresql://...`). Remote hosts automatically receive `sslmode=require` if omitted. |
| `APP_ENV` | No | `development` | Runtime environment (`development`, `staging`, `production`). |
| `API_HOST` | No | `0.0.0.0` | FastAPI bind host. |
| `API_PORT` | No | `8000` | FastAPI bind port. |
| `CORS_ORIGINS` | No | `http://localhost:5173` | Comma-separated allowed frontend origins. |
| `DB_POOL_MIN_SIZE` | No | `1` | Minimum connections in `AsyncConnectionPool`. |
| `DB_POOL_MAX_SIZE` | No | `5` | Maximum connections in `AsyncConnectionPool`. |
| `DB_CONNECT_TIMEOUT_SECONDS` | No | `10` | Connection timeout in seconds. |

## 3. Connection Implementation

- **Driver & Pooling**: Uses `psycopg` (v3) with `psycopg_pool.AsyncConnectionPool` managed in [backend/app/core/database.py](../../backend/app/core/database.py).
- **Secret Protection**: `DATABASE_URL` is stored as a `pydantic.SecretStr`. Diagnostic logs only emit `Settings.redacted_database_url`, which masks the password (`postgresql://user:***@host/db`).
- **Health Checks**:
  - `GET /healthz` — service liveness check.
  - `GET /healthz/db` — runs a read-only `SELECT 1` check via `db_manager.check_connectivity()` and returns `200` when connected or `503` when unconfigured/unavailable.

## 4. Local Verification (No Remote Mutations)

Run the local unit tests from `backend/`:

```bash
cd backend
python -m pytest
```

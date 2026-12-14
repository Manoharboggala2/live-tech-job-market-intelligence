# Backend (FastAPI)

FastAPI backend service for the Live Tech Job Market & Skill-Gap Intelligence Hub.

## Structure

```text
backend/
├── app/
│   ├── api/            # HTTP route handlers (health checks, upcoming analytics routes)
│   ├── core/           # Settings (DATABASE_URL, CORS) and AsyncConnectionPool manager
│   ├── models/         # Pydantic schemas (reserved)
│   ├── repositories/   # Database repositories (reserved)
│   ├── services/       # Business logic services (reserved)
│   └── main.py         # FastAPI entry point
├── tests/              # Local unit tests
├── pyproject.toml
└── requirements.txt
```

## Environment Setup

Copy the root `.env.example` to `.env` and populate `DATABASE_URL`:

```env
DATABASE_URL=postgresql://USER:PASSWORD@HOST.neon.tech/DBNAME?sslmode=require
```

See [docs/database/NEON_CONNECTION_SETUP.md](../docs/database/NEON_CONNECTION_SETUP.md) for full details.

## Local Checks & Tests

```bash
cd backend
python -m pytest
```

## Local Development Server (Windows)

Psycopg 3 async mode requires `SelectorEventLoop` on Windows. Start Uvicorn with the custom loop factory (also configured in `.vscode/launch.json`):

```bash
cd backend
uvicorn app.main:app --host 127.0.0.1 --port 8000 --loop app.core.event_loop:create_event_loop
```

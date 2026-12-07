# Live Tech Job Market & Skill-Gap Intelligence Hub

A full-stack career intelligence platform that collects technology job-market data, processes it through Python ETL pipelines into Oracle Autonomous Database, exposes analytics via FastAPI, and delivers interactive dashboards and AI-assisted career insights through a React frontend.

## Monorepo Structure

```text
live-tech-job-market-intelligence/
├── frontend/                 # React + TypeScript + Vite analytics UI
├── backend/                  # Reserved for FastAPI REST & AI service (upcoming)
├── etl/                      # Reserved for Python ETL pipelines (upcoming)
├── sql/                      # Oracle Autonomous Database DDL, constraints, indexes
├── docs/                     # Architecture, database, API, ETL, and deployment docs
│   ├── architecture/
│   ├── database/
│   ├── api/
│   ├── etl/
│   ├── deployment/
│   └── requirements/
└── .github/workflows/        # CI/CD workflow definitions (upcoming)
```

## Components

- **Frontend (`frontend/`)**: Active React 18, TypeScript, Tailwind CSS, and Recharts application featuring Market Overview, Skill Explorer, Salary Intelligence, Remote & Location Intelligence, AI Career Assistant, and Skill Gap Analyzer. See [frontend/README.md](frontend/README.md) for setup and scripts.
- **Backend (`backend/`)**: Reserved for the FastAPI application (`python-oracledb`, analytics endpoints, controlled AI Career Assistant).
- **ETL (`etl/`)**: Reserved for Python ingestion, normalization, skill extraction, and Oracle Autonomous Database loading pipelines.
- **Database (`sql/`)**: Oracle-compatible staging, core, analytics star schema, constraints, and index scripts. See [sql/README.md](sql/README.md).
- **Documentation (`docs/`)**: System architecture, data modeling, API design, security, and deployment guides.

## Getting Started (Frontend)

```bash
cd frontend
npm install
npm run dev
```

To create a production build:

```bash
cd frontend
npm run build
```

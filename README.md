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

## Career Intelligence & Weekly Learning Missions

- **Database Migration (`sql/postgresql/09_migrations/010_create_weekly_learning_missions.sql`)**: Creates 9 normalized tables (`learning_categories`, `learning_technologies`, `user_learning_preferences`, `user_learning_technologies`, `mission_templates`, `weekly_learning_plans`, `mission_assignments`, `mission_submissions`, `user_skill_evidence`) and seeds 14 categories, 13 launch technologies, and 24 curated mission templates. Apply only after explicit production review.
- **Sandbox Execution Engine**: Untrusted learner code (`python`, `javascript`, `java`) and SQL (`postgresql`, `mysql`) are never executed inside FastAPI or production Neon. Configure `SANDBOX_PROVIDER=remote_http` with `SANDBOX_API_URL` and `SANDBOX_API_KEY` (see `.env.example`) once an isolated external runner is provisioned; by default `SANDBOX_PROVIDER=none` safely reports sandbox execution as unavailable.
- **Unsupported / Upcoming Coverage**: Categories without launch technologies are marked as upcoming tracks, and skill gaps without curated mission templates report unavailable learning coverage rather than fabricated pathways.

# System Architecture Overview

## Purpose
The **Live Tech Job Market & Skill‑Gap Intelligence Hub** is a public‑facing analytics platform that enables job seekers, students, and professionals to explore technology job‑market trends, skill demand, salary insights, remote work opportunities, and personalized skill‑gap analysis.

## Users
| Role | Needs |
|------|-------|
| **Job seeker / Student** | Interactive dashboards, AI career assistant, skill‑gap recommendations |
| **Product owner** | Insight into market trends, data quality, and system health |
| **Engineering team** | Maintainable codebase, clear separation of concerns, observability |
| **Data analyst** | Access to raw and aggregated data via OAC / APEX |

## High‑Level Boundaries
```
External Job Sources → ETL → Oracle Autonomous DB → FastAPI Backend → React Frontend
           ^                     ^                     ^                     ^
       GitHub Actions          Security               API Layer            UI Layer
```

* **External Job Sources** – public APIs (Remotive, Arbeitnow, Adzuna, etc.)
* **ETL** – nightly Python pipeline that extracts, validates, normalises, de‑duplicates and extracts skills.
* **Oracle Autonomous DB** – stores raw staging tables, core canonical model and analytics star schema.
* **FastAPI Backend** – modular monolith exposing versioned REST APIs, AI orchestration and skill‑gap analysis.
* **React Frontend** – existing Vite + TS + Tailwind UI, powered by mock data now, later switched to real API.
* **GitHub Actions** – CI/CD, scheduled ETL triggers, linting and security scans.

## Component Diagram (Mermaid)
```mermaid
flowchart LR
    subgraph Ext[External Sources]
        S1[Remotive API]
        S2[Arbeitnow API]
        S3[Adzuna API]
    end
    subgraph ETL[ETL Pipeline]
        E1[Extractors]
        E2[Validator & Normalizer]
        E3[Skill Extraction]
        E4[Load to DB]
    end
    subgraph DB[Oracle Autonomous DB]
        DB1[STG_* tables]
        DB2[CORE tables]
        DB3[Analytics star schema]
    end
    subgraph BE[FastAPI Backend]
        BE1[API Layer]
        BE2[Service Layer]
        BE3[Repository Layer]
        BE4[AI Orchestrator]
    end
    subgraph FE[React Frontend]
        FE1[Dashboard UI]
        FE2[AI Career Assistant UI]
        FE3[Skill Gap Analyzer UI]
    end
    subgraph CI[GitHub Actions]
        CI1[CI pipelines]
        CI2[Scheduled ETL runs]
    end
    S1 & S2 & S3 --> E1 --> E2 --> E3 --> E4 --> DB1 --> DB2 --> DB3
    DB3 --> BE1
    BE1 --> FE1
    BE4 --> FE2
    BE1 --> FE3
    CI1 --> BE1
    CI2 --> E1
``` 

## Key Design Principles
1. **Separation of Concerns** – UI, API, business logic and data persistence are isolated.
2. **Strong Typing** – TypeScript on the front‑end; Pydantic models on the back‑end.
3. **Modular Monolith** – Single FastAPI service with clear layers, avoiding premature micro‑service complexity.
4. **Security‑by‑Design** – Least‑privilege DB accounts, CORS, input validation, and controlled AI access.
5. **Observability** – Structured logs, run‑metadata tables, health checks.
6. **Cost‑Conscious** – Leveraging Oracle Always‑Free tier where possible; no unnecessary infrastructure.
7. **Incremental Evolution** – Mock data → real API integration without breaking existing UI.

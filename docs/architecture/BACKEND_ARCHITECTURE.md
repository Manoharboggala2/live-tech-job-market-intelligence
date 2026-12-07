# Backend Architecture

## Overview
The backend is a **modular monolith** built with **FastAPI** (Python 3.11). It follows a clear layered architecture:

```
API Layer → Service Layer → Repository Layer → Database
```

* **API Layer** – request/response handling, routing, validation, OpenAPI docs, versioning (`/api/v1`).
* **Service Layer** – business logic, analytics orchestration, AI query orchestration, skill‑gap calculations.
* **Repository Layer** – thin data‑access objects, raw SQL via `python‑oracledb`, transaction management.
* **Database** – Oracle Autonomous DB (core, staging, analytics schemas).

## Folder Layout (suggested)
```
backend/
├─ app/
│   ├─ api/           # Router modules per domain (analytics, skills, ai, etc.)
│   ├─ services/      # Business logic classes/functions
│   ├─ repositories/  # SQL queries, data mappers
│   ├─ models/        # Pydantic schemas (request/response)
│   ├─ core/          # config, logging, security utils
│   └─ main.py        # FastAPI entry point
├─ tests/             # Unit & integration tests
└─ pyproject.toml
```

## Decisions Justifying This Structure
| Concern | Choice | Rationale |
|---------|--------|-----------|
| **Maintainability** | Layered monolith | Keeps codebase simple, avoids distributed‑transaction complexity while still enabling clear separation of concerns. |
| **Performance** | Direct SQL (no ORM) | FastAPI + raw SQL gives fine‑grained control for analytical queries; avoids ORM overhead on large fact tables. |
| **Extensibility** | Service‑oriented modules | New analytics or AI features can be added as separate services without affecting routing. |
| **Testing** | Dependency injection friendly | Services accept repository interfaces, enabling mock implementations for unit tests. |

## Security Controls (Backend)
* **Authentication** – JWT issued by an OAuth provider (e.g., Auth0) for protected endpoints.
* **Authorization** – scopes (`analytics:read`, `ai:query`, `skillgap:analyze`). Public dashboards are unauthenticated (read‑only) while AI/skill‑gap require auth.
* **Input Validation** – Pydantic models enforce type safety; additional sanitisation for free‑form text passed to AI.
* **CORS** – whitelist the frontend origin.
* **Rate Limiting** – per‑IP and per‑user limits via FastAPI middleware.
* **Least‑Privilege DB Users** – Separate DB credentials for ETL (write) and API (read‑only). 

## Observability (Backend)
* **Structured JSON logs** – request_id, level, message.
* **Health endpoint** – `/healthz` returns service status.
* **Metrics** – Prometheus exporter for request latency, error counts.
* **Error handling** – Global exception handler returning standardized error payloads.

The backend will evolve iteratively; additional modules (e.g., caching) can be introduced later if justified by performance tests.

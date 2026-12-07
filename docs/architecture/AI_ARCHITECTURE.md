# AI Architecture

## Goal
Provide a **controlled** AI assistant that can answer job‑market questions using only the data present in the Oracle database. The AI must never execute arbitrary SQL from an untrusted user.

## High‑Level Flow
```
User Question → Frontend POST /api/v1/assistant/query
    ↓
FastAPI endpoint validates request → AI Service
    ↓
Intent Recognition (keyword / regex based) → selects an approved analytic operation
    ↓
Parameter sanitisation & whitelist validation
    ↓
FastAPI Service builds a **parameterised** SQL query (or calls an existing analytics service)
    ↓
Database returns result set (structured JSON)
    ↓
AI Service formats a natural‑language answer using a **local LLM stub** (e.g., open‑source model) or a **template**
    ↓
Response sent back to the frontend
```

## Components
| Component | Responsibility |
|-----------|------------------|
| **API Layer** (`/assistant/query`) | Input validation, authentication (optional), rate limiting |
| **Intent Engine** | Lightweight rule‑based matcher (e.g., `skill demand`, `remote trends`, `salary by role`). No ML model at launch. |
| **Analytics Dispatcher** | Maps intent to a concrete service call (e.g., `GET /analytics/trends`). |
| **SQL Builder** | Generates **parameterised** queries; never interpolates raw user strings. |
| **Result Formatter** | Turns raw rows into a concise JSON payload for the AI to embed. |
| **Answer Generator** | Uses a deterministic template language (Jinja) or a small local LLM to produce a human‑readable answer. |
| **Safety Guard** | Checks that generated SQL does not exceed allowed tables/columns; enforces row‑limit (e.g., max 1000 rows). |

## Supported Question Categories
1. **Skill demand** – "What are the top cloud skills in Germany?"
2. **Remote trends** – "How has remote hiring changed over the last 12 months?"
3. **Salary insights** – "Average salary for Data Engineer in the US."
4. **Role popularity** – "Which technology roles are most advertised this quarter?"
5. **General overview** – "Give me a summary of the current job market."

### Unsupported / Rejected
* Direct data‑dump requests (e.g., "show all rows from JOB_POSTINGS").
* Personal data queries.
* Requests that require external knowledge beyond the dataset.

## Security Controls
* **Authentication** – optional JWT; public endpoints are read‑only and rate‑limited.
* **Input sanitisation** – only allow predefined filter fields; reject unknown keys.
* **SQL Whitelisting** – the SQL builder only accesses views within the `analytics` schema.
* **Row limits** – cap result sets to 500 rows; larger requests must be paginated.
* **Model costs** – if a cloud LLM is used later, enforce per‑user quotas.

## Extensibility
* New intents can be added by extending the rule‑set and mapping to existing analytics services.
* If Oracle **Select AI** becomes available, it can replace the template‑based answer generator but must still respect the same safety guard.

## Failure Modes & Mitigations
| Failure | Impact | Mitigation |
|---------|--------|------------|
| Intent not recognised | User receives generic fallback answer | Provide helpful hint list of supported question types |
| Analytics service error | No data returned | Return error payload with `error.code="ANALYTICS_FAILURE"` |
| LLM service outage | No natural‑language answer | Return structured data only, with a warning |

The AI architecture remains **backend‑centric**; the frontend simply displays the answer and any data visualisations returned.

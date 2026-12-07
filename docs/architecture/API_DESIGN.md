# API Design

## Versioning
All endpoints are versioned under `/api/v1/`. Future major versions will use `/api/v2/` etc.

## Conventions
* **Pagination** – `page` (default 1) and `page_size` (default 20). Responses contain `total`, `page`, `page_size`, `records`.
* **Filtering** – common query parameters: `start_date`, `end_date`, `country`, `technology_role`, `remote`, `employment_type`.
* **Sorting** – `sort_by` and `sort_order` (`asc`/`desc`).
* **Error Model** – `{ "error": { "code": "string", "message": "...", "details": [] } }` with proper HTTP status codes.

## Endpoint Catalogue
| Category | Method | Path | Purpose | Params / Body |
|----------|--------|------|---------|---------------|
| **Analytics** | GET | `/api/v1/analytics/overview` | Global KPIs (total postings, remote share, top countries). | filter query params |
| | GET | `/api/v1/analytics/trends` | Monthly time‑series of total vs remote postings. | `start_date`, `end_date`, optional `role`, `country` |
| | GET | `/api/v1/analytics/roles` | Distribution of postings by technology role. | `start_date`, `end_date`, `country` |
| | GET | `/api/v1/analytics/countries` | Postings per country. | `start_date`, `end_date` |
| | GET | `/api/v1/analytics/remote` | Remote vs on‑site breakdown over time. | `start_date`, `end_date` |
| **Skills** | GET | `/api/v1/skills` | List canonical skills (paginated). | `search`, `page`, `page_size` |
| | GET | `/api/v1/skills/demand` | Top‑N demanded skills with counts. | `top_n`, `start_date`, `end_date`, `role` |
| | GET | `/api/v1/skills/{skill_id}` | Detail for a single skill (aliases, category). | – |
| | GET | `/api/v1/skills/{skill_id}/related` | Skills co‑mentioned with the given skill. | `top_n` |
| | GET | `/api/v1/skills/trends` | Demand trend for a skill over time. | `skill_id`, `start_date`, `end_date` |
| **Salary** | GET | `/api/v1/salary/overview` | Median/average salary across all postings. | `currency`, `start_date`, `end_date` |
| | GET | `/api/v1/salary/by-role` | Salary stats per technology role. | `start_date`, `end_date` |
| | GET | `/api/v1/salary/by-country` | Salary stats per country. | `start_date`, `end_date` |
| | GET | `/api/v1/salary/by-skill` | Salary impact of a particular skill. | `skill_id` |
| | GET | `/api/v1/salary/distribution` | Salary bucket distribution (e.g., 0‑50k, 50‑100k). | `currency` |
| **Jobs** | GET | `/api/v1/jobs` | Search job postings with rich filters. | all filter params, pagination |
| | GET | `/api/v1/jobs/{job_id}` | Full job detail. | – |
| **Locations** | GET | `/api/v1/locations/countries` | List countries with posting counts. | `start_date`, `end_date` |
| | GET | `/api/v1/locations/analytics` | Country‑level analytics (remote share, salary). | `country` |
| | GET | `/api/v1/locations/skills` | Top skills per country. | `country`, `top_n` |
| | GET | `/api/v1/locations/roles` | Role distribution per country. | `country` |
| **AI** | POST | `/api/v1/assistant/query` | Controlled AI query – returns answer + optional data payload. | `{ "question": "...", "filters": {…} }` |
| **Skill‑Gap** | POST | `/api/v1/skill-gap/analyze` | Analyse skill gap for a target role. | `{ "role": "...", "skills": ["..."], "country": "...", "experience_level": "...", "work_mode": "..." }` |

## Sample Contract – AI Assistant
```json
POST /api/v1/assistant/query
Content-Type: application/json

{
  "question": "What are the most in‑demand cloud skills in Germany?",
  "filters": { "country": "Germany", "start_date": "2023-01-01", "end_date": "2023-12-31" }
}
```
**Response**
```json
{
  "answer": "The top cloud‑related skills in Germany are AWS, Azure, and GCP...",
  "data": {
    "skill_counts": [{"skill":"AWS","count":1243}, {"skill":"Azure","count":987}, {"skill":"GCP","count":432}]
  }
}
```

All endpoints are documented via OpenAPI (auto‑generated from FastAPI).
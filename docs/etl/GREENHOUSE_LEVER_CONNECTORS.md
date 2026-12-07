# Greenhouse & Lever Job Source Connectors

Phase 11 & Phase 17.1 documentation for `GreenhouseConnector` and `LeverConnector` under `etl/app/connectors/`.

## 1. Official Endpoints & Access Requirements

### Greenhouse Job Board API (`GreenhouseConnector`)
- **Official Endpoint:** `GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true`
- **Authentication:** None required for public `GET` endpoints.
- **Pagination:** None; returns all published jobs for the given `board_token` in a single `{"jobs": [...], "meta": {"total": N}}` response.
- **Rate Limits & Terms:** Greenhouse does not publish a hard numeric threshold on the public Job Board API, noting requests *"may be rate limited for security and traffic reasons."* Only publicly published board data is exposed; there is no global multi-company directory.

### Lever Postings API v0 (`LeverConnector`)
- **Official Endpoint:** `GET https://api.lever.co/v0/postings/{company}?mode=json&limit={page_size}&skip={skip}` (or `api.eu.lever.co` for EU-hosted companies).
- **Authentication:** None required for public `GET` endpoints.
- **Pagination:** Offset-based via `skip` and `limit`, stopping when an empty array `[]` or fewer than `page_size` items are returned, or `max_pages_per_company` is reached.
- **Rate Limits & Terms:** ~10 req/s steady state (burst 20 req/s), returning `429` with exponential backoff required. Only publicly published postings are exposed; no global search endpoint exists.

## 2. Curated Allowlist Configuration (Phase 17.1)

Configured in [etl/app/connectors/config.py](../../etl/app/connectors/config.py) via `GreenhouseConfig`, `LeverConfig`, and `build_curated_source_settings()`:
- `GreenhouseConfig()` and `LeverConfig()` default to empty `board_tokens=[]` / `company_slugs=[]` to preserve safe opt-in defaults.
- `CURATED_GREENHOUSE_BOARD_TOKENS` (**24 verified public boards**):
  - **India / Global Engineering:** `groww`, `databricks`, `toast`
  - **Remote-First & Developer Platforms:** `gitlab`, `canonical`, `vercel`, `cockroachlabs`
  - **AI / Data / Cloud / SaaS / Fintech / Mid-Sized:** `anthropic`, `scaleai`, `datadog`, `cloudflare`, `stripe`, `mongodb`, `rubrik`, `figma`, `airtable`, `calendly`, `discord`, `reddit`, `coinbase`, `focalsystems`, `nearform`, `mitratech`, `legion`
- `CURATED_LEVER_COMPANY_SLUGS` (**13 verified public boards**):
  - **India / Global Tech:** `meesho`, `cred`, `zeta`, `paytm`, `netomi`
  - **Remote / EU / SaaS / AI & Robotics:** `airtm`, `resilinc`, `wypoon`, `spotify`, `palantir`, `zoox`, `angellist`, `outreach`
- **Controls:** `max_boards_per_run` / `max_companies_per_run` (default `20`), `timeout_seconds` (`15.0`), `max_retries` (`2`), `backoff_base_seconds` (`1.0`), `min_request_interval_seconds` (`1.0`), Lever `page_size` (`50`) and `max_pages_per_company` (`5`).

### Adding Companies or Disabling Sources
- **Add a company:** Verify the public board returns `200 OK` with active jobs (`boards-api.greenhouse.io/v1/boards/{token}/jobs` or `api.lever.co/v0/postings/{slug}?mode=json&limit=5`), then append the lowercase token/slug to `CURATED_GREENHOUSE_BOARD_TOKENS` or `CURATED_LEVER_COMPANY_SLUGS` in `etl/app/connectors/config.py`.
- **Disable a source:** Set `include_greenhouse=False` / `include_lever=False` in `build_curated_source_settings()`, or set `enabled=False` on `GreenhouseConfig` / `LeverConfig`.

## 3. Bounded Read-Only Dry-Run Results (Phase 17.1)

Executed read-only (zero DB writes, `min_request_interval_seconds=1.0`, `<=20` jobs sampled per board/company):

| Source | Boards / Companies | Success | Total Available | Sampled | Validated | Missing Explicit `tags` | Missing Skills (Normalizer) | Missing Location (`XX`) | Missing Salary | Missing Desc |
|---|---|---|---|---|---|---|---|---|---|---|
| **Greenhouse** (`groww`, `vercel`, `gitlab`, `focalsystems`, `cockroachlabs`) | 5 | 5/5 | 392 | 80 | 80 (100%) | 80 (100%) | 26 (32.5%) | 28 (35.0%) | 80 (100%) | 0 (0%) |
| **Lever** (`meesho`, `cred`, `airtm`, `resilinc`, `wypoon`) | 5 | 5/5 | >=54 | 54 | 54 (100%) | 54 (100%) | 39 (72.2%) | 6 (11.1%) | 51 (94.4%) | 0 (0%) |

### Known Data Quality Observations
1. **Explicit `tags`/`skills` arrays are absent (`100%`):** Neither Greenhouse nor Lever payloads populated `tags`/`skills` arrays in the sampled boards. Because `CoreLoader` currently maps only explicit tags (not descriptions), loading these jobs into core before implementing Phase 17.3 taxonomy-matched description extraction would yield `0` mapped skills for ATS jobs.
2. **Employment Type:** Greenhouse board responses omit employment type (`80/80` `Unknown`), whereas Lever `categories.commitment` populated `Full-time` for `31/54` (`57.4%`) sampled jobs.
3. **Location (`XX`):** Remote-first boards (`vercel`, `gitlab`, `cockroachlabs`, `airtm`) frequently list `"Remote"` or `"Global"` without a country, mapping to `country_code = 'XX'`.
4. **Salary:** `3/14` `resilinc` Lever jobs included structured `salaryRange`; `0/80` Greenhouse jobs included structured salary fields.

## 4. Failure Isolation & Testing

- **Board/Company Isolation:** If one board/company fails with `ConnectorHttpError`, the connector logs a warning and continues remaining boards/companies.
- **Offline Tests:** Verified offline in [etl/tests/test_greenhouse_and_lever.py](../../etl/tests/test_greenhouse_and_lever.py) (`45 passed` across `etl/tests/`) using `httpx.MockTransport` and synthetic payloads.

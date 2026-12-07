# Phase 22 — Source Coverage & Connector Assessment

**Assessment Date:** `2026-12-07`  
**Mode:** Code inspection + read-only HTTP GET probes against official public JSON APIs. No database writes or unauthorized scraping performed.

---

## 1. Audit of Existing Four Connectors (`etl/app/connectors/`)

### Shared HTTP Client Audit ([http_client.py](../etl/app/connectors/http_client.py))
- `PoliteHttpClient` enforces sequential spacing (`min_request_interval_seconds`), `timeout_seconds=15.0`, `max_retries=2` (up to 3 total attempts), exponential backoff `backoff_base_seconds * (2 ** attempt)` (`1.0s`, `2.0s`), transient retries on `{429, 500, 502, 503, 504}` + transport timeouts, and honors `Retry-After` headers capped at `120.0s`. Non-retryable `4xx` errors (`401`, `403`, `404`) fail fast via `ConnectorHttpError`.
- **Scaling Gaps Identified:**
  1. **No jitter on backoff:** Under multiple boards, adding `±15%` jitter prevents synchronized retry bursts.
  2. **No per-host circuit breaker:** Inside multi-board loops (Greenhouse/Lever), if an upstream host returns repeated `429` or `5xx` responses across consecutive boards (e.g., 3 consecutive failures), the loop keeps calling remaining boards rather than stopping early cleanly as `RunCompleteness.PARTIAL`.
  3. **Synchronous per-client limiter:** Fine for single-process runs (~1–5 min runtime), provided total request count stays within GitHub Actions' 15-minute ceiling.

### Per-Connector Engineering & Live-Volume Review

| Connector | Endpoint & Config Defaults ([config.py](../etl/app/connectors/config.py)) | Pagination & Rate-Limit Behavior | Live Probe Result (`2026-12-07`) | Identified Limitations & Fixes Needed |
|---|---|---|---|---|
| **Remotive** ([remotive.py](../etl/app/connectors/remotive.py)) | `GET https://remotive.com/api/remote-jobs` (`category="software-dev"`, `limit=100`, `35.0s` min interval) | **No page/cursor pagination.** Respects strict >2 req/min limit via `35.0s` minimum spacing. Sets `RunCompleteness.CAPPED` whenever `limit` is hit/truncated, preventing expiry. | `category=software-dev` (no limit) returned `job-count = 14`, `14` rows. | Single-category default misses `data`, `devops`, `qa`; free feed volume is small (`~14–50` jobs total across categories). Require attribution link (`job_url`). |
| **Arbeitnow** ([arbeitnow.py](../etl/app/connectors/arbeitnow.py)) | `GET https://www.arbeitnow.com/api/job-board-api` (`max_pages=3`, `2.0s` min interval) | `?page=1..max_pages` (`le=20`), exits cleanly when `links.next` is null or `data` is empty. Uses `sha256` compaction (`100` chars) for long slugs. | Live feed spans **17+ pages** (`4,339` jobs observed on pages 1–17 in Phase 21.7 check). | High German non-technical listing ratio + ATS syndication (e.g., `Canonical` already appears on Greenhouse). Default `max_pages=3` forces `CAPPED` completeness, blocking expiry. |
| **Greenhouse** ([greenhouse.py](../etl/app/connectors/greenhouse.py)) | `GET https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` (`board_tokens=[]`, `max_boards_per_run=20`, `1.0s` delay) | **Unpaginated single JSON response per board.** Per-board `ConnectorHttpError` isolation marks `PARTIAL` rather than aborting remaining boards. | **24 / 24** tokens in `CURATED_GREENHOUSE_BOARD_TOKENS` returned `HTTP 200` totaling **`5,666` raw open postings**. | 1) Default `board_tokens=[]` disables connector out of the box.<br>2) `CURATED_GREENHOUSE_BOARD_TOKENS` has `24` boards vs `max_boards_per_run=20` → drops 4 boards and marks `CAPPED`.<br>3) Missing shared `<=100` char `source_job_id` compaction.<br>4) `work_mode` falls back to `unknown` whenever `location` omits `"Remote"`. |
| **Lever** ([lever.py](../etl/app/connectors/lever.py)) | `GET https://api.lever.co/v0/postings/{slug}?mode=json&limit=50&skip=N` (`company_slugs=[]`, `page_size=50`, `max_pages_per_company=5`, `1.0s` delay) | **Offset pagination (`skip` / `limit`)** per company; exits when `len(payload) < page_size`; marks `CAPPED` if `max_pages_per_company` or `max_companies_per_run` truncates. | **13 / 13** slugs in `CURATED_LEVER_COMPANY_SLUGS` returned `HTTP 200` totaling **`601+` page-1 postings** (`paytm`, `spotify`, `palantir`, `zoox` capped at 100). | 1) Default `company_slugs=[]`.<br>2) `page_size=50` doubles HTTP requests vs Lever max `100`.<br>3) No `api.eu.lever.co` host support for EU-hosted boards.<br>4) Missing shared `<=100` char `source_job_id` compaction.<br>5) Lever `lists` skill extraction was fixed in Phase 21 (`normalizer.py`). |

### Curated Existing Allowlist Probe Breakdown (`2026-12-07`)
- **Greenhouse (`24/24` HTTP 200 — `5,666` total raw):** `databricks` (`840`), `stripe` (`749`), `anthropic` (`671`), `cloudflare` (`540`), `mongodb` (`429`), `datadog` (`390`), `canonical` (`319`), `toast` (`290`), `coinbase` (`260`), `gitlab` (`230`), `rubrik` (`230`), `reddit` (`171`), `scaleai` (`160`), `figma` (`132`), `vercel` (`81`), `focalsystems` (`42`), `discord` (`32`), `legion` (`26`), `nearform` (`23`), `mitratech` (`23`), `airtable` (`9`), `groww` (`8`), `cockroachlabs` (`7`), `calendly` (`4`).
- **Lever (`13/13` HTTP 200 — `601+` page-1 raw):** `paytm` (`100+`), `spotify` (`100+`), `palantir` (`100+`), `zoox` (`100+`), `meesho` (`60`), `zeta` (`37`), `angellist` (`35`), `outreach` (`18`), `netomi` (`17`), `resilinc` (`14`), `cred` (`11`), `airtm` (`7`), `wypoon` (`2`).

> **Critical Insight:** Our existing Greenhouse + Lever connectors alone already have verified access to **`6,200+` live raw postings** without adding any scraping or paid keys — Phase 1 merely needs curated allowlists, non-technical role gating, deduplication precedence, and controlled per-run volume governance.

---

## 2. Assessment of Ashby & Additional Legitimate Job Sources

All external candidate sources are restricted strictly to **official public posting APIs or sanctioned developer feeds**. Credentialed portals or anti-bot targets (LinkedIn, Indeed, Glassdoor, Wellfound) remain strictly out of bounds.

### 2.1 Ashby Public Posting API (Tier 1 Recommendation)
- **Endpoint:** `GET https://api.ashbyhq.com/posting-api/job-board/{board_name}?includeCompensation=true`
- **Auth & Pagination:** Zero auth required (official public GET API). Returns full unpaginated `{"apiVersion": ..., "jobs": [...]}` per company board.
- **Empirical Live Probe (`2026-12-07` — 9 sample boards tested):**

| Board | HTTP Status | Total Jobs | Listed (`isListed`) | Disclosed Compensation | Disclosed Ratio |
|---|---:|---:|---:|---:|---:|
| `openai` | 200 | 887 | 887 | 683 | `77.0%` |
| `ramp` | 200 | 185 | 185 | 178 | `96.2%` |
| `notion` | 200 | 177 | 177 | 0 | `0.0%` |
| `perplexity` | 200 | 142 | 142 | *(present in payload)* | — |
| `supabase` | 200 | 83 | 83 | 0 | `0.0%` |
| `linear` | 200 | 30 | 30 | 12 | `40.0%` |
| `posthog` | 200 | 10 | 10 | *(present in payload)* | — |
| `vercel` | 200 | 0 | 0 | 0 | Migrated to Greenhouse |
| `retool` | 404 | — | — | — | Board slug invalid/moved |
| **Sample Total (7 active)** | **200** | **`1,514`** | **`1,514`** | **`873+`** | **High salary coverage** |

- **Observed JSON Fields:** `id`, `title`, `department`, `team`, `location`, `secondaryLocations`, `address`, `isRemote`, `workplaceType`, `employmentType`, `descriptionPlain`, `descriptionHtml`, `publishedAt`, `jobUrl`, `applyUrl`, `isListed`, `shouldDisplayCompensationOnJobPostings`, `compensation` (`summaryComponents[]` with `compensationType="Salary"`, `currencyCode`, `interval`, `minValue`, `maxValue`).
- **Strategic Value:**
  1. Directly fixes the current **`2.8%` salary coverage bottleneck** (`1/36` jobs) using clean, structured vendor compensation ranges (zero regex guessing).
  2. Cleanly populates `workplaceType`, `isRemote`, `employmentType`, `department`/`team`, and `publishedAt`, avoiding the `unknown` attribute gaps seen on Greenhouse/Arbeitnow.
  3. Low integration effort (`AshbyConnector` mirrors `GreenhouseConnector` + small `Normalizer` update for `compensation.summaryComponents` and `isListed` filtering).

### 2.2 Secondary / Conditional Legitimate Sources
| Source | Official Public Endpoint | Auth / Terms | Priority & Trade-Off |
|---|---|---|---|
| **SmartRecruiters Postings API** | `GET https://api.smartrecruiters.com/v1/companies/{id}/postings?limit=100&offset=N` | Keyless public GET | **Tier 2 (Post-Phase 1):** Strong European & enterprise engineering coverage; requires per-job detail requests for descriptions, increasing HTTP calls per board. |
| **Adzuna Jobs API** | `GET https://api.adzuna.com/v1/api/jobs/{country}/search/{page}` | Free eval key (`14-day` org eval; written license + UI `"Adzuna"`/`"Jobsworth"` attribution required for public use) | **Conditional Tier 2:** High multi-country salary density (`US`, `GB`, `DE`, `IN`, `CA`), but paused pending legal/attribution UI review. |
| **USAJOBS Search API** | `GET https://data.usajobs.gov/api/search` | Free API key + email `User-Agent` | **Optional Niche:** High salary coverage, US Federal IT/cyber only. |
| **Reed.co.uk API** | `GET https://www.reed.co.uk/api/1.0/search` | Free Basic-Auth key | **Optional Regional:** UK-only GBP salary supplement. |

---

## 3. Summary Recommendations Before Expansion Implementation

1. Keep **Greenhouse + Lever + Ashby + Remotive + Arbeitnow** as the Tier-1 stack (all keyless, official JSON APIs, `0` anti-bot friction).
2. Fix three existing connector hygiene gaps first:
   - Extract shared `normalize_source_job_id` (`<=100` chars) for all connectors.
   - Align `max_boards_per_run >= len(curated_list)` on controlled curated sets so `RunCompleteness.COMPLETE` can operate safely, and raise Lever `page_size` to `100` + add `api.eu.lever.co`.
   - Enforce **ATS-over-aggregator deduplication precedence** (`greenhouse` / `lever` / `ashby` > `arbeitnow` / `remotive`) before promoting hundreds of jobs from overlapping companies such as `Canonical`.

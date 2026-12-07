# Job Source Quality, Freshness & Usage Assessment

**Phase:** 10 — Pre-Ingestion Source Evaluation  
**Scope:** Documentation & terms-of-use assessment only. No live API calls, scraping, SQL execution, or code changes performed.

---

## 1. Executive Comparison Matrix

| Source | Official Access | Auth | Cost | Rate Limits | Attribution / Key Terms | Recommendation |
|---|---|---|---|---|---|---|
| **Remotive Public API** | `GET https://remotive.com/api/remote-jobs` | None | Free | Hard >2 req/min blocked; rec. <=4x/day | **Required:** link back to Remotive URL + cite Remotive; no republishing to aggregators | **Keep** (implemented) |
| **Arbeitnow Public API** | `GET https://www.arbeitnow.com/api/job-board-api` | None | Free (light use) | No published numeric cap (polite use) | Commercial/high-volume use requires agreement | **Keep** (implemented) |
| **Adzuna API** | `GET https://api.adzuna.com/v1/api/jobs/{country}/search/{page}` | `app_id` + `app_key` | Free eval; paid commercial | Dynamic per account | 14-day trial for orgs; strict "Adzuna" + "Jobsworth" branding; commercial license required | **Requires Approval** |
| **Greenhouse Job Board API** | `GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs` | None (GET) | Free | Unpublished ("may be rate limited") | Per-company `board_token` only (no global search) | **Keep (Optional Phase 11+)** |
| **Lever Postings API (v0)** | `GET https://api.lever.co/v0/postings/{company}` | None (GET) | Free | ~10 req/s steady, 20 req/s burst (`429` backoff) | Per-company slug only (no global search) | **Keep (Optional Phase 11+)** |
| **Apify Remotive Scraper** | Third-party Apify Actor | Apify Token | $0–$999/mo + ~$1.90–$21/1k jobs | Apify compute limits | Does **not** bypass Remotive's attribution/redistribution rules | **Avoid** |
| **Remote OK API** | `GET https://remoteok.com/api` | None | Free | Unpublished (polite use) | Must attribute Remote OK & link back to original URL | **Requires Approval** |
| **The Muse API (v2)** | `GET https://www.themuse.com/api/public/v2/jobs` | API Key | Free tier | Fair-use (undisclosed numeric) | Brand attribution required; server-side recommended | **Requires Approval** |
| **USAJOBS API** | `GET https://data.usajobs.gov/api/search` | Free API Key + Email UA | Free | Portal-governed | US Federal civil-service jobs only (narrow tech coverage) | **Low Priority** |

---

## 2. Detailed Source Evaluation (Facts vs. Assumptions vs. Unknowns)

### 2.1 Remotive Public API
- **Verified Facts:** Documented at `github.com/remotive-com/remote-jobs-api`; keyless `GET` returning JSON `jobs[]` (`id`, `url`, `title`, `company_name`, `category`, `tags`, `job_type`, `publication_date`, `candidate_required_location`, `salary` text, `description`). Hard block above 2 req/min; recommends <= 4x/day. Requires linking back to Remotive URL and citing Remotive; prohibits republishing to major aggregators or email harvesting.
- **Assumptions & Unknowns:** Exact SLA and freshness guarantee are **unknown** (Remotive notes jobs do not change rapidly and feeds may be cached, so freshness is observed rather than contractually guaranteed).
- **Integration Effort:** Low (already implemented in `RemotiveConnector`).

### 2.2 Arbeitnow Public API
- **Verified Facts:** Public keyless `GET` (`arbeitnow.com` EU/Germany + `arbeitnow.co.uk` UK) returning `data[]` (`slug`, `company_name`, `title`, `description`, `remote`, `url`, `tags`, `job_types`, `location`, `created_at`), `links`, and `meta`. Supports `?page=N` and `?visa_sponsorship=true|false`.
- **Assumptions & Unknowns:** Exact numeric rate limit and guaranteed update SLA are **unknown** (polite use only). Commercial redistribution requires contacting Arbeitnow.
- **Integration Effort:** Low (already implemented in `ArbeitnowConnector`).

### 2.3 Adzuna API
- **Verified Facts:** Documented at `developer.adzuna.com`; requires `app_id` & `app_key`. Covers ~16–19 countries (`us`, `gb`, `de`, `in`, `ca`, `au`, etc.) with rich salary fields, `/history`, and `/histogram`. Free evaluation key is instant, but commercial/gov/academic orgs have a 14-day trial; ongoing public/commercial use requires a written license and strict "Adzuna" + "Jobsworth" visual branding.
- **Assumptions & Unknowns:** Exact free-tier daily/monthly request cap is **unknown** until account registration; salary estimates mix employer-posted and Adzuna-predicted values unless filtered.
- **Integration Effort:** Medium (requires credential management, multi-country loop, and UI branding compliance).

### 2.4 Greenhouse Public Job Board API
- **Verified Facts:** `GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true` is keyless, official, and returns structured JSON (`id`, `title`, `updated_at`, `location`, `departments`, `offices`, `absolute_url`, `content`). Direct from company ATS → highest observed freshness.
- **Assumptions & Unknowns:** No global directory of `board_token`s; requires maintaining an explicit allowlist of target companies. Numeric rate limit is **unknown** ("may be rate limited for security and traffic reasons").
- **Integration Effort:** Low-Medium (simple JSON, requires curated company token list).

### 2.5 Lever Public Postings API (v0)
- **Verified Facts:** Keyless `GET https://api.lever.co/v0/postings/{company}?mode=json` (and EU host). Rate limit ~10 req/s steady (burst 20 req/s, `429` backoff). Returns structured JSON (`id`, `text`, `categories.location/team/commitment`, `createdAt`, `hostedUrl`, `descriptionPlain`).
- **Assumptions & Unknowns:** Like Greenhouse, requires maintaining a curated list of company slugs (no global search). Exact EU vs Global host discovery per company must be configured.
- **Integration Effort:** Low-Medium (simple JSON, requires curated company list).

### 2.6 Apify Remotive Jobs Scraper
- **Verified Facts:** Third-party community-maintained Apify actors charging $1.90–$21.00 per 1,000 results plus Apify platform credits ($0 free $5 credit, $19–$999/mo). Community actors can break when target markup/API changes.
- **Risk & Policy Note:** Using a third-party scraper **does not** bypass Remotive's Terms of Service (attribution, no aggregator redistribution, rate limits) and duplicates data already available free from Remotive's official API.

---

## 3. Project-Specific Recommendations

1. **Sources to Keep:**
   - **Remotive** & **Arbeitnow** (core baseline, keyless, already implemented with polite throttling and attribution preservation).
   - **Greenhouse** & **Lever** (recommended for a future phase using a curated, small allowlist of 10–30 well-known tech companies to add fresh, direct-from-employer US/EU postings).
2. **Sources to Avoid:**
   - **Apify Remotive Jobs Scraper** (unnecessary cost, third-party fragility, and redundant with the official free Remotive API).
3. **Sources Requiring Approval / Further Review:**
   - **Adzuna** (hold until licensing/14-day trial terms and UI branding obligations are approved).
   - **Remote OK** & **The Muse** (only add if broader coverage is needed and attribution/API-key terms are approved).
4. **Development Source & Scheduling Strategy:**
   - **Remotive:** Schedule at most **2–4 runs/day** (e.g., every 6–12 hours), single request (`limit=100`), `min_request_interval_seconds >= 35s`.
   - **Arbeitnow:** Schedule **2–4 runs/day**, capped at `max_pages=3` with `>= 2s` between pages.
   - **Greenhouse / Lever (if added):** Nightly sync (`1x/day`) over a small curated company list with `>= 1s` delay between companies.
5. **Measuring Job Freshness in Our Platform:**
   - **Posting Age:** `CURRENT_DATE - posted_date` (from source `publication_date` / `created_at`).
   - **Observation Recency:** `last_seen_at - first_seen_at` and `NOW() - last_seen_at` in `job_postings`; mark jobs unseen for **>90 days** as `is_active = FALSE` (matching `DATA_ARCHITECTURE.md`).
   - **Pipeline Lag:** Track `MAX(end_timestamp)` per `source_name` in `etl_source_logs` where `status = 'success'`.
6. **Cross-Source Duplicate Handling:**
   - **Intra-source:** Enforce strict uniqueness via `uq_job_source` on `(source_name, source_job_id)` and upsert `last_seen_at`.
   - **Cross-source:** Use `job_postings.dedup_hash` (`SHA-256` of `title | company_normalized_name | country_code | city`) as a non-blocking candidate signal. When a match occurs across sources, prefer direct ATS sources (Greenhouse/Lever) over aggregators, or retain the earliest `first_seen_at` record for analytics counts while keeping source URLs intact.

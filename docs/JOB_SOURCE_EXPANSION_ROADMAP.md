# Job Source Expansion & Reliability Roadmap (Phase 19)

**Scope:** Architecture and expansion plan only. Zero database changes, zero live ETL runs, zero workflow activations, and zero code modifications performed.

---

## 1. Phase 2 — Legitimate Source Expansion Assessment

All candidates below expose official public APIs or sanctioned developer programs. Restricted portals requiring credentialed scraping or anti-bot bypass (LinkedIn, Indeed, Glassdoor, Wellfound) are **strictly excluded**.

| Source | Endpoint / Access | Auth Required | Rate Limits | Pagination | Geography Coverage | Expected Active Tech Volume | Terms & Restrictions | Integration Complexity |
|---|---|---|---|---|---|---|---|---|
| **Greenhouse Job Board API** *(Implemented, currently unpopulated by default)* | `GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true` | None (Public GET) | Unpublished ("may be rate limited"); polite `1.0s` spacing works reliably | None (full board returned per call) | Global (Strong US, EU, UK, IN, APAC) | `1,500 – 6,000+` tech jobs across `60–150` curated tech companies *(30–50% non-tech filtered out)* | Public board display only; no automated spam/apply bots | **Low** (already built; needs allowlist curation + non-tech filter) |
| **Lever Postings API (v0)** *(Implemented, US host only)* | `GET https://api.lever.co/v0/postings/{company}` (+ EU `api.eu.lever.co`) | None (Public GET) | ~10 req/s steady, 20 req/s burst (`429` backoff) | `?mode=json&limit=100&skip=N` | Global + EU + India startups | `500 – 2,000+` tech jobs across `40–80` curated slugs | Public job display; respect `429` & EU endpoint split | **Low** (already built; needs `api.eu.lever.co` + `limit=100` + slug curation) |
| **Ashby Public Job Board API** *(High-priority new ATS)* | `GET https://api.ashbyhq.com/posting-api/job-board/{board_name}?includeCompensation=true` | None (Public GET) | Fair-use / polite `1.0s` delay; `429` backoff | None (single JSON `jobs[]` per company board) | Strong US, UK, EU remote/hybrid startups (especially AI/SaaS) | `800 – 2,500+` tech jobs across `40–100` curated AI/SaaS companies | Official public Posting API; includes structured compensation (`compensation`) when published | **Low-Medium** (single-file JSON connector mirroring `GreenhouseConnector`) |
| **SmartRecruiters Public Postings API** *(Enterprise ATS)* | `GET https://api.smartrecruiters.com/v1/companies/{companyIdentifier}/postings` | None (Public GET) | Fair-use; polite `0.5s–1.0s` delay | `?limit=100&offset=N` | Strong Global / EU / Enterprise | `400 – 1,500+` tech jobs across `20–40` curated enterprise boards | Official public Postings API; note detail endpoint needed if full description isn't in list | **Medium** (list + optional per-job detail fetch; higher HTTP count) |
| **Remotive Public API** *(Implemented)* | `GET https://remotive.com/api/remote-jobs` | None (Public GET) | **Strict:** >2 req/min blocked; rec. `<=4` runs/day | None (`category`, `limit`) | Worldwide / US / EU remote | `150 – 350` remote tech jobs (`software-dev` + `data` + `devops` + `qa`) | **Mandatory attribution link-back** (`job_url`); no aggregator redistribution | **Minimal** (already built; add multi-category spacing `>=35s`) |
| **Arbeitnow Public API** *(Implemented)* | `GET https://www.arbeitnow.com/api/job-board-api` | None (Public GET) | Polite use (`>=2s` between pages) | `?page=N` + `links.next` | Germany / UK / EU (heavy German-language mix) | `250 – 800` tech jobs after non-tech/language filtering | Commercial/high-volume redistribution requires Arbeitnow agreement | **Minimal** (already built; increase `max_pages` to `5–10` cleanly) |
| **Adzuna Jobs API** *(Conditional — License Review)* | `GET https://api.adzuna.com/v1/api/jobs/{country}/search/{page}` | `app_id` + `app_key` (Free eval key) | Dynamic per-account daily/monthly quota | `/{page}` + `results_per_page=50` | 16+ countries (`us`, `gb`, `de`, `in`, `ca`, `au`, etc.) | `1,000 – 5,000+` tech jobs with **high salary coverage** (`salary_min`/`salary_max`) | **14-day org evaluation**, written license for ongoing public/commercial use, mandatory `"Adzuna"` + `"Jobsworth"` UI branding | **Medium** (env secrets, multi-country quota budgeting, UI attribution compliance) |
| **The Muse Public API (v2)** *(Optional Supplement)* | `GET https://www.themuse.com/api/public/v2/jobs` | API Key (Free registration) | Fair-use / key-based rate limit | `?page=N&category=...` | Primarily US + global hubs | `200 – 600` tech jobs | Attribution required; sparse salary fields | **Low-Medium** |
| **USAJOBS Search API** *(Niche US Public Sector)* | `GET https://data.usajobs.gov/api/search` | Free API Key + `User-Agent` email | Portal-governed | `?Page=N&ResultsPerPage=500` | United States Federal Government only | `150 – 400` federal IT/cybersecurity roles (high salary coverage) | US citizenship requirements narrow audience; federal metadata normalization | **Medium** |
| **Reed.co.uk Public API** *(Regional UK Option)* | `GET https://www.reed.co.uk/api/1.0/search` | Free API Key (HTTP Basic Auth) | Key-based fair use | `?resultsToTake=100&resultsToSkip=N` | United Kingdom | `300 – 1,000` UK tech jobs with GBP salary ranges | UK-only scope; registration key required | **Low-Medium** |

> **Recommended Priority Tier 1 (Zero Auth / Immediate Highest Quality):** Curated **Greenhouse** + **Lever** (global + EU) + **Ashby** (includes compensation!) + tuned **Remotive** / **Arbeitnow**.  
> **Recommended Priority Tier 2 (Optional Multi-Country Salary Enrichment After Licensing Review):** **Adzuna** (only if visual branding & commercial/academic usage terms are approved) or **USAJOBS** / **The Muse**.

---

## 2. Phase 3 — Pipeline Reliability Architecture Design

### 2.1 Pagination Reliability
- **Exhaustive Cursor/Offset Guarding:** Replace arbitrary default page caps (`max_pages=3` on Arbeitnow, `max_boards=20 < 24` on Greenhouse) with **complete-board modes** for curated allowlists (`max_boards_per_run >= len(allowlist)`), while preserving hard safety ceilings against infinite pagination loops (`seen_page_tokens` / `last_payload_hash` repeat detection to break stuck API cursors).
- **Lever `page_size=100` + EU Host Support:** Increase default `page_size` from `50` to `100` (50% fewer API calls) and support per-slug host routing (`region: "us" | "eu"` -> `api.lever.co` vs `api.eu.lever.co`).
- **Remotive Multi-Category Loop:** Query `["software-dev", "data", "devops"]` sequentially with `35.0s` delay (`<2 req/min`) and deduplicate by `id` inside `RemotiveConnector`.

### 2.2 Retry, Backoff & Rate-Limit Protection
- Keep `PoliteHttpClient` backoff (`1s -> 2s -> 4s`) + `Retry-After` honoring (`max 120s`), and add **small jitter** (`±15%`) plus per-host rate limiting (`RateLimiter` keyed by hostname so Greenhouse/Lever/Ashby bursts stay isolated).
- **Circuit Breaker per Source Host:** If a host returns consecutive `429` or `5xx` errors across 3 consecutive boards, abort remaining boards for that source cleanly and mark `RunCompleteness.PARTIAL` (never crashing sibling sources, and never triggering expiry).

### 2.3 Long Source IDs (`>100` Characters)
- Extract Arbeitnow's inline `sha256` compaction into a **shared utility** `normalize_source_job_id(source_name, raw_id, max_len=100)` (`etl/app/connectors/id_utils.py`):
  - If `len(raw_id) <= 100`: preserve exact ID.
  - If `len(raw_id) > 100`: deterministic `f"{raw_id[:67]}-{sha256(raw_id)[:32]}"` (`100` chars).
- Apply across **every** connector (`Arbeitnow`, `Greenhouse`, `Lever`, `Ashby`, `SmartRecruiters`) before instantiating `RawJobRecord` (avoiding future `ValidationError` drops while keeping `VARCHAR(100)` schema intact).

### 2.4 Deduplication & Cross-Source Precedence
- **Two-Layer Deterministic Deduplication:**
  1. **Intra-Source Exact Key (`uq_job_source`):** Keep `(source_name, source_job_id)` authoritative for `last_seen_at` refresh and expiry. Enable `skip_same_source_duplicate_hashes=True` in production runs so multi-ID re-posts inside the same ATS (e.g. `toast:8038744` vs `toast:8333416`) do not inflate core counts.
  2. **Normalized `dedup_hash`:** Strip trailing remote/location/level parenthetical suffixes in a canonical title helper (e.g., `"Senior Python Engineer (Remote)"` -> `"senior python engineer"`) and map canonical city aliases (`Bangalore` -> `Bengaluru`) **before** computing `dedup_hash`.
  3. **Canonical Cross-Source Precedence:** Rank direct ATS sources above aggregators (`greenhouse = lever = ashby = 1` > `remotive = arbeitnow = 2` > `adzuna = 3`). Retain cross-source provenance in logs/candidate table, or add a query/analytics-layer canonical filter (`is_canonical_duplicate` / primary selection) so dashboard KPIs do not double-count cross-posted jobs.

### 2.5 Source-Specific Failure Isolation
- **Decouple Staging & Core Commits per Source:** Currently `CoreLoader.run()` wraps all sources inside a single DB transaction (`dry_run=False`). Scaling to `2,000–5,000` jobs increases lock duration and rollback blast radius if one source's batch fails late. Process `CoreLoader` in **per-source or bounded `250`-row chunks** with idempotent `ON CONFLICT` upserts so a transient error on Lever does not roll back validated Greenhouse/Remotive updates.

### 2.6 Job Expiry Detection (Zero False Expiry)
- **Strict Completeness Gate:** Expiry for `source_name` may execute **only** when:
  1. `source_observations[source_name].completeness == RunCompleteness.COMPLETE` (never `CAPPED`, `PARTIAL`, `FAILED`, or `EMPTY`), AND
  2. `max_records_per_source is None` and `limit is None`, AND
  3. Observed active count is above a sanity floor (e.g., `>= 50%` of prior 7-day active count for that source, protecting against silent upstream truncation!).
- **Grace Windows by Source Cadence:**
  - Direct ATS boards (`Greenhouse`, `Lever`, `Ashby`): `expiry_after_days = 7` (ATS boards remove filled roles immediately; 7 days covers transient board misses).
  - Job aggregators (`Remotive`, `Arbeitnow`): `expiry_after_days = 21` (feeds rotate/re-index more gradually).

### 2.7 Historical Snapshots Without Count Inflation
- **Active-Only Snapshot Fact Policy + Bounded Retention:**
  - Confirm `AnalyticsLoader` runs once per UTC day (`date_key = CURRENT_DATE`) **after** `CoreLoader` completes.
  - Keep `WHERE f.date_key = %s AND f.is_active = TRUE` in all single-day API endpoints so adding `30+` days of `date_key` rows never multiplies overview counts.
  - **Optimization for Neon Free Tier (`0.5 GB`):** Update `AnalyticsLoader` to snapshot `is_active = TRUE` jobs (plus jobs deactivated on `snap_date` if churn metrics are tracked) rather than repeating rows for months-old `is_active = FALSE` postings on every future date.
  - Add a future `/api/analytics/trends` endpoint explicitly grouping `GROUP BY date_key` only after `>= 7` distinct `date_key` snapshots exist.

### 2.8 Data Quality Monitoring Metrics
Track and surface after every run (stored in `etl_runs` / logs and `/api/analytics/data-quality`):
1. `completeness_by_source` (`COMPLETE` vs `CAPPED` vs `PARTIAL` vs `FAILED`).
2. `non_technical_excluded_rate` (per source, flagging sudden shifts on Arbeitnow/Greenhouse).
3. `zero_skill_tech_rate` (**strictly** measured across technical + unknown roles after exclusion).
4. `xx_country_rate` (`location_id IS NULL OR country_code = 'XX'`).
5. `same_source_dup_hash_skipped` & `cross_source_dup_rate`.
6. `salary_coverage_rate` & `active_vs_expired_churn` (`new_jobs`, `refreshed_jobs`, `expired_jobs`, `reactivated_jobs`).

---

## 3. Recommended Implementation Sequence

| Step | Scope & Target Changes | Risk / Gate |
|---|---|---|
| **Step 1 — Execute Pending Phase 21 Core Write & First Post-Fix Snapshot** | Apply Phase 21.6 synthetic-role fix + controlled Phase 21 write (`20 -> ~45–53` clean jobs) + daily `AnalyticsLoader` snapshot | Low; staging already verified (`stg_job_postings=90`) |
| **Step 2 — Shared ID Compaction + Allowlist Config Hygiene** | Extract `normalize_source_job_id` (`<=100` chars), align `max_boards_per_run >= len(allowlist)`, add `api.eu.lever.co` + `page_size=100`, validate curated Greenhouse (`~60` boards) & Lever (`~35` slugs) in **dry-run** | Low; prevents `CAPPED` status so lifecycle works |
| **Step 3 — Location, Employment & Skill Taxonomy Enrichment** | Add `Costa Rica`, `South Korea`, German city hubs, German employment types (`Vollzeit`/`Werkstudent`), ATS sub-campus canonicalization, and modern data/AI skill aliases (`dbt`, `Airflow`, `LangChain`, `LLM`, `Grafana`, `Kotlin`) + enable `supplement_skills_from_description=True` | Low-Medium; pure deterministic offline-tested rules |
| **Step 4 — Ashby Connector (`includeCompensation=true`)** | Add `AshbyConnector` implementing `SourceConnector` for curated AI/SaaS companies -> increases both tech coverage and explicit salary coverage | Low; mirrors `GreenhouseConnector`, zero auth |
| **Step 5 — Deduplication Precedence & Active-Snapshot Storage Tuning** | Enable `skip_same_source_duplicate_hashes=True`, normalize title/city inside `compute_dedup_hash()`, add ATS-over-aggregator precedence rule, and enforce sanity-floor expiry gate | Medium; verify reconciliation dry-run before live |
| **Step 6 — Scheduled Daily Pipeline & Multi-Snapshot Trends** | Once dry-run + live batch writes pass cleanly on Neon, enable daily GitHub Actions ingestion -> core -> snapshot (capped concurrency, zero `CAPPED` false expiry) | High-control gate; enable only after explicit sign-off |
| **Step 7 — Conditional Tier-2 Sources (`Adzuna` / `USAJOBS`)** | Only if broader country salary benchmarks are desired and Adzuna license/branding terms are approved | Legal/attribution approval gate |

---

## 4. Expected Data Volume Estimates & Explicit Assumptions

| Horizon / Configuration | Expected Raw Fetched | Expected Non-Tech / Dup Excluded | Net Active Core Tech Jobs | Key Assumptions |
|---|---:|---:|---:|---|
| **Current Live DB (`job_postings`)** | `20` pilot | `0` | **`20`** | Pilot capped at `10` Remotive + `10` Arbeitnow. |
| **Immediate After Phase 21 Controlled Load** | `90` staged | `~37–43` | **`~47 – 53`** | Exact Phase 20 batch (`remotive`, `arbeitnow`, 3 Greenhouse boards, 3 Lever slugs) after Phase 21.6 non-tech & dup filtering. |
| **Phase A: Curated Tier-1 Expansion** *(~60 Greenhouse + ~35 Lever + Remotive 3-cat + Arbeitnow 5 pages)* | `~5,000 – 9,500` | `~40% – 55%` non-tech/dup *(Greenhouse product/ops/sales + German non-tech)* | **`~2,200 – 4,500`** | Assumes average `50–100` open roles/company on mid/large Greenhouse boards, `15–40` roles/company on Lever, `45–60%` tech-role ratio, and `~5–10%` cross-source overlap. |
| **Phase B: + Ashby (`~50` AI/SaaS boards)** | `+1,200 – 2,500` | `~35% – 45%` non-tech/dup | **`~3,000 – 6,000`** total active | Assumes average `25–50` roles/board across curated Ashby companies, with ~20–35% including structured compensation. |
| **Phase C: + Adzuna (5–6 countries, post-license approval)** | `+2,500 – 6,000` | `~25% – 35%` dup/non-tech | **`~5,000 – 9,500`** total active | Assumes `500–1,000` tech search results per country across `US`, `GB`, `DE`, `IN`, `CA` within free/licensed API request quotas. |

### Critical Scaling Constraints (Neon Free Tier & GitHub Actions)
- **Neon Storage (`0.5 GB` Free Limit):** `6,000` active jobs with `~8` skills each = `6,000` `job_postings` + `48,000` `job_skills` (~`25–40 MB` with indexes). **30 days** of snapshots = `180,000` `fact_job_postings` + `1.44M` `bridge_job_skill` (~`180–260 MB` total including B-tree indexes). Pruning or skipping long-expired `is_active=FALSE` jobs in daily snapshots keeps Neon safely below `0.5 GB` for `60–90+` days of history; retention rollups (>90 days) should be planned before surpassing `10,000` active jobs.
- **Pipeline Runtime:** At `1.0s` polite delay per ATS board (`~150` boards total) + `35s` × 3 Remotive calls + batch Neon SQL (`250`/chunk), a full daily run finishes in **`~4 – 6 minutes`**, fitting comfortably within GitHub Actions' `15`-minute job timeout.

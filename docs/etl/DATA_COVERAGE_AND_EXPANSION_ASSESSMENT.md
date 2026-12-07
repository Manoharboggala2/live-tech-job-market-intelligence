# Job Market Data Coverage & Expansion Assessment (Phase 17.0)

**Status:** Assessment & Preparation Only  
**Baseline Verified:** `stg_job_postings = 20`, `job_postings = 20` (`10` Remotive, `10` Arbeitnow), `companies = 10`, `locations = 7`, `skills = 84`, `job_skills = 144`, `fact_job_postings = 20` (`2026-11-30`), `bridge_job_skill = 144`.  
**Restrictions Observed:** Zero database writes, zero migrations, zero live ingestion, zero API/frontend edits.

---

## 1. Existing Architecture Assessment

The current pipeline is cleanly layered across extraction, staging, core normalization, and star-schema analytics:

- **Connectors (`etl/app/connectors/`):**
  - `PoliteHttpClient` (`http_client.py`) wraps synchronous `httpx.Client` (`timeout=15.0s`, `max_retries=2`, exponential backoff `1.0 * 2**attempt`, transient retry on `429, 500, 502, 503, 504`, `Retry-After` capped at `120.0s`).
  - `ETLSourceSettings` (`config.py`) configures `RemotiveConfig`, `ArbeitnowConfig`, `GreenhouseConfig`, and `LeverConfig` with `batch_size=100` (max `1000`).
- **Orchestrator & Staging (`etl/app/pipeline/orchestrator.py`, `etl/app/staging/writer.py`):**
  - `ETLOrchestrator` isolates source failures per connector, records `ETLRunRecord` and `ETLSourceLogRecord`, normalizes via `JobNormalizer`, validates via `JobValidator`, evaluates intra-run/cross-source duplicates via `DeduplicationDetector`, and writes batches to `stg_job_postings` / `rejected_jobs`.
- **Core Loader (`etl/app/core_loader/`):**
  - `CoreLoader` reads `validated` staging rows, caches existing `companies`, `locations`, `skills`, `(source_name, source_job_id)` keys, and `dedup_hash` values, classifies explicit `tags`/`skills` via `classify_skill_tags()` (never inventing skills from descriptions), and inserts into `companies`, `locations`, `skills`, `job_postings`, and `job_skills` inside a single transaction.
- **Analytics Loader (`etl/app/analytics_loader/`):**
  - `AnalyticsLoader` verifies `dim_date` coverage, synchronizes `dim_country`, `dim_role`, and `dim_employment_type` (reusing `dim_skill` via trigger `trg_sync_dim_skill`), and upserts `fact_job_postings` (`UNIQUE (job_id, date_key)`) and `bridge_job_skill` (`UNIQUE (fact_id, skill_id)`).

---

## 2. Source-by-Source Assessment

| Source | Current Config & Cap | Pagination & Discovery | Rate Limits & Reliability | Scaling Potential | Key Operational Risks |
|---|---|---|---|---|---|
| **Remotive** | `limit=100` (max `500`), `category="software-dev"`, `min_request_interval_seconds=35.0` | Single `GET` endpoint; **no page cursor** | Hard block >2 req/min; recommends <=4 runs/day | **Low** (hundreds of active remote jobs, not thousands) | Cannot paginate beyond `limit`; requires attribution link-back; cached feed freshness |
| **Arbeitnow** | `max_pages=3` (max `20`), `min_request_interval_seconds=2.0` | `?page=N` + `links.next` | No published numeric cap; polite use required | **Medium** (hundreds to low-thousands per run; EU/DE/UK heavy) | Heavy European/German-language skew; commercial redistribution requires agreement |
| **Greenhouse** | `board_tokens=[]` (empty default), `max_boards_per_run=20` (max `200`), `min_request_interval_seconds=1.0`, `include_content=True` | Per-company `board_token` only; **no global search** | Unpublished ("may be rate limited"); per-board error isolation implemented | **High** (50–200 curated tech company boards -> 2,000–10,000+ direct ATS jobs) | Requires curated allowlist maintenance; `content=true` increases payload size; some boards have empty `tags` |
| **Lever** | `company_slugs=[]` (empty default), `max_companies_per_run=20` (max `200`), `page_size=50`, `max_pages_per_company=5`, `min_request_interval_seconds=1.0` | Per-company `slug` with `?limit=50&skip=...`; **no global search** | ~10 req/s steady, 20 req/s burst; per-company error isolation implemented | **High** (50–200 curated tech company slugs -> 1,500–8,000+ direct ATS jobs) | Requires curated slug maintenance; EU vs global host split (`api.lever.co` vs `api.eu.lever.co`); sparse explicit `tags` |

### Additional Legitimate Source Candidates (Assessment Only)
- **Adzuna API:** Strong multi-country (`us`, `gb`, `de`, `in`, `ca`, `au`) and salary-field coverage, but commercial/public use requires written license + strict visual branding ("Adzuna" + "Jobsworth") after a 14-day trial. Keep gated behind explicit approval.
- **The Muse API (v2) / Remote OK API / USAJOBS API:** Viable future supplements if API keys/attribution terms are approved, but **curated Greenhouse + Lever allowlists** provide the highest-quality, highest-freshness, keyless expansion first.

---

## 3. Data Coverage Analysis (Observed vs. Assumed)

### Observed Baseline (20-Job Pilot)
- **Sources:** `10` Remotive + `10` Arbeitnow (`0` Greenhouse, `0` Lever).
- **Companies & Locations:** `10` companies, `7` locations; `jobs_missing_location = 2` (`10.0%`, `location_id IS NULL` or `country_code = 'XX'`).
- **Skills:** `84` canonical skills, `144` `job_skills` associations; `jobs_missing_skills = 7` (`35.0%` of core jobs have `0` mapped technical skills).
  - *Root cause:* `CoreLoader` restricts skill mapping to explicit `tags`/`skills` arrays via `classify_skill_tags()`. Jobs without explicit tags (or with only non-technical tags) yield `0` skills.
- **Salary Availability:** `salary_coverage_count = 0 / 20` (`0.0%`).
- **Duplicates:** `cross_source_duplicate_candidates = 0` in the 20-job pilot.

### Expected Coverage Impact When Scaling
- **Geographic & Work-Mode Skew:** Remotive (`100%` remote) + Arbeitnow (EU/Germany/UK) under-represent North American, APAC, and hybrid/on-site roles. Enabling curated Greenhouse/Lever boards will substantially diversify US, UK, EU, APAC, and hybrid/on-site postings.
- **Skill Coverage Risk (Assumed):** Greenhouse and Lever payloads frequently omit structured `tags[]` and instead embed requirements inside `content` / `descriptionPlain`. Without **taxonomy-matched description extraction** (strictly against curated canonical `skills` / aliases—never hallucinating), `jobs_missing_skills` will likely exceed `50%` on ATS boards.
- **Duplicate Risk (Assumed):** Scaling across 2+ aggregators and 50+ ATS boards will introduce cross-source duplicates (e.g., a company's Greenhouse job also syndicated to Remotive). Current `dedup_hash` (`title | company_normalized_name | country_code | city`) detects candidates but does not yet automatically prioritize ATS over aggregator records.

---

## 4. Historical Snapshot & Lifecycle Strategy

### Current Gap
- `fact_job_postings` enforces `UNIQUE (job_id, date_key)` and stores `is_active BOOLEAN`.
- However, `CoreLoader.run()` currently skips any `(source_name, source_job_id)` already in `job_postings`:
  - `last_seen_at` is **not** refreshed on re-ingestion.
  - Mutable fields (`title`, `location_id`, `work_mode`, `job_url`, `salary_*`) are **not** updated.
  - There is **no** expiry sweep marking unseen jobs as `is_active = FALSE`.
- **Consequence:** Daily `AnalyticsLoader` runs would snapshot every historical job as active indefinitely, making growth/decline, job expiry, and emerging-skill trends inaccurate.

### Recommended Lifecycle & Snapshot Design
1. **Observation Tracking on Re-Ingestion:** When `(source_name, source_job_id)` is seen again in a successful source run, update `job_postings.last_seen_at = NOW()` (and selectively update mutable attributes if changed).
2. **Source-Scoped Expiry Sweep:** Only after a connector completes with `status = 'success'` (so transient network failures never expire valid jobs), mark `job_postings.is_active = FALSE` for that `source_name` where `last_seen_at` has not been observed within the freshness window (e.g., `> 14 days` for daily ATS boards, `> 30 days` for aggregators).
3. **Daily Analytics Snapshots:** Run `AnalyticsLoader` once per UTC day (`date_key = CURRENT_DATE`) over active jobs (`is_active = TRUE`) to power:
   - **Active Job Volume & Growth/Decline:** Compare `COUNT(*)` across `date_key`s.
   - **Emerging-Skill Detection:** Compare 7-day / 30-day rolling `demand_percentage` deltas once >=14–30 daily snapshots exist.
   - **Expiry & Removal Tracking:** Track newly inactive jobs (`is_active` transitions) and `last_seen_at - first_seen_at` posting lifespan.

---

## 5. ETL Scalability Assessment

### Identified Bottlenecks
1. **Row-by-Row Database Round-Trips:** `CoreRepository.insert_job_posting()` and `AnalyticsRepository.upsert_fact_job_posting()` execute one `INSERT ... RETURNING` per job over remote Neon TLS (`us-east-2`). At 2,000–5,000 jobs, ~4–6 queries/job = 10,000+ round-trips, creating multi-minute latency and timeout risk.
2. **In-Memory Full-Table Preloads:** `CoreRepository` loads all `companies`, `locations`, `skills`, `job_keys`, and `dedup_hashes` into Python dicts/sets at run start. Safe up to ~50k rows, but needs chunked/indexed SQL upserts beyond that.
3. **Synchronous Sequential HTTP Fetching:** `PoliteHttpClient` blocks sequentially (`1.0s` per Greenhouse/Lever board = ~100–200s for 100 boards; `35.0s` for Remotive).
4. **Transaction & Failure Boundaries:** `CoreLoader` and `AnalyticsLoader` use a single transaction for the whole run. At 5,000+ rows, a late transient error rolls back the entire batch.

### Recommended Optimizations (Phased)
- **Set-Based / Batch Upserts:** Replace per-row `INSERT ... RETURNING` with `psycopg` `executemany(..., returning=True)` or PostgreSQL `INSERT ... SELECT * FROM UNNEST(...)` batches (`batch_size = 100–250`).
- **Source-Isolated Staging & Chunked Core Commits:** Commit staging per source (already isolated in `ETLOrchestrator`) and process core loads in bounded batches with idempotent `ON CONFLICT` keys.
- **Connection Hygiene:** Keep `DB_POOL_MAX_SIZE` bounded (Neon serverless pool limits) and configure explicit `connect_timeout` and `statement_timeout`.

---

## 6. Salary Data Strategy

### Current State
- `JobNormalizer` (`etl/app/transformers/normalizer.py`) and `salary.py` already normalize `salary_min`, `salary_max`, `salary_currency` (3-letter ISO), and `salary_period` (`hourly`, `monthly`, `annual`, `unknown`), distinguishing `None` from `0`.
- **Gap 1 — Free-text `salary` strings:** Remotive returns a free-text `salary` field (e.g., `"$120k - $150k"`) that `JobNormalizer` does not currently parse because it only reads numeric `salary_min`/`salary_max` or `salaryRange.{min,max}`.
- **Gap 2 — ATS salary sparsity:** Arbeitnow, Greenhouse, and Lever payloads rarely populate structured salary fields unless the employer includes compensation metadata or structured text in descriptions.
- **Gap 3 — Cross-currency & period comparison:** Comparing `hourly`, `monthly`, and `annual` salaries across `USD`, `EUR`, `GBP`, `INR`, `CAD`, `AUD` requires storing raw observed values alongside explicit normalization rules (e.g., `annual_equivalent_usd` via a dated FX table, never fabricated when absent).

### Policy
- Never fabricate or impute missing salaries.
- Only extract salaries from explicit source fields or unambiguous structured salary ranges (with currency + period), marking source provenance (`reported` vs `parsed_text`).

---

## 7. Prioritized Expansion Roadmap

| Phase | Objective | Scope & Likely Files | DB / Live Data Implications | Risks & Testing | Approval Gate |
|---|---|---|---|---|---|
| **Phase 17.1 — Curated ATS Allowlist & Dry-Run** | Enable `greenhouse` & `lever` with a curated allowlist (15–30 tech companies) and verify payloads | `etl/app/connectors/config.py`, `etl/config/` (allowlist JSON/YAML), `etl/tests/` | Live read-only API dry-run (no DB writes) or bounded staging test | Dead/renamed board tokens; test per-board error isolation | Approve curated company list & dry-run |
| **Phase 17.2 — Job Lifecycle & `last_seen_at` Upserts** | Update `last_seen_at` on re-ingestion and add source-scoped expiry (`is_active = FALSE`) | `etl/app/core_loader/loader.py`, `etl/app/core_loader/repository.py`, `etl/app/analytics_loader/` | Core `UPDATE` on `job_postings`; no schema migration required (`last_seen_at` & `is_active` already exist) | False expiry if a source fails mid-run -> gate expiry strictly on `SourceLogStatus.SUCCESS` | Approve lifecycle logic + offline tests before live run |
| **Phase 17.3 — Controlled Taxonomy Skill Extraction** | Reduce `jobs_missing_skills` (`35%` -> target `<10%`) by matching job descriptions strictly against canonical `skills` + curated aliases | `etl/app/transformers/skills.py`, `etl/app/core_loader/loader.py`, `etl/tests/` | Core `job_skills` enrichment (no unreviewed auto-promotion of noisy words) | False-positive substring matches (e.g. `Go`, `R`, `C`) -> require word-boundary/alias rules + unit tests | Approve alias dictionary & dry-run diff |
| **Phase 17.4 — Batch SQL Upserts & Scalability** | Replace row-by-row inserts with batch `UNNEST`/`executemany` upserts for 1k–10k job scale | `etl/app/core_loader/repository.py`, `etl/app/analytics_loader/repository.py` | Faster transactional writes on Neon; no schema changes | Batch partial-failure handling; benchmark with synthetic 1,000-row offline/test load | Approve after offline benchmark & unit tests |
| **Phase 17.5 — Salary Text Parsing & Multi-Snapshot Scheduling** | Parse explicit Remotive/ATS salary strings safely and schedule daily `AnalyticsLoader` snapshots | `etl/app/transformers/salary.py`, `etl/app/transformers/normalizer.py`, scheduler/CI config | Populates `salary_*` where explicitly stated; creates daily `date_key` snapshots | Regex mis-parsing (e.g. "401k" as `$401k`) -> strict currency/range unit tests | Approve parser rules + daily schedule |

---

## 8. Risks & Dependencies Summary

- **External API Stability:** Greenhouse/Lever tokens can be renamed or deprecated by companies; per-board isolation must remain strict.
- **Terms & Attribution Compliance:** Remotive requires link-back attribution (`job_url` is now persisted and surfaced in the UI); Adzuna remains excluded until licensing/branding is approved.
- **Neon Serverless Connection Limits:** Batch SQL upserts and bounded `DB_POOL_MAX_SIZE` are prerequisites before scaling ingestion beyond ~500 jobs/run.
- **Data Truthfulness:** `0 / 20` salaries and `1` snapshot (`2026-11-30`) mean trend charts and salary benchmarks must remain gated until multi-day snapshots and verified salary parsing are in place.

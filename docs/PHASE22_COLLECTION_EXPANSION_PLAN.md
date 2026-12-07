# Phase 22 — Collection Expansion Plan (Phase 1 Target: 500–1,000+ Active Tech Jobs)

**Plan Date:** `2026-12-07`  
**Scope:** Implementation design, board budgeting, data-quality gates, and acceptance criteria to scale the verified Neon production baseline from **`36`** active jobs to **`500 – 1,000+` genuine verified technology jobs**.  
**Execution Status:** Planning deliverable only — **STOP after this plan; Phase 1 implementation and Neon writes require explicit approval.**

---

## 1. Strategic Target & Why Controlled Sizing Matters

Our live probes confirmed `6,200+` raw postings in existing curated Greenhouse/Lever allowlists plus `1,514` raw postings across just 7 sample Ashby boards. Ingesting all available boards blindly would pull `8,000–10,000+` raw rows (40–55% non-technical roles, large Neon snapshot growth on the `0.5 GB` free tier, and long review cycles).

**Phase 1 Goal:** Use a **curated, right-sized multi-source allowlist** across our 5 official Tier-1 sources to maintain **`500 – 1,000+` genuine, active, skill-rich technology jobs** with explicit salary coverage from Ashby and full historical snapshot continuity.

---

## 2. Ordered Phase 1 Implementation Steps

| Order | Workstream | Concrete Changes & Files | Safety / Verification Gate |
|---:|---|---|---|
| **Step 1** | **Connector Hardening & Config Alignment** | 1. Extract shared `normalize_source_job_id(source, raw_id, max_len=100)` utility (`etl/app/connectors/id_utils.py`) and apply across `Arbeitnow`, `Greenhouse`, `Lever`, and `Ashby`.<br>2. Update `LeverConfig`: default `page_size=100` (50% fewer requests) and add optional EU host routing (`api.eu.lever.co`).<br>3. Update `PoliteHttpClient` ([http_client.py](../etl/app/connectors/http_client.py)): add `±15%` retry jitter and consecutive-failure circuit breaker per board loop.<br>4. Add explicit Phase 1 profile helper (separate from empty/conservative defaults) where `max_boards_per_run >= len(allowlist)` so curated runs achieve `RunCompleteness.COMPLETE` without unintended `CAPPED` truncation. | Offline connector + mock HTTP retry/circuit-breaker unit tests (`pytest etl/tests`). |
| **Step 2** | **Ashby Connector & Salary/Attribute Normalization** | 1. Implement `AshbyConnector` (`etl/app/connectors/ashby.py`) calling `GET https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true` and skipping unlisted (`isListed == False`) items.<br>2. Update `JobNormalizer` ([normalizer.py](../etl/app/transformers/normalizer.py)): parse Ashby `compensation.summaryComponents` (`compensationType == "Salary"` → `salary_min`, `salary_max`, `salary_currency`, `salary_period`), read `department`/`team`, `publishedAt`, `workplaceType`/`isRemote`, `employmentType`, and `secondaryLocations`.<br>3. Add `html.unescape` + tag normalization cleanly for HTML-entity-encoded Arbeitnow descriptions (`&lt;p&gt;`), and enrich Greenhouse `work_mode` inference when `location` / title mentions `Remote` or `Hybrid`. | Offline Ashby fixture tests + compensation parsing tests covering disclosed vs. undisclosed tiers (`pytest etl/tests`). |
| **Step 3** | **Deduplication & Legacy Pilot Hygiene** | 1. Improve `compute_dedup_hash()` ([detector.py](../etl/app/deduplication/detector.py)): strip trailing parenthetical/bracketed remote or location suffixes from titles and canonicalize common city aliases (`Bangalore` ↔ `Bengaluru`) before hashing.<br>2. Add canonical **source-precedence deduplication (`ATS > aggregator`)** so jobs posted both on direct ATS (`greenhouse`, `lever`, `ashby`) and syndicated aggregators (`arbeitnow`, `remotive`) keep only the direct ATS record active.<br>3. Plan a **targeted, auditable one-time reconciliation** (dry-run verified first) for the 20 pilot baseline rows (`job_id` 11–30): normalize legacy role names (`"Software Engineer"` → `"Software Engineering"`, etc.) and re-extract skills on technical pilot rows such as `job_id=27` (`Python`/`MongoDB`). *(Note: decide explicitly before live run whether legacy non-tech pilot rows `18, 21, 22, 23, 24` remain preserved or are transitioned only under explicit approval.)* | Offline unit tests for cross-source ATS precedence + city alias dedup + Neon read-only dry-run audit. |
| **Step 4** | **Phase 1 Curated Allowlist & Board Volume Budget** | Curate a balanced Phase 1 allowlist sized specifically for **~650–950 net active tech postings** (avoiding single-company dominance like Databricks' 840 raw roles):<br>• **Greenhouse (`8–10` curated medium-sized tech boards):** e.g., `vercel` (`81`), `figma` (`132`), `scaleai` (`160`), `reddit` (`171`), `gitlab` (`230`), `toast` (`290`), `canonical` (`319`), `focalsystems` (`42`), `discord` (`32`), `groww` (`8`) → ~`1,465` raw → **~380–520 tech**.<br>• **Lever (`8–10` curated slugs):** e.g., `meesho` (`60`), `zeta` (`37`), `angellist` (`35`), `outreach` (`18`), `netomi` (`17`), `resilinc` (`14`), `cred` (`11`), `airtm` (`7`), plus capped/selected `spotify` / `paytm` → ~`250–450` raw → **~130–230 tech**.<br>• **Ashby (`6` AI/SaaS boards, excluding giant outliers or capping responsibly):** `ramp` (`185`, `96%` salary), `notion` (`177`), `perplexity` (`142`), `supabase` (`83`), `linear` (`30`, `40%` salary), `posthog` (`10`) → ~`627` raw → **~250–360 tech** (with ~120+ salary records!).<br>• **Remotive (`software-dev` + `data` + `devops`)**: sequential `35s` spacing → **~25–45 tech**.<br>• **Arbeitnow (`max_pages=3`, `2.0s` delay)**: strict role & dedup filter against Greenhouse (`Canonical`) → **~30–60 net unique EU tech**. | Projected net Phase 1 batch total: **`~815 – 1,215` raw tech → `~700 – 1,050` unique active core postings** across US, DE, IN, UK/IE, CA, KR, CR, JP, and Remote (`XX`). |
| **Step 5** | **Staging → Core → Snapshot Dry-Run Gate** | 1. Run `ETLOrchestrator` against Neon staging in controlled Phase 1 execution (or local dry-run inspection first via `ReadOnlyReconcilingCoreRepository`!).<br>2. Validate `CoreLoader` dry-run: zero `UNKNOWN` role promotions without manual review, `skip_same_source_duplicate_hashes=True`, zero mapping errors, zero broken URLs.<br>3. Verify `AnalyticsLoader` dry-run snapshot row count, bridge count, and `0` constraint conflicts. | Zero live core/snapshot writes until full dry-run verification report is approved. |
| **Step 6** | **Approved Live Write & End-to-End Verification** | Execute live Phase 1 Core + Daily Snapshot transactionally on Neon (`enable_expiry=False` on initial expansion batch, or gated strictly on `RunCompleteness.COMPLETE` thereafter), verify PostgreSQL counts, trigger sync, API HTTP `200` parity, and check Neon storage footprint (`pg_database_size`). | Scheduled GitHub Actions workflows stay disabled until post-Phase 1 stability is verified over manual runs. |

---

## 3. Source Limitations, Rate Limits & Runtime Budget

| Source | Enforced Spacing | Max Retries & Timeout | Expected HTTP Calls (Phase 1) | Estimated Wall Time | Key Upstream Limitations |
|---|---|---|---:|---:|---|
| **Remotive** | `35.0s` / request | `max_retries=2`, `15s` | 3 (`software-dev`, `data`, `devops`) | ~`105s` | Strict >2 req/min throttle; mandatory attribution (`job_url`); modest active count. |
| **Arbeitnow** | `2.0s` / page | `max_retries=2`, `15s` | 3–5 pages | ~`10s` | Heavy German non-tech ratio; HTML entities; overlaps with Greenhouse/JOIN. |
| **Greenhouse** | `1.0s` / board | `max_retries=2`, `15s` | 10 boards | ~`15s` | No pagination filter server-side (`databricks`/`stripe` return 750–850 jobs in one payload); `work_mode` sparse. |
| **Lever** | `1.0s` / page | `max_retries=2`, `15s` | ~12–16 pages (`page_size=100`) | ~`20s` | Page-size max `100`; EU accounts require `api.eu.lever.co`; requires `lists` parsing (fixed in Phase 21). |
| **Ashby** | `1.0s` / board | `max_retries=2`, `15s` | 6 boards (`includeCompensation=true`) | ~`12s` | Compensation fields optional per employer (`notion`/`supabase` omit salary); `vercel` returned `0` after moving ATS. |
| **Total Phase 1 Ingestion + Neon Load** | — | — | **~35–40 HTTP GETs** | **~`3 – 4 minutes`** | Fits well under Render/GitHub Actions `15`-minute ceiling; Neon DB write adds `<15s` with `250`-row batch chunks. |

### Neon Free Tier Storage Check (`0.5 GB` Limit)
- At **`1,000` active jobs** (`~8` skills/job = `8,000` `job_skills`), core + staging JSON payloads require ~`15–25 MB`.
- Each daily analytics snapshot adds `1,000` `fact_job_postings` + `8,000` `bridge_job_skill` (~`1.5–2.5 MB`/day with indexes), supporting **`90+` daily snapshots** comfortably under `0.5 GB`.

---

## 4. Expected Data Quality Checks (Automated Pre-Promotion Gates)

1. **ID & Schema Safety:** `100%` of `source_job_id` <= `100` chars; `0` staging `rejected` failures due to overlong IDs; `0` schema changes required.
2. **URL Validity:** `100%` valid `http://` / `https://` `job_url` across all promoted records (`core_valid_url == core_total`).
3. **Role Classification Precision:** `0` non-technical false positives (`Sales`, `Marketing`, `HR`, `Finance`, `Operations`) in active technology roles; `0` unreviewed `UNKNOWN` promotions (`include_non_technical=False`); unified canonical `dim_role` labels.
4. **Skill Extraction Coverage:** Zero-skill technical posting rate **`<= 5%`** (verified genuinely absent skills vs. parser omissions); `0` fabricated skills; `skills == dim_skill` (`trg_sync_dim_skill` verified).
5. **Geographic & Work-Mode Coverage:** `country_code = 'XX'` kept **`<= 10%`** (restricted cleanly to genuine global/worldwide remote postings).
6. **Salary Enrichment Target:** Explicit structured salary coverage **`>= 15%`** of active jobs once Ashby (`ramp`, `linear`, `perplexity`/`openai` subset) is included (up from `2.8%`).
7. **Deduplication Integrity:** `0` within-source semantic duplicates promoted (`skip_same_source_duplicate_hashes=True`); cross-source overlap (`canonical`, etc.) resolved in favor of direct ATS (`0` double-counted active duplicates in `fact_job_postings`).

---

## 5. Measurable Phase 1 Acceptance Criteria

Phase 1 expansion is accepted **only when all criteria below pass in verified post-execution Neon + FastAPI checks**:

- [ ] **Scale Target Met:** `500 <= active job_postings <= 1,250` across at least **4 distinct sources** (`greenhouse`, `lever`, `ashby`, `arbeitnow`/`remotive`), spanning **>= 25 distinct companies** and **>= 10 countries**.
- [ ] **Zero Data Loss / Unwanted Churn:** Zero unexpected deactivation of verified active jobs; `fact_duplicate_groups = 0` on `(job_id, date_key)`; `orphan_job_skills = 0`.
- [ ] **Rich Skill & Salary Signal:** `>= 90%` of active technical jobs have `>= 1` linked skill in `job_skills`; structured salary coverage **`>= 15%`** (or **`>= 100` salary-backed active postings**).
- [ ] **Clean Role & Quality Parity:** `dim_role` contains only normalized role taxonomy categories + approved legacy categories (if retained); `GET /healthz`, `/healthz/db`, and all 6 `/api/analytics/*` routes return `HTTP 200` within latency SLA and match PostgreSQL counts `1:1`.
- [ ] **Offline & Integration Test Gate:** `100%` of ETL unit/integration tests pass (`pytest etl/tests`) including new Ashby connector, compensation parser, ID compaction, circuit breaker, and deduplication precedence tests.

---

**Next Action Required:** Review and approve `PHASE22_COLLECTION_EXPANSION_PLAN.md` (and confirm whether pilot baseline rows `job_id` 11–30 should also be backfilled/re-classified in Step 3) before Phase 1 implementation begins.

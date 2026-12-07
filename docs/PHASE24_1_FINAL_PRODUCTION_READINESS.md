# Phase 24.1 — Final Production Readiness Verification

**Generated:** 2026-12-07  
**Manifest Artifact:** [phase24_1_manifest.json](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/docs/phase24_1_manifest.json) (`1,000` verified jobs)  
**Execution Mode:** Strictly Read-Only (`BEGIN READ ONLY` + `ROLLBACK` on Neon PostgreSQL; `0` production writes, `0` deletions/deactivations, `0` workflow activations, `0` Git commits/pushes)

---

## 1. URL Verification & Availability Confirmation

### A. Resolution of the Two Transient Lever URLs (from the 87-Job Sample)
In the Phase 24 sample of 87 checked URLs, `10 / 12` Lever URLs returned `HTTP 200` and `2` Lever URLs timed out / returned transient `unknown`. Re-checking all Lever candidates individually with a `12s` timeout, `6s` connect timeout, per-host concurrency throttling, and up to `3` exponential-backoff retries (`1.2s` base) identified and resolved both records cleanly:

| Source Job ID | Application URL | Attempts Needed | Final Verification Result |
|---|---|---:|---|
| `outreach:3280dd18-b1b6-411f-9edd-41c9093acdeb` | `https://jobs.lever.co/outreach/3280dd18-b1b6-411f-9edd-41c9093acdeb` | 3 | `VERIFIED_OPEN` — `HTTP 200 + HTML(apply for this job,/apply,jobposting) + LiveATSFeed` |
| `outreach:dbdbe0ec-5aa7-4942-b296-47d91c31a8a7` | `https://jobs.lever.co/outreach/dbdbe0ec-5aa7-4942-b296-47d91c31a8a7` | 2 | `VERIFIED_OPEN` — `HTTP 200 + HTML(apply for this job,/apply,jobposting) + LiveATSFeed` |

All **`13 / 13`** (`100%`) Lever candidates in the Phase 24.1 window passed `VERIFIED_OPEN` inspection.

### B. Full-Batch Application-Open Verification Strategy (1,100 Candidate Window)
To ensure HTTP 200 alone was **never** treated as proof of an open job, every candidate across the top **`1,100`** ranked records (`1,000` initial target + `100` backfill buffer; `164.16s` total async check duration) was inspected with a multi-signal verifier requiring:
1. Live HTTP response without `>= 400` status (`404`/`410`/`403`/`429`),
2. Script/style-stripped visible text free of closed/expired banners (`this job has expired`, `no longer accepting`, `job is closed`, `position has been filled`, `this posting has closed`, `nicht mehr verfügbar`, `stelle ist besetzt`, etc.),
3. Final URL path not redirected to a bare generic careers landing page without a job slug or query parameter (soft-404 guard), AND
4. Positive open-application evidence: explicit apply CTA / form / JSON-LD `JobPosting` signals (`apply for this job`, `apply now`, `submit application`, `/apply`, `job_application`, `jobposting`, `jetzt bewerben`) and/or live ATS board/feed confirmation (strictly requiring `/apply` or `JobPosting` HTML signals on Arbeitnow).

### C. Verification Counts & Quarantined Records
- **Initial Top 1,000 Cohort:**
  - `VERIFIED_OPEN`: **`952`** (`95.2%`)
  - `QUARANTINED_UNVERIFIED`: **`48`** (`4.8%` — excluded from the final manifest: **`33`** Greenhouse URLs returning bot-protection `HTTP 403` across `rubrik`, `coinbase`, and **`15`** Arbeitnow URLs returning `HTTP 429` after 3 retry attempts)
  - `QUARANTINED_CLOSED_OR_EXPIRED`: **`0`** (`0` confirmed closed banners, `0` `404`/`410`)
- **Full 1,100-Candidate Window (`1,000` + `100` Backfill):**
  - Total `VERIFIED_OPEN`: **`1,013`**
  - Total Quarantined (`QUARANTINED_UNVERIFIED`): **`87`** (`72` Greenhouse `HTTP 403` across `rubrik`, `coinbase`, `anthropic`, `gitlab`, `discord`, `vercel`; `15` Arbeitnow `HTTP 429`)
  - Deterministic Final Manifest Selection: Top **`1,000`** `VERIFIED_OPEN` records (`13` surplus verified records held in reserve).

*(Note: The `72` Greenhouse `HTTP 403` pages returned `ats_feed_present=True` in the Greenhouse Boards JSON API, meaning the positions exist on Greenhouse, but because public HTML verification returned `HTTP 403`, they remain strictly quarantined in Phase 24.1 under the rule excluding records whose application page availability cannot be directly confirmed.)*

---

## 2. Snapshot Accounting & PostgreSQL UPSERT Investigation (`2026-12-07`)

### A. Why Phase 24's Unseeded Dry-Run Reported `facts_inserted = 1,036`
In [phase24_full_dryrun.py](file:///C:/Users/manoh/.gemini/antigravity/brain/a5ceeb0a-ac75-4792-9180-b4782f288ea8/scratch/phase24_full_dryrun.py), `AnalyticsLoader` ran against an empty in-memory `InMemoryAnalyticsRepository` whose `self.facts` cache was not seeded with the `36` existing `2026-12-07` Neon rows. As a result, `fetch_existing_facts_for_date("2026-12-07")` returned `{}` in memory, causing the dry-run counter to classify all `1,036` facts as `facts_inserted`.

### B. Verified SQL, Constraints & Transaction Behavior (`AnalyticsLoader` / `PsycopgAnalyticsRepository`)
Audited [loader.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/analytics_loader/loader.py#L55-L195) and [repository.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/analytics_loader/repository.py#L307-L459) plus Neon table metadata (`BEGIN READ ONLY`):

1. **Pre-read of Existing Snapshot Keys** ([loader.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/analytics_loader/loader.py#L55)):  
   Before processing, `AnalyticsLoader.run()` executes:
   ```sql
   SELECT job_id, fact_id FROM fact_job_postings WHERE date_key = %s
   ```
   Rows matching `snap_date` are flagged `is_update = True` (`report.facts_updated`); new `job_id`s are flagged `is_update = False` (`report.facts_inserted`).
2. **Idempotent UPSERT in Single Transaction** ([loader.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/analytics_loader/loader.py#L190-L194), [repository.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/analytics_loader/repository.py#L420-L437)):  
   Inside `with self._conn.transaction():`, chunks of `batch_size=250` execute:
   ```sql
   INSERT INTO fact_job_postings (
       job_id, date_key, country_code, role_id, employment_type_id,
       work_mode, salary_min, salary_max, salary_currency,
       salary_period, posted_date, is_active
   ) VALUES ...
   ON CONFLICT (job_id, date_key) DO UPDATE SET ...
   RETURNING job_id, fact_id
   ```
   followed by idempotent `bridge_job_skill` upserts (`ON CONFLICT (fact_id, skill_id) DO UPDATE SET confidence = EXCLUDED.confidence`).
3. **Database Uniqueness Enforcement Verified on Neon:**
   - Primary key: `fact_job_postings_pkey` (`PRIMARY KEY (fact_id)`)
   - Composite uniqueness constraint: `uq_fact_job_date` (`UNIQUE (job_id, date_key)`)
   - Historical snapshot dates (such as `2026-11-30`) are **never** modified or deleted because every statement operates strictly on `(job_id, date_key = '2026-12-07')` without `DELETE`.

### C. Existing vs. Neon-Seeded Projected Snapshot Counts
| Snapshot Date | Current Neon Rows | Distinct `(job_id, date_key)` Pairs | Legacy Rows (`job_id <= 30`) | Phase 21 Rows (`job_id > 30`) | Projected Post-Phase 24.1 Batch |
|---|---:|---:|---:|---:|---|
| `2026-11-30` | 20 | 20 | 20 | 0 | **20** *(untouched historical baseline)* |
| `2026-12-07` | 36 | 36 | 20 | 16 | **1,036 unique facts** (`36` updated via UPSERT preserving `fact_id`, `1,000` newly inserted) |

Neon-seeded `AnalyticsLoader` dry-run output (`date=2026-12-07`):
- `core_jobs_scanned`: **`1,036`**
- `eligible_jobs`: **`1,036`**
- `facts_inserted` (**new**): **`1,000`**
- `facts_updated` (**existing 36 UPSERTed in place**): **`36`**
- Total unique `(job_id, date_key)` facts for `2026-12-07`: **`1,036`**
- `bridges_planned`: **`6,445`**
- `errors`: **`[]`**

*(Note: If production execution occurs on a later calendar/UTC date instead of `2026-12-07`, `AnalyticsLoader` will insert all `1,036` active rows on that new `snapshot_date`, leaving both `2026-11-30` (`20` rows) and `2026-12-07` (`36` rows) completely untouched.)*

---

## 3. Final Deterministic Manifest (`1,000` Verified Jobs)

Full 1,000-record JSON manifest written to [phase24_1_manifest.json](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/docs/phase24_1_manifest.json).

### Uniqueness & Integrity Audit
- **Total proposed records:** **`1,000`**
- **Unique `(source_name, source_job_id)` keys:** **`1,000 / 1,000`** (`0` duplicates)
- **Unique `dedup_hash` keys:** **`1,000 / 1,000`** (`0` same-source or cross-source duplicates; `0` overlap with existing `36` Neon jobs)
- **Exact `(company_normalized_name, lower(title), country_code, city)` collisions:** **`0`**
  *(Manual inspection note: `batch_rank 3` and `batch_rank 4` are both Arbeitnow `AI Applied Engineer` in Lausanne, CH posted under `Artefactlinkedin` (`ai-applied-engineer-lausanne-vaud-16173`) vs `Artefact` (`ai-applied-engineer-lausanne-vaud-277902`). Their `dedup_hash` and `company_normalized_name` differ; company-suffix cleanup for `"linkedin"` artifacts is recommended in a future normalizer pass if desired.)*
- **Confirmed technology role coverage:** **`1,000 / 1,000`** (`100%`)
- **Extracted skills coverage:** **`1,000 / 1,000`** (`100%`)
- **Concrete country & city resolution:** **`1,000 / 1,000`** (`100%` across `26` resolved countries, **`0` `XX`**)
- **Structured salary present:** **`9 / 1,000`**
- **URL verification status:** **`1,000 / 1,000` `VERIFIED_OPEN`** (`100%`)

### Manifest Distribution Breakdown
- **By Source:** `greenhouse: 755`, `arbeitnow: 227`, `lever: 13`, `ashby: 5`
- **By Role Category:** `Software Engineering: 326`, `Technical Support: 314`, `Data & Analytics: 139`, `Product & Technical Management: 123`, `DevOps & Cloud: 47`, `Cybersecurity: 27`, `IT & Infrastructure: 18`, `QA & Testing: 6`
- **By Work Mode:** `unknown: 714`, `on_site: 224`, `remote: 43`, `hybrid: 19`
- **By Country (`26` countries):** `US: 386`, `GB: 81`, `IN: 79`, `NL: 74`, `DE: 70`, `CH: 57`, `FR: 55`, `IE: 41`, `JP: 31`, `CA: 30`, `AU: 22`, `SG: 15`, `RS: 11`, `MX: 8`, `IT: 6`, `SE: 6`, `BR: 5`, `DK: 5`, `ES: 5`, `KR: 5`, `NZ: 3`, `CN: 1`, `CR: 1`, `CZ: 1`, `IL: 1`, `PL: 1`

*(Each entry in [phase24_1_manifest.json](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/docs/phase24_1_manifest.json) contains `batch_rank`, `source_name`, `source_job_id`, `title`, `company_name`, `role_category`, `country_code`, `city`, `work_mode`, `application_url`, `posted_date`, `extracted_skills`, `salary_min`, `salary_max`, `salary_currency`, `salary_period`, `url_verification_status`, `url_http_status`, and `url_verification_evidence`.)*

---

## 4. Separate Legacy Pilot Remediation Proposals (`job_id` 11–30)

All `20` legacy pilot postings (`job_id` 11–30) remain completely separated from the Phase 24.1 `1,000`-job ingestion batch. Live availability verification confirmed **`20 / 20` `live_active` (HTTP 200)** with **`15` `ENRICH_IN_PLACE`** and **`5` `RECLASSIFY_NON_TECH_REVIEW`** proposals. Historical snapshot facts for `2026-11-30` and past runs must remain preserved.

| `job_id` | Source / ID | Title (`Company`) | URL Status | Before Role → Proposed Role | Before → Proposed Location | Before → Proposed Work Mode / Emp Type | Before → Proposed Skills (Count & Key Diffs) | Recommended Action |
|---:|---|---|---|---|---|---|---|---|
| **11** | `remotive` / `2091212` | Produktspezialist:in (German-speaking) (`Creative Force`) | `live_active` (200) | `Customer Service` → `Unknown` | `DE` (no city) → `DE` (no city) | `remote` / `Full-time` → unchanged | `4` (`API, CSS, HTML, JavaScript`) → `4` (unchanged) | `ENRICH_IN_PLACE` |
| **12** | `remotive` / `2091179` | WordPress Theme & Plugin Developer (`Steward Web Development`) | `live_active` (200) | `Software Development` → `Software Engineering` | `CA` (no city) → `CA` (no city) | `remote` / `Contract` → unchanged | `3` (`Full-Stack, OOP, WordPress`) → `2` (`OOP, WordPress`) | `ENRICH_IN_PLACE` |
| **13** | `remotive` / `2091177` | Content Reviewer - United States (`TELUS Digital`) | `live_active` (200) | `All others` → `Unknown` | `US` (no city) → `US` (no city) | `remote` / `Part-time` → unchanged | `3` (`AI/ML, Android, iOS`) → `3` (unchanged) | `ENRICH_IN_PLACE` |
| **14** | `remotive` / `2069746` | Tech Lead Full-Stack Rails Engineer (`Mitre Media`) | `live_active` (200) | `Software Development` → `Software Engineering` | `CA` (no city) → `CA` (no city) | `remote` / `Full-time` → unchanged | `21` → `18` (`-Full-Stack, -Microservices, -System Architecture, -Web Applications, +Tailwind CSS`) | `ENRICH_IN_PLACE` |
| **15** | `remotive` / `2091173` | Content Creator - YouTube (`Metics Media`) | `live_active` (200) | `Marketing` → `Non-Technical` | `CA` (no city) → `CA` (no city) | `remote` / `Full-time` → unchanged | `2` (`AI/ML, Shopify`) → `2` (unchanged) | `RECLASSIFY_NON_TECH_REVIEW` |
| **16** | `remotive` / `1680495` | Remote Office Assistant (`Coalition Technologies`) | `live_active` (200) | `Marketing` → `Non-Technical` | `XX` (no city) → `XX` (no city) | `remote` / `Full-time` → unchanged | `15` → `16` (`-Frontend, +Data Analysis, +Google Sheets`) | `RECLASSIFY_NON_TECH_REVIEW` |
| **17** | `remotive` / `2091137` | Senior Data Engineer (`Lemon.io`) | `live_active` (200) | `Data and Analytics` → `Data & Analytics` | `CA` (no city) → `CA` (no city) | `remote` / `Full-time` → unchanged | `47` → `45` (`-Automation, -Full-Stack, -Infrastructure, -Site Reliability, +Apache Airflow, +Machine Learning`) | `ENRICH_IN_PLACE` |
| **18** | `remotive` / `2091171` | Customer Service Representative (`ShyftOff`) | `live_active` (200) | `Customer Service` → `Non-Technical` | `US` (no city) → `US` (no city) | `remote` / `Contract` → unchanged | `0` → `0` | `RECLASSIFY_NON_TECH_REVIEW` |
| **19** | `remotive` / `2091136` | Senior React Full-stack Developer (`Lemon.io`) | `live_active` (200) | `Software Development` → `Software Engineering` | `CA` (no city) → `CA` (no city) | `remote` / `Full-time` → unchanged | `43` → `42` (`-Automation, -Full-Stack, -Site Reliability, +Data Analysis, +Machine Learning`) | `ENRICH_IN_PLACE` |
| **20** | `remotive` / `2086540` | Inside Sales Contractor (`Credit Wellness, LLC`) | `live_active` (200) | `Sales` → `Non-Technical` | `XX` (no city) → `XX` (no city) | `remote` / `Full-time` → unchanged | `2` (`CRM, Google Sheets`) → `2` (unchanged) | `RECLASSIFY_NON_TECH_REVIEW` |
| **21** | `arbeitnow` / `telecom-account-executive-berlin-114854` | Telecom Account Executive (`Canonical_Managed_Posts`) | `live_active` (200) | `Software Engineer` → `Non-Technical` | `DE` (`Berlin`) → unchanged | `on_site` / `Unknown` → unchanged | `0` → `2` (`Linux, Machine Learning`) | `RECLASSIFY_NON_TECH_REVIEW` |
| **22** | `arbeitnow` / `technical-author-multiple-roles-and-seniority-levels-berlin-327110` | Technical Author (`Canonical_Managed_Posts`) | `live_active` (200) | `Software Engineer` → `Unknown` | `DE` (`Berlin`) → unchanged | `on_site` / `Unknown` → unchanged | `0` → `2` (`Git, Linux`) | `ENRICH_IN_PLACE` |
| **23** | `arbeitnow` / `software-alliances-director-emea-berlin-236215` | Software Alliances Director, EMEA (`Canonical_Managed_Posts`) | `live_active` (200) | `Software Engineer` → `Unknown` | `DE` (`Berlin`) → unchanged | `on_site` / `Unknown` → unchanged | `0` → `0` | `ENRICH_IN_PLACE` |
| **24** | `arbeitnow` / `software-alliance-ecosystem-manager-berlin-418811` | Software Alliance Ecosystem Manager (`Canonical_Managed_Posts`) | `live_active` (200) | `Software Engineer` → `Unknown` | `DE` (`Berlin`) → unchanged | `on_site` / `Unknown` → unchanged | `0` → `0` | `ENRICH_IN_PLACE` |
| **25** | `arbeitnow` / `senior-web-engineer-berlin-194701` | Senior Web Engineer (`Canonical_Managed_Posts`) | `live_active` (200) | `Software Engineer` → `Software Engineering` | `DE` (`Berlin`) → unchanged | `on_site` / `Unknown` → unchanged | `1` (`Web Engineering`) → `4` (`Data Science, Docker, Kubernetes, Linux`) | `ENRICH_IN_PLACE` |
| **26** | `arbeitnow` / `senior-staff-principal-engineer-berlin-36361` | Senior/Staff/Principal Engineer (`Canonical_Managed_Posts`) | `live_active` (200) | `Software Engineer` → `Software Engineering` | `DE` (`Berlin`) → unchanged | `on_site` / `Unknown` → unchanged | `0` → `13` (`C, C++, Data Science, Docker, Flutter, Go, Kubernetes, NoSQL, Python, React, Rust, SQL, TypeScript`) | `ENRICH_IN_PLACE` |
| **27** | `arbeitnow` / `senior-software-engineer-python-mongodb-berlin-362804` | Senior Software Engineer - Python/MongoDB (`Canonical_Managed_Posts`) | `live_active` (200) | `Software Engineer` → `Software Engineering` | `DE` (`Berlin`) → unchanged | `on_site` / `Unknown` → unchanged | `0` → `4` (`Kubernetes, Linux, MongoDB, Python`) | `ENRICH_IN_PLACE` |
| **28** | `arbeitnow` / `senior-software-engineer-python-golang-kubernetes-berlin-148145` | Senior Software Engineer - Python/Golang - Kubernetes (`Canonical_Managed_Posts`) | `live_active` (200) | `Software Engineer` → `DevOps & Cloud` | `DE` (`Berlin`) → unchanged | `on_site` / `Unknown` → unchanged | `1` (`Cloud Engineering`) → `5` (`Data Science, Go, Kubernetes, Linux, Python`) | `ENRICH_IN_PLACE` |
| **29** | `arbeitnow` / `senior-software-engineer-maas-berlin-134510` | Senior Software Engineer - MAAS (`Canonical_Managed_Posts`) | `live_active` (200) | `Software Engineer` → `Software Engineering` | `DE` (`Berlin`) → unchanged | `on_site` / `Unknown` → unchanged | `1` (`Cloud Engineering`) → `6` (`Data Science, Go, Linux, Python, React, TypeScript`) | `ENRICH_IN_PLACE` |
| **30** | `arbeitnow` / `senior-software-engineer-digital-workplace-berlin-341649` | Senior Software Engineer - Digital Workplace (`Canonical_Managed_Posts`) | `live_active` (200) | `Software Engineer` → `Software Engineering` | `DE` (`Berlin`) → unchanged | `on_site` / `Unknown` → unchanged | `1` (`Web Engineering`) → `8` (`Data Engineering, Data Science, Go, Kubernetes, PostgreSQL, Python, React, TypeScript`) | `ENRICH_IN_PLACE` |

---

## 5. Safety & Execution Sign-Off Gate

- **Neon PostgreSQL Access:** Strictly `BEGIN READ ONLY` + `ROLLBACK` (`transaction_read_only = on` verified).
- **Production DB State Untouched:** Still `36` total / `36` active rows (`20` legacy pilot + `16` Phase 21) and historical snapshots `2026-11-30` (`20` rows) and `2026-12-07` (`36` rows).
- **Zero Side Effects:** No deletions, no deactivations, no scheduled workflow activations, no Git commits or pushes executed.

**Production execution has NOT been started.** Awaiting explicit operator sign-off on [phase24_1_manifest.json](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/docs/phase24_1_manifest.json) (and separate decision on the `5` legacy `RECLASSIFY_NON_TECH_REVIEW` items) before running controlled Core + Analytics ingestion.

# Phase 23 — Legacy Pilot Data Remediation Report (`job_id` 11–30)

**Audit Date:** `2026-12-07`  
**Scope:** All `20` initial pilot postings (`job_id` 11–20 Remotive, `job_id` 21–30 Arbeitnow) evaluated read-only via [remediation.py](../etl/app/core_loader/remediation.py). **Zero production database updates or deactivations performed.**

---

## 1. Executive Remediation Summary

| Metric | Result (`20` Pilot Jobs) | Notes |
|---|---:|---|
| Live Availability Check | **20 / 20 Live (`HTTP 200`)** | `0` expired or 404 postings (`10/10` Remotive matched in live API feed; `10/10` Arbeitnow verified HTTP 200 on original URLs, though aged past page 5 of live API). |
| Application URLs Valid | **20 / 20 (`100%`)** | All `job_url` values validated `http/https` and reachable. |
| Recommended: `ENRICH_IN_PLACE` | **16** | Updates normalized roles and/or backfills missing extracted skills (`job_id` 26: `0 → 13`, `job_id` 27: `0 → 4` incl. `Python`, `MongoDB`, `Kubernetes`, `Linux`). |
| Recommended: `RECLASSIFY_NON_TECH_REVIEW` | **4** | Genuine non-technical pilot roles (`job_id` 15, 16, 20, 21) flagged for explicit lifecycle decision (`is_active = FALSE` only upon sign-off, preserving `2026-11-30` & `2026-12-07` snapshots). |
| Recommended: `EXPIRE_UNAVAILABLE` | **0** | No dead postings detected. |
| Cross-Source Duplicate Flags (`Canonical` overlap) | **0 auto-matched** *(gap identified)* | Arbeitnow `company_name="Canonical_Managed_Posts"` normalizes to `canonical-managed-posts`, whereas Greenhouse `_board_token="canonical"` normalizes to `canonical`. Company alias mapping is recommended before remediation execution. |

---

## 2. Full Before / After Comparison (`job_id` 11–30)

| `job_id` | Source | Title | Before Role → After Role | Before Skills → After Skills | Live Status | Recommended Action |
|---:|---|---|---|---:|---|---|
| 11 | `remotive` | `Produktspezialist:in (German-speaking)` | `Customer Service` → `Unknown` *(note 1)* | `4 → 4` | Live `200` (API+URL) | `ENRICH_IN_PLACE` |
| 12 | `remotive` | `WordPress Theme & Plugin Developer` | `Software Development` → `Unknown` *(note 1)* | `3 → 2` | Live `200` (API+URL) | `ENRICH_IN_PLACE` |
| 13 | `remotive` | `Content Reviewer - United States` | `All others` → `Unknown` *(note 1)* | `3 → 3` | Live `200` (API+URL) | `ENRICH_IN_PLACE` |
| 14 | `remotive` | `Tech Lead Full-Stack Rails Engineer` | `Software Development` → `Unknown` *(note 1)* | `21 → 18` *(added `Tailwind CSS`)* | Live `200` (API+URL) | `ENRICH_IN_PLACE` |
| 15 | `remotive` | `Content Creator - YouTube` | `Marketing` → `Non-Technical` | `2 → 2` | Live `200` (API+URL) | `RECLASSIFY_NON_TECH_REVIEW` |
| 16 | `remotive` | `Remote Office Assistant` | `Marketing` → `Non-Technical` | `15 → 16` | Live `200` (API+URL) | `RECLASSIFY_NON_TECH_REVIEW` |
| 17 | `remotive` | `Senior Data Engineer` | `Data and Analytics` → `Data & Analytics` | `47 → 45` *(added `Apache Airflow`, `Machine Learning`)* | Live `200` (API+URL) | `ENRICH_IN_PLACE` |
| 18 | `remotive` | `Customer Service Representative` | `Customer Service` → `Unknown` *(non-tech candidate)* | `0 → 0` | Live `200` (API+URL) | `ENRICH_IN_PLACE` *(or non-tech rule update)* |
| 19 | `remotive` | `Senior React Full-stack Developer` | `Software Development` → `Software Engineering` | `43 → 42` | Live `200` (API+URL) | `ENRICH_IN_PLACE` |
| 20 | `remotive` | `Inside Sales Contractor` | `Sales` → `Non-Technical` | `2 → 2` | Live `200` (API+URL) | `RECLASSIFY_NON_TECH_REVIEW` |
| 21 | `arbeitnow` | `Telecom Account Executive` | `Software Engineer` → `Non-Technical` | `0 → 2` (`Linux`, `Machine Learning`) | Live `200` (URL) | `RECLASSIFY_NON_TECH_REVIEW` |
| 22 | `arbeitnow` | `Technical Author (multiple roles and seniority levels)` | `Software Engineer` → `Unknown` | `0 → 2` (`Git`, `Linux`) | Live `200` (URL) | `ENRICH_IN_PLACE` |
| 23 | `arbeitnow` | `Software Alliances Director, EMEA` | `Software Engineer` → `Unknown` *(non-tech candidate)* | `0 → 0` | Live `200` (URL) | `ENRICH_IN_PLACE` *(or non-tech rule)* |
| 24 | `arbeitnow` | `Software Alliance Ecosystem Manager` | `Software Engineer` → `Unknown` *(non-tech candidate)* | `0 → 0` | Live `200` (URL) | `ENRICH_IN_PLACE` *(or non-tech rule)* |
| 25 | `arbeitnow` | `Senior Web Engineer` | `Software Engineer` → `Software Engineering` | **`1 → 4`** (`Data Science`, `Docker`, `Kubernetes`, `Linux`) | Live `200` (URL) | `ENRICH_IN_PLACE` |
| 26 | `arbeitnow` | `Senior/Staff/Principal Engineer` | `Software Engineer` → `Software Engineering` | **`0 → 13`** (`C`, `C++`, `Python`, `Go`, `Rust`, `React`, `TypeScript`, `Docker`, `Kubernetes`, `SQL`, `NoSQL`, `Flutter`, `Data Science`) | Live `200` (URL) | `ENRICH_IN_PLACE` |
| 27 | `arbeitnow` | `Senior Software Engineer - Python/MongoDB` | `Software Engineer` → `Software Engineering` | **`0 → 4`** (`Kubernetes`, `Linux`, `MongoDB`, `Python`) | Live `200` (URL) | `ENRICH_IN_PLACE` |
| 28 | `arbeitnow` | `Senior Software Engineer - Python/Golang - Kubernetes` | `Software Engineer` → `DevOps & Cloud` | **`1 → 5`** (`Data Science`, `Go`, `Kubernetes`, `Linux`, `Python`) | Live `200` (URL) | `ENRICH_IN_PLACE` |
| 29 | `arbeitnow` | `Senior Software Engineer - MAAS` | `Software Engineer` → `Software Engineering` | **`1 → 6`** (`Data Science`, `Go`, `Linux`, `Python`, `React`, `TypeScript`) | Live `200` (URL) | `ENRICH_IN_PLACE` |
| 30 | `arbeitnow` | `Senior Software Engineer - Digital Workplace` | `Software Engineer` → `Software Engineering` | **`1 → 8`** (`Data Engineering`, `Data Science`, `Go`, `Kubernetes`, `PostgreSQL`, `Python`, `React`, `TypeScript`) | Live `200` (URL) | `ENRICH_IN_PLACE` |

---

## 3. Remediation Audit Observations & Safe Execution Policy

1. **Skill Recovery Success (`job_id` 25–30):**
   - Decoding HTML entities (`html.unescape`) plus running `TaxonomySkillExtractor` recovered **`40` real `job_skills` links** across `job_id` 25–30 — completely resolving zero-skill pilot engineers `job_id=26` (`0 → 13`) and `job_id=27` (`0 → 4`, extracting `Python`, `MongoDB`, `Kubernetes`, `Linux`).
2. **Classifier Precision Gaps Surfaced by Note (1):**
   - `WordPress Theme & Plugin Developer` (`job_id=12`) and `Tech Lead Full-Stack Rails Engineer` (`job_id=14`) shifted from `"Software Development"` to `"Unknown"` because `roles.py` lacked explicit regex patterns for `"WordPress ... Developer"` / `"Rails Engineer"` / `"Tech Lead"`, while `Customer Service Representative` (`18`) and `Software Alliances Director / Ecosystem Manager` (`23, 24`) also hit `"Unknown"` instead of `"Non-Technical"`. These patterns should be added before applying any automated remediation writes.
3. **Historical Snapshot Preservation & Non-Destructive Lifecycle:**
   - Existing snapshots (`2026-11-30` and `2026-12-07`) remain immutable historical records (`fact_job_postings` keys on `(job_id, date_key)`).
   - Remediation updates will only touch future snapshots and mutable core fields (`technology_role`, `job_skills`) upon explicit approval, never deleting rows or rewriting `2026-11-30` / `2026-12-07` history.

# Job Data Quality Report (Phase 19 Audit)

**Scope:** Code-level and reconciled baseline assessment of core, staging, and analytics quality across extraction, normalization, and loading. No database writes or live ETL executions performed.

---

## 1. Current Baseline Metrics (Core & Pending Staging)

| Metric | Live Core Baseline (`20` Jobs, `2026-11-30`) | Phase 20 Staged Reconciliation (`33` Planned Tech/Unknown + `37` Non-Tech Excluded) | Primary Root Cause |
|---|---:|---:|---|
| **Active Core Postings** | `20` (`10` Remotive, `10` Arbeitnow) | `90` staged (`11` Remotive, `20` Arbeitnow, `29` Greenhouse, `30` Lever) | Capped pilot + Phase 21 gate |
| **Valid `job_url` Coverage** | `20 / 20` (`100.0%`) | `33 / 33` (`100.0%`) | Normalized `url`/`absolute_url`/`hostedUrl` fallback |
| **Salary Coverage (`salary_min/max`)** | `0 / 20` (`0.0%`) | `1 / 33` (`3.0%`) | ATS feeds omit structured compensation; Remotive `salary` text often empty |
| **Zero-Skill Jobs (`jobs_missing_skills`)** | `7 / 20` (`35.0%`) | `20 / 33` (`60.6%`) | Sparse ATS `tags[]`; un-aliased skills; zero-skill non-technical/ambiguous titles |
| **Missing / `XX` Location (`Global / Unspecified`)** | `2 / 20` (`10.0%`) | `7 / 33` (`21.2%`) | German non-hub cities (`Magdeburg`, `Konz`, `Karlsruhe`) & unmapped countries (`Costa Rica`, `South Korea`) |
| **Non-Technical Role Contamination** | Low in 20-job pilot | `37 / 79` raw staged were non-tech; German/role fallback leaked 7 records pre-fix | Synthetic `"Software Engineer"` fallback in `_extract_role()` (flagged in Phase 21.6) |
| **Cross-Source / Batch Duplicate Candidates** | `0` in 20-job pilot | `1` within-batch (`greenhouse:toast:8038744`) | Dual Greenhouse posting IDs for identical Dublin Android role |

*(Sources: [PHASE_20_CONTROLLED_STAGING_WRITE_REPORT.md](PHASE_20_CONTROLLED_STAGING_WRITE_REPORT.md), [PHASE_21_FINAL_PRE_APPROVAL_AUDIT.md](PHASE_21_FINAL_PRE_APPROVAL_AUDIT.md), [DATA_COVERAGE_AND_EXPANSION_ASSESSMENT.md](etl/DATA_COVERAGE_AND_EXPANSION_ASSESSMENT.md).)*

---

## 2. Dimension-by-Dimension Assessment

### 2.1 Salary Coverage (`0%` Pilot -> `~3%` Phase 20 Reconciliation)
- **What is implemented ([salary.py](../etl/app/transformers/salary.py), [normalizer.py](../etl/app/transformers/normalizer.py#L87-L106)):**
  - Reads numeric `salary_min`/`salary_max`, `salaryRange.{min,max}`, and falls back to `parse_salary_text()` on `raw_payload["salary"]` with currency aliases (`USD`, `EUR`, `GBP`, `INR`, `CAD`, `AUD`, `CHF`, `SEK`, `PLN`) and period normalization (`hourly`, `monthly`, `annual`).
  - Safeguards exist against `"401k"`, `"Series A"`, `"24/7"`, and `"years of experience"` false positives.
- **Why coverage stays near zero:**
  1. Greenhouse `/v1/boards/{token}/jobs?content=true` and Lever `/v0/postings/{company}` **do not expose structured salary fields** in standard list endpoints (Lever includes optional `salaryRange` only on select US postings).
  2. Free-text compensation ranges frequently live inside `content` / `descriptionPlain` (e.g., US pay-transparency ranges in NY/CA/WA postings) rather than top-level `salary`, which `JobNormalizer` does **not** extract from descriptions.
  3. Cross-currency analytics (`v_salary_summary` in [create_analytics_views.sql](../sql/postgresql/07_views/create_analytics_views.sql#L65-L88)) groups strictly by `(role, currency, period)` without FX conversion—preventing false currency mixing, but fragmenting small sample sizes until volume scales.

### 2.2 Location & Country Coverage (`10%` `XX` Pilot -> `21.2%` `XX` in Phase 20)
- **What is implemented ([location.py](../etl/app/transformers/location.py)):**
  - Deterministic city/state/country/region normalization returning `XX` (`Unknown / Global`) when uncertain rather than guessing.
- **Observed Quality Gaps:**
  1. **Missing Country Aliases:** Common hiring countries observed in Phase 20/21 (`Costa Rica`, `South Korea`) lacked entries in `_COUNTRY_ALIASES`, resolving to `XX` (`Seoul, South Korea` kept `city="Seoul"` with `country_code="XX"`!).
  2. **German Secondary Cities (Arbeitnow):** Cities like `Magdeburg`, `Karlsruhe`, `Eschenburg`, `Konz` are absent from the German city hub map, resolving to `XX` (`on_site` / `remote`) instead of `DE`.
  3. **ATS Sub-Campus Strings:** Lever/Greenhouse strings like `"Bengaluru-VTP, India"`, `"Bangalore - DD"`, `"Bangalore - WF"` create duplicate canonical city variants (`Bengaluru` vs `Bangalore` vs `Bengaluru-VTP`), fragmenting location rows.
  4. **Lever Country Hint Limitation:** Only `country` top-level hint is checked; multi-office `offices[]` metadata on Greenhouse is ignored when `location.name` is vague (e.g., `"Remote"` or `"EMEA"`).

### 2.3 Employment Type & Work Mode Coverage ([employment.py](../etl/app/transformers/employment.py))
- **Employment Type:** Maps standard tokens (`full-time`, `permanent`, `contract`, `part-time`, `internship`, `freelance`). **Gap:** Greenhouse `jobs` list endpoint commonly omits `employment_type` completely (`metadata` array isn't parsed for `"Employment Type"`), and German/EU Arbeitnow `job_types` (`"Festanstellung"`, `"Vollzeit"`, `"Teilzeit"`, `"Werkstudent"`, `"Praktikum"`) are not in `_EMPLOYMENT_MAP` -> all map to `Unknown`!
- **Work Mode:** Maps `work_mode` / `workplaceType` (`remote`, `hybrid`, `on-site`) with `remote_flag` fallback and `"remote"` substring fallback in `location_hint`. **Gap:** Remotive forces `remote_flag=True` cleanly, whereas Greenhouse boards returning `"Hybrid - Dublin"` vs `"San Francisco, CA"` (with `remote` mentioned only in title/description) often map to `unknown` (`50%+` `unknown` on Greenhouse/Lever in Phase 21!).

### 2.4 Skill Extraction Coverage (`35%` -> `60.6%` Zero-Skill Without Expansion)
- **What is implemented ([skills.py](../etl/app/transformers/skills.py)):**
  - Deterministic 3-way classifier (`TECHNICAL_SKILL`, `NON_TECHNICAL_TAG`, `AMBIGUOUS_REVIEW`) + description fallback when explicit tags yield 0 skills (`extract_skills()`).
- **Observed Quality Gaps:**
  1. **Tag Sparsity on ATS Feeds:** Greenhouse and Lever rarely populate `tags[]`/`skills[]`, forcing reliance on `description` fallback.
  2. **High `0`-Skill Rate on Short/German/Ambiguous Descriptions:** In Phase 20, `20 / 33` planned jobs still had `0` skills—either because they were non-technical/ambiguous titles (`House Manager`, `Content - Intern`, `Growth Lead`, `Kaufmännischer Betriebsmanager`) or because modern stack terms (e.g. `dbt`, `Airflow`, `Snowflake`, `LangChain`, `LLM`, `RAG`, `Prometheus`, `Grafana`, `Helm`, `ArgoCD`, `FastAPI`, `Tailwind CSS`, `Kotlin`, `Spark`, `ClickHouse`) were missing or under-aliased in older runs.
  3. **No Description Supplementation by Default:** Notice `CoreLoader.run(..., supplement_skills_from_description: bool = False)` skips description extraction whenever **even 1** explicit tag exists (`Remotive` job with `tags=["Python"]` will miss `AWS`, `Docker`, `PostgreSQL` listed in its description unless `supplement_skills_from_description=True` is enabled!).

### 2.5 Role Classification & Non-Technical Contamination
- **Historical Defect Identified in Phase 21.6:** `JobNormalizer._extract_role()` defaulted missing source role/department metadata to synthetic `"Software Engineer"`, which fooled `classify_role()` into tagging German marketing, finance, retail, and sales postings (`Online-Marketing & Sales`, `Finanzberater`, `Filialleiter`, `Betriebsmanager`) as `"Software Engineering"`.
- **Action Required Before Scaling:** Ensure missing role metadata passes `None` / `"Unknown"` (never `"Software Engineer"`), preserve legitimate `IT & Infrastructure` / `SAP` / `Systemadministrator` roles, and filter `Non-Technical` postings strictly before core/analytics loading (`include_non_technical=False`).

---

## 3. Quality Targets for Scaled Production Dataset

| Dimension | Current Pilot (`20` Jobs) | Target After Expansion & Reliability Fixes |
|---|---:|---|
| **Active Core Postings** | `20` | `1,500 – 4,000+` active tech postings |
| **Non-Technical Contamination** | Excluded manually | `< 2%` (filtered deterministically before core) |
| **Zero-Skill Tech Jobs** | `35%` (pilot) / `60.6%` (Phase 20 raw) | `< 12%` across verified technical roles |
| **Unknown (`XX`) Location Rate** | `10%` (pilot) / `21.2%` (Phase 20) | `< 8%` (after country/city + German hub expansion) |
| **Salary Coverage (Explicit Only)** | `0%` | `12% – 25%` (via US/EU transparency ranges + Ashby/Adzuna/Remotive text) |
| **Active Snapshot History** | `1` date (`2026-11-30`) | `30+` consecutive daily `date_key` snapshots with verified expiry |

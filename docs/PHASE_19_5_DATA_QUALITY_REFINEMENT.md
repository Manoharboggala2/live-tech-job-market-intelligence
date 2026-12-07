# Phase 19.5 — Data Quality Refinement, Skill Fallback, Role Filtering & Location Normalization

## 1. Executive Summary
Phase 19.5 addressed the three data-quality gaps identified during Phase 19.0 while preserving all read-only Neon safety protections:
1. **Skill Extraction Fallback & HTML Cleaning**: Removed generic role/domain words (`Backend`, `Frontend`, `Full-Stack`, `Infrastructure`, `Automation`, etc.) from canonical skills so generic tags trigger description fallback cleanly, and added double-HTML-unescape + HTML tag stripping before regex extraction.
2. **Role Classification & Non-Tech Filtering**: Added `classify_role()` with 10 canonical `RoleCategory` values (`Software Engineering`, `Data & Analytics`, `DevOps & Cloud`, `Cybersecurity`, `IT & Infrastructure`, `Product & Technical Management`, `QA & Testing`, `Technical Support`, `Non-Technical`, `Unknown`) and configurable `include_non_technical` filtering (default `True` to avoid silent behavioral change).
3. **Location Normalization Refinement**: Added US/Indian states, additional tech hub cities, parenthetical/dash ATS formats, and multi-office (`;` / `|`) resolution without guessing countries across multi-country strings.
4. **Remotive Over-Return Safety**: `RemotiveConnector` now deterministically slices results above `config.limit` and tracks both `last_raw_returned_count` and `last_retained_count` while marking `RunCompleteness.CAPPED`.

---

## 2. Implemented Refinements

### 2.1 Skill Fallback (`etl/app/transformers/skills.py`, `etl/app/core_loader/loader.py`)
- Source-provided tags are classified first; if zero canonical technical skills are produced (even when generic or industry tags exist), description extraction runs automatically.
- Valid canonical explicit tags preserve existing explicit-only behavior unless `supplement_skills_from_description=True`.
- Double-escaped HTML (e.g. `&amp;nbsp;`, `&lt;p&gt;`) from Greenhouse/Remotive is unescaped and stripped before matching.
- Ambiguity guards (`Go`, `R`, `C`, `Spring`, `Excel`) and duplicate prevention remain enforced.

### 2.2 Role Classification (`etl/app/transformers/roles.py`, `etl/app/core_loader/loader.py`)
- Title is evaluated first so engineers inside business units (e.g. `"Software Engineer"` in `"Finance"`) remain `Software Engineering`.
- `include_non_technical: bool = True` (default) preserves existing pipeline volume while normalizing roles into `RoleCategory` values.
- Setting `include_non_technical=False` auditably excludes `RoleCategory.NON_TECHNICAL` rows into `report.excluded_records` (`excluded_non_technical_count`) while preserving `RoleCategory.UNKNOWN`.

### 2.3 Location Normalization (`etl/app/transformers/location.py`)
- Evaluates known cities before ambiguous state/country tokens so `"San Francisco, CA"` resolves to `US` (not Canada `CA`), while `"Toronto, CA"` resolves to `CA`.
- Resolves multi-office strings cleanly when all concrete branches share one country (`"Bengaluru, India | Hyderabad, India"` → `IN`), and keeps `XX` when branches span different countries (`"New York, USA | London, UK"`).

### 2.4 Remotive Limit & Quality Audit Metrics
- `RemotiveConnector.fetch_raw_jobs()` tracks `last_raw_returned_count` vs `last_retained_count`, truncating excess items when `len(records) > config.limit` and preserving `RunCompleteness.CAPPED`.
- `CoreLoadReport` now records role counts (`technical_role_count`, `non_technical_role_count`, `unknown_role_count`, `excluded_non_technical_count`), skill source counts (`jobs_with_explicit_skills`, `jobs_with_description_fallback_skills`, `jobs_with_supplemented_skills`, `jobs_with_zero_skills`), `xx_country_mappings`, `remote_jobs_count`, and `salary_parsed_count`.

---

## 3. Before / After Live Sample Comparison (`N=79` Retained Cap, Read-Only Neon Reconciliation)

> **Note**: Sample-based metrics from bounded live API dry-runs (`<= 100` cap); not extrapolated to the full job market.

| Metric | Phase 19.2 (Before) | Phase 19.5.7 (`include_non_technical=True`) | Phase 19.5.7 (`include_non_technical=False`) |
|---|---:|---:|---:|
| Raw Returned / Retained | 1522 / 79 | 1522 / 79 | 1522 / 79 |
| Validated / Rejected | 79 / 0 | 79 / 0 | 79 / 0 |
| Existing Neon Matches (`skipped`) | 9 | 9 | 9 |
| New Jobs Planned | 70 | 70 | 33 |
| Non-Tech Roles Excluded | 0 | 0 (`37` tagged `Non-Technical`) | 37 (`auditable`) |
| Unknown Roles Preserved | — | 13 | 13 |
| New Raw `dim_role` Values | +30 raw strings | Normalized to `RoleCategory` | Normalized to tech/unknown |
| Arbeitnow New Jobs w/ Skills | 2 / 10 (20.0%) | 4 / 10 (40.0%) | 3 / 8 (37.5%) |
| New Jobs w/ Canonical Skills | 17 / 70 (24.3%) | 19 / 70 (27.1%) | 13 / 33 (39.4%) |
| `XX` Country Mappings (new jobs) | 22 / 79 (27.8% of total) | 14 / 70 (20.0%) | 7 / 33 (21.2%) |
| Lifecycle Expired Jobs | 0 | 0 | 0 |

---

## 4. Safety Confirmation & Remaining Limitations
- **Database Safety**: Zero Neon writes, migrations, or expiry operations occurred (`BEGIN READ ONLY` + `ROLLBACK`).
- **Remaining Limitations**:
  - `18`–`20%` `XX` mappings on non-country-specific remote/regional listings (e.g. Arbeitnow unspecified locations) remain conservative by design.
  - `20/33` technical/unknown sample jobs still had zero matched skills when postings lacked explicit tags and listed only high-level engineering concepts or unrecognized tools.

# Phase 23 — Source Collection Report (Read-Only Live Dry-Run)

**Collection Date:** `2026-12-07` (`12:10:13Z` – `12:14:45Z` fetch; `273.3s` total collection duration)  
**Target DB State Checked Against:** `neondb.public` (`36` active baseline jobs preserved untouched via `ReadOnlyReconcilingCoreRepository` inside `BEGIN READ ONLY`).

---

## 1. Source-by-Source Collection Funnel

> Raw API posting counts are **never** treated as verified unique technology jobs. Every job passed normalization, Pydantic validation, non-technical exclusion, same-source duplicate suppression, and cross-source ATS precedence deduplication.

| Source | Boards / Pages Configured | Completeness | Raw Extracted | Passed Schema Validation | Skipped (Already in Core) | Non-Technical Excluded | Same-Source Dups Excluded | Cross-Source Dups Excluded | **New Unique Tech Candidates** |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| **Greenhouse** | `24 / 24` HTTP 200 | `complete` | 5,669 | 5,669 (`100%`) | 4 | 2,005 | 126 | 0 | **3,534** |
| **Lever** | `13 / 13` HTTP 200 | `complete` | 1,045 | 1,045 (`100%`) | 7 | 261 | 3 | 0 | **774** |
| **Ashby** | `6 / 6` HTTP 200 | `complete` | 627 | 627 (`100%`) | 0 | 288 | 0 | 0 | **339** |
| **Arbeitnow** | `5` pages HTTP 200 | `capped` *(5-page limit)* | 1,447 | 1,447 (`100%`) | 0 | 226 | 85 | 6 | **1,130** |
| **Remotive** | `4 / 4` categories HTTP 200 (`35s` spacing) | `complete` | 14 *(from 56 raw field check)* | 14 (`100%`) | 11 | 1 | 0 | 0 | **2** |
| **Total** | **All 5 Sources Healthy** | **4 `complete`, 1 `capped`** | **8,802** | **8,802 (`0` rejected)** | **22** | **2,781 (`31.6%`)** | **214** | **6** | **5,779** |

*Note on Remotive categories:* `software-dev` returned `14` jobs, while `data`, `devops`, and `qa` returned `0` additional jobs during the `2026-12-07` window; all 4 category calls respected `35s` spacing cleanly (`105s` wall time).

*Note on Upstream Resilience Observed Live:* Lever hit 1 transient `ReadTimeout` during pagination and automatically recovered via jittered `PoliteHttpClient` retry (`retrying in 1.07s`) with `13/13` companies completing cleanly (`0` board/company errors across Greenhouse, Lever, and Ashby).

---

## 2. Scale Target Comparison (`500–1,000+` Target vs. Full 5-Source Dry-Run)

The full 43-board ATS + 5-page Arbeitnow run yields **`5,779` new candidates (`5,815` total active)**. However, **Quality Gate Analysis ([PHASE23_DATA_QUALITY_REPORT.md](PHASE23_DATA_QUALITY_REPORT.md)) identified two critical reasons to control the initial Phase 1 promotion batch rather than promoting all `5,779` rows at once**:

1. **Unclassified `UNKNOWN` Roles Passing Through:** `2,477` of the `5,779` promoted rows classified as `Unknown` (heavy concentration on Arbeitnow German listings where unrecognized non-technical roles are not blocked because `include_non_technical=False` only excludes `NON_TECHNICAL`).
2. **Controlled `500–1,000+` Initial Target Slice (`~800–1,000` Verified Tech Jobs):**
   - Filtering the `5,779` dry-run pool cleanly to **verified technical ATS postings** (excluding `UNKNOWN` roles and capping single giant boards / noisy Arbeitnow `UNKNOWN` pages) keeps the Phase 1 dataset squarely inside **`500 – 1,000+` high-precision tech postings** with `<15%` zero-skill/unknown rates, **`~15–20%` explicit salary coverage** (driven by Ashby & Lever), and minimal Neon free-tier footprint (`~15–25 MB`).

### Coverage Breakdown of Full `5,779` New Candidates
- **Companies:** `+572` new (`591` total projected).
- **Countries (`23` new countries):** `US: 2,294`, `XX: 1,472`, `GB: 423`, `IN: 386`, `DE: 252`, `FR: 196`, `IE: 130`, `CA: 119`, `NL: 115`, `CH: 79`, `SG: 75`, `AU: 65`, `JP: 63`, `SE: 21`, `KR: 20`, `BR: 17`, `IL: 15`, `PL: 14`, `MX: 9`, `ES: 5`, `CR: 3`, `NZ: 3`, `PT: 3`.
- **Salary Coverage:** **`368`** new jobs with structured compensation (`lever: 204`, `ashby: 162`, `remotive: 2`; **`47.8%` of Ashby tech promotions include structured salary**).
- **Skills Coverage:** `4,098` jobs with `>=1` skill (`19,458` new `job_skills` links; `+18` new canonical skills discovered: `BigQuery`, `Redshift`, `Prometheus`, `Grafana`, `Tableau`, `Artificial Intelligence`, `Vue.js`, `R`, `NoSQL`, `dbt`, `MongoDB`, `Ansible`, `NumPy`, `Django`, `Flask`, `Power BI`, `Apache Airflow`, `Tailwind CSS`).
- **Analytics Snapshot Simulation (`2026-12-07`):** `core_jobs_scanned=5,815`, `eligible_jobs=5,815`, `facts_inserted=5,815`, `bridges_planned=19,703`, `errors=[]`.

# Phase 30.1.5 — Experience-Level Classification and Filtering Implementation Report

**Date:** 2026-12-08  
**Strict Boundaries Preserved:** Zero Neon production writes, Migration `004` not applied, zero production indexes created/modified, existing ETL pipeline untouched, zero workflow/Netlify/Render/env changes, zero Git commits/pushes.

---

## 1. Existing Data Audit (Read-Only Neon Inspection)

- **Database:** `neondb` (`PostgreSQL 18.7`)
- **Total Active Jobs:** `3,997` (`0` missing/empty descriptions)
- **Existing Schema:** `job_postings` had no experience-level columns prior to Phase 30.1.5.
- **Title Keyword Distribution (Informational Only — Not Used for Fresher/Junior/Mid/Senior Classification):**
  - `117` titles with `intern` / `internship` / `co-op`
  - `76` titles with `junior` / `associate` / `graduate` / `entry-level` / `trainee`
  - `1,792` titles with `senior` / `staff` / `principal` / `lead`

---

## 2. Classification Rules

Implemented in [experience_classifier.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/experience_classifier.py) (`CLASSIFIER_VERSION = "v1.0.0"`):

| Category (`experience_level`) | Classification Rule |
|---|---|
| `fresher` | Description explicitly accepts `0` years of experience (`0 years`, `0-1 years`, `0-2 years`, `no experience required`, `fresh graduates welcome`) |
| `internship` | Explicitly advertised as an internship or co-op (title or role-level description phrasing; takes precedence over `fresher`) |
| `junior` | Description explicitly states `1–2` years of experience |
| `mid` | Description explicitly states a bounded range within `3–5` years (e.g. `3-5 years`) or exact `3` / `4` / `5` years without `+` |
| `senior` | Description explicitly states `> 5` years or `5+` / `6+` years of experience |
| `not_specified` | No explicit experience requirement found (`not_specified`), OR open-ended (`3+`, `4+`), cross-boundary, or conflicting requirements (`ambiguous`) |

**Strict Zero-Experience Guardrails:**
- Title keywords (`Junior`, `Associate`, `Graduate`, `Entry Level`, `Trainee`) **never** qualify a job as `fresher`.
- Missing/empty descriptions always yield `not_specified`.
- Conflicting requirements (e.g., `"0 years"` and `"3+ years"`, or `"3+ years"` React + `"5+ years"` overall) and cross-boundary ranges (e.g., `"2-4 years"`, `"3-6 years"`) are conservatively classified as `experience_level = 'not_specified'` with `classification_status = 'ambiguous'`.

---

## 3. Classification Coverage & Counts (Phase 30.1.5.1 Corrected vs. Initial Audit)

Re-audited read-only against all **`3,997`** active Neon jobs after correcting open-ended `3+` / `4+` rules:

| `experience_level` | `classification_status` | Initial Count | Corrected Count | Delta | Corrected Share |
|---|---|---:|---:|---:|---:|
| `fresher` | `confirmed` | **6** | **6** | `0` | 0.15% |
| `internship` | `confirmed` | **122** | **122** | `0` | 3.05% |
| `junior` | `confirmed` | **95** | **93** | `-2` | 2.33% |
| `mid` | `confirmed` | **330** | **100** | **`-230`** | 2.50% |
| `senior` | `confirmed` | **1,291** | **1,290** | `-1` | 32.27% |
| `not_specified` | `ambiguous` | **250** | **483** | **`+233`** | 12.08% |
| `not_specified` | `not_specified` | **1,903** | **1,903** | `0` | 47.61% |
| **Total** | | **3,997** | **3,997** | `0` | **100.00%** |

- **Confirmed Total:** `1,844` -> **`1,611`** (`233` open-ended `3+` / `4+` / `more than <5` postings moved conservatively to `ambiguous`).
- **Verified Fresher (`6` jobs):** Unchanged (`[515]`, `[2438]`, `[2591]`, `[2680]`, `[2684]`, `[2688]`). All 6 were re-verified from Neon evidence (`0–1` / `0–2` years or `New grad or 0-2 years`):
  - `[515]` Associate Solutions Architect (`0–2 years of professional experience, including recent graduates...`)
  - `[2438]` Product Manager: New Grad Accelerator (`New grad or 0-2 years of professional experience...`)
  - `[2591]` Associate Solutions Architect (`0–2 years of professional experience...`)
  - `[2680]` Software Engineer - Data Protection (`0 - 2 years of product development experience...`)
  - `[2684]` Software Engineer - Product Platform Security (`0-2 years of software development experience...`)
  - `[2688]` Software Engineer - Virtual Platform (`0-1 years of experience...`)

---

## 4. Architecture & Schema Changes

Prepared locally in [004_add_experience_classification.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/004_add_experience_classification.sql) (**not applied to Neon**):
- Added 7 columns to `job_postings`:
  - `experience_level VARCHAR(20) NOT NULL DEFAULT 'not_specified'`
  - `experience_classification_status VARCHAR(20) NOT NULL DEFAULT 'not_specified'`
  - `experience_required_years_min SMALLINT`
  - `experience_required_years_max SMALLINT`
  - `experience_classification_reason TEXT`
  - `experience_evidence TEXT`
  - `experience_classifier_version VARCHAR(20)`
- Added `CHECK` constraints `ck_job_postings_experience_level` and `ck_job_postings_experience_status`.
- Added partial composite index `idx_job_postings_experience_active ON job_postings (experience_level, experience_classification_status) WHERE is_active = TRUE` (`CREATE INDEX CONCURRENTLY IF NOT EXISTS`, must execute outside a transaction block).

---

## 5. Backend API Changes

- **[backend/app/api/jobs.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/api/jobs.py):** Added `experience_level: Literal["fresher", "internship", "junior", "mid", "senior", "not_specified"] | None = Query(default=None)` to `GET /api/jobs` (returns HTTP `422` on invalid values).
- **[backend/app/repositories/jobs.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/repositories/jobs.py):** Added `jp.experience_level = %s` to `_build_filters` (shared by `COUNT(*)` and `SELECT ... LIMIT`), returned experience fields in `search_jobs` and `get_job_detail`, and added `experience_levels` facet counts in `get_job_filters`.
- **[backend/app/services/jobs.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/jobs.py) & [models/jobs.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/models/jobs.py):** Extended `JobSummaryItem`, `JobDetailResponse`, and `JobFiltersResponse` without breaking existing fields.

---

## 6. Frontend Changes

- **[frontend/src/types/jobs.ts](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/types/jobs.ts) & [services/jobsApi.ts](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/services/jobsApi.ts):** Added `experience_level` query parameter serialization and `formatExperienceLevelLabel` / `formatRequiredYears` helpers.
- **[frontend/src/pages/JobExplorer.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/pages/JobExplorer.tsx):** Added **Experience Level** dropdown (`All experience levels`, `Fresher / Entry Level`, `Internship`, `Junior (1–2 years)`, `Mid-Level (3–5 years)`, `Senior (5+ years)`, `Not specified`), URL sync, page-1 reset, removable filter chip, and Browser Back/Forward support.
- **[frontend/src/components/jobs/JobCard.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/components/jobs/JobCard.tsx):** Displays `Fresher Friendly` badge **strictly** when `experience_level === 'fresher' && experience_classification_status === 'confirmed'`. Never shown for ambiguous or unspecified jobs.
- **[frontend/src/pages/JobDetails.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/pages/JobDetails.tsx):** Displays Experience Requirements card (level, classification status, confirmed required years, and plain-language explanation without internal implementation details).

---

## 7. Classification Accuracy & Ambiguous Cases

- **False-Positive Risk (Fresher):** `0` false positives observed across the `6` confirmed Fresher jobs on Neon. Guardrails block title-only matches (`Junior`, `Associate`, `Graduate`, `Entry Level`, `Trainee`) and give `internship` precedence over `fresher`.
- **Ambiguous Cases (`483` jobs):** Includes `233` newly reclassified open-ended `3+` / `4+` / `more than <5` descriptions (which may span Mid-Level and Senior), cross-boundary ranges (`2–3 years`, `2–4 years`, `3–6 years`), and multi-requirement conflicts (e.g., `"5+ years of software development experience"` alongside `"React.js 3+ years"`).

---

## 8. Performance Considerations

- Zero runtime description parsing occurs during `GET /api/jobs` requests.
- Filtering uses indexed `jp.experience_level = %s` on the partial index `idx_job_postings_experience_active` (`WHERE is_active = TRUE`).
- Existing ETL pipeline was not modified; controlled backfill + ETL integration require separate approval.

---

## 9. Regression Test Results

| Check | Command | Result |
|---|---|---|
| **Python Compilation** | `python -m compileall backend\app -q` | **Exit `0`** |
| **Backend Tests** | `python -m pytest backend\tests -v` | **42 passed, 0 failed** (`1.82s`, 3 deprecation warnings; includes [test_experience_classifier.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/tests/test_experience_classifier.py) & [test_jobs_api.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/tests/test_jobs_api.py)) |
| **Frontend Tests** | `npm test` (`vitest run`) | **4 test files, 26 passed, 0 failed** (`37.24s`) |
| **Frontend Build** | `npm run build` (`tsc -b && vite build`) | **Exit `0`** (`2,027` modules, `9.12s`) |

---

## 10. Remaining Limitations

1. Migration `004` is local-only and **must** be applied to Neon (along with a controlled one-time backfill using `classify_experience`) before deploying the Phase 30.1.5 backend.
2. `483` ambiguous and `1,903` unspecified jobs remain in `not_specified` by design to avoid guessing requirements.
3. Newly ingested jobs will default to `not_specified` until `classify_experience` is wired into the ETL pipeline under a separate approval.

---

## 11. Recommended Next Steps (Requiring Approval)

1. Approve and apply Migration `004` (`004_add_experience_classification.sql`) to Neon in autocommit mode.
2. Approve a controlled, one-time read-and-update backfill script using `classify_experience` for existing active `job_postings`.
3. Approve integrating `classify_experience` into the ETL ingestion/enrichment pipeline for future job runs, then deploy backend + frontend.

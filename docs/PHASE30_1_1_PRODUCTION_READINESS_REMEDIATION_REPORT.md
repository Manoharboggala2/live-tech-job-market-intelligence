# Phase 30.1.1 — Job Explorer Production Readiness Remediation Report

**Generated:** 2026-12-08  
**Strict Boundaries Preserved:** Zero Neon production writes, migration `003` not applied to Neon, zero production indexes created, zero ETL/workflow/Render/Netlify modifications, zero Git commits/pushes.

---

## 1. Root Cause of Each Remediated Issue

1. **Frontend Debounce Race Condition:** [JobExplorer.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/pages/JobExplorer.tsx) previously scheduled a 250ms `setTimeout` calling `setPage(1)` on initial mount even when search/filter text had not changed, overwriting rapid pagination (`page=2` → `page=1`).
2. **Missing URL State Synchronization:** `JobExplorer.tsx` stored search, filters, sort, and page in local `useState`, losing state on Browser Back/Forward and navigation back from `/jobs/:jobId`.
3. **Uncomparable Salary Sorting & Filtering:** Neon `job_postings` holds `262` `USD` salary rows across mixed periods (`144` `unknown`, `110` `annual`, `6` `monthly`, `2` `hourly`). Raw `salary_desc` sorting and `salary_min` filtering compared incompatible units.
4. **Unused FTS Index & Non-Concurrent DDL in Migration `003`:** `idx_job_postings_fts` (`GIN to_tsvector`) was unused by `JobsRepository` (`ILIKE`), and index statements were not marked `CONCURRENTLY` / partial (`WHERE is_active = TRUE`).

---

## 2. Files Modified

| File | Summary of Changes |
|---|---|
| [frontend/src/pages/JobExplorer.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/pages/JobExplorer.tsx) | Replaced local filter/page state with `useSearchParams()`, guarded 250ms debounce (`if (nextQ === urlQ && nextCity === urlCity && nextCompany === urlCompany) return;`), cancelled pending timers on change/unmount, prevented duplicate history entries, and removed salary sort & min-salary filter UI controls. |
| [frontend/src/components/jobs/JobCard.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/components/jobs/JobCard.tsx) & [JobDetails.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/pages/JobDetails.tsx) | Propagated `location.search` into `/jobs/:jobId` links and `"Back to Job Explorer"` link so returning from details preserves exact search/filter state. |
| [frontend/src/types/jobs.ts](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/types/jobs.ts) & [services/jobsApi.ts](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/services/jobsApi.ts) | Removed `'salary_desc'`, `salary_min`, `salary_currency`, `salary_currencies`; updated `formatSalaryRange` to label unknown periods as `(period unspecified)` rather than assuming annual. |
| [backend/app/api/jobs.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/api/jobs.py), [services/jobs.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/jobs.py), [repositories/jobs.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/repositories/jobs.py), [models/jobs.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/models/jobs.py) | Removed `salary_desc` from `_SORT_SQL_MAP` and `Literal` sort options (`422` if requested), rejected `salary_min`/`salary_currency` params with HTTP `422`, and removed `salary_currencies` from `/api/jobs/filters` while keeping salary display fields intact. |
| [003_job_explorer_search_indexes.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/003_job_explorer_search_indexes.sql) | Removed unused `idx_job_postings_fts`, switched all `CREATE INDEX` statements to `CREATE INDEX CONCURRENTLY IF NOT EXISTS`, made `idx_job_postings_title_trgm` and `idx_job_postings_explorer_active` partial (`WHERE is_active = TRUE`), and documented non-transactional execution & `neondb_owner` permissions. |
| [backend/tests/test_jobs_api.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/tests/test_jobs_api.py) & [frontend/src/pages/JobExplorer.test.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/pages/JobExplorer.test.tsx) | Added regression tests for mount debounce non-reset, debounce cancellation, direct URL loading, Browser Back/Forward, JobDetails round-trip, and `422` rejection of salary sort/filter params. |

---

## 3. Revised Migration 003 & Neon Read-Only Query-Plan Findings

### Revised Migration SQL ([003_job_explorer_search_indexes.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/003_job_explorer_search_indexes.sql))
- `CREATE EXTENSION IF NOT EXISTS pg_trgm;` *(requires `neondb_owner` / extension privilege)*
- `CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_job_postings_title_trgm ON job_postings USING GIN (title gin_trgm_ops) WHERE is_active = TRUE;`
- `CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_companies_name_trgm ON companies USING GIN (name gin_trgm_ops);`
- `CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_job_postings_explorer_active ON job_postings (technology_role, work_mode, posted_date DESC NULLS LAST, first_seen_at DESC, job_id DESC) WHERE is_active = TRUE;`

### Observed Neon `EXPLAIN ANALYZE` Plans (`BEGIN READ ONLY`, Before Index Creation, `3,997` Active Rows)

| Query Pattern | Observed Plan & Execution Time | Notes |
|---|---|---|
| `default_newest` | `Seq Scan on job_postings` + `top-N heapsort (30kB)` — **`24.900 ms`** | Fast at `3,997` rows |
| `company_filter` (`Databricks`) | `Seq Scan on companies` + `Bitmap Index Scan (idx_job_postings_company_id)` — **`0.940 ms`** | `idx_companies_name_trgm` helps once `companies` grows |
| `combined_filters` (`US`, `remote`, role, `Python`) | `Index Scan (idx_job_postings_role)` + `Index Only Scan (uq_job_skill)` — **`1.483 ms`** | Already index-backed |
| `general_keyword_python` (`q='Python'`) | `Seq Scan` + 7-way `OR` `ILIKE` — **`147.221 ms`** | Acceptable at `3,997` rows |
| `title_search_like` (`q='Senior Backend Engineer'`) | `Seq Scan` + `OR description ILIKE` — **`1,496.229 ms`** | **Limitation:** Unindexed `description ILIKE` inside the 7-way `OR` scans descriptions when `title` does not short-circuit. Trigram indexes on `title`/`companies.name` alone will not eliminate description scan overhead on multi-column `OR` `q` queries. |

---

## 4. Verification & Build Results (Post-Final Edit)

| Check | Command | Outcome |
|---|---|---|
| **Backend Compile** | `python -m compileall backend\app -q` | **Exit `0`** |
| **Backend Pytest** | `python -m pytest backend\tests -v` | **36 passed, 0 failed** (`3.68s`, 3 warnings) |
| **Frontend Vitest** | `npm test` (`vitest run`) | **4 files, 26 passed, 0 failed** (`7.09s`, exit `0`) |
| **Frontend Build** | `npm run build` (`tsc -b && vite build`) | **Exit `0`** (`built in 8.92s`, 2,027 modules) |

---

## 5. Remaining Limitations & Production Deployment Instructions

- **Remaining Limitations:** General keyword `q` searches scanning `description ILIKE` take `~150–1,500 ms` at `3,997` rows until a future phase adopts FTS (`tsvector`) or dedicated title/company search; salary sorting/filtering remains disabled until ETL normalizes annualized USD amounts.
- **Deployment Instructions (Awaiting Approval):**
  1. Review local diff.
  2. Run each statement in [003_job_explorer_search_indexes.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/003_job_explorer_search_indexes.sql) against Neon **outside a transaction block** (autocommit mode).
  3. Commit and push to `main` so Render & Netlify deploy.
  4. Smoke-test `/api/jobs`, `/jobs`, Browser Back/Forward, and verify `Market Overview` remains unaffected.

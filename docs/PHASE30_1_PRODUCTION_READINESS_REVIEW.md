# Phase 30.1 — Job Explorer Production Readiness Review

**Generated:** 2026-12-08  
**Scope:** Focused read-only audit of SQL migration `003`, `JobsRepository`, `JobsService`, `/api/jobs*`, and `JobExplorer` / `JobDetails` before any production migration, commit, or deploy.  
**Strict Boundaries Preserved:** Zero Neon writes, migration `003` not applied, zero production setting changes, zero commits/pushes, zero ETL/workflow edits.

---

## 1. Search Index Compatibility (`003_job_explorer_search_indexes.sql` vs. `JobsRepository`)

Inspected [003_job_explorer_search_indexes.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/003_job_explorer_search_indexes.sql), [backend/app/repositories/jobs.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/repositories/jobs.py), and Neon PostgreSQL `18.7` (`BEGIN READ ONLY`):

| Check | Status | Finding & Recommendation |
|---|---|---|
| `pg_trgm` extension & permissions | **Compatible** | `pg_trgm` `1.6` is available on Neon and `neondb_owner` owns the DB (`CREATE EXTENSION IF NOT EXISTS pg_trgm` is permitted). |
| `idx_job_postings_title_trgm` & `idx_companies_name_trgm` | **Compatible (Partial Benefit)** | Matches `jp.title ILIKE %s` and `comp.name ILIKE %s`. Note: `OR COALESCE(jp.description, '') ILIKE %s` in `_build_filters` still triggers a scan when `q` is non-empty unless description also uses trigram/FTS. |
| `idx_job_postings_fts` (`GIN to_tsvector`) | **Mismatch / Unused** | `JobsRepository` uses `ILIKE`, **not** `@@ plainto_tsquery('english', %s)`. Remove `idx_job_postings_fts` from `003` (avoiding unused GIN write/storage overhead) OR update `q` search to use `@@`. |
| `idx_job_postings_explorer_active` | **Compatible (Improve to Partial)** | Matches `(is_active, technology_role, work_mode, posted_date DESC NULLS LAST, first_seen_at DESC, job_id DESC)`. Adding `WHERE is_active = TRUE` reduces index size. |
| Locking / Migration safety | **Safe for 3,997 rows; use `CONCURRENTLY`** | On `3,997` rows, `CREATE INDEX` locks briefly (~20ms), but running `CREATE INDEX CONCURRENTLY` outside a transaction block avoids write blocking in production. |

---

## 2. Search Correctness & Join Cardinality

- **Verified Search Paths:** Title, company (`comp.name`), location (`city`, `country_name`, `raw_location`), description, and skill (`EXISTS` on `job_skills` + `skills`) all execute cleanly via parameterized `%s` queries.
- **Zero Row Multiplication:** `FROM job_postings jp JOIN companies comp ON comp.company_id = jp.company_id LEFT JOIN locations l ON l.location_id = jp.location_id` joins strictly on unique PKs (`company_id`, `location_id`). Skill filtering uses `EXISTS (...)` and skill badges load in one separate `ANY(%s)` batch query, so `COUNT(*)` and paged rows are never inflated.
- **Multi-Skill Semantics:** Multiple `skills=` params generate `AND EXISTS (...)` per skill (**AND semantics**: job must match all selected skills).
- **Wildcard Escaping:** `_escape_like` escapes `\`, `%`, `_` with `ESCAPE '\'`.

---

## 3. Salary Comparability Audit (Neon Read-Only Evidence)

Queried active `job_postings` (`262` of `3,997` rows have `salary_min IS NOT NULL OR salary_max IS NOT NULL`):

| Currency | Salary Period | Active Jobs |
|---|---|---:|
| `USD` | `unknown` | `144` |
| `USD` | `annual` | `110` |
| `USD` | `monthly` | `6` |
| `USD` | `hourly` | `2` |

**Critical Finding:** Currencies are currently `USD`, **but `salary_period` is NOT normalized** (`annual`, `monthly`, `hourly`, and `unknown` are mixed, and future feeds may add `EUR`/`GBP`/`INR`).
- Sorting via `COALESCE(salary_max, salary_min) DESC` (`salary_desc`) or filtering `salary_min` without requiring `salary_period = 'annual'` AND `salary_currency` compares incompatible units (e.g., `$10,000/monthly` vs `$120,000/annual` vs `$75/hourly`).
- **Missing salary safety:** `_build_filters` explicitly checks `(jp.salary_min IS NOT NULL OR jp.salary_max IS NOT NULL)` and `NULLS LAST`, so missing salary is never treated as `0`.
- **Required Fix Before Deploy:** Either restrict `salary_min` filter + `salary_desc` sort strictly to `salary_currency = 'USD' AND salary_period = 'annual'` (or require both currency + period params), or hide `salary_desc` sort / `Min Salary` filter until ETL normalizes annualized USD equivalents.

---

## 4. Pagination, API Behavior & Security

- **Deterministic Ordering:** Every sort key in `_SORT_SQL_MAP` ends with `jp.job_id DESC/ASC` tie-breakers.
- **Route Registration:** `GET /api/jobs/filters` is registered before `GET /api/jobs/{job_id}` in [backend/app/api/jobs.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/api/jobs.py).
- **Status Codes & Validation:** Invalid params (`country=DE;DROP`, `sort=invalid`, `page=0`, `page_size=200`, `job_id=0`) return `422`; missing/inactive jobs return `404`; DB outages return `503` with secrets masked.
- **URL & XSS Safety:** `_sanitize_http_url` (backend) and `isSafeExternalUrl` (frontend) reject non-`http(s)` schemes; external links use `target="_blank" rel="noopener noreferrer"`; `formatJobDescription` strips ATS HTML tags into plain text without `dangerouslySetInnerHTML`.

---

## 5. Frontend Integration Findings

- `/jobs` and `/jobs/:jobId` integrate cleanly into `Sidebar.tsx`, `TopNav.tsx`, and `App.tsx` without altering Market Overview or `/ai-career-assistant` / `/skill-gap-analyzer`.
- **Two UI/UX Gaps Identified:**
  1. **Debounce mount bug in [JobExplorer.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/pages/JobExplorer.tsx#L81-L91):** The 250ms debounce `useEffect` fires `setPage(1)` 250ms after initial mount even when text inputs haven't changed, overwriting rapid pagination (`page=2` → `page=1`) and causing a race in `JobExplorer.test.tsx`. Fix: guard with a `didMount` ref and only call `setPage(1)` when `searchInput`/`cityInput`/`companyInput`/`salaryMinInput` actually changed.
  2. **No URL query-string persistence:** `JobExplorer.tsx` uses local `useState` rather than `useSearchParams()`, so navigating `/jobs` → `/jobs/:id` → Browser Back resets active filters and page number.

---

## 6. Test Execution Results (Run During Review)

| Suite | Command | Outcome | Notes |
|---|---|---|---|
| **Backend Pytest** | `python -m pytest backend\tests -v` | **35 passed, 0 failed** (`1.34s`, 2 warnings) | All analytics + `test_jobs_api.py` tests pass |
| **Frontend Vitest** | `npm test` (`vitest run`) | **24 passed, 1 failed** (`9.05s`) | `JobExplorer.test.tsx` exposed the real `250ms` mount-debounce `setPage(1)` bug above |

---

## 7. Remaining Blockers & Final Recommendation

**Verdict: HOLD DEPLOYMENT FOR 3 SMALL TARGETED FIXES.**

Before running migration `003` or deploying Phase 30.1:
1. **Fix `JobExplorer.tsx` debounce `setPage(1)` bug** (and optionally sync filters to `useSearchParams()`) so all `25/25` frontend tests pass deterministically.
2. **Scope/guard cross-period & cross-currency salary sorting/filtering** in `JobsRepository` + `JobExplorer.tsx` (require `salary_period = 'annual'` + explicit currency, or defer `salary_desc` until ETL normalizes annualized USD).
3. **Align `003_job_explorer_search_indexes.sql` with `JobsRepository`:** Remove unused `idx_job_postings_fts` (or switch `q` to `@@`), make `idx_job_postings_explorer_active` partial (`WHERE is_active = TRUE`), and use `CONCURRENTLY`.

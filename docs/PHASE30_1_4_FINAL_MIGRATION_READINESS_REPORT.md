# Phase 30.1.4 — Final Job Explorer Migration Readiness Report

**Date:** 2026-12-08  
**Scope:** Read-only production-readiness audit of Phase 30.1 Public Job Explorer, Hybrid Job Search (Phase 30.1.3), and Migration `003` (`sql/postgresql/09_migrations/003_job_explorer_search_indexes.sql`).  
**Strict Boundaries Preserved:** Zero Neon production writes, Migration `003` not applied, zero production indexes created/modified/dropped, zero ETL/workflow/Netlify/Render/env changes, zero Git commits/pushes.

---

## 1. Executive Summary

**Final Recommendation: READY WITH CONDITIONS**

The Phase 30.1 Public Job Explorer and Phase 30.1.3 Hybrid Job Search implementation are **correct, SQL-injection safe, well-tested, and compatible with PostgreSQL 18.7 on Neon**. Standard search (`include_descriptions=false`, default) already executes in **`1.694–4.426 ms`** on production Neon data (`3,997` active jobs) without Migration `003`. Deep description search (`include_descriptions=true`) currently takes **`2,106.113–2,312.364 ms`** because it performs an unindexed `Seq Scan` with on-the-fly `to_tsvector()` over TOAST-stored descriptions (`13,034` shared buffer hits).

Migration `003` (`sql/postgresql/09_migrations/003_job_explorer_search_indexes.sql`) is **safe to consider for a separately approved production migration**, provided it is executed under the following conditions:
1. Executed **outside a transaction block** (autocommit mode, one statement at a time).
2. Post-execution verification confirms **`indisvalid = true`** on all four created indexes (since `IF NOT EXISTS` skips `INVALID` indexes left by an interrupted `CONCURRENTLY` build).
3. Post-migration read-only `EXPLAIN ANALYZE` confirms PostgreSQL selects `idx_job_postings_desc_fts` and deep description queries meet the `< 200 ms` target.

---

## 2. Verified Implementation Findings

All core files were inspected directly:
- **Backend Repository ([backend/app/repositories/jobs.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/repositories/jobs.py)):**
  - `JobsRepository._build_filters` constructs a `UNION` subquery on `jp.job_id IN (...)` when `q` is provided.
  - Standard search (`include_descriptions=False`) unions 4 branches: `jp_t.title`, `comp_c.name`, `l_l.{city, country_name, raw_location}`, and `s_q.name`.
  - Deep search (`include_descriptions=True`) appends a 5th `UNION` branch on `jp_d.description` using `to_tsvector('english', COALESCE(jp_d.description, '')) @@ websearch_to_tsquery('english', %s)`.
- **Backend Service & API ([backend/app/services/jobs.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/jobs.py), [backend/app/api/jobs.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/api/jobs.py)):**
  - `GET /api/jobs` exposes `include_descriptions: bool = Query(default=False)` and forwards it cleanly to `JobsService.search_jobs` -> `JobsRepository.search_jobs`.
  - Invalid `salary_min` / `salary_currency` parameters are explicitly rejected with HTTP `422`.
  - `_sanitize_http_url` restricts external URLs (`job_url`, `company_website_url`) to `http`/`https` with non-empty `netloc`.
- **Frontend ([frontend/src/pages/JobExplorer.tsx](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/pages/JobExplorer.tsx), [frontend/src/services/jobsApi.ts](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/services/jobsApi.ts), [frontend/src/types/jobs.ts](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/frontend/src/types/jobs.ts)):**
  - `"Include job descriptions"` checkbox defaults to `false`, persists `include_descriptions=true` in URL search params, resets `page` to `1` on toggle, adds a removable filter chip, and syncs with Browser Back/Forward.
  - Text-input debounce (`250 ms`) skips initial mount when `nextQ === urlQ && nextCity === urlCity && nextCompany === urlCompany`, preventing pagination race conditions.

---

## 3. Search Correctness Findings

| Check | Status | Verified Details |
|---|---|---|
| **Standard search coverage** | Verified | Covers `jp_t.title`, `comp_c.name`, `l_l.city`, `l_l.country_name`, `l_l.raw_location`, and `s_q.name`. |
| **Deep search isolation** | Verified | Appends the 5th `UNION` branch only when `include_descriptions=True`; standard branches are unchanged. |
| **Duplicate removal** | Verified | `UNION` (not `UNION ALL`) deduplicates `job_id`s across all matching branches. |
| **List & COUNT parity** | Verified | Both `COUNT(*)::int` and `SELECT ... LIMIT %s OFFSET %s` use the exact same `where_sql` and `params`. |
| **Pagination & sort stability** | Verified | All 4 entries in `_SORT_SQL_MAP` (`newest`, `oldest`, `title_asc`, `company_asc`) include `jp.job_id` as a deterministic tie-breaker. |
| **Active jobs only** | Verified | `jp.is_active = TRUE` is the base clause in `_build_filters`, and `WHERE jp.job_id = %s AND jp.is_active = TRUE` is enforced in `get_job_detail`. |
| **SQL injection & parameter binding** | Verified | Every dynamic filter value is bound via `%s`; `ILIKE` metacharacters (`\`, `%`, `_`) are escaped by `_escape_like`; `websearch_to_tsquery` safely parses arbitrary user punctuation/operators without throwing `tsquery` syntax errors. |
| **Skill filter semantics** | Verified | Each entry in `skills: list[str]` adds an `EXISTS (... LOWER(s_f.name) = LOWER(%s))` clause (`AND` semantics). |
| **Input validation** | Verified | `country` (`^[A-Za-z]{2}$`), `source` (`^[A-Za-z0-9_-]+$`), `work_mode` & `sort` (`Literal`), `include_descriptions` (`bool`), `page` (`1..1000`), `page_size` (`1..50`), `posted_within_days` (`1..365`) all return `422` on invalid values. |

**Minor Non-Blocking Observations:**
- The keyword `skills` branch in `_build_filters` (`js_q JOIN skills s_q`) does not filter `s_q.is_active = TRUE` (unlike `get_job_filters()`), though the outer `jp.is_active = TRUE` still prevents inactive jobs from being returned.
- `'english'` stemming in `to_tsvector`/`websearch_to_tsquery` does not stem non-English postings (e.g., German) and strips/normalizes punctuation-heavy tokens (`C++`, `Node.js`); standard search `ILIKE` preserves exact substring matching for those cases.

---

## 4. Migration `003` SQL Review

Inspected [003_job_explorer_search_indexes.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/003_job_explorer_search_indexes.sql):

1. `CREATE EXTENSION IF NOT EXISTS pg_trgm;`
   - **Verified:** `pg_trgm` is not currently installed on Neon (`EXTENSIONS: []`). Current role `neondb_owner` owns `neondb`, so extension creation is permitted.
2. `CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_job_postings_title_trgm ON job_postings USING GIN (title gin_trgm_ops) WHERE is_active = TRUE;`
   - **Verified:** Matches `jp_t.is_active = TRUE AND jp_t.title ILIKE %s ESCAPE '\'`.
3. `CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_companies_name_trgm ON companies USING GIN (name gin_trgm_ops);`
   - **Verified:** Matches `comp_c.name ILIKE %s` and `comp.name ILIKE %s`. `companies` is small (`352` rows, `120 kB`).
4. `CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_job_postings_desc_fts ON job_postings USING GIN (to_tsvector('english', COALESCE(description, ''))) WHERE is_active = TRUE;`
   - **Verified:** Expression (`to_tsvector('english', COALESCE(description, ''))`) and partial predicate (`WHERE is_active = TRUE`) match `JobsRepository._build_filters` character-for-character.
5. `CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_job_postings_explorer_active ON job_postings (technology_role, work_mode, posted_date DESC NULLS LAST, first_seen_at DESC, job_id DESC) WHERE is_active = TRUE;`
   - **Note:** Supports `technology_role` and `work_mode` filtering on active rows, **but** `_SORT_SQL_MAP["newest"]` sorts by `COALESCE(jp.posted_date, (jp.first_seen_at AT TIME ZONE 'UTC')::date) DESC`, which differs from `posted_date DESC NULLS LAST`. Consequently, PostgreSQL will still perform a fast `top-N heapsort` rather than an index-order scan for `newest` sorting.
6. **Locking & Transaction Safety:**
   - All 4 `CREATE INDEX CONCURRENTLY IF NOT EXISTS` statements avoid `SHARE` table write locks, require no table rewrites, and **must be executed outside a transaction block** (autocommit).
   - **Retry Caveat:** If a `CONCURRENTLY` build fails or is interrupted, PostgreSQL leaves an `INVALID` index (`indisvalid = false`). Re-running `CREATE INDEX CONCURRENTLY IF NOT EXISTS` will silently skip the invalid index; manual `DROP INDEX CONCURRENTLY IF EXISTS <index_name>;` is required before retrying.

---

## 5. Read-Only Neon Query-Plan Findings

**Environment (Measured in `BEGIN READ ONLY` on Neon):**
- **PostgreSQL Version:** `PostgreSQL 18.7 (1a43115) on aarch64-unknown-linux-gnu`
- **Role / DB:** `neondb_owner` / `neondb`
- **Table Stats:** `3,997` total jobs (`3,997` active), `352` companies, `287` locations; `job_postings` total size `21 MB`; `companies` total size `120 kB`.

### Measured Pre-Migration `EXPLAIN (ANALYZE, BUFFERS)` Results

| Query Scenario | `COUNT(*)` Time | `LIST (LIMIT 20)` Time | Key Observed Plan Nodes |
|---|---:|---:|---|
| 1. Default active listing | `1.541 ms` | `1.694 ms` | `Seq Scan on job_postings` (`252` buffers) + `top-N heapsort` (`29 kB`) |
| 2. Standard title/keyword (`q='Python'`) | `4.051 ms` | `4.426 ms` | `HashAggregate` over 4 `UNION` branches (`654` buffers total) |
| 3. Company filter (`company='Databricks'`) | `0.321 ms` | `0.415 ms` | `Seq Scan on companies` + `Bitmap Index Scan on idx_job_postings_company_id` (`44` buffers) |
| 4. Location search (`q='Berlin'`) | `2.583 ms` | `2.628 ms` | `HashAggregate` over 4 `UNION` branches + `idx_job_postings_location_id` (`563` buffers) |
| 5. Skill filter (`skills=['Python']`) | `3.633 ms` | `3.775 ms` | `Bitmap Index Scan on idx_job_skills_skill_id` + `Index Scan` on `job_postings_pkey` (`5,161` buffers) |
| 6. Deep description (`q='Python'`, unindexed) | `2,312.364 ms` | `2,133.723 ms` | `Seq Scan on job_postings jp_d` computing `to_tsvector()` (`13,034` buffers on `jp_d`) |
| 7. Deep description + filters (`q='Engineer'`, `US`, `remote`, `Python`, unindexed) | `2,106.113 ms` | `2,114.763 ms` | `Seq Scan on job_postings jp_d` (`2,097–2,106 ms`, `13,034` buffers) dominates total cost |

### Estimated Post-Migration Index Selection (Hypothetical — Not Yet Applied)

- **`idx_job_postings_desc_fts` (Estimate):** Because `JobsRepository` uses the exact expression `to_tsvector('english', COALESCE(jp_d.description, '')) @@ websearch_to_tsquery('english', %s)` with `jp_d.is_active = TRUE`, PostgreSQL 18.7 is **expected** to choose a `Bitmap Index Scan` on `idx_job_postings_desc_fts` instead of the `2.1–2.3s` `Seq Scan` + TOAST read. Actual post-migration latency must be verified with `EXPLAIN ANALYZE` after Migration `003` is applied.
- **`idx_job_postings_title_trgm` & `idx_companies_name_trgm` (Estimate):** At `3,997` and `352` rows, PostgreSQL's planner may still choose `Seq Scan` for short/common trigrams or `Bitmap Index Scan` for selective multi-character terms; standard search is already `0.4–4.4 ms`.

---

## 6. Production Migration Execution Procedure (Do Not Execute Here)

1. **Pre-Migration Checks (Read-Only):**
   - Verify target database and role (`SELECT current_database(), current_user, version();` -> `neondb`, `neondb_owner`, `PostgreSQL 18.7`).
   - Check for active long-running queries or DDL locks:
     ```sql
     SELECT pid, state, wait_event_type, wait_event, left(query, 80)
     FROM pg_stat_activity
     WHERE datname = current_database() AND state <> 'idle';
     ```
   - Snapshot existing indexes on `job_postings` and `companies` from `pg_indexes`.
2. **Required Permissions:**
   - `neondb_owner` (or database owner / superuser) for `CREATE EXTENSION IF NOT EXISTS pg_trgm` and index creation on `job_postings` and `companies`.
3. **Execute Outside a Transaction Block:**
   - Using `psql` in default autocommit mode (never `--single-transaction` / `-1`), run statements **one at a time** (or via `psql -v ON_ERROR_STOP=1 -f sql/postgresql/09_migrations/003_job_explorer_search_indexes.sql`, ensuring no `BEGIN`/`COMMIT` wrapper).
4. **Monitor Concurrent Index Creation:**
   - In a second session, observe progress if needed:
     ```sql
     SELECT pid, relid::regclass, index_relid::regclass, phase, blocks_done, blocks_total
     FROM pg_stat_progress_create_index;
     ```
5. **Verify Index Existence and Validity:**
   ```sql
   SELECT c.relname AS index_name, i.indisvalid, i.indisready
   FROM pg_index i
   JOIN pg_class c ON c.oid = i.indexrelid
   WHERE c.relname IN (
       'idx_job_postings_title_trgm',
       'idx_companies_name_trgm',
       'idx_job_postings_desc_fts',
       'idx_job_postings_explorer_active'
   );
   ```
   All 4 rows must report `indisvalid = true` and `indisready = true`.
6. **Identify & Recover from an Interrupted / Invalid Build:**
   - Any index with `indisvalid = false` is broken and ignored by the planner, and `CREATE INDEX CONCURRENTLY IF NOT EXISTS` will **skip** it.
   - Recover only the affected index:
     ```sql
     DROP INDEX CONCURRENTLY IF EXISTS <invalid_index_name>;
     -- Then re-run only the single CREATE INDEX CONCURRENTLY statement for <invalid_index_name>.
     ```
7. **Post-Migration Verification:**
   - Run read-only `EXPLAIN (ANALYZE, BUFFERS)` for `q='Python'` and `q='Engineer'` with `include_descriptions=True` to confirm `idx_job_postings_desc_fts` is selected and latency drops below `< 200 ms`.

---

## 7. Regression Verification Results

All checks were executed locally after all code/test inspections:

| Check | Command | Outcome |
|---|---|---|
| **Python Compilation** | `python -m compileall backend\app -q` | **Exit `0`** |
| **Backend Tests** | `python -m pytest backend\tests -v` | **36 passed, 0 failed** (`1.54s`, 3 deprecation warnings) |
| **Frontend Tests** | `npm test` (`vitest run`) | **4 test files, 26 passed, 0 failed** (`7.86s`, exit `0`) |
| **Frontend Production Build** | `npm run build` (`tsc -b && vite build`) | **Exit `0`** (`2,027` modules, built in `11.07s`) |

---

## 8. Remaining Risks

1. **Unindexed Deep Search Latency (`~2.1–2.3s`):** Until Migration `003` is applied, enabling `"Include job descriptions"` performs a sequential TOAST scan. (Mitigated in UX by `include_descriptions=false` default and explanatory label.)
2. **`CONCURRENTLY` Interrupted Build Risk:** If the migration session disconnects mid-build, an `INVALID` index can remain until dropped and rebuilt per Section 6.
3. **Stemming / Multi-Language Trade-off:** `'english'` FTS does not stem non-English descriptions and normalizes symbols like `C++` / `Node.js` (documented and acceptable for deep description search).
4. **Sort Index Mismatch (`idx_job_postings_explorer_active`):** Does not match `COALESCE(posted_date, ...)` in `_SORT_SQL_MAP["newest"]`; harmless at current scale (`~1.7 ms` top-N heapsort).

---

## 9. Recommendation

**READY WITH CONDITIONS** — Migration `003` is safe to consider for a separately approved production migration window using the autocommit, `indisvalid`-verified procedure in Section 6.

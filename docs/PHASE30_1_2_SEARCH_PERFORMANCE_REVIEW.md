# Phase 30.1.2 — Final Search Performance Verification Report

**Generated:** 2026-12-08  
**Scope:** Strictly read-only (`BEGIN READ ONLY`) audit of `JobsRepository` search SQL, revised migration `003`, measured Neon `EXPLAIN ANALYZE` query plans, and optimization trade-offs.  
**Strict Boundaries Preserved:** Migration `003` not applied, zero Neon indexes created, zero DB writes, zero code/workflow edits, zero commits/pushes.

---

## 1. Root Cause & Existing SQL Audit ([backend/app/repositories/jobs.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/repositories/jobs.py))

1. **Keyword Search Clauses (`q`):** `_build_filters` combines `jp.is_active = TRUE` with a **7-way cross-table `OR`**:
   - `jp.title ILIKE %s`
   - `comp.name ILIKE %s`
   - `COALESCE(l.city, '') ILIKE %s`
   - `COALESCE(l.country_name, '') ILIKE %s`
   - `COALESCE(l.raw_location, '') ILIKE %s`
   - `COALESCE(jp.description, '') ILIKE %s`
   - `EXISTS (SELECT 1 FROM job_skills js_q JOIN skills s_q ... WHERE s_q.name ILIKE %s)`
2. **Why `description ILIKE` Bottlenecks Cold & `COUNT(*)` Queries:**
   - Neon `job_postings` (`3,997` active rows) has heap size **`2,016 kB`**, total size **`21 MB`** (TOAST + indexes), average description **`7,458` chars**, max **`44,291` chars**.
   - Every `q` search evaluates `COALESCE(jp.description, '') ILIKE %s` across TOAST-stored descriptions on both `SELECT COUNT(*)` and `SELECT ... LIMIT 20`.
   - Furthermore, PostgreSQL cannot use `BitmapOr` across different joined tables (`jp`, `comp`, `l`, `EXISTS`), so cross-table `OR` disables index scans on `title` / `companies.name` whenever `description ILIKE` is in the same `OR`.
3. **Join Cardinality:** `company_id` and `location_id` are unique PK joins (`0` row multiplication; `COUNT(*)` is exact).

---

## 2. Revised Migration `003` Compatibility ([003_job_explorer_search_indexes.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/003_job_explorer_search_indexes.sql))

| Index | Definition | Supported Pattern | Assessment |
|---|---|---|---|
| `idx_job_postings_title_trgm` | `GIN (title gin_trgm_ops) WHERE is_active = TRUE` | `jp.is_active = TRUE AND jp.title ILIKE %s` | Valid partial trigram index; **not used** by 7-way cross-table `OR` `q` until query is split |
| `idx_companies_name_trgm` | `GIN (name gin_trgm_ops)` | `comp.name ILIKE %s` (`company` filter) | Valid; accelerates dedicated `company=` filter as `companies` grows |
| `idx_job_postings_explorer_active` | `(technology_role, work_mode, posted_date DESC NULLS LAST, first_seen_at DESC, job_id DESC) WHERE is_active = TRUE` | Active listing + role/work_mode filters + newest sort | Valid partial composite index; matches `is_active = TRUE` |
| Description coverage | *(None in `003`)* | `jp.description ILIKE %s` | Intentionally unindexed in `003`; remains bottleneck for `q` |

---

## 3. Measured Neon `EXPLAIN ANALYZE` Benchmarks (`BEGIN READ ONLY`, No New Indexes)

| Query Pattern | `LIST (LIMIT 20)` Measured | `COUNT(*)` Measured | Plan Notes |
|---|---:|---:|---|
| `default_newest` | **`2.448 ms`** | **`1.420 ms`** | `Seq Scan (3,997)` + `top-N heapsort (30kB)` |
| `company='Databricks'` | **`0.938 ms`** | **`0.310 ms`** | `Bitmap Index Scan (idx_job_postings_company_id)` |
| `combined_filters` (`US`, `remote`, role, `Python`) | **`0.071 ms`** | **`0.058 ms`** | `Index Scan (idx_job_postings_role)` + `uq_job_skill` |
| `q='Python'` (baseline, warm cache) | **`135.827 ms`** | **`132.505 ms`** | Cross-table `OR` + TOAST description `ILIKE` |
| `q='Senior Backend Engineer'` (baseline, warm cache) | **`147.523 ms`** *(cold: `1,496.229 ms`)* | **`148.344 ms`** | De-TOASTing `~7.5KB` descriptions dominates cold-cache latency |
| `NO_DESC` (`q='Python'`, excluding `description ILIKE`) | **`6.329 ms`** | **`5.914 ms`** | **~22x faster**, zero TOAST reads |
| `NO_DESC` (`q='Senior Backend Engineer'`) | **`5.241 ms`** (`9` rows vs `19`) | **`5.202 ms`** | Fast; `10` description-only matches excluded |
| `FTS_UNINDEXED` (`q='Python'`, no GIN index) | `1,263.317 ms` | `1,221.183 ms` | Unindexed `to_tsvector()` on 3,997 TOAST rows is slow *(only fast once GIN-indexed)* |

---

## 4. Optimization Alternatives Comparison

| Option | Storage & Write Cost | Query Complexity | Expected Performance (`3,997` → `50k` jobs) | Trade-Offs |
|---|---|---|---|---|
| **A. Partial `pg_trgm` GIN on `description`** | **High** (large index on 7.5KB HTML; slow 6-hourly ETL upserts) | Low | Still blocked by cross-table `OR` unless `UNION`ed | Heavy Neon free-tier storage & write amplification |
| **B. Separate `UNION` branches (`title`, `company`, `location`, `skills`, optional `description`)** | **Zero** extra storage beyond `003` | Medium (`job_id IN (... UNION ...)`) | **`~5–10 ms`** without description; `~140 ms` warm with description | Enables `003` trigram indexes immediately |
| **C. PostgreSQL FTS (`tsvector` + partial GIN) for `description`** | **Moderate** (smaller than `gin_trgm_ops`) | Medium (`websearch_to_tsquery` + `UNION`) | *Estimated* **`< 50 ms`** cold & warm at `50k` jobs *(requires post-migration `EXPLAIN`)* | Best full-text relevance (`engineer` ↔ `engineering`) |
| **D. Hybrid (`title/company/location/skills` fast path + FTS/optional `description`)** | Low–Moderate | Medium | **`~5–6 ms`** measured for structured fields; `< 50 ms` estimated with indexed FTS | Preserves exact counts, zero duplicates, best UX/cost balance |

---

## 5. Final Recommendation & Migration `003` Readiness

1. **Is revised migration `003` ready for production?**  
   **Yes — safe to apply (`CONCURRENTLY`, zero locking risk, low storage).** However, `003` **alone** will not accelerate `q` searches while `JobsRepository` keeps `OR COALESCE(jp.description, '') ILIKE %s` inside a cross-table `OR`.
2. **Recommended Follow-Up Query Change (Local Code, Zero Schema Change First):**
   - Rewrite `JobsRepository._build_filters(q=...)` to evaluate `jp.job_id IN (SELECT job_id ... UNION ...)` so PostgreSQL can use `idx_job_postings_title_trgm`, `idx_companies_name_trgm`, and `idx_job_skills_skill_id` independently, and either (a) match `title/company/location/skills` (`~5–6 ms`) with an explicit `"Include descriptions"` option, or (b) add a partial GIN FTS index on `description` (`to_tsvector('english', COALESCE(description, ''))`) + `websearch_to_tsquery` in a subsequent approved step and verify `< 200 ms` cold-cache via `EXPLAIN ANALYZE`.

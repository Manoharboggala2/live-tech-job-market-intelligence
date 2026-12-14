# Phase 1 Engineering Audit — Live Tech Job Market & Skill-Gap Intelligence Hub

**Date:** 2026-12-14  
**Scope:** Read-only full-stack architecture, performance, database reliability, security, test coverage, and Career Intelligence 3D pilot readiness audit.  
**Production Targets:** Frontend on Netlify (`https://live-tech-job-market-intelligence.netlify.app/`), Backend on Render (`https://live-tech-job-market-intelligence.onrender.com/`), Database on Neon PostgreSQL (`neondb`).

---

## 1. Executive Summary

The platform has a solid modular foundation (FastAPI + Psycopg 3 async + `AsyncConnectionPool` + React 18 + Vite + Tailwind + Recharts + 19 PostgreSQL schema/migration scripts). However, production readiness and performance are constrained by four primary categories of findings:

1. **Database Reliability (Partially Remediated Locally, Pending Deploy):** Local remediation just resolved three critical production defects—(a) `get_current_user()` holding a second pooled connection for the entire request duration (causing `PoolTimeout` at `max_size=5`), (b) `UndefinedColumn` (`42703`: `loc.state`, `jp.source_url`) and `InvalidColumnReference` (`42P10`: `SELECT DISTINCT ... ORDER BY LOWER(s.name)`), and (c) global exception masking (`"Analytics service temporarily unavailable."` on non-analytics routes). **These fixes are local and not yet deployed to Render.**
2. **Backend Scalability & CPU Blocking:** `RecommendationsRepository.list_candidate_jobs()` loads all ~4,000+ active jobs and all job skills into Python memory on every recommendation request without SQL-level limits or caching; `SkillMatchRepository.list_matched_jobs()` aggregates `COUNT(DISTINCT s.skill_id)` across all active jobs on every request; `argon2-cffi` password hashing and `pypdf`/`python-docx` resume extraction run synchronously on the asyncio event loop thread.
3. **Frontend Bundle & Request Waterfall:** `frontend/src/App.tsx` eagerly imports all 24 routes into a single **`858.16 kB` (`225.86 kB` gzip)** JS bundle with zero `React.lazy()` code splitting. On startup/navigation, `BackendStatusProvider`, `AuthContext`, `FiltersProvider`, `TopNav`, and `DashboardPage` trigger redundant or high-concurrency API waterfalls (e.g., `FiltersProvider` fetches `/api/analytics/filters` even on non-analytics routes; `TopNav` re-fetches `/api/users/me/notifications/unread-count` on every route change; `AuthContext` calls `/api/auth/refresh` even for anonymous visitors).
4. **Demo/Mock Pages vs. Live Data & Career Intelligence 3D Pilot:** Three routes (`AICareerAssistant.tsx`, `SalaryIntelligence.tsx`, `SkillGapAnalyzer.tsx`) still render static `mockData.ts`, whereas `SkillMatchPage.tsx` and `RecommendationsPage.tsx` use live Neon data. For the **Career Intelligence** 3D pilot, CSS 3D transforms + lightweight motion (`prefers-reduced-motion`-safe) are strongly recommended over Three.js / React Three Fiber to preserve fast LCP/INP and mobile battery life.

---

## 2. Existing Architecture Overview

| Layer | Technology | Key Modules |
|---|---|---|
| Frontend | React 18.3, TypeScript 5.6, Vite 6.0, Tailwind 3.4, Recharts 2.15, Lucide React | `frontend/src/App.tsx`, `context/{Auth,BackendStatus,Filters}Context.tsx`, `services/*Api.ts`, `pages/*.tsx` |
| Backend | FastAPI 0.162, Uvicorn 0.54, Python 3.10, Psycopg 3.3, `psycopg_pool` 3.3 | `backend/app/main.py`, `core/{config,database,logging,cache,security,event_loop}.py`, `api/*.py`, `services/*.py`, `repositories/*.py` |
| Database | Neon PostgreSQL (`neondb`) | Staging (`stg_job_postings`), Core (`job_postings`, `companies`, `locations`, `skills`, `job_skills`), Star Analytics (`fact_job_postings`, `bridge_job_skill`, `dim_*`), Auth/User (`users`, `user_sessions`, `user_profiles`, `user_resumes`, `user_skills`, `saved_jobs`, `job_applications`, `job_alerts`, `user_notifications`, `job_alert_deliveries`, `job_recommendation_feedback`) |
| ETL | Python pipeline + GitHub Actions | `etl/app/` (6-hourly collection + daily analytics snapshot + post-ETL alert evaluation hook) |

---

## 3. Frontend Performance Findings

1. **Monolithic JS Bundle (Measured):** `npm run build` (`tsc -b && vite build`) produces `dist/assets/index-CSHRkBYw.js` at **`858.16 kB` (`225.86 kB` gzip)** and `dist/assets/index-Dhgm4t97.css` at `29.66 kB` (`5.77 kB` gzip) across `2,051` modules, triggering Vite's `> 500 kB` chunk warning. `App.tsx` synchronously imports all 24 pages, Recharts, and `mockData.ts`.
2. **Global Filter Fetch on Non-Analytics Routes:** `FiltersContext.tsx` fetches `GET /api/analytics/filters` as soon as `backendStatus === 'connected'`, regardless of whether the user is on `/jobs`, `/login`, `/dashboard`, or `/profile`.
3. **Unauthenticated Refresh Call on Every First Load:** `AuthContext.tsx` unconditionally calls `POST /api/auth/refresh` on mount even for anonymous visitors browsing `/market-overview` or `/jobs`, adding an extra Render round-trip and expected 401 log noise.
4. **TopNav Notification Polling on Every Route Change:** `TopNav.tsx` has `[isAuthenticated, accessToken, location.pathname]` in `useEffect`, firing `GET /api/users/me/notifications/unread-count` on every single client-side route transition and silently swallowing errors (`.catch(() => {})`).
5. **Dashboard 6-Request Concurrent Burst:** Mounting `DashboardPage.tsx` fires 5 parallel authenticated calls via `Promise.all` (`profile`, `skills`, `saved-jobs`, `applications`, `recommendations/summary`) simultaneously with `TopNav`'s `unread-count` call.
6. **Context Re-render Scope:** `FiltersContext` passes a freshly allocated object literal on every render (not wrapped in `useMemo`), causing all filter consumers to re-render when unrelated state updates.
7. **Mock-Data Pages:** `AICareerAssistant.tsx`, `SalaryIntelligence.tsx`, and `SkillGapAnalyzer.tsx` still import `frontend/src/data/mockData.ts` instead of live APIs.

---

## 4. Backend Architecture Findings

1. **Authentication Connection Lifecycle (Fixed Locally, Pending Deploy):** `get_current_user` in `backend/app/api/auth.py` previously held `get_auth_service`'s DB connection open for the entire endpoint lifecycle, doubling connection usage per authenticated request. Fixed locally so `get_current_user` releases its connection before the route service checks out a connection.
2. **CPU-Bound Blocking on Event Loop:**
   - `AuthService.register()` and `AuthService.login()` invoke `argon2-cffi` synchronously on the asyncio event loop while holding a DB connection.
   - `ResumesService.upload_and_process()` executes `pypdf` / `python-docx` extraction and local storage writes synchronously on the event loop while holding a DB connection (`get_resumes_service`).
3. **In-Memory Cache & Rate Limiter Scope:** `analytics_cache` (`AnalyticsTTLCache`, max 256 entries, 300s TTL) and `auth_rate_limiter` are process-local in-memory structures. They reset on Render restarts/deploys and do not share state across multiple workers.
4. **Observability & Error Classification (Enhanced Locally, Pending Deploy):** `logging.py`, `database.py`, `base.py`, `main.py`, `analytics.py`, and `jobs.py` now emit structured JSON logs with `request_id`, `sqlstate`, `db_failure_kind`, `db_acquire_ms`, `db_hold_ms`, `db_query_ms`, and pool stats (`pool_size`, `pool_available`, `requests_waiting`) without logging DSNs, tokens, or SQL parameters.

---

## 5. API Performance Findings

*Note: Live production p50/p95/p99 latencies on Render are **unmeasured** in this read-only audit; targets below are engineering baselines.*

| Endpoint Group | Method & Path | Router / Service / Repo | Potential Bottleneck | Recommended Optimization | Validation Method |
|---|---|---|---|---|---|
| Recommendations | `GET /api/users/me/recommendations`, `/summary` | `api/recommendations.py` -> `RecommendationsService` -> `RecommendationsRepository` | Loads **all** active jobs (~4,000+) and **all** job skills into Python memory without SQL `LIMIT`; 7 sequential DB round-trips per request. | Pre-filter/rank in SQL with `LIMIT` or cache active job/skill catalog in `AnalyticsTTLCache` (short TTL); consolidate user signal queries. | Measure p95 latency & memory before/after with `db_query_ms` logs. |
| Skill Match | `GET /api/users/me/skill-match/jobs`, `/summary` | `api/skill_match.py` -> `SkillMatchService` -> `SkillMatchRepository` | Runs `COUNT(DISTINCT s.skill_id)` + `LEFT JOIN job_skills` + `GROUP BY` across all active jobs on every request. | Add composite covering index / short-TTL cache for active job skill counts; push pagination earlier where possible. | `EXPLAIN (ANALYZE, BUFFERS)` + `db_query_ms` comparison. |
| Auth | `POST /api/auth/login`, `/register` | `api/auth.py` -> `AuthService` -> `AuthRepository` | Synchronous Argon2id blocks event loop and holds DB connection during hashing (~50–150ms). | Offload Argon2id to `asyncio.to_thread()` and acquire DB connection only after password hashing/verification where applicable. | Concurrent login load test + event-loop lag check. |
| Resumes | `POST /api/users/me/resumes` | `api/resumes.py` -> `ResumesService` -> `ResumesRepository` | Synchronous PDF/DOCX extraction + file write while holding a DB connection. | Offload `extract_resume_text` to `asyncio.to_thread()` and release/defer DB connection during CPU/IO work. | Upload latency & pool hold time (`db_hold_ms`) check. |
| Analytics | `GET /api/analytics/*` | `api/analytics.py` -> `AnalyticsService` -> `AnalyticsRepository` | Cache miss runs multi-table star-schema aggregations across `fact_job_postings`; cache cold after Render spin-down. | Pre-warm `/overview` and `/filters` on startup (non-blocking) or keep `AnalyticsTTLCache` hit rate high. | Compare cached (`<200ms` target) vs uncached (`db_query_ms`). |
| Job Explorer | `GET /api/jobs`, `/filters`, `/{job_id}` | `api/jobs.py` -> `JobsService` -> `JobsRepository` | Standard search uses indexed UNION branches; deep description search uses GIN FTS. | Ensure `003_job_explorer_search_indexes.sql` is verified active in Neon; keep description FTS opt-in. | `EXPLAIN` on `search_jobs` + `db_query_ms`. |

---

## 6. PostgreSQL & Connection-Pool Findings

- **Pool Configuration (`backend/app/core/config.py`):** `min_size=1`, `max_size=5`, `db_connect_timeout_seconds=10`, `db_pool_wait_timeout_seconds=15.0`, `db_pool_max_idle_seconds=300.0`, `db_pool_max_lifetime_seconds=1800.0`, `db_pool_reconnect_timeout_seconds=30.0`, `db_statement_timeout_ms=15000`.
- **Neon Compatibility:** `max_size=5` is appropriate for Neon's pooled connection limits on a single Render instance now that authenticated requests hold at most 1 connection at a time.
- **Query Patterns:** Zero `SELECT *` queries across all 9 repositories. All `UndefinedColumn` (`loc.state`, `jp.source_url`) and `InvalidColumnReference` (`42P10`) defects were confirmed against live Neon (`BEGIN READ ONLY`) and fixed locally (`TOTAL FAILURES: 0` across 27 read-only checks).
- **Transaction Boundaries:** All write transactions use `self._conn.transaction()` on the injected connection.

---

## 7. Security & Reliability Findings

1. **JWT & Refresh Cookies:** Short-lived HS256 access tokens + Argon2id passwords + HttpOnly refresh cookies with `SameSite=None; Secure=True` in production and token-replay revocation in `user_sessions`.
2. **Secret Redaction:** `SecretRedactingFilter` in `logging.py` masks DSN credentials and `password`/`secret`/`token`/`api_key` patterns; `BaseRepository._execute_timed` never logs SQL text or parameter values.
3. **In-Memory Rate Limiter:** `auth_rate_limiter` in `security.py` is process-local and resets on Render restart.
4. **Uncommitted Local Reliability Fixes:** The local working tree contains critical fixes (`849053d` is committed, while `event_loop.py`, `auth.py`, `database.py`, `logging.py`, `base.py`, `main.py`, `analytics.py`, `jobs.py`, `saved_jobs.py`, `recommendations.py`, `skill_match.py` have uncommitted changes) that **must be reviewed, committed, pushed, and deployed** to take effect on Render.

---

## 8. 3D Design & UI Readiness — Pilot Module: Career Intelligence

Per the Design Rollout Strategy, **Career Intelligence** (`SkillMatchPage`, `RecommendationsPage`, and/or a unified Career Intelligence hub) is the sole pilot module; Dashboard, Jobs, Saved Jobs, and Profile remain untouched.

- **Recommended Architecture:**
  - **CSS 3D Transforms + Lightweight Motion (`framer-motion` or CSS/WAAPI)** inside a strictly scoped `frontend/src/features/career-intelligence/` module.
  - **Why NOT Three.js / `@react-three/fiber`:** Three.js + R3F adds ~500–700 kB+ to an already `858.16 kB` bundle, introduces WebGL context loss/memory risks on mobile, and provides no functional advantage over CSS 3D depth cards, layered glass surfaces (`backdrop-filter`), and animated SVG/Recharts skill-gap gauges.
  - **Accessibility & Mobile Guardrails:** Wrap all 3D tilt/parallax/transition effects in `@media (prefers-reduced-motion: reduce)` and disable pointer-hover 3D tilt on coarse pointers (`(pointer: coarse)`), using `transform` and `opacity` only for 60fps GPU compositing without layout shifts (`CLS < 0.1`).

---

## 9. Existing Test Coverage

- **Backend:** 16 test files under `backend/tests/`; **`80 passed, 3 warnings in 14.87s`** via `pytest -v` (covering auth, analytics, jobs, users, resumes, saved jobs, skill match, job alerts, recommendations, DI lifecycle, event loop, and DB reliability/observability). **Gap:** No automated load/concurrency stress test against a real `AsyncConnectionPool` or Render/Neon latency benchmark.
- **Frontend:** 11 test files (`*.test.ts` / `*.test.tsx`) under `frontend/src/`; **`11 test files, 43 passed` in `51.24s`** via `npx vitest run`. **Gap:** No automated Lighthouse / Web Vitals (LCP, CLS, INP) or Playwright E2E performance regression suite.

---

## 10. Critical Bugs & Production Risks

1. **[P0] Local Reliability & `UndefinedColumn` Fixes Not Yet Deployed to Render:** Render is still serving the pre-fix code until reviewed, committed, pushed, and deployed.
2. **[P0] Full-Catalog In-Memory Scoring in `RecommendationsService`:** `list_candidate_jobs()` fetches all ~4,000+ active jobs + skills on every call; as job count grows (e.g., 20k+ active jobs), this will cause OOM or >15s `statement_timeout` on Render.
3. **[P1] Monolithic `858.16 kB` Frontend Bundle:** Delays FCP/LCP on mobile and cold networks.
4. **[P1] Synchronous Argon2id & Resume Parsing on Asyncio Event Loop:** Blocks concurrent requests on single-worker Uvicorn.
5. **[P2] Demo/Mock Pages (`AICareerAssistant`, `SalaryIntelligence`, `SkillGapAnalyzer`):** Still render static `mockData.ts` instead of live Neon data.

---

## 11. Recommended Optimizations

See `docs/PHASE_1_OPTIMIZATION_BACKLOG.md` for the complete P0–P3 backlog with affected files, proposed solutions, risks, and verification methods.

---

## 12. Prioritized Implementation Roadmap

1. **Immediate (Deploy Gate):** Review, commit, push, and deploy existing local DB reliability + `UndefinedColumn` + observability fixes to Render; verify `/healthz/db` and authenticated endpoints in production.
2. **Phase 2 (Performance & Scalability — P0/P1):**
   - Backend: Bound/cache `RecommendationsRepository.list_candidate_jobs()` & `SkillMatchRepository`, offload Argon2id and resume extraction to `asyncio.to_thread()`.
   - Frontend: Add `React.lazy()` route code splitting + `manualChunks` (Recharts vendor chunk), scope `FiltersProvider` to analytics routes, deduplicate `TopNav` unread polling, memoize `FiltersContext`.
3. **Phase 3 (Career Intelligence 3D Pilot — P2/P3):**
   - Build scoped `Career Intelligence` light-theme 3D glass/depth UI module using CSS 3D transforms + reduced-motion/mobile fallbacks, backed by real `SkillMatch` and `Recommendations` APIs, and benchmark LCP/CLS/INP/CPU before wider rollout.

---

## 13. Performance Measurement Baseline & Missing Measurements

| Metric | Target | Current Baseline / Status |
|---|---|---|
| Frontend JS Bundle (Main Chunk) | < 250 kB raw / < 80 kB gzip | **Measured:** `858.16 kB` raw (`225.86 kB` gzip) |
| Frontend CSS Bundle | < 50 kB raw | **Measured:** `29.66 kB` raw (`5.77 kB` gzip) |
| Cached API p95 | < 200 ms | **Unmeasured** in live Render production |
| Normal DB-backed API p95 | < 500 ms | **Unmeasured** in live Render production |
| API Error Rate | < 0.5% | **Unmeasured** (Render logs showed 503s prior to local fix) |
| Frontend LCP / CLS / INP | < 2.5s / < 0.1 / < 200ms | **Unmeasured** (requires Lighthouse / Web Vitals run) |

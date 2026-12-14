# Phase 1 Optimization Backlog

Prioritized engineering backlog derived from `docs/PHASE_1_ENGINEERING_AUDIT.md`.

---

## P0 — Critical Reliability & Security Problems

### P0-1: Deploy Verified Local DB Reliability, `UndefinedColumn`, and Observability Fixes
- **Affected files:** `backend/app/api/auth.py`, `backend/app/core/{database,logging,event_loop}.py`, `backend/app/repositories/{base,saved_jobs,recommendations,skill_match}.py`, `backend/app/main.py`, `backend/app/api/{analytics,jobs}.py`
- **Problem:** Production Render still runs pre-fix code with 2-connection auth holds (`PoolTimeout`), `loc.state`/`jp.source_url` (`UndefinedColumn`), `42P10` (`InvalidColumnReference`), and generic `"Analytics service temporarily unavailable."` error masking.
- **Proposed solution:** Review, commit, push to `origin/main`, and deploy to Render; run post-deploy smoke checks.
- **Expected benefit:** Eliminates `PoolTimeout` deadlocks, `42703`/`42P10` 500/503 errors, and surfaces exact `sqlstate`/`db_failure_kind` in Render logs.
- **Risk:** Low (already verified by 80 backend unit tests and 27 live Neon read-only checks).
- **Verification method:** `GET /healthz/db`, `GET /api/users/me/profile`, `/saved-jobs`, `/applications`, `/recommendations/summary`, `/notifications/unread-count` on Render.
- **Dependencies:** User approval to commit, push, and deploy.

### P0-2: Bound & Cache `RecommendationsRepository.list_candidate_jobs()` Catalog Scan
- **Affected files:** `backend/app/repositories/recommendations.py`, `backend/app/services/recommendations.py`, `backend/app/core/cache.py`
- **Problem:** `list_candidate_jobs()` fetches **all** active jobs (~4,000+ rows) and **all** `job_skills` into Python memory on every recommendation request with no `LIMIT` or caching.
- **Proposed solution:** Cache the active candidate-job + skill snapshot in `AnalyticsTTLCache` with a short TTL (e.g., 60–120s) or push pre-filtering + bounded candidate selection (`LIMIT`) into SQL before Python scoring.
- **Expected benefit:** Prevents OOM / `statement_timeout` as active jobs scale past 10k+ and cuts DB round-trips from 7 to 1–2 per request.
- **Risk:** Medium (must preserve exact deterministic scoring and user-specific exclusions like applied jobs).
- **Verification method:** Benchmark `GET /api/users/me/recommendations` latency and memory, plus `test_recommendations_api.py` regression tests.
- **Dependencies:** P0-1.

---

## P1 — High-Impact Performance Improvements

### P1-1: Route-Level Code Splitting & Vendor Chunking in Frontend
- **Affected files:** `frontend/src/App.tsx`, `frontend/vite.config.ts`
- **Problem:** All 24 routes and Recharts are bundled into one `858.16 kB` (`225.86 kB` gzip) JS file, delaying initial page load.
- **Proposed solution:** Convert route imports in `App.tsx` to `React.lazy()` + `Suspense` fallback, and configure `build.rollupOptions.output.manualChunks` in `vite.config.ts` to split `react-vendor` and `recharts-vendor`.
- **Expected benefit:** Cuts initial JS payload significantly (~40–60% reduction on non-chart routes like `/jobs` and `/login`), improving LCP and mobile TTI.
- **Risk:** Low (standard Vite/React pattern; ensure loading fallback prevents CLS).
- **Verification method:** `npm run build` chunk size comparison and Lighthouse LCP/INP audit.
- **Dependencies:** None.

### P1-2: Eliminate Unnecessary Startup & Navigation API Waterfalls
- **Affected files:** `frontend/src/context/FiltersContext.tsx`, `frontend/src/context/AuthContext.tsx`, `frontend/src/components/layout/TopNav.tsx`
- **Problem:** `FiltersProvider` fetches `/api/analytics/filters` on non-analytics routes; `AuthContext` calls `/api/auth/refresh` for anonymous visitors; `TopNav` re-fetches `/api/users/me/notifications/unread-count` on every `location.pathname` change.
- **Proposed solution:** Lazy-load `/api/analytics/filters` only when an analytics route mounts; track a lightweight session-hint flag or throttle `TopNav` unread-count refreshes (e.g., on auth state change + explicit notification actions / 60s interval instead of every route click).
- **Expected benefit:** Reduces backend connection demand and eliminates wasted requests on public routes.
- **Risk:** Low-Medium (must ensure unread badge still updates after marking notifications read).
- **Verification method:** Network waterfall inspection in Chrome DevTools + `AuthContext.test.tsx` / `JobAlertsAndNotifications.test.tsx`.
- **Dependencies:** None.

### P1-3: Offload Blocking CPU/IO Work (`argon2-cffi`, `pypdf`, `python-docx`) from Event Loop
- **Affected files:** `backend/app/services/auth.py`, `backend/app/services/resumes.py`
- **Problem:** Synchronous Argon2id hashing/verification and PDF/DOCX text extraction block the single-worker Uvicorn asyncio event loop and hold DB connections during CPU/disk work.
- **Proposed solution:** Wrap `hash_password`, `verify_password`, and `extract_resume_text` in `await asyncio.to_thread(...)`, and acquire DB connections only around actual DB reads/writes in `upload_and_process`.
- **Expected benefit:** Keeps event loop responsive under concurrent logins and resume uploads and minimizes `db_hold_ms`.
- **Risk:** Low.
- **Verification method:** `test_auth_api.py`, `test_resumes_api.py`, and concurrent login/upload latency check.
- **Dependencies:** P0-1.

### P1-4: Optimize `SkillMatchRepository.list_matched_jobs()` Aggregation
- **Affected files:** `backend/app/repositories/skill_match.py`, `backend/app/services/skill_match.py`
- **Problem:** `list_matched_jobs()` computes `COUNT(DISTINCT s.skill_id)` across all active `job_postings` + `job_skills` on every request.
- **Proposed solution:** Pre-aggregate active job skill counts or cache active job skill-set metadata in `AnalyticsTTLCache` (short TTL), and ensure `COUNT(*)` / pagination only scans matching rows.
- **Expected benefit:** Faster `GET /api/users/me/skill-match/jobs` p95 response time.
- **Risk:** Medium (must preserve exact match percentage formula and filters).
- **Verification method:** `EXPLAIN (ANALYZE, BUFFERS)` + `test_skill_match_api.py`.
- **Dependencies:** P0-1.

---

## P2 — Important Architecture & UX Improvements

### P2-1: Memoize `FiltersContext` Provider Value & Deduplicate Dashboard Fetches
- **Affected files:** `frontend/src/context/FiltersContext.tsx`, `frontend/src/pages/DashboardPage.tsx`
- **Problem:** `FiltersContext` passes an un-memoized `value` object on every render; `DashboardPage` fires 5 separate calls on every visit.
- **Proposed solution:** Wrap `FiltersContext` value in `useMemo`; consider a lightweight `/api/users/me/dashboard-summary` or short-lived client cache for dashboard counts.
- **Expected benefit:** Fewer unnecessary React re-renders and faster `/dashboard` load.
- **Risk:** Low.
- **Verification method:** React DevTools Profiler + `UserDashboardAndProfile.test.tsx`.
- **Dependencies:** P1-2.

### P2-2: Wire or Retire Static Mock-Data Pages
- **Affected files:** `frontend/src/pages/AICareerAssistant.tsx`, `frontend/src/pages/SalaryIntelligence.tsx`, `frontend/src/pages/SkillGapAnalyzer.tsx`, `frontend/src/data/mockData.ts`
- **Problem:** Three routed pages still use hardcoded `mockData.ts` (`demo mode`), conflicting with the product requirement that every feature works with real data.
- **Proposed solution:** Either connect `SkillGapAnalyzer` / `SalaryIntelligence` to real `skillMatchApi` / `analyticsApi` endpoints (where data exists) or clearly gate/remove unbacked demo routes.
- **Expected benefit:** Eliminates stale mock data from production bundle and aligns product with real Neon data.
- **Risk:** Low.
- **Verification method:** Route audit + `npm run build`.
- **Dependencies:** Product confirmation.

### P2-3: Career Intelligence 3D Pilot Architecture (Scoped Module)
- **Affected files:** New scoped module under `frontend/src/features/career-intelligence/` (consuming existing `SkillMatchPage` / `RecommendationsPage` data)
- **Problem:** Current Career Intelligence UI uses flat standard cards without depth hierarchy or smooth transitions.
- **Proposed solution:** Build an isolated, reusable CSS 3D depth card & layered glass design system (`perspective`, `translateZ`, subtle pointer-parallax tilt, smooth GPU transitions, `prefers-reduced-motion: reduce`, coarse-pointer mobile fallback) without adding Three.js.
- **Expected benefit:** Premium SaaS visual feel on the Career Intelligence pilot with minimal bundle impact (<25 kB) and 60fps performance.
- **Risk:** Low (strictly scoped to Career Intelligence; does not touch Dashboard, Jobs, Saved Jobs, or Profile).
- **Verification method:** Lighthouse LCP/CLS/INP, Chrome Performance CPU/memory profile, mobile viewport check.
- **Dependencies:** Phase 2 performance baseline.

---

## P3 — Visual Refinements & Optional Enhancements

### P3-1: Automated Load & Web Vitals Telemetry Baseline
- **Affected files:** `backend/tests/` (async pool concurrency harness), `docs/` (baseline report)
- **Problem:** Live p50/p95/p99 API latencies and frontend LCP/CLS/INP are currently unmeasured.
- **Proposed solution:** Add a local `k6` / `locust` / `pytest` concurrency benchmark and Lighthouse CI check against preview builds.
- **Expected benefit:** Verifiable tracking against `<200ms` cached / `<500ms` DB-backed p95 and `<2.5s` LCP targets.
- **Risk:** Low (run only against local/staging, never production load-testing).
- **Verification method:** Reproducible benchmark report.
- **Dependencies:** P0–P1.

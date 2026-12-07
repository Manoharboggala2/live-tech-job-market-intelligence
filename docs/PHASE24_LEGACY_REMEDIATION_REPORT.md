# Phase 24 — Legacy Pilot Remediation Preview Report

**Generated:** 2026-12-07  
**Evaluator Module:** [remediation.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/remediation.py)  
**Scope:** Legacy pilot `job_postings` rows `job_id` 11–30 (20 rows; Phase 21 rows `31–46` untouched)  
**Execution Mode:** Strictly read-only (`BEGIN READ ONLY` + `ROLLBACK`, 0 Neon DB writes)

---

## 1. Executive Summary

All `20` legacy pilot jobs (`job_id` 11–30: `10` Remotive + `10` Arbeitnow) were re-evaluated against current Phase 24 role/skill normalizers and checked live via HTTP:
- **Live HTTP availability:** `20 / 20` returned **`live_active` (HTTP 200)**; `0` expired or closed.
- **`ENRICH_IN_PLACE`:** **`15`** rows (updated from `16` in Phase 23 because `job_id 18` moved to non-technical review).
- **`RECLASSIFY_NON_TECH_REVIEW`:** **`5`** rows (`job_id` 15, 16, 18, 20, 21 — requires explicit operator sign-off before changing historical active status).
- **Zero-skill legacy recovery:** `job_id` 22, 26, 27 gain verified skills from stored source descriptions (`0 → 2`, `0 → 13`, `0 → 4`).

---

## 2. Complete Row-by-Row Preview (`job_id` 11–30)

| `job_id` | Source | Title | Live Status | Before Role | Phase 24 Role | Skills (`Before → After`) | Recommended Action |
|---:|---|---|---|---|---|---|---|
| 11 | `remotive` | Produktspezialist:in (German-speaking) | `live_active` | Customer Service | Unknown | 4 → 4 | `ENRICH_IN_PLACE` |
| 12 | `remotive` | WordPress Theme & Plugin Developer | `live_active` | Software Development | Software Engineering | 3 → 2 | `ENRICH_IN_PLACE` |
| 13 | `remotive` | Content Reviewer - United States | `live_active` | All others | Unknown | 3 → 3 | `ENRICH_IN_PLACE` |
| 14 | `remotive` | Tech Lead Full-Stack Rails Engineer | `live_active` | Software Development | Software Engineering | 21 → 18 | `ENRICH_IN_PLACE` |
| 15 | `remotive` | Content Creator - YouTube | `live_active` | Marketing | Non-Technical | 2 → 2 | `RECLASSIFY_NON_TECH_REVIEW` |
| 16 | `remotive` | Remote Office Assistant | `live_active` | Marketing | Non-Technical | 15 → 16 | `RECLASSIFY_NON_TECH_REVIEW` |
| 17 | `remotive` | Senior Data Engineer | `live_active` | Data and Analytics | Data & Analytics | 47 → 45 | `ENRICH_IN_PLACE` |
| 18 | `remotive` | Customer Service Representative | `live_active` | Customer Service | Non-Technical | 0 → 0 | `RECLASSIFY_NON_TECH_REVIEW` |
| 19 | `remotive` | Senior React Full-stack Developer | `live_active` | Software Development | Software Engineering | 43 → 42 | `ENRICH_IN_PLACE` |
| 20 | `remotive` | Inside Sales Contractor | `live_active` | Sales | Non-Technical | 2 → 2 | `RECLASSIFY_NON_TECH_REVIEW` |
| 21 | `arbeitnow` | Telecom Account Executive | `live_active` | Software Engineer | Non-Technical | 0 → 2 | `RECLASSIFY_NON_TECH_REVIEW` |
| 22 | `arbeitnow` | Technical Author (multiple roles and seniority levels) | `live_active` | Software Engineer | Unknown | 0 → 2 | `ENRICH_IN_PLACE` |
| 23 | `arbeitnow` | Software Alliances Director, EMEA | `live_active` | Software Engineer | Unknown | 0 → 0 | `ENRICH_IN_PLACE` |
| 24 | `arbeitnow` | Software Alliance Ecosystem Manager | `live_active` | Software Engineer | Unknown | 0 → 0 | `ENRICH_IN_PLACE` |
| 25 | `arbeitnow` | Senior Web Engineer | `live_active` | Software Engineer | Software Engineering | 1 → 4 | `ENRICH_IN_PLACE` |
| 26 | `arbeitnow` | Senior/Staff/Principal Engineer | `live_active` | Software Engineer | Software Engineering | 0 → 13 | `ENRICH_IN_PLACE` |
| 27 | `arbeitnow` | Senior Software Engineer - Python/MongoDB | `live_active` | Software Engineer | Software Engineering | 0 → 4 | `ENRICH_IN_PLACE` |
| 28 | `arbeitnow` | Senior Software Engineer - Python/Golang - Kubernetes | `live_active` | Software Engineer | DevOps & Cloud | 1 → 5 | `ENRICH_IN_PLACE` |
| 29 | `arbeitnow` | Senior Software Engineer - MAAS | `live_active` | Software Engineer | Software Engineering | 1 → 6 | `ENRICH_IN_PLACE` |
| 30 | `arbeitnow` | Senior Software Engineer - Digital Workplace | `live_active` | Software Engineer | Software Engineering | 1 → 8 | `ENRICH_IN_PLACE` |

---

## 3. Historical Snapshot Immutability Guarantee

Verified via Neon PostgreSQL (`BEGIN READ ONLY`):
- `2026-11-30`: `20` `fact_job_postings` rows (`20` covering legacy `job_id` 11–30).
- `2026-12-07`: `36` `fact_job_postings` rows (`20` covering legacy `job_id` 11–30 + `16` Phase 21 jobs).

Future remediation execution MUST follow these non-destructive rules:
1. Update `job_postings` / `job_skills` rows **in place** without deleting or changing `job_id` keys or altering historical `fact_job_postings` rows for `2026-11-30` or past dates.
2. Only apply the `5` `RECLASSIFY_NON_TECH_REVIEW` actions with explicit human approval so historical trend baselines stay transparent and reversible.
3. No remediation writes were executed in Phase 24.

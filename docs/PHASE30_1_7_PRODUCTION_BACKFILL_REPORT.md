# Phase 30.1.7 — Production Experience Classification Backfill Report

**Date:** 2026-12-09  
**Target Database:** Neon PostgreSQL `neondb` (`public` schema, host `ep-super-star-bbv1snip-pooler.c-15.us-east-1.aws.neon.tech`, role `neondb_owner`)  
**Classifier Version:** `v1.0.0` ([experience_classifier.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/experience_classifier.py))  
**Strict Scope Preserved:** Updated **only** the 7 approved experience-classification columns on `public.job_postings`. Zero ETL/workflow/frontend/backend/deployment/Git changes; recovery snapshot retained intact.

---

## 1. Preflight Verification Results

- **Database Identity:** `neondb`, schema `public`, role `neondb_owner`.
- **Schema & Index:** All `7/7` Migration `004` columns verified; `ck_job_postings_experience_level` (`convalidated = True`) and `ck_job_postings_experience_status` (`convalidated = True`) verified; `idx_job_postings_experience_active` (`indisvalid = True`, `indisready = True`) verified.
- **Disk & Snapshot Guard:** `221,246.7 MB` free disk space; snapshot file did not pre-exist.
- **Pre-Backfill Job Counts:** `total = 4,241`, `active = 4,241`.

---

## 2. Execution Summary (`17` Keyset Batches, `250` Rows/Batch)

- **Execution Duration:** `1,562.31s` (`26m 45s` total including preflight/post-checks)
- **Records Inspected:** `4,241`
- **Records Classified:** `4,241`
- **Records Updated:** `4,241` (`16 × 250` + `1 × 241`)
- **Already-Matching Skipped:** `0`
- **Concurrently Changed Skipped:** `0`
- **Failed Records / Failed Batches:** `0` / `0` (`[]`)

---

## 3. Final Classification & Status Distribution (Verified in Neon)

| `experience_level` | `experience_classification_status` | Total Active Jobs | Share |
|---|---|---:|---:|
| `fresher` | `confirmed` | **6** | 0.14% |
| `internship` | `confirmed` | **127** | 2.99% |
| `junior` | `confirmed` | **103** | 2.43% |
| `mid` | `confirmed` | **107** | 2.52% |
| `senior` | `confirmed` | **1,341** | 31.62% |
| `not_specified` | `ambiguous` | **504** | 11.88% |
| `not_specified` | `not_specified` | **2,053** | 48.41% |
| **Total** | | **4,241** | **100.00%** |

- **Status Breakdown:** `confirmed = 1,684` (`39.71%`), `ambiguous = 504` (`11.88%`), `not_specified = 2,053` (`48.41%`).
- **Confirmed Fresher Jobs (`COUNT` query):** `6`
- **Invalid Records (`experience_level IS NULL OR experience_classification_status IS NULL`):** `0`

---

## 4. Evidence & Experience-Year Extraction Statistics

- **Active Jobs with `experience_classifier_version = 'v1.0.0'`:** `4,241 / 4,241`
- **Records with `experience_required_years_min`:** `1,966`
- **Records with `experience_required_years_max`:** `154`
- **Records with supporting `experience_evidence`:** `2,188`

---

## 5. Snapshot Durability & Checksum Verification

- **Absolute Snapshot Path:**  
  `C:\Users\manoh\.gemini\antigravity\brain\a5ceeb0a-ac75-4792-9180-b4782f288ea8\scratch\phase30_1_7_backfill_snapshot.jsonl`
- **Durability Protocol:** Appended per batch, `flush()`'d, `os.fsync()`'d, and read back with SHA-256 verification **before** each batch's `with conn.transaction():` committed.
- **Post-Backfill Full Integrity Audit:** `4,241` JSONL lines (`3,639,542` bytes), `4,241 / 4,241` SHA-256 checksums verified, `1:1` reconciliation with `4,241` committed updates.
- **Rollback Readiness:** Conditional rollback SQL (guarded by `IS NOT DISTINCT FROM` across all 7 `after_image` columns) is ready; `0` rollback actions needed and `0` rollback conflicts encountered. Snapshot file is retained intact.

---

## 6. Database Constraint & Index Integrity

- **Total / Active Jobs:** `total = 4,241`, `active = 4,241` (no unexpected inserts, deletes, or deactivations).
- **Constraints:** `ck_job_postings_experience_level` (`convalidated = True`), `ck_job_postings_experience_status` (`convalidated = True`).
- **Index:** `idx_job_postings_experience_active` (`indisvalid = True`, `indisready = True`).
- **Columns Modified:** Exclusively `experience_level`, `experience_classification_status`, `experience_required_years_min`, `experience_required_years_max`, `experience_classification_reason`, `experience_evidence`, and `experience_classifier_version`.

---

## 7. Production API Verification (`https://live-tech-job-market-intelligence.onrender.com`)

| Endpoint | HTTP Status | `total_count` | Sample First Result |
|---|---:|---:|---|
| `GET /healthz` | `200` | — | `{"status":"ok"}` |
| `GET /healthz/db` | `200` | — | `{"status":"ok","database":"connected"}` |
| `GET /api/jobs?page=1` | `200` | `4,241` | `Data & AI Engineer` (`exp=not_specified`) |
| `GET /api/jobs?experience_level=fresher` | `200` | `6` | `Associate Solutions Architect` (`exp=fresher`) |
| `GET /api/jobs?experience_level=internship` | `200` | `127` | `AI Engineer Intern (x/f/m) - Nantes` (`exp=internship`) |
| `GET /api/jobs?experience_level=junior` | `200` | `103` | `System Engineering Manager, Commercial` (`exp=junior`) |
| `GET /api/jobs?experience_level=mid` | `200` | `107` | `Senior Mobile Engineer (iOS) - Marketing & Merchandising Team` (`exp=mid`) |
| `GET /api/jobs?experience_level=senior` | `200` | `1,341` | `Staff Product Manager – Firefox Enterprise` (`exp=senior`) |

Every API `total_count` matches the Neon post-backfill distribution **exactly**.

---

## 8. Unresolved Issues

None (`0` failed batches, `0` invalid records, `0` API discrepancies). Note that newly ingested jobs from future ETL runs will default to `not_specified` until `classify_experience` is integrated into the ETL pipeline under a separate approval.

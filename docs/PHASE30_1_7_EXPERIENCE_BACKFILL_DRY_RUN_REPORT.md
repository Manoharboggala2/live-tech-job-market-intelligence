# Phase 30.1.7 — Experience Classification Production Backfill Dry-Run Report

**Date:** 2026-12-09  
**Target Database:** `neondb` (`public` schema, `PostgreSQL 18.7`, host `ep-super-star-bbv1snip-pooler.c-15.us-east-1.aws.neon.tech`, user `neondb_owner`)  
**Classifier:** [experience_classifier.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/experience_classifier.py) (`CLASSIFIER_VERSION = "v1.0.0"`)  
**Mode:** Strictly Read-Only Dry Run (`BEGIN READ ONLY` + `ROLLBACK`). Zero production writes performed.

---

## 1. Stage 1 — Pre-Execution Verification

- **Classifier Unit Tests:** `pytest backend/tests/test_experience_classifier.py -v` → **6 passed, 0 failed** (`0.15s`).
- **Schema Verification (`public.job_postings`):**
  - All 7 Migration `004` columns verified present: `experience_level`, `experience_classification_status`, `experience_required_years_min`, `experience_required_years_max`, `experience_classification_reason`, `experience_evidence`, `experience_classifier_version`.
  - Both `CHECK` constraints verified present: `ck_job_postings_experience_level`, `ck_job_postings_experience_status`.
  - Partial index verified valid & ready: `idx_job_postings_experience_active` (`indisvalid = True`, `indisready = True`).

---

## 2. Stage 2 — Production Dry-Run Coverage (`4,241` Active Jobs)

All `4,241` active rows in `public.job_postings` were read in keyset-paginated read-only batches (`500` rows/batch) and evaluated with `classify_experience(title, description)`:

| `experience_level` | `classification_status` | Proposed Count | Share | Previous Audit (`3,997` jobs) | Delta (`+244` new active jobs) |
|---|---|---:|---:|---:|---:|
| `fresher` | `confirmed` | **6** | 0.14% | 6 | `0` |
| `internship` | `confirmed` | **127** | 2.99% | 122 | `+5` |
| `junior` | `confirmed` | **103** | 2.43% | 93 | `+10` |
| `mid` | `confirmed` | **107** | 2.52% | 100 | `+7` |
| `senior` | `confirmed` | **1,341** | 31.62% | 1,290 | `+51` |
| `not_specified` | `ambiguous` | **504** | 11.88% | 483 | `+21` |
| `not_specified` | `not_specified` | **2,053** | 48.41% | 1,903 | `+150` |
| **Total** | | **4,241** | **100.00%** | **3,997** | **`+244`** |

### Additional Dry-Run Metrics
- **Total Active Jobs Inspected:** `4,241`
- **Eligible for Update:** `4,241` (`ALREADY_MATCHING: 0`, because all rows currently hold Migration `004` defaults)
- **Classification Status Breakdown:** `confirmed = 1,684` (`39.71%`), `ambiguous = 504` (`11.88%`), `not_specified = 2,053` (`48.41%`)
- **Extracted Years & Evidence:**
  - Records with `required_years_min`: `1,966`
  - Records with `required_years_max`: `154`
  - Records with supporting `evidence`: `2,188`
  - Records with conflicting/ambiguous or insufficient evidence: `2,557` (`504` ambiguous + `2,053` not_specified)

---

## 3. Representative Dry-Run Examples & Observed Edge Cases

- **`fresher` (`confirmed`, `6` jobs):** `[515]` Associate Solutions Architect (`0–2 years`), `[2438]` Product Manager: New Grad Accelerator (`New grad or 0-2 years`), `[2591]` Associate Solutions Architect (`0–2 years`), `[2680]` Software Engineer - Data Protection (`0 - 2 years`), `[2684]` Software Engineer - Product Platform Security (`0-2 years`), `[2688]` Software Engineer - Virtual Platform (`0-1 years`).
- **`internship` (`confirmed`, `127` jobs):** e.g., `[88]` Working Student Software Engineering, `[221]` Machine Learning Engineer Intern, `[248]` IT Internship: Backend Engineer.
- **`junior` (`confirmed`, `103` jobs):** e.g., `[41]` fraud analytics engineer (`1–2 years`), `[81]` Associate Solutions Architect (`2 years`), `[168]` Software Development Engineer II C++ (`2+years`).
- **`mid` (`confirmed`, `107` jobs):** e.g., `[42]` Analyst II - SIEM/SecOps (`3–5 years`), `[84]` Product Engineer (`3-5 years`).
- **`senior` (`confirmed`, `1,341` jobs):** e.g., `[23]` Software Alliances Director (`7+ years`), `[38]` AI Engineer (`7+ years`).
- **`not_specified` (`ambiguous`, `504` jobs):** Open-ended `3+` / `4+` (e.g., `[17]` `4+ years`, `[31]` `3+ years`), cross-boundary ranges (`[39]` `2-4 years`), and multi-requirement conflicts (`[19]` `5+ years` overall + `3+ years` React.js).
- **`not_specified` (`not_specified`, `2,053` jobs):** No explicit years or zero-experience statement in description.

**Observed Edge-Case Patterns (Documented Without Altering Classifier Rules):**
1. `[15]` (`"training from people with over 8 years of experience"`): non-applicant experience phrase matched `senior`.
2. `[24]` (`"up to 7 years of experience"`): ceiling phrase matched `senior`.
3. `[40]` (`"3.5 years to 8 years"`): decimal `3.5` skipped, matching `8 years`.
4. `[11]`, `[12]`, `[68]` (`"Minimum 3 years"`, `"At least 4 years"`, `"At least 5 years"`): `"Minimum"` / `"At least"` without `+` matched `mid`.

---

## 4. Stage 3 — Safety, Idempotency, Batch & Rollback Plan

- **Determinism:** Verified `0` mismatches across `4,241` double-evaluated postings (`classify_experience` called twice per row).
- **Columns Modified:** **Only** the 7 experience-classification columns (`experience_level`, `experience_classification_status`, `experience_required_years_min`, `experience_required_years_max`, `experience_classification_reason`, `experience_evidence`, `experience_classifier_version`). `job_id`, `title`, `description`, `is_active`, `salary_*`, and timestamps remain untouched.
- **Bounded Batch & Concurrency Strategy (Proposed for Stage 4):**
  - Re-read active jobs in keyset batches of **`250` rows** (`WHERE is_active = TRUE AND job_id > %s ORDER BY job_id ASC LIMIT 250`).
  - Within each batch transaction, execute parameterized `UPDATE public.job_postings` with:
    1. **Concurrency guard:** `AND title IS NOT DISTINCT FROM %s AND description IS NOT DISTINCT FROM %s` (prevents overwriting concurrent ETL changes).
    2. **Idempotency guard:** `AND (experience_level, experience_classification_status, experience_required_years_min, experience_required_years_max, experience_classification_reason, experience_evidence, experience_classifier_version) IS DISTINCT FROM (%s, %s, %s, %s, %s, %s, %s)` (skips already-matching rows).
  - Estimated updates on initial run: **`4,241`** rows (~17 batches of 250 rows). Re-running immediately after will update **`0`** rows.
- **Rollback Approach:**
  - Per-batch transactions roll back automatically on error without corrupting prior batches; failed batches can be retried safely.
  - Full backfill rollback (if ever needed):
    ```sql
    UPDATE public.job_postings
    SET experience_level = 'not_specified',
        experience_classification_status = 'not_specified',
        experience_required_years_min = NULL,
        experience_required_years_max = NULL,
        experience_classification_reason = NULL,
        experience_evidence = NULL,
        experience_classifier_version = NULL
    WHERE experience_classifier_version = 'v1.0.0';
    ```

---

## 5. Approval Gate

**STOPPED BEFORE ANY PRODUCTION WRITE.** Please review this dry-run report and explicitly approve executing **Stage 4–7 (Production Backfill & Verification)** against `neondb`.

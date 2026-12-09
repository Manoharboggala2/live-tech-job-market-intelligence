# Phase 30.1.7 — Production Backfill Safety Review

**Date:** 2026-12-09  
**Mode:** Strictly Read-Only Review & Local Simulation (`0` production writes executed).  
**Target:** `public.job_postings` in Neon PostgreSQL `neondb` (`4,241` active rows).

---

## 1. Conditional Rollback Using After-Image Verification

### Why `job_id`-Only Rollback Is Insufficient
Restoring by `WHERE job_id = %s` alone could overwrite legitimate updates made *after* the backfill (e.g., an ETL update or manual correction).

### Pre-Image + After-Image Snapshot Record Structure
Every updated row (`cur.rowcount == 1`) writes one JSONL record containing:
- `job_id`: primary key of the updated posting.
- `batch_id`: sequential batch number (`1..N`).
- `pre_image`: exact original values of all 7 experience columns (preserving `null` / SQL `NULL`).
- `after_image`: exact 7 values written by the backfill.
- `sha256`: SHA-256 hex digest of canonical JSON (`job_id`, `batch_id`, `pre_image`, `after_image`).

### Exact Parameterized Conditional Rollback SQL
```sql
UPDATE public.job_postings
SET experience_level = %s,
    experience_classification_status = %s,
    experience_required_years_min = %s,
    experience_required_years_max = %s,
    experience_classification_reason = %s,
    experience_evidence = %s,
    experience_classifier_version = %s
WHERE job_id = %s
  AND experience_level IS NOT DISTINCT FROM %s
  AND experience_classification_status IS NOT DISTINCT FROM %s
  AND experience_required_years_min IS NOT DISTINCT FROM %s
  AND experience_required_years_max IS NOT DISTINCT FROM %s
  AND experience_classification_reason IS NOT DISTINCT FROM %s
  AND experience_evidence IS NOT DISTINCT FROM %s
  AND experience_classifier_version IS NOT DISTINCT FROM %s;
```
*(Set parameters = `pre_image` 7 columns; `WHERE` parameters = `job_id` + `after_image` 7 columns.)*

### Conflict-Handling Logic
1. Verify the JSONL line's `sha256` checksum before issuing SQL; abort if corrupted.
2. Execute the conditional `UPDATE` inside a transaction.
3. If `cur.rowcount == 1`, the current row matched `after_image` and was safely restored to `pre_image`.
4. If `cur.rowcount == 0`, at least one of the 7 columns changed after the backfill; the row is **skipped** (never overwritten) and its `job_id` is recorded in `rollback_conflicts`.

---

## 2. Snapshot Durability

- **Exact Absolute Filesystem Path:**  
  `C:\Users\manoh\.gemini\antigravity\brain\a5ceeb0a-ac75-4792-9180-b4782f288ea8\scratch\phase30_1_7_backfill_snapshot.jsonl`
- **Persistent Storage:** Local NTFS disk outside the Git repository (survives process termination/restart; never committed or pushed; contains zero credentials).
- **Write-Before-Commit Protocol (Per Batch):**
  1. Execute batch `UPDATE`s inside `with conn.transaction():` and collect rows where `cur.rowcount == 1`.
  2. Append JSONL lines (with `sha256`) to the snapshot file, call `f.flush()` and `os.fsync(f.fileno())`.
  3. Read back and parse the newly written JSONL lines and verify every `sha256` checksum.
  4. **Only after** step 3 succeeds does `with conn.transaction():` exit and `COMMIT` the database batch. Any `OSError`, disk-full error, `fsync` failure, or checksum mismatch raises an exception inside `with conn.transaction():`, causing an automatic PostgreSQL `ROLLBACK` of that batch.
- **Retention:** The snapshot file will be retained until post-backfill production verification and user acceptance are complete.

### Local Simulation Validation
Verified via `simulate_30_1_7_safety.py`:
- `FINAL_SAFETY_SIMULATION_PASSED: after_image_rollback=OK, conflict_detected=[2], fsync_sha256=OK, disk_error_rollback=OK`

---

## 3. Concurrency & Batch Transaction Safety

- **Classifier Inputs ([experience_classifier.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/services/experience_classifier.py)):** `title` and `description` (with `is_active = TRUE` eligibility).
- **Conditional `UPDATE` Concurrency Guard:** `WHERE job_id = %s AND is_active = TRUE AND title IS NOT DISTINCT FROM %s AND description IS NOT DISTINCT FROM %s AND (...) IS DISTINCT FROM (...)`. Concurrent ETL edits yield `rowcount == 0` and are skipped safely.
- **Bounded Batches:** `250` rows per keyset batch (`job_id > last_id ORDER BY job_id ASC LIMIT 250`), each in an independent `with conn.transaction():`.

---

## 4. Final Execution Readiness Checklist

- [x] **Rollback protects subsequent changes:** Conditional rollback restores `pre_image` only when all 7 current columns still match `after_image` (`IS NOT DISTINCT FROM`); conflicts are skipped and logged.
- [x] **Snapshot durability is established:** Persistent NTFS JSONL at `C:\Users\manoh\.gemini\antigravity\brain\a5ceeb0a-ac75-4792-9180-b4782f288ea8\scratch\phase30_1_7_backfill_snapshot.jsonl`, `flush()` + `os.fsync()` + read-back `sha256` verification before DB `COMMIT`; snapshot/disk failures abort the DB transaction.
- [x] **Every batch has an independently recoverable pre-image:** Each record includes `job_id`, `batch_id`, `pre_image`, `after_image`, and `sha256`.
- [x] **No unapproved tables or columns are modified:** Only the 7 experience-classification columns on `public.job_postings` are updated.
- [x] **Concurrent ETL changes are detected:** `is_active = TRUE`, `title IS NOT DISTINCT FROM %s`, and `description IS NOT DISTINCT FROM %s` detect and skip concurrent edits.
- [x] **Failed batches can be retried safely:** Per-batch `with conn.transaction():` + `IS DISTINCT FROM` idempotency guard prevent partial batch commits and duplicate updates.

---

**STOPPED AT APPROVAL GATE.** Awaiting your explicit approval to execute **Stage 4–7 (Production Backfill & Verification)** against `neondb`.

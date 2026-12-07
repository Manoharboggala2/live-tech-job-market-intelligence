# Job Lifecycle Tracking & Source-Scoped Expiry (Phase 17.2)

**Status:** Implemented & Verified Offline (Zero Database Writes)  
**Schema Dependencies:** Uses existing `job_postings.first_seen_at`, `job_postings.last_seen_at`, `job_postings.is_active`, and `uq_job_source (source_name, source_job_id)` in [sql/postgresql/02_core/create_core.sql](../../sql/postgresql/02_core/create_core.sql). **No SQL migrations required.**

---

## 1. Core Lifecycle Semantics

- **`first_seen_at`:** Immutable timestamp recording when `(source_name, source_job_id)` was first inserted into `job_postings`.
- **`last_seen_at`:** Observation watermark updated via `GREATEST(last_seen_at, stg.fetched_at)` whenever a validated staging row for an existing `(source_name, source_job_id)` is re-observed.
- **`is_active`:**
  - Defaults to `TRUE` on insert.
  - Restored to `TRUE` (`reactivate`) if an inactive job is observed again and `LifecycleConfig.reactivate_inactive = True`.
  - Transitioned to `FALSE` (`expire`) only via source-scoped expiry when a job is absent from a verified **complete** source observation beyond the grace period.

---

## 2. Run Completeness (`RunCompleteness`)

To prevent `etl_source_logs` (`CHECK (status IN ('running', 'success', 'failed'))`) constraint violations while capturing full observation fidelity, `ETLSourceLogRecord.completeness` tracks:

| Value | Meaning | Expiry Allowed? |
|---|---|---|
| `complete` | Source returned full un-capped results without errors | **Yes** (if `observed_job_ids` is non-empty) |
| `capped` | `max_records_per_source` truncated extracted records | **No** (Protected) |
| `partial` | Subset of boards/companies or pages succeeded | **No** (Protected) |
| `truncated` | Upstream feed truncated results | **No** (Protected) |
| `empty` | Source returned 0 records | **No** (Protected) |
| `rate_limited` | HTTP `429` exhausted retries | **No** (Protected) |
| `failed` | Connector raised an error | **No** (Protected) |

---

## 3. Source-Scoped Expiry Rules (`LifecycleConfig`)

Configured in [etl/app/core_loader/models.py](../../etl/app/core_loader/models.py):
- `reactivate_inactive: bool = True`
- `enable_expiry: bool = True`
- `expiry_after_days: int = 14`
- `require_complete_run: bool = True`

For each `source_name` in `source_observations`:
1. If `require_complete_run` and `completeness != RunCompleteness.COMPLETE` -> all active jobs for that source are marked **`protected`**.
2. If `observed_job_ids` is empty -> all active jobs for that source are marked **`protected`**.
3. Otherwise, for each active job of that `source_name` not in `observed_job_ids`:
   - If `(observed_at - last_seen_at) >= expiry_after_days` -> queued for **`expire`** (`is_active = FALSE`).
   - Otherwise -> marked **`protected`** (within grace window).
4. Jobs belonging to any other `source_name` are **never** touched.

---

## 4. Transactional Safety & Batching

- `CoreRepository.refresh_job_observations_batch()` updates `last_seen_at` and `is_active` using `executemany`.
- `CoreRepository.expire_jobs_batch()` deactivates expired `job_id`s in a single `UPDATE job_postings SET is_active = FALSE WHERE job_id = ANY(%s) AND is_active = TRUE`.
- All inserts, refreshes, reactivations, and expirations execute inside `CoreLoader`'s single `with self._conn.transaction():` boundary.

---

## 5. Offline Simulation & Known Limitations

- **Verified Offline:** [etl/tests/test_lifecycle_tracking.py](../../etl/tests/test_lifecycle_tracking.py) (`57 passed` across `etl/tests/`), including a deterministic multi-source simulation (`insert`, `refresh`, `reactivate`, `expire`, and `protected` decisions across `greenhouse`, `lever`, `remotive`, and `arbeitnow`).
- **Known Limitations:**
  - `RunCompleteness` is currently tracked in-memory on `ETLSourceLogRecord` and `SourceObservation` (not persisted to `etl_source_logs`, which only stores `running | success | failed`).
  - `GreenhouseConnector` and `LeverConnector` isolate per-board failures internally; if a connector completes with partial board failures (`succeeded_boards < len(tokens)`), callers must pass `RunCompleteness.PARTIAL` in `SourceObservation` (or future connector metadata can emit it directly).

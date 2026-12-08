# Phase 26 — Job Lifecycle Management Report

**Generated:** 2026-12-08  
**Core Modules:** [loader.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/loader.py), [models.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/models.py), [repository.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/repository.py)  
**Migration Prepared (Not Applied):** [002_add_lifecycle_tracking_columns.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/002_add_lifecycle_tracking_columns.sql)

---

## 1. Safe Lifecycle & Missing-Field Protection Rules (Tasks 3 & 4)

Every active posting is managed under strict non-destructive invariants:

### A. Re-Observed Active & Inactive Jobs
1. **Original `first_seen_at` Never Overwritten:** All `UPDATE` statements omit `first_seen_at`, preserving exact initial discovery timestamps forever.
2. **`last_seen_at` Only Advances on Observation:** Updated via `GREATEST(last_seen_at, observed_at)`. Failed or missing runs never alter `last_seen_at`.
3. **Missing-Field Protection (`update_existing_changed_fields=True`):**
   - Empty or missing `description`, `posted_date`, `salary_*`, or `job_url` never overwrites existing populated values.
   - `"Unknown"` `technology_role`, `"Unknown"` `employment_type`, and `"unknown"` `work_mode` never downgrade an existing concrete classification.
   - `"XX"` resolved locations never overwrite an existing concrete country (`country_code != 'XX'`).
   - Incoming `skills` are merged additively via `ON CONFLICT (job_id, skill_id) DO NOTHING`; an empty extraction never deletes existing verified `job_skills`.
4. **Resetting Missing Streaks & Reactivation:** Any job re-observed on a subsequent run resets `consecutive_missing_runs = 0` (`last_lifecycle_event = 'refreshed' | 'updated' | 'reactivated'`) and restores `is_active = TRUE`, clearing `expired_at` if previously deactivated.

---

## 2. Multi-Gate Conservative Expiry Protocol

A posting transitions from `is_active = TRUE` to `is_active = FALSE` **only when every single gate below holds**:

| Gate | Requirement | Protection Guarantee |
|---|---|---|
| 1. Explicit Enablement | `enable_expiry=True` AND `dry_run=False` AND uncapped (`limit=None`, `max_records_per_source=None`) | Dry-runs (`ENABLE_EXPIRY` off by default in workflow) and test slices never expire anything. |
| 2. Authoritative Completeness | Source `RunCompleteness == COMPLETE` AND `len(observed_job_ids) > 0` | `FAILED`, `PARTIAL`, `RATE_LIMITED`, `CAPPED` (e.g. Arbeitnow 5-page cap), and `EMPTY` runs **neither increment missing counters nor expire jobs**. |
| 3. Consecutive Missing Runs | `consecutive_missing_runs + 1 >= consecutive_missing_threshold` (default `3` in daily collection) | Missing from 1 or 2 runs (e.g. transient ATS board pagination/cache glitch) increments counter (`missing_complete_run`) without deactivating. |
| 4. Minimum Age Window | `(observed_at - last_seen_at) >= expiry_after_days` (default `14` days) | Newly unobserved postings remain protected inside the 14-day grace period. |
| 5. Live URL Re-Check | `availability_checker(job_url)` (`verify_before_expiry=True`) | If HTTP check confirms open job (`True`), job stays `is_active = TRUE` (`expiry_verification_live_protected += 1`). |
| 6. Auditability & Snapshot Integrity | Sets `is_active = FALSE`, `expired_at`, `last_lifecycle_event = 'expired'`, `last_lifecycle_at` | **Zero row deletions**; `job_postings` rows and all historical `fact_job_postings` snapshots (`2026-11-30`, `2026-12-07`) stay completely intact. |

---

## 3. Prerequisite Before Enabling Live Expiry on Neon

Neon's `job_postings` table currently preserves all `1,036` active rows without `consecutive_missing_runs`, `expired_at`, `last_lifecycle_event`, or `last_lifecycle_at` columns. Until [002_add_lifecycle_tracking_columns.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/002_add_lifecycle_tracking_columns.sql) is reviewed and applied to Neon:
- `daily-job-collection.yml` defaults `enable_expiry: false` so **zero** of the `1,036` active baseline jobs can be deactivated automatically.
- `PsycopgCoreRepository.supports_lifecycle_columns()` safely detects column absence via `information_schema.columns`, keeping production queries backward-compatible.

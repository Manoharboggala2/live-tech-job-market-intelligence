# Phase 26.5 — Failure-Recovery Audit Report

**Generated:** 2026-12-08  
**Entrypoint Audited & Hardened:** [etl/app/pipeline/daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/daily_collection.py#L254-L338)  
**Regression Tests:** [etl/tests/test_phase26_daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_phase26_daily_collection.py#L374-L667)

---

## 1. Run-History Persistence Failure Analysis & Atomic Recovery

### Vulnerability Identified in Phase 26.4
Previously, `_persist_live_run()` executed `CoreLoader(...).run()` and `staging_writer.record_run()` as **two separate sequential `with conn.transaction():` commits**:
1. Collection succeeds.
2. `CoreLoader` promotes jobs and commits to PostgreSQL.
3. If `staging_writer.record_run()` raised an exception (e.g., transient DB/network error or constraint error), the promoted production jobs remained committed while `etl_runs` and `etl_source_logs` lacked any record of that run.

### Atomic Fix Implemented (Zero Schema Changes)
In `psycopg` v3, nested `with conn.transaction():` blocks create PostgreSQL `SAVEPOINT`s inside an active outer transaction. `_persist_live_run()` now wraps **both** `CoreLoader(...).run()` **and** `staging_writer.record_run(ingestion_summary.run)` inside **one shared outer `with conn.transaction():`** (`nullcontext()` when `conn` lacks `transaction`):

```
staging_writer.write_batch(...)   # commits raw/rejected staging rows
with conn.transaction():          # single outer atomic transaction
  ├─ CoreLoader(...).run(...)     # inner savepoint: promotes job_postings + job_skills
  └─ staging_writer.record_run()  # inner savepoint: records etl_runs + etl_source_logs
                                  # SINGLE ATOMIC COMMIT on exit!
```

- **If `CoreLoader` fails OR `record_run()` fails:** The outer transaction rolls back **everything inside it** (`job_postings`, `companies`, `locations`, `skills`, `job_skills`, and `etl_runs` inserts). **Zero orphaned production jobs can ever be committed without run history.**
- **Fallback failure logging & safe retry:** Outside the rolled-back outer transaction, `_persist_live_run()` resets session state (`conn.rollback()`) and calls `staging_writer.record_run(_build_failed_promotion_run(...))` (`status='failed'`, `records_inserted=0`, `records_updated=0`, `error_message='core_publication_failed: ...'`). Subsequent retries re-run idempotently on `(source_name, source_job_id)` and `dedup_hash` with **zero duplicate production records**.

---

## 2. Separating Source Collection Outcomes from Publication Outcomes

### Issue Identified
In Phase 26.4, `_build_failed_promotion_run()` overwrote every `ETLSourceLogRecord.status` to `SourceLogStatus.FAILED` whenever `CoreLoader` failed — inaccurately marking healthy source connectors (e.g., `greenhouse: success`) as failed collections.

### Backward-Compatible Resolution
- `_build_failed_promotion_run()` in [daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/daily_collection.py#L254-L286) now **preserves each `src.status`** (`SUCCESS` for connectors that fetched & staged cleanly, `FAILED` only for connectors that failed).
- Publication failure is recorded solely at the run level: `etl_runs.status = 'failed'`, `records_inserted = 0`, `records_updated = 0`, `error_message = 'core_publication_failed: ...'`.
- **Freshness safety preserved:** In [backend/app/repositories/analytics.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/backend/app/repositories/analytics.py#L89-L111), `latest_etl_run_at` filters `WHERE status IN ('success', 'partial_success')` and `source_freshness` joins `etl_runs r ON r.run_id = s.run_id` filtering `r.status IN ('success', 'partial_success')`. Therefore, a failed publication **never** advances either `latest_etl_run_at` or `source_freshness.last_success_at`, while `etl_source_logs` retains truthful per-source collection history.

---

## 3. Recovery Test Matrix Verified

All 6 recovery scenarios are verified in [test_phase26_daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/tests/test_phase26_daily_collection.py#L374-L667):

| Scenario | Verified Assertions |
|---|---|
| Successful collection + promotion | `CoreLoader` + `record_run` commit inside outer tx; `ETLRunStatus.SUCCESS` |
| Promotion success + `record_run()` failure | Outer tx rolls back all `CoreLoader` rows (`len(job_postings) == 0`); fallback records `ETLRunStatus.FAILED` with truthful `SourceLogStatus.SUCCESS` on healthy source |
| Collection success + `CoreLoader` failure | Core writes rolled back (`0` rows); `ETLRunStatus.FAILED` (`core_publication_failed`), secret redacted, truthful `SourceLogStatus.SUCCESS` preserved |
| Partial collection + promotion success | `ETLRunStatus.PARTIAL_SUCCESS` recorded; healthy source promoted; failed source logged `FAILED` |
| Retry after failed publication | Clean recovery inserts `1` job (`ETLRunStatus.SUCCESS`) with `0` duplicates |
| Repeat retry with identical data | Updates/refreshes cleanly with `0` new duplicate rows |

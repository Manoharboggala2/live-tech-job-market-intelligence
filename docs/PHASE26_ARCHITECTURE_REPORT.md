# Phase 26 — Daily Automated Job Collection Architecture Report

**Generated:** 2026-12-08  
**Entrypoint:** [daily_collection.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/daily_collection.py)  
**Workflow:** [.github/workflows/daily-job-collection.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-job-collection.yml)  
**Optional Schema Migration:** [002_add_lifecycle_tracking_columns.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/002_add_lifecycle_tracking_columns.sql)

---

## 1. Existing Architecture Audit (Task 1)

Prior to implementing Phase 26, all existing ETL and automation modules were audited so no orchestration or database-writing logic was duplicated:

| Component | Module | Audited Capabilities & Role in Phase 26 |
|---|---|---|
| Source Config & Allowlists | [config.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/connectors/config.py) & [factory.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/connectors/factory.py) | `build_phase1_expansion_settings()` + `build_enabled_connectors()` configure all 5 curated sources: Remotive (4 categories, 35s interval), Arbeitnow (max 5 pages), Greenhouse (24 curated tokens), Lever (13 slugs + EU host support, `page_size=100`), Ashby (6 boards, cursor pagination + compensation). |
| Polite HTTP Client | [http_client.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/connectors/http_client.py) | Centralizes timeouts, rate-limit intervals, `429 Retry-After` honoring, exponential backoff, jitter (`jitter_ratio`), capped max delay (`max_backoff_seconds=30.0`), and `retry_count` tracking propagated to all 5 connectors. |
| Extraction Orchestrator | [orchestrator.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/orchestrator.py) | `ETLOrchestrator` executes extract → normalize → `JobValidator` → `DeduplicationDetector` → `StagingWriter` with per-source exception isolation (`PARTIAL_SUCCESS` vs `FAILED` vs `SUCCESS`) and `RunCompleteness` tracking. |
| Staging Writer | [writer.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/staging/writer.py) | `PsycopgStagingWriter` persists `etl_runs`, `etl_source_logs`, and `stg_job_postings`; enhanced in Phase 26 so re-observed staging payloads refresh `raw_payload` and `fetched_at` in place (`UPDATE` then `INSERT`) for incremental change detection. |
| Core Loader & Repo | [loader.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/loader.py) & [repository.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/core_loader/repository.py) | `CoreLoader` + `PsycopgCoreRepository` map companies, locations, skills, `job_postings`, and `job_skills` transactionally; extended in Phase 26 with safe missing-field-protected incremental updates (`update_existing_jobs_batch`), consecutive missing-run tracking (`increment_missing_runs_batch`), and `availability_checker` pre-expiry gating. |
| Pipeline Bridge | [runner.py](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/etl/app/pipeline/runner.py) | `IntegratedPipelineRunner` + `ReadOnlyReconcilingCoreRepository` bridge `ETLOrchestrator` → `CoreLoader` cleanly and keep `run_snapshot=False` separated from analytics snapshots. |
| Existing Analytics Workflow | [daily-analytics-snapshot.yml](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/.github/workflows/daily-analytics-snapshot.yml) | Separate scheduled analytics workflow at `02:00 UTC` gated on `ENABLE_DAILY_SNAPSHOT == 'true'`. Untouched in Phase 26. |

---

## 2. Production Ingestion Entry Point & Neon Idle-Timeout Finding

The safest production entry point is **`etl/app/pipeline/daily_collection.py`** (`python -m app.pipeline.daily_collection`), reusing `ETLOrchestrator`, `PsycopgStagingWriter`, `CoreLoader`, and `PsycopgCoreRepository` cleanly inside a **two-phase fetch-then-DB pattern**:

1. **Phase A — External Source Extraction (No DB Connection Held Open):**  
   Runs `ETLOrchestrator` against all 5 connectors using an in-memory staging buffer first. During the initial live dry-run test, holding a Neon connection open across the `~5m` multi-source fetch (`Remotive` 35s spacing + ATS pagination) caused Neon/PgBouncer to drop the idle connection (`OperationalError: the connection is lost`). Moving external HTTP fetching before `psycopg.connect(...)` reduces active PostgreSQL connection hold time to only a few seconds and eliminates idle pooler timeouts.
2. **Phase B — Transactional Database Reconciliation:**  
   - **Dry-Run (`dry_run=True`):** Opens Neon inside `BEGIN READ ONLY`, wraps `PsycopgCoreRepository` in `ReadOnlyReconcilingCoreRepository` (blocking every write operation), runs `CoreLoader(dry_run=True)`, and finishes with `ROLLBACK`.
   - **Live Mode (`--live --confirm-live`):** Acquires PostgreSQL session advisory lock `pg_try_advisory_lock(26002026)` (after resetting implicit tx state to `IDLE`), writes refreshed staging rows and run logs via `PsycopgStagingWriter`, executes incremental core inserts/updates/lifecycle checks in a single `with conn.transaction():` via `CoreLoader`, and releases the advisory lock in `finally:`.

---

## 3. Incremental Ingestion Data Flow

```
5 Connectors (Remotive 35s, Arbeitnow 5p, Greenhouse 24 boards, Lever 13+EU, Ashby 6)
        │  [PoliteHttpClient: retries, 429 Retry-After, bounded backoff <= 30s + jitter]
        ▼
ETLOrchestrator -> InMemoryStagingWriter (normalize + JobValidator + same-source dedup)
        │
        ├──[Dry-Run]──> Neon BEGIN READ ONLY -> ReadOnlyReconcilingCoreRepository -> ROLLBACK
        │
        └──[Live]────> Advisory Lock -> PsycopgStagingWriter (UPDATE/INSERT stg + etl_runs)
                                          │
                                          ▼
                       CoreLoader (within single conn.transaction())
                       ├─ Cross-source & same-source dedup (ATS precedence)
                       ├─ Role filter (exclude Non-Technical & unvetted Unknown)
                       ├─ New jobs -> batch INSERT job_postings + job_skills
                       ├─ Existing changed jobs -> protected field merge (never overwrite good values, preserve first_seen_at)
                       ├─ Existing unchanged jobs -> refresh last_seen_at / reset consecutive_missing_runs
                       └─ Lifecycle expiry (COMPLETE non-empty runs only + consecutive threshold + age + URL check)
                                          │
                                          ▼
                       Structured Redacted JSON Report (+ GitHub Step Summary / Artifact)
```

---

## 4. Schema-Aware Backward Compatibility

Neon's current `job_postings` schema (`1,036` active rows) does not yet contain persistent `consecutive_missing_runs` / `expired_at` columns. Following the repository's existing `supports_job_url_column()` pattern, `PsycopgCoreRepository.supports_lifecycle_columns()` checks `information_schema.columns`:
- Before [002_add_lifecycle_tracking_columns.sql](file:///c:/Users/manoh/OneDrive/Desktop/live-tech-job-market-intelligence/sql/postgresql/09_migrations/002_add_lifecycle_tracking_columns.sql) is applied, Neon queries operate safely without failing on missing columns.
- Once applied by the operator, `PsycopgCoreRepository` automatically reads, increments, resets, and persists `consecutive_missing_runs`, `expired_at`, `last_lifecycle_event`, and `last_lifecycle_at` inside the same transaction.

# ETL Architecture

## Lifecycle Overview
```
Extract → Validate → Normalize → Deduplicate → Skill Extraction → Load → Reconciliation → Reporting
```

### 1. Extract
* **Source adapters** – one Python module per external API (Remotive, Arbeitnow, Adzuna). Handles auth, pagination, rate‑limit back‑off.
* **Retry policy** – exponential back‑off (max 5 attempts). Transient HTTP errors are retried; permanent errors are logged and the source marked failed for the run.

### 2. Validate
* Schema validation against a lightweight Pydantic model representing the raw payload.
* Required fields: `id`, `title`, `company`, `location`, `posted_date`, `employment_type`.
* Validation failures are written to `STG_JOB_POSTINGS` with a `status='rejected'` flag and an error description.

### 3. Normalize
* Convert dates to ISO‑8601 UTC, map employment strings to canonical enum, normalise salary fields, standardise country codes (ISO‑3166‑1 alpha‑2).
* Enrich with derived fields (e.g., `remote_flag` based on remote keywords).

### 4. Deduplicate
* Compute a deterministic **source_job_key** = `hash(source_name + source_job_id)`.
* If a row with the same key exists in `JOB_POSTINGS` and `last_seen_at` is within the last 30 days, treat as an update; otherwise insert.
* Store a `hash(title + company + location)` to detect fuzzy duplicates across sources.

### 5. Skill Extraction
* Pass the cleaned job description to the **Skill Extraction Service** (see Skill Extraction Architecture).
* Returned skills are persisted to `JOB_SKILLS` with a confidence score.

### 6. Load
* **Staging → Core** – bulk upsert into `JOB_POSTINGS`, `COMPANIES`, `LOCATIONS`, `SKILLS`.
* Use Oracle `MERGE` statements inside a single transaction per source batch to guarantee atomicity.

### 7. Reconciliation
* After all sources are processed, run a reconciliation step that:
  * Marks jobs not seen in the last 90 days as `is_active = FALSE`.
  * Computes derived aggregates for the analytics layer (materialised views or incremental loads into `FACT_JOB_POSTINGS`).

### 8. Reporting / Metadata
* Populate `ETL_RUNS` with run‑level metrics (records extracted, validated, rejected, inserted, updated, duration, status).
* Persist source‑level logs in `ETL_SOURCE_LOGS` for auditability.

## Failure Isolation
* Each source runs in its own try/except block; a failure in one source does **not** abort processing of other sources.
* On failure, the run status is `partial_success` and alerts are emitted via GitHub Actions workflow.

## Scheduling
* Nightly run via GitHub Actions (`cron: '0 2 * * *'` – 02:00 UTC). Manual trigger available for back‑fills.

## Observability Hooks
* Structured JSON log entries emitted to stdout; GitHub Actions captures them.
* Optional integration with CloudWatch (if deployed on OCI) via OCI Logging SDK.

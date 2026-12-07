# ETL Pipeline Foundation

This document describes the Phase 8 Python ETL foundation implemented under `etl/`.

## 1. Pipeline Flow

```text
SourceConnector (RawJobRecord)
   └──▶ JobNormalizer (CanonicalJobRecord)
          └──▶ JobValidator (valid vs. rejected separation)
                 └──▶ DeduplicationDetector (source key + candidate dedup_hash)
                        └──▶ StagingMapper & StagingWriter (stg_job_postings + etl_runs/etl_source_logs)
```

## 2. Canonical Job Data Model (`CanonicalJobRecord`)

Aligned with `sql/postgresql/02_core/create_core.sql` (`job_postings`):
- **Identity & Deduplication:** `source_name`, `source_job_id`, `dedup_hash`
- **Role & Company:** `title`, `company_name`, `company_normalized_name`, `technology_role`, `description`
- **Geography:** `raw_location`, `country_code` (ISO-3166-1 alpha-2, `'XX'` fallback), `country_name`, `city`, `region`
- **Classification:** `employment_type`, `work_mode` (`remote`, `hybrid`, `on_site`, `unknown`), and computed `is_remote` derived from `work_mode`
- **Compensation:** `salary_min`, `salary_max`, `salary_currency` (3-letter uppercase), `salary_period` (`hourly`, `monthly`, `annual`, `unknown`) — distinguishes `None` (unknown) from `0` (valid zero)
- **Metadata:** `skills`, `job_url`, `posted_date` (UTC), `expiry_date` (UTC), `raw_payload`, `extracted_at`

## 3. Validation Rules (`JobValidator`)

- Required non-empty fields: `source_name`, `source_job_id`, `title`, `company_name`, `technology_role`
- Salaries: `salary_min >= 0`, `salary_max >= 0`, `salary_max >= salary_min` (when both present)
- Currency: 3-letter alphabetic ISO code when present
- Dates: `expiry_date >= posted_date` (when both present)

## 4. Deduplication Strategy (`DeduplicationDetector`)

- **Source-level uniqueness:** `(source_name, source_job_id)` duplicates within a run are rejected and recorded.
- **Cross-source candidate signal:** SHA-256 `dedup_hash` over `title | company_normalized_name | country_code | city` flags cross-source candidates without discarding legitimate separate postings.

## 5. Staging Mapping & Run Lifecycle

- `StagingMapper` maps `RawJobRecord` + `StagingStatus` (`validated` / `rejected`) to `stg_job_postings` (`JSONB` `raw_payload`).
- `ETLOrchestrator` tracks `ETLRunRecord` (`running` → `success` / `partial_success` / `failed`) and per-source `ETLSourceLogRecord` with failure isolation across connectors.
- `PsycopgStagingWriter` provides transactional batch writes for future phases (no Neon writes are executed in Phase 8).

# Data Architecture

## Logical Layering
| Layer | Purpose | Main Tables |
|-------|---------|-------------|
| **Staging** | Ingest raw payloads, retain source metadata, enable replay & audit | `STG_JOB_POSTINGS`, `STG_SOURCE_LOGS`, `ETL_RUNS` |
| **Core** | Canonical, deduplicated representation of jobs, companies, locations, skills | `JOB_POSTINGS`, `COMPANIES`, `LOCATIONS`, `SKILLS`, `JOB_SKILLS` |
| **Analytics** | Star‑schema for reporting, pre‑aggregated facts, dimension tables | `FACT_JOB_POSTINGS`, `DIM_DATE`, `DIM_COUNTRY`, `DIM_SKILL`, `DIM_ROLE`, `BRIDGE_JOB_SKILL` |

## Staging Details
* **Raw payload** – stored as JSONB (or CLOB) to preserve original source data for debugging.
* **Source metadata** – source name, request_id, pagination token, fetch timestamp.
* **ETL_RUNS** – one row per pipeline execution; tracks start/end, status, row counts, and any errors.
* Retention – 30 days (configurable) – enough for replay, not indefinite storage.

## Core Model
* **JOB_POSTINGS** – one row per unique job posting. Primary key `job_id` derived from source identifier + hash to guarantee uniqueness across sources.
* **COMPANIES** – normalized company entity, linked via `company_id`.
* **LOCATIONS** – normalized location (country, city) with ISO codes.
* **SKILLS** – canonical skill list (see Skill Extraction Architecture). Stores `skill_id`, `name`, `category`, `aliases`.
* **JOB_SKILLS** – many‑to‑many bridge linking jobs to extracted skills with a confidence score.
* **Deduplication** – source‑level unique constraints (`source_job_key`) and fuzzy‑matching on title + company.
* **Updates** – `last_seen_at` timestamp refreshed on each successful ETL run; `is_active` flag derived from recency.

## Analytics Layer (Star Schema)
* **FACT_JOB_POSTINGS** – grain: one row per *job‑posting snapshot* for a given day (snapshot fact). Contains foreign keys to dimension tables, `remote_flag`, `employment_type`, `salary_min`, `salary_max`, `currency`, `posted_date`, `ingestion_date`.
* **DIM_DATE** – standard calendar table (day, month, quarter, year).
* **DIM_COUNTRY**, **DIM_SKILL**, **DIM_ROLE** – descriptive attributes for filtering and grouping.
* **BRIDGE_JOB_SKILL** – many‑to‑many bridge for analytic queries (skill demand per role, per country, per time).

### Grain & History Decisions
* **Snapshot fact** – enables historical trend analysis without storing every version of a job posting. A daily snapshot is sufficient for our market‑trend use‑cases.
* **Active‑state view** – a materialised view `V_ACTIVE_JOBS` selects the latest snapshot where `is_active = true` for fast current‑state dashboards.
* **Expiration** – jobs not seen for 90 days are marked inactive; they remain in the fact table for historical analysis.

## ER Diagram (Mermaid)
```mermaid
erDiagram
    JOB_POSTINGS ||--|{ JOB_SKILLS : has
    SKILLS ||--|{ JOB_SKILLS : referenced_by
    COMPANIES ||--|{ JOB_POSTINGS : employs
    LOCATIONS ||--|{ JOB_POSTINGS : located_in
    JOB_POSTINGS ||--|{ FACT_JOB_POSTINGS : snapshots
    DIM_DATE ||--|{ FACT_JOB_POSTINGS : on_date
    DIM_COUNTRY ||--|{ FACT_JOB_POSTINGS : in_country
    DIM_SKILL ||--|{ BRIDGE_JOB_SKILL : groups
    FACT_JOB_POSTINGS ||--|{ BRIDGE_JOB_SKILL : includes
```

## Considerations
* **Avoid over‑normalisation** – analytics queries stay performant with indexed foreign keys and materialised aggregates.
* **Scalability** – partition FACT by `ingestion_date` (monthly) if data volume grows beyond several million rows.
* **Data Quality** – validation rules (see Data Quality Architecture) are enforced before loading into Core tables.

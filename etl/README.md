# ETL Pipeline Foundation (`etl/`)

Modular Python ETL pipeline foundation for the Live Tech Job Market & Skill-Gap Intelligence Hub.

## Structure

```text
etl/
├── app/
│   ├── core/            # Structured JSON logging with secret redaction
│   ├── models/          # RawJobRecord, CanonicalJobRecord, Staging & ETL run models
│   ├── connectors/      # SourceConnector ABC, PoliteHttpClient, Remotive, Arbeitnow, Greenhouse, Lever
│   ├── transformers/    # Text, date, location, salary, employment/work-mode, skill prep
│   ├── validators/      # Required-field & business-rule validation
│   ├── deduplication/   # Source uniqueness + SHA-256 candidate dedup_hash
│   ├── staging/         # StagingMapper + InMemoryStagingWriter + PsycopgStagingWriter
│   ├── core_loader/     # CoreLoader + CoreRepository (staging -> core, dry-run & transactional)
│   ├── analytics_loader/# AnalyticsLoader + AnalyticsRepository (core -> star schema)
│   └── pipeline/        # ETLOrchestrator (batching, run tracking, failure isolation)
├── tests/               # Unit tests using synthetic data & mocks
├── pyproject.toml
└── requirements.txt
```

See [docs/etl/ETL_FOUNDATION.md](../docs/etl/ETL_FOUNDATION.md) for architecture, validation rules, and staging mapping.

## Running Local Tests

```bash
cd etl
python -m pytest -v
```

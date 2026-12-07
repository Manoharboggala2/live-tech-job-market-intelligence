# PostgreSQL Schema Foundation (Neon)

This directory contains the **PostgreSQL-native** DDL, constraint, index, seed, view, and validation scripts for **Neon PostgreSQL**.

> **Note:** The original Oracle Autonomous Database SQL scripts in the parent `sql/` directories (`01_staging/` through `05_indexes/`) are preserved intact for historical reference. Do not run Oracle scripts against Neon; use only the scripts under `sql/postgresql/`.

## Directory Structure

```text
sql/postgresql/
├── 01_staging/
│   └── create_staging.sql
├── 02_core/
│   └── create_core.sql
├── 03_analytics/
│   └── create_analytics.sql
├── 04_constraints/
│   └── create_constraints.sql
├── 05_indexes/
│   └── create_indexes.sql
├── 06_seed/
│   ├── seed_date_dimension.sql
│   ├── seed_employment_types.sql
│   ├── seed_countries.sql
│   └── seed_skills.sql
├── 07_views/
│   └── create_analytics_views.sql
└── 08_validation/
    └── validate_schema.sql
```

## Safety Guarantees

- **Non-destructive:** All DDL scripts use `CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`, `CREATE OR REPLACE VIEW`, and `ON CONFLICT DO NOTHING`. No `DROP TABLE` or `TRUNCATE` statements are included.
- **Documentation:** See [POSTGRESQL_SCHEMA_DESIGN.md](../../docs/database/POSTGRESQL_SCHEMA_DESIGN.md) and [POSTGRESQL_INITIALIZATION_ORDER.md](../../docs/database/POSTGRESQL_INITIALIZATION_ORDER.md) before executing against Neon.

# SQL Scripts for Live Tech Job Market Database

This directory contains all Oracle‑compatible DDL/DML scripts needed to provision the database foundation for the project.

**Execution Order**
1. `00_setup/README.md` – read for prerequisites.
2. `01_staging/create_staging.sql`
3. `02_core/create_core.sql`
4. `03_analytics/create_analytics.sql`
5. `04_constraints/create_constraints.sql` (additional checks if needed)
6. `05_indexes/create_indexes.sql`
7. `06_seed/` – seed dimension data.
8. `07_views/create_analytics_views.sql`
9. `08_validation/validate_schema.sql` – run to verify.

All scripts are **idempotent** where possible; they use `DROP TABLE IF EXISTS`‑style constructs (`BEGIN EXECUTE IMMEDIATE ... EXCEPTION WHEN OTHERS THEN NULL; END;`).

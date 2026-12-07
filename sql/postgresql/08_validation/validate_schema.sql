-- sql/postgresql/08_validation/validate_schema.sql
-- Read-only validation queries for Neon PostgreSQL after schema initialization.
-- Safe to run at any time; performs SELECT queries only.

-- 1. Verify all 16 expected base tables exist
SELECT
    expected.table_name,
    (t.table_name IS NOT NULL) AS exists_in_public
FROM (
    VALUES
        ('stg_job_postings'),
        ('etl_runs'),
        ('etl_source_logs'),
        ('etl_rejected_records'),
        ('companies'),
        ('locations'),
        ('skills'),
        ('job_postings'),
        ('job_skills'),
        ('dim_date'),
        ('dim_country'),
        ('dim_skill'),
        ('dim_role'),
        ('dim_employment_type'),
        ('fact_job_postings'),
        ('bridge_job_skill')
) AS expected(table_name)
LEFT JOIN information_schema.tables t
    ON t.table_schema = 'public'
   AND t.table_type = 'BASE TABLE'
   AND t.table_name = expected.table_name
ORDER BY expected.table_name;

-- 2. Verify primary keys, foreign keys, unique constraints, and check constraints
SELECT
    tc.table_name,
    tc.constraint_type,
    tc.constraint_name
FROM information_schema.table_constraints tc
WHERE tc.table_schema = 'public'
  AND tc.constraint_type IN ('PRIMARY KEY', 'FOREIGN KEY', 'UNIQUE', 'CHECK')
ORDER BY tc.table_name, tc.constraint_type, tc.constraint_name;

-- 3. Verify indexes in public schema
SELECT
    tablename,
    indexname,
    indexdef
FROM pg_indexes
WHERE schemaname = 'public'
ORDER BY tablename, indexname;

-- 4. Verify all 5 expected analytics views exist
SELECT
    expected.view_name,
    (v.table_name IS NOT NULL) AS exists_in_public
FROM (
    VALUES
        ('v_active_jobs'),
        ('v_skill_demand'),
        ('v_location_demand'),
        ('v_salary_summary'),
        ('v_remote_distribution')
) AS expected(view_name)
LEFT JOIN information_schema.views v
    ON v.table_schema = 'public'
   AND v.table_name = expected.view_name
ORDER BY expected.view_name;

-- 5. Verify skill-dimension sync trigger exists
SELECT
    t.tgname AS trigger_name,
    c.relname AS table_name,
    p.proname AS function_name
FROM pg_trigger t
JOIN pg_class c ON c.oid = t.tgrelid
JOIN pg_proc p ON p.oid = t.tgfoid
WHERE NOT t.tgisinternal
  AND t.tgname = 'trg_sync_dim_skill';

-- 6. Verify baseline seed data counts
SELECT 'dim_date' AS table_name, COUNT(*) AS row_count FROM dim_date
UNION ALL
SELECT 'dim_country', COUNT(*) FROM dim_country
UNION ALL
SELECT 'dim_employment_type', COUNT(*) FROM dim_employment_type
UNION ALL
SELECT 'skills', COUNT(*) FROM skills
UNION ALL
SELECT 'dim_skill', COUNT(*) FROM dim_skill;

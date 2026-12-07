-- 04_constraints/create_constraints.sql
-- Additional constraints that are not covered in table definitions
-- This script is safe to re‑run: it attempts to add constraints only if they do not already exist.

DECLARE
    cnt NUMBER;
BEGIN
    -- Ensure salary_period check on job_postings (already present but re‑affirm for safety)
    SELECT COUNT(*) INTO cnt FROM user_constraints WHERE constraint_name = 'CK_JOB_POSTINGS_SALARY_PERIOD';
    IF cnt = 0 THEN
        EXECUTE IMMEDIATE 'ALTER TABLE job_postings ADD CONSTRAINT CK_JOB_POSTINGS_SALARY_PERIOD CHECK (salary_period IN (''hourly'',''monthly'',''annual'',''unknown''))';
    END IF;

    -- Ensure remote_flag values on job_postings
    SELECT COUNT(*) INTO cnt FROM user_constraints WHERE constraint_name = 'CK_JOB_POSTINGS_REMOTE_FLAG';
    IF cnt = 0 THEN
        EXECUTE IMMEDIATE 'ALTER TABLE job_postings ADD CONSTRAINT CK_JOB_POSTINGS_REMOTE_FLAG CHECK (remote_flag IN (''Y'',''N''))';
    END IF;

    -- Ensure is_active values on job_postings
    SELECT COUNT(*) INTO cnt FROM user_constraints WHERE constraint_name = 'CK_JOB_POSTINGS_IS_ACTIVE';
    IF cnt = 0 THEN
        EXECUTE IMMEDIATE 'ALTER TABLE job_postings ADD CONSTRAINT CK_JOB_POSTINGS_IS_ACTIVE CHECK (is_active IN (''Y'',''N''))';
    END IF;
END;
/

COMMIT;
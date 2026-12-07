-- create_indexes.sql
-- Indexes for Phase 2.5 Oracle Autonomous DB deployment
-- All indexes are created IF NOT EXISTS where possible using PL/SQL blocks.

DECLARE
  v_cnt INTEGER;
BEGIN
  -- IDX on job_postings (source_name, source_job_id)
  SELECT COUNT(*) INTO v_cnt FROM user_indexes WHERE index_name = 'IDX_JOB_POSTINGS_SRC';
  IF v_cnt = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IDX_JOB_POSTINGS_SRC ON job_postings (source_name, source_job_id)';
  END IF;

  -- IDX on job_postings (company_id)
  SELECT COUNT(*) INTO v_cnt FROM user_indexes WHERE index_name = 'IDX_JOB_POSTINGS_COMPANY';
  IF v_cnt = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IDX_JOB_POSTINGS_COMPANY ON job_postings (company_id)';
  END IF;

  -- IDX on job_postings (location_id)
  SELECT COUNT(*) INTO v_cnt FROM user_indexes WHERE index_name = 'IDX_JOB_POSTINGS_LOCATION';
  IF v_cnt = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IDX_JOB_POSTINGS_LOCATION ON job_postings (location_id)';
  END IF;

  -- IDX on job_postings (technology_role)
  SELECT COUNT(*) INTO v_cnt FROM user_indexes WHERE index_name = 'IDX_JOB_POSTINGS_ROLE';
  IF v_cnt = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IDX_JOB_POSTINGS_ROLE ON job_postings (technology_role)';
  END IF;

  -- IDX on job_postings (remote_flag)
  SELECT COUNT(*) INTO v_cnt FROM user_indexes WHERE index_name = 'IDX_JOB_POSTINGS_REMOTE';
  IF v_cnt = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IDX_JOB_POSTINGS_REMOTE ON job_postings (remote_flag)';
  END IF;

  -- IDX on fact_job_postings (date_key)
  SELECT COUNT(*) INTO v_cnt FROM user_indexes WHERE index_name = 'IDX_FACT_JOB_POSTINGS_DATE';
  IF v_cnt = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IDX_FACT_JOB_POSTINGS_DATE ON fact_job_postings (date_key)';
  END IF;

  -- IDX on fact_job_postings (country_code)
  SELECT COUNT(*) INTO v_cnt FROM user_indexes WHERE index_name = 'IDX_FACT_JOB_POSTINGS_COUNTRY';
  IF v_cnt = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IDX_FACT_JOB_POSTINGS_COUNTRY ON fact_job_postings (country_code)';
  END IF;

  -- IDX on fact_job_postings (role_id)
  SELECT COUNT(*) INTO v_cnt FROM user_indexes WHERE index_name = 'IDX_FACT_JOB_POSTINGS_ROLE';
  IF v_cnt = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IDX_FACT_JOB_POSTINGS_ROLE ON fact_job_postings (role_id)';
  END IF;

  -- IDX on bridge_job_skill (fact_id)
  SELECT COUNT(*) INTO v_cnt FROM user_indexes WHERE index_name = 'IDX_BRIDGE_JOB_SKILL_FACT';
  IF v_cnt = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IDX_BRIDGE_JOB_SKILL_FACT ON bridge_job_skill (fact_id)';
  END IF;

  -- IDX on bridge_job_skill (skill_id)
  SELECT COUNT(*) INTO v_cnt FROM user_indexes WHERE index_name = 'IDX_BRIDGE_JOB_SKILL_SKILL';
  IF v_cnt = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IDX_BRIDGE_JOB_SKILL_SKILL ON bridge_job_skill (skill_id)';
  END IF;
END;
/

-- sql/postgresql/06_seed/seed_employment_types.sql
-- Baseline canonical employment types aligned with frontend and ETL normalization.

INSERT INTO dim_employment_type (emp_type_name)
VALUES
    ('Full-time'),
    ('Contract'),
    ('Part-time'),
    ('Internship'),
    ('Freelance')
ON CONFLICT (emp_type_name) DO NOTHING;

-- Approved synthetic dataset for PostgreSQL SQL missions (never production data)
CREATE TABLE companies (
    company_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE jobs (
    job_id INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(company_id),
    title TEXT NOT NULL,
    technology_role TEXT NOT NULL,
    salary_midpoint NUMERIC(10, 2),
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE job_skills (
    job_id INTEGER NOT NULL REFERENCES jobs(job_id),
    skill_name TEXT NOT NULL
);

INSERT INTO companies (company_id, name) VALUES
    (1, 'Acme'),
    (2, 'Beta');

INSERT INTO jobs (job_id, company_id, title, technology_role, salary_midpoint, is_active) VALUES
    (1, 1, 'Senior Backend Engineer', 'Backend', 130000, TRUE),
    (2, 2, 'Junior Data Analyst', 'Data', NULL, TRUE);

INSERT INTO job_skills (job_id, skill_name) VALUES
    (1, 'Python'),
    (1, 'FastAPI'),
    (1, 'PostgreSQL');

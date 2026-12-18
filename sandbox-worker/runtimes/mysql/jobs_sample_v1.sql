-- Approved synthetic dataset for MySQL SQL missions (never production data)
CREATE DATABASE IF NOT EXISTS mission_db;
USE mission_db;

CREATE TABLE companies (
    company_id INT PRIMARY KEY,
    name VARCHAR(120) NOT NULL
);

CREATE TABLE jobs (
    job_id INT PRIMARY KEY,
    company_id INT NOT NULL,
    title VARCHAR(180) NOT NULL,
    technology_role VARCHAR(80) NOT NULL,
    salary_midpoint DECIMAL(10, 2) NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1
);

INSERT INTO companies (company_id, name) VALUES
    (1, 'Acme'),
    (2, 'Beta');

INSERT INTO jobs (job_id, company_id, title, technology_role, salary_midpoint, is_active) VALUES
    (1, 1, 'Senior Backend Engineer', 'Backend', 130000, 1),
    (2, 2, 'Junior Data Analyst', 'Data', NULL, 1);

-- sql/postgresql/06_seed/seed_skills.sql
-- Baseline canonical skill taxonomy in core `skills` and analytics `dim_skill`.

INSERT INTO skills (name, category, aliases)
VALUES
    ('Python', 'Language', '["python3", "py"]'::jsonb),
    ('JavaScript', 'Language', '["js", "ecmascript"]'::jsonb),
    ('TypeScript', 'Language', '["ts"]'::jsonb),
    ('Java', 'Language', '["java8", "java17", "java21"]'::jsonb),
    ('Go', 'Language', '["golang"]'::jsonb),
    ('SQL', 'Database', '["ansi sql", "t-sql", "pl/sql"]'::jsonb),
    ('PostgreSQL', 'Database', '["postgres", "psql"]'::jsonb),
    ('Oracle', 'Database', '["oracle db", "oracle autonomous database"]'::jsonb),
    ('React', 'Framework', '["reactjs", "react.js"]'::jsonb),
    ('Spring Boot', 'Framework', '["springboot"]'::jsonb),
    ('FastAPI', 'Framework', '["fast api"]'::jsonb),
    ('Node.js', 'Runtime', '["nodejs", "node"]'::jsonb),
    ('AWS', 'Cloud', '["amazon web services"]'::jsonb),
    ('Azure', 'Cloud', '["microsoft azure"]'::jsonb),
    ('GCP', 'Cloud', '["google cloud", "google cloud platform"]'::jsonb),
    ('Docker', 'DevOps', '["docker containers"]'::jsonb),
    ('Kubernetes', 'DevOps', '["k8s"]'::jsonb),
    ('Terraform', 'DevOps', '["iac", "hashicorp terraform"]'::jsonb),
    ('PyTorch', 'AI/ML', '["torch"]'::jsonb),
    ('TensorFlow', 'AI/ML', '["tf"]'::jsonb),
    ('Spark', 'Data Engineering', '["apache spark", "pyspark"]'::jsonb),
    ('Kafka', 'Data Engineering', '["apache kafka"]'::jsonb)
ON CONFLICT (name) DO NOTHING;

INSERT INTO dim_skill (skill_id, skill_name, category)
SELECT s.skill_id, s.name, s.category
FROM skills s
ON CONFLICT (skill_id) DO UPDATE
    SET skill_name = EXCLUDED.skill_name,
        category   = EXCLUDED.category;

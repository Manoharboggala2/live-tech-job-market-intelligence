-- sql/postgresql/06_seed/seed_countries.sql
-- Baseline ISO-3166-1 alpha-2 country dimension rows (plus 'XX' fallback for unspecified locations).

INSERT INTO dim_country (country_code, country_name)
VALUES
    ('US', 'United States'),
    ('IN', 'India'),
    ('GB', 'United Kingdom'),
    ('DE', 'Germany'),
    ('CA', 'Canada'),
    ('AU', 'Australia'),
    ('NL', 'Netherlands'),
    ('SG', 'Singapore'),
    ('FR', 'France'),
    ('IE', 'Ireland'),
    ('ES', 'Spain'),
    ('BR', 'Brazil'),
    ('JP', 'Japan'),
    ('XX', 'Unknown / Global')
ON CONFLICT (country_code) DO NOTHING;

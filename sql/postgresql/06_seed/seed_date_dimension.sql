-- sql/postgresql/06_seed/seed_date_dimension.sql
-- Populates dim_date from 2020-01-01 through 2030-12-31 idempotently.

INSERT INTO dim_date (
    date_key,
    year_num,
    month_num,
    day_num,
    week_of_year,
    quarter_num,
    month_name,
    day_name,
    is_weekend
)
SELECT
    d::date AS date_key,
    EXTRACT(YEAR FROM d)::integer AS year_num,
    EXTRACT(MONTH FROM d)::integer AS month_num,
    EXTRACT(DAY FROM d)::integer AS day_num,
    EXTRACT(WEEK FROM d)::integer AS week_of_year,
    EXTRACT(QUARTER FROM d)::integer AS quarter_num,
    TRIM(TO_CHAR(d, 'Month')) AS month_name,
    TRIM(TO_CHAR(d, 'Day')) AS day_name,
    (EXTRACT(ISODOW FROM d) IN (6, 7)) AS is_weekend
FROM generate_series('2020-01-01'::date, '2030-12-31'::date, '1 day'::interval) AS d
ON CONFLICT (date_key) DO NOTHING;

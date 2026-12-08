"""Read-only PostgreSQL repository for analytics endpoints."""

from __future__ import annotations

from datetime import date
from typing import Any

from app.repositories.base import BaseRepository


class AnalyticsRepository(BaseRepository):
    """Executes parameterized read-only SQL queries against Neon star-schema & core tables."""

    async def get_latest_snapshot_date(self) -> date | None:
        return await self.fetch_val("SELECT MAX(date_key) FROM fact_job_postings")

    async def snapshot_exists(self, snapshot_date: date) -> bool:
        val = await self.fetch_val(
            "SELECT EXISTS (SELECT 1 FROM fact_job_postings WHERE date_key = %s)",
            (snapshot_date,),
        )
        return bool(val)

    async def get_overview_counts(self, snapshot_date: date) -> dict[str, Any]:
        total_jobs = await self.fetch_val(
            "SELECT COUNT(*) FROM fact_job_postings WHERE date_key = %s AND is_active = TRUE",
            (snapshot_date,),
        )
        by_source = await self.fetch_all(
            """
            SELECT jp.source_name AS label, COUNT(*)::int AS count
            FROM fact_job_postings f
            JOIN job_postings jp ON jp.job_id = f.job_id
            WHERE f.date_key = %s AND f.is_active = TRUE
            GROUP BY jp.source_name
            ORDER BY count DESC, label ASC
            """,
            (snapshot_date,),
        )
        by_work_mode = await self.fetch_all(
            """
            SELECT f.work_mode AS label, COUNT(*)::int AS count
            FROM fact_job_postings f
            WHERE f.date_key = %s AND f.is_active = TRUE
            GROUP BY f.work_mode
            ORDER BY count DESC, label ASC
            """,
            (snapshot_date,),
        )
        by_employment_type = await self.fetch_all(
            """
            SELECT e.emp_type_name AS label, COUNT(*)::int AS count
            FROM fact_job_postings f
            JOIN dim_employment_type e ON e.emp_type_id = f.employment_type_id
            WHERE f.date_key = %s AND f.is_active = TRUE
            GROUP BY e.emp_type_name
            ORDER BY count DESC, label ASC
            """,
            (snapshot_date,),
        )
        by_location = await self.fetch_all(
            """
            SELECT c.country_code, c.country_name, COUNT(*)::int AS count
            FROM fact_job_postings f
            JOIN dim_country c ON c.country_code = f.country_code
            WHERE f.date_key = %s AND f.is_active = TRUE
            GROUP BY c.country_code, c.country_name
            ORDER BY count DESC, c.country_code ASC
            LIMIT 25
            """,
            (snapshot_date,),
        )
        by_company = await self.fetch_all(
            """
            SELECT comp.name AS label, COUNT(*)::int AS count
            FROM fact_job_postings f
            JOIN job_postings jp ON jp.job_id = f.job_id
            JOIN companies comp ON comp.company_id = jp.company_id
            WHERE f.date_key = %s AND f.is_active = TRUE
            GROUP BY comp.name
            ORDER BY count DESC, label ASC
            LIMIT 25
            """,
            (snapshot_date,),
        )
        snapshot_dates_available = await self.fetch_val(
            "SELECT COUNT(DISTINCT date_key)::int FROM fact_job_postings"
        )
        latest_etl_row = await self.fetch_one(
            """
            SELECT end_timestamp, status
            FROM etl_runs
            WHERE status IN ('success', 'partial_success')
              AND end_timestamp IS NOT NULL
            ORDER BY end_timestamp DESC, run_id DESC
            LIMIT 1
            """
        )
        latest_etl_run_at = latest_etl_row["end_timestamp"] if latest_etl_row else None
        latest_etl_status = latest_etl_row["status"] if latest_etl_row else None
        source_freshness = await self.fetch_all(
            """
            SELECT DISTINCT ON (s.source_name)
                   s.source_name,
                   s.end_timestamp AS last_success_at,
                   COALESCE(s.records_extracted, 0)::int AS records_extracted
            FROM etl_source_logs s
            JOIN etl_runs r ON r.run_id = s.run_id
            WHERE s.status = 'success'
              AND r.status IN ('success', 'partial_success')
              AND s.end_timestamp IS NOT NULL
            ORDER BY s.source_name ASC, s.end_timestamp DESC, s.log_id DESC
            """
        )
        return {
            "total_jobs": int(total_jobs or 0),
            "by_source": by_source,
            "by_work_mode": by_work_mode,
            "by_employment_type": by_employment_type,
            "by_location": by_location,
            "by_company": by_company,
            "snapshot_dates_available": int(snapshot_dates_available or 0),
            "latest_etl_run_at": latest_etl_run_at,
            "latest_etl_status": latest_etl_status,
            "source_freshness": source_freshness,
        }

    @staticmethod
    def _build_fact_filters(
        snapshot_date: date,
        country: str | None,
        work_mode: str | None,
        source: str | None,
        employment_type: str | None,
    ) -> tuple[str, list[Any]]:
        clauses = ["f.date_key = %s", "f.is_active = TRUE"]
        params: list[Any] = [snapshot_date]

        if country:
            clauses.append("TRIM(f.country_code) = %s")
            params.append(country.strip().upper())
        if work_mode:
            clauses.append("f.work_mode = %s")
            params.append(work_mode.strip().lower())
        if source:
            clauses.append("jp.source_name = %s")
            params.append(source.strip().lower())
        if employment_type:
            clauses.append("e.emp_type_name = %s")
            params.append(employment_type.strip())

        return " AND ".join(clauses), params

    async def get_skills_demand(
        self,
        *,
        snapshot_date: date,
        country: str | None = None,
        work_mode: str | None = None,
        source: str | None = None,
        employment_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        where_sql, params = self._build_fact_filters(
            snapshot_date, country, work_mode, source, employment_type
        )
        population_jobs = await self.fetch_val(
            f"""
            SELECT COUNT(DISTINCT f.job_id)::int
            FROM fact_job_postings f
            JOIN job_postings jp ON jp.job_id = f.job_id
            JOIN dim_employment_type e ON e.emp_type_id = f.employment_type_id
            WHERE {where_sql}
            """,
            params,
        )
        total_skills = await self.fetch_val(
            f"""
            SELECT COUNT(DISTINCT b.skill_id)::int
            FROM bridge_job_skill b
            JOIN fact_job_postings f ON f.fact_id = b.fact_id
            JOIN job_postings jp ON jp.job_id = f.job_id
            JOIN dim_employment_type e ON e.emp_type_id = f.employment_type_id
            WHERE {where_sql}
            """,
            params,
        )
        offset = (page - 1) * page_size
        items = await self.fetch_all(
            f"""
            SELECT
                ds.skill_id,
                ds.skill_name,
                ds.category,
                COUNT(DISTINCT f.job_id)::int AS job_count
            FROM bridge_job_skill b
            JOIN dim_skill ds ON ds.skill_id = b.skill_id
            JOIN fact_job_postings f ON f.fact_id = b.fact_id
            JOIN job_postings jp ON jp.job_id = f.job_id
            JOIN dim_employment_type e ON e.emp_type_id = f.employment_type_id
            WHERE {where_sql}
            GROUP BY ds.skill_id, ds.skill_name, ds.category
            ORDER BY job_count DESC, ds.skill_name ASC
            LIMIT %s OFFSET %s
            """,
            [*params, page_size, offset],
        )
        return {
            "population_jobs": int(population_jobs or 0),
            "total_skills": int(total_skills or 0),
            "items": items,
        }

    async def get_skill_detail(
        self,
        *,
        skill_id: int,
        snapshot_date: date,
        country: str | None = None,
        work_mode: str | None = None,
        source: str | None = None,
        employment_type: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any] | None:
        skill = await self.fetch_one(
            "SELECT skill_id, skill_name, category FROM dim_skill WHERE skill_id = %s",
            (skill_id,),
        )
        if skill is None:
            return None

        where_sql, params = self._build_fact_filters(
            snapshot_date, country, work_mode, source, employment_type
        )
        demand_count = await self.fetch_val(
            f"""
            SELECT COUNT(DISTINCT f.job_id)::int
            FROM bridge_job_skill b
            JOIN fact_job_postings f ON f.fact_id = b.fact_id
            JOIN job_postings jp ON jp.job_id = f.job_id
            JOIN dim_employment_type e ON e.emp_type_id = f.employment_type_id
            WHERE b.skill_id = %s AND {where_sql}
            """,
            [skill_id, *params],
        )
        jobs = await self.fetch_all(
            f"""
            SELECT
                jp.job_id,
                jp.title,
                comp.name AS company_name,
                jp.source_name,
                TRIM(c.country_code) AS country_code,
                c.country_name,
                f.work_mode,
                e.emp_type_name AS employment_type,
                f.posted_date,
                jp.job_url
            FROM bridge_job_skill b
            JOIN fact_job_postings f ON f.fact_id = b.fact_id
            JOIN job_postings jp ON jp.job_id = f.job_id
            JOIN companies comp ON comp.company_id = jp.company_id
            JOIN dim_country c ON c.country_code = f.country_code
            JOIN dim_employment_type e ON e.emp_type_id = f.employment_type_id
            WHERE b.skill_id = %s AND {where_sql}
            ORDER BY f.posted_date DESC NULLS LAST, jp.job_id DESC
            LIMIT %s
            """,
            [skill_id, *params, limit],
        )
        return {
            "skill": skill,
            "demand_count": int(demand_count or 0),
            "jobs": jobs,
        }

    async def get_locations_summary(self, snapshot_date: date, limit: int = 50) -> list[dict[str, Any]]:
        return await self.fetch_all(
            """
            SELECT
                TRIM(c.country_code) AS country_code,
                c.country_name,
                CASE
                    WHEN TRIM(c.country_code) = 'XX' THEN 'Global / Unspecified'
                    ELSE 'Country'
                END AS location_category,
                COUNT(*)::int AS total_jobs,
                COUNT(*) FILTER (WHERE f.work_mode = 'remote')::int AS remote_jobs,
                COUNT(*) FILTER (WHERE f.work_mode = 'hybrid')::int AS hybrid_jobs,
                COUNT(*) FILTER (WHERE f.work_mode = 'on_site')::int AS on_site_jobs
            FROM fact_job_postings f
            JOIN dim_country c ON c.country_code = f.country_code
            WHERE f.date_key = %s AND f.is_active = TRUE
            GROUP BY TRIM(c.country_code), c.country_name
            ORDER BY total_jobs DESC, country_code ASC
            LIMIT %s
            """,
            (snapshot_date, limit),
        )

    async def get_companies_summary(self, snapshot_date: date, limit: int = 20) -> list[dict[str, Any]]:
        companies = await self.fetch_all(
            """
            SELECT
                comp.company_id,
                comp.name AS company_name,
                COUNT(DISTINCT f.job_id)::int AS job_count
            FROM fact_job_postings f
            JOIN job_postings jp ON jp.job_id = f.job_id
            JOIN companies comp ON comp.company_id = jp.company_id
            WHERE f.date_key = %s AND f.is_active = TRUE
            GROUP BY comp.company_id, comp.name
            ORDER BY job_count DESC, comp.name ASC
            LIMIT %s
            """,
            (snapshot_date, limit),
        )
        if not companies:
            return []

        company_ids = [c["company_id"] for c in companies]
        skill_rows = await self.fetch_all(
            """
            SELECT jp.company_id, ds.skill_name, COUNT(DISTINCT f.job_id)::int AS cnt
            FROM fact_job_postings f
            JOIN job_postings jp ON jp.job_id = f.job_id
            JOIN bridge_job_skill b ON b.fact_id = f.fact_id
            JOIN dim_skill ds ON ds.skill_id = b.skill_id
            WHERE f.date_key = %s AND f.is_active = TRUE AND jp.company_id = ANY(%s)
            GROUP BY jp.company_id, ds.skill_name
            ORDER BY jp.company_id, cnt DESC, ds.skill_name ASC
            """,
            (snapshot_date, company_ids),
        )
        skills_map: dict[int, list[str]] = {}
        for r in skill_rows:
            lst = skills_map.setdefault(r["company_id"], [])
            if len(lst) < 5:
                lst.append(r["skill_name"])

        for c in companies:
            c["top_skills"] = skills_map.get(c["company_id"], [])
        return companies

    async def get_data_quality_metrics(self) -> dict[str, Any]:
        row = await self.fetch_one(
            """
            SELECT
                COUNT(*)::int AS total_core_jobs,
                COUNT(*) FILTER (WHERE job_url IS NOT NULL AND job_url ~* '^https?://')::int AS jobs_with_valid_url,
                COUNT(*) FILTER (WHERE location_id IS NULL)::int AS jobs_missing_location_fk,
                COUNT(*) FILTER (WHERE salary_min IS NOT NULL OR salary_max IS NOT NULL)::int AS salary_coverage_count
            FROM job_postings
            """
        )
        missing_loc_or_xx = await self.fetch_val(
            """
            SELECT COUNT(*)::int
            FROM job_postings jp
            LEFT JOIN locations l ON l.location_id = jp.location_id
            WHERE jp.location_id IS NULL OR TRIM(l.country_code) = 'XX'
            """
        )
        missing_skills = await self.fetch_val(
            """
            SELECT COUNT(*)::int
            FROM job_postings jp
            LEFT JOIN job_skills js ON js.job_id = jp.job_id
            WHERE js.job_id IS NULL
            """
        )
        cross_source_dups = await self.fetch_val(
            """
            SELECT COUNT(*)::int FROM (
                SELECT dedup_hash
                FROM job_postings
                WHERE dedup_hash IS NOT NULL
                GROUP BY dedup_hash
                HAVING COUNT(DISTINCT source_name) > 1
            ) sub
            """
        )
        source_cov = await self.fetch_all(
            "SELECT source_name, COUNT(*)::int AS core_jobs FROM job_postings GROUP BY source_name ORDER BY source_name"
        )
        snapshot_dates_count = await self.fetch_val(
            "SELECT COUNT(DISTINCT date_key)::int FROM fact_job_postings"
        )
        latest_snap = await self.get_latest_snapshot_date()
        latest_snap_jobs = 0
        if latest_snap is not None:
            latest_snap_jobs = int(
                await self.fetch_val(
                    "SELECT COUNT(*)::int FROM fact_job_postings WHERE date_key = %s",
                    (latest_snap,),
                )
                or 0
            )
        return {
            "total_core_jobs": (row or {}).get("total_core_jobs", 0),
            "jobs_with_valid_url": (row or {}).get("jobs_with_valid_url", 0),
            "jobs_missing_location": int(missing_loc_or_xx or 0),
            "jobs_missing_skills": int(missing_skills or 0),
            "cross_source_duplicate_candidates": int(cross_source_dups or 0),
            "salary_coverage_count": (row or {}).get("salary_coverage_count", 0),
            "snapshot_dates_count": int(snapshot_dates_count or 0),
            "latest_snapshot_date": latest_snap,
            "latest_snapshot_jobs": latest_snap_jobs,
            "source_coverage": source_cov,
        }

    async def get_filters_metadata(self) -> dict[str, Any]:
        sources = await self.fetch_all(
            "SELECT DISTINCT source_name FROM job_postings ORDER BY source_name"
        )
        work_modes = await self.fetch_all(
            "SELECT DISTINCT work_mode FROM fact_job_postings ORDER BY work_mode"
        )
        emp_types = await self.fetch_all(
            "SELECT emp_type_name FROM dim_employment_type ORDER BY emp_type_name"
        )
        countries = await self.fetch_all(
            """
            SELECT DISTINCT TRIM(c.country_code) AS code, c.country_name AS name
            FROM fact_job_postings f
            JOIN dim_country c ON c.country_code = f.country_code
            ORDER BY code
            """
        )
        snapshot_dates = await self.fetch_all(
            "SELECT DISTINCT date_key FROM fact_job_postings ORDER BY date_key DESC"
        )
        categories = await self.fetch_all(
            "SELECT DISTINCT category FROM dim_skill WHERE category IS NOT NULL ORDER BY category"
        )
        return {
            "sources": [r["source_name"] for r in sources],
            "work_modes": [r["work_mode"] for r in work_modes],
            "employment_types": [r["emp_type_name"] for r in emp_types],
            "countries": countries,
            "snapshot_dates": [r["date_key"] for r in snapshot_dates],
            "skill_categories": [r["category"] for r in categories],
        }

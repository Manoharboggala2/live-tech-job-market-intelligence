"""Read-only PostgreSQL repository for public Job Explorer endpoints."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.repositories.base import BaseRepository

_SORT_SQL_MAP: dict[str, str] = {
    "newest": "COALESCE(jp.posted_date, (jp.first_seen_at AT TIME ZONE 'UTC')::date) DESC, jp.first_seen_at DESC, jp.job_id DESC",
    "oldest": "COALESCE(jp.posted_date, (jp.first_seen_at AT TIME ZONE 'UTC')::date) ASC, jp.first_seen_at ASC, jp.job_id ASC",
    "title_asc": "LOWER(jp.title) ASC, jp.job_id ASC",
    "company_asc": "LOWER(comp.name) ASC, LOWER(jp.title) ASC, jp.job_id ASC",
}


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class JobsRepository(BaseRepository):
    """Queries live active `job_postings` directly (never historical analytics snapshots)."""

    @staticmethod
    def _build_filters(
        *,
        q: str | None = None,
        include_descriptions: bool = False,
        country: str | None = None,
        city: str | None = None,
        company: str | None = None,
        skills: list[str] | None = None,
        role: str | None = None,
        employment_type: str | None = None,
        work_mode: str | None = None,
        source: str | None = None,
        experience_level: str | None = None,
        posted_within_days: int | None = None,
    ) -> tuple[str, list[Any]]:
        clauses = ["jp.is_active = TRUE"]
        params: list[Any] = []

        if q:
            like = f"%{_escape_like(q)}%"
            if include_descriptions:
                clauses.append(
                    """jp.job_id IN (
                        SELECT jp_t.job_id
                        FROM job_postings jp_t
                        WHERE jp_t.is_active = TRUE AND jp_t.title ILIKE %s ESCAPE '\\'
                        UNION
                        SELECT jp_c.job_id
                        FROM job_postings jp_c
                        JOIN companies comp_c ON comp_c.company_id = jp_c.company_id
                        WHERE jp_c.is_active = TRUE AND comp_c.name ILIKE %s ESCAPE '\\'
                        UNION
                        SELECT jp_l.job_id
                        FROM job_postings jp_l
                        JOIN locations l_l ON l_l.location_id = jp_l.location_id
                        WHERE jp_l.is_active = TRUE
                          AND (
                              COALESCE(l_l.city, '') ILIKE %s ESCAPE '\\'
                              OR COALESCE(l_l.country_name, '') ILIKE %s ESCAPE '\\'
                              OR COALESCE(l_l.raw_location, '') ILIKE %s ESCAPE '\\'
                          )
                        UNION
                        SELECT js_q.job_id
                        FROM job_skills js_q
                        JOIN skills s_q ON s_q.skill_id = js_q.skill_id
                        WHERE s_q.name ILIKE %s ESCAPE '\\'
                        UNION
                        SELECT jp_d.job_id
                        FROM job_postings jp_d
                        WHERE jp_d.is_active = TRUE
                          AND to_tsvector('english', COALESCE(jp_d.description, ''))
                              @@ websearch_to_tsquery('english', %s)
                    )"""
                )
                params.extend([like] * 6 + [q])
            else:
                clauses.append(
                    """jp.job_id IN (
                        SELECT jp_t.job_id
                        FROM job_postings jp_t
                        WHERE jp_t.is_active = TRUE AND jp_t.title ILIKE %s ESCAPE '\\'
                        UNION
                        SELECT jp_c.job_id
                        FROM job_postings jp_c
                        JOIN companies comp_c ON comp_c.company_id = jp_c.company_id
                        WHERE jp_c.is_active = TRUE AND comp_c.name ILIKE %s ESCAPE '\\'
                        UNION
                        SELECT jp_l.job_id
                        FROM job_postings jp_l
                        JOIN locations l_l ON l_l.location_id = jp_l.location_id
                        WHERE jp_l.is_active = TRUE
                          AND (
                              COALESCE(l_l.city, '') ILIKE %s ESCAPE '\\'
                              OR COALESCE(l_l.country_name, '') ILIKE %s ESCAPE '\\'
                              OR COALESCE(l_l.raw_location, '') ILIKE %s ESCAPE '\\'
                          )
                        UNION
                        SELECT js_q.job_id
                        FROM job_skills js_q
                        JOIN skills s_q ON s_q.skill_id = js_q.skill_id
                        WHERE s_q.name ILIKE %s ESCAPE '\\'
                    )"""
                )
                params.extend([like] * 6)

        if country:
            clauses.append("UPPER(TRIM(COALESCE(l.country_code, 'XX'))) = %s")
            params.append(country)

        if city:
            clauses.append("COALESCE(l.city, '') ILIKE %s ESCAPE '\\'")
            params.append(f"%{_escape_like(city)}%")

        if company:
            clauses.append("comp.name ILIKE %s ESCAPE '\\'")
            params.append(f"%{_escape_like(company)}%")

        if skills:
            for skill_name in skills:
                clauses.append(
                    """EXISTS (
                        SELECT 1
                        FROM job_skills js_f
                        JOIN skills s_f ON s_f.skill_id = js_f.skill_id
                        WHERE js_f.job_id = jp.job_id
                          AND LOWER(s_f.name) = LOWER(%s)
                    )"""
                )
                params.append(skill_name)

        if role:
            clauses.append("jp.technology_role = %s")
            params.append(role)

        if employment_type:
            clauses.append("jp.employment_type = %s")
            params.append(employment_type)

        if work_mode:
            clauses.append("jp.work_mode = %s")
            params.append(work_mode)

        if source:
            clauses.append("jp.source_name = %s")
            params.append(source)

        if experience_level:
            clauses.append("jp.experience_level = %s")
            params.append(experience_level)

        if posted_within_days is not None:
            clauses.append(
                "COALESCE(jp.posted_date, (jp.first_seen_at AT TIME ZONE 'UTC')::date) >= (CURRENT_DATE - %s::int)"
            )
            params.append(posted_within_days)

        return " AND ".join(clauses), params

    async def _fetch_skills_for_jobs(self, job_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
        if not job_ids:
            return {}
        rows = await self.fetch_all(
            """
            SELECT js.job_id, s.skill_id, s.name, s.category
            FROM job_skills js
            JOIN skills s ON s.skill_id = js.skill_id
            WHERE js.job_id = ANY(%s)
            ORDER BY s.name ASC
            """,
            (job_ids,),
        )
        grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            grouped[int(r["job_id"])].append(
                {
                    "skill_id": int(r["skill_id"]),
                    "name": r["name"],
                    "category": r["category"],
                }
            )
        return grouped

    async def search_jobs(
        self,
        *,
        q: str | None = None,
        include_descriptions: bool = False,
        country: str | None = None,
        city: str | None = None,
        company: str | None = None,
        skills: list[str] | None = None,
        role: str | None = None,
        employment_type: str | None = None,
        work_mode: str | None = None,
        source: str | None = None,
        experience_level: str | None = None,
        posted_within_days: int | None = None,
        sort: str = "newest",
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        where_sql, params = self._build_filters(
            q=q,
            include_descriptions=include_descriptions,
            country=country,
            city=city,
            company=company,
            skills=skills,
            role=role,
            employment_type=employment_type,
            work_mode=work_mode,
            source=source,
            experience_level=experience_level,
            posted_within_days=posted_within_days,
        )
        order_sql = _SORT_SQL_MAP.get(sort, _SORT_SQL_MAP["newest"])
        offset = (page - 1) * page_size

        total_count = await self.fetch_val(
            f"""
            SELECT COUNT(*)::int
            FROM job_postings jp
            JOIN companies comp ON comp.company_id = jp.company_id
            LEFT JOIN locations l ON l.location_id = jp.location_id
            WHERE {where_sql}
            """,
            params,
        )
        total_int = int(total_count or 0)
        if total_int == 0:
            return {"total_count": 0, "items": []}

        rows = await self.fetch_all(
            f"""
            SELECT
                jp.job_id,
                jp.title,
                jp.company_id,
                comp.name AS company_name,
                UPPER(TRIM(COALESCE(l.country_code, 'XX'))) AS country_code,
                COALESCE(l.country_name, 'Unknown / Global') AS country_name,
                l.city,
                l.region,
                l.raw_location,
                jp.technology_role,
                jp.employment_type,
                jp.work_mode,
                jp.posted_date,
                jp.first_seen_at,
                jp.salary_min,
                jp.salary_max,
                TRIM(jp.salary_currency) AS salary_currency,
                jp.salary_period,
                jp.source_name,
                jp.job_url,
                jp.experience_level,
                jp.experience_classification_status,
                jp.experience_required_years_min,
                jp.experience_required_years_max
            FROM job_postings jp
            JOIN companies comp ON comp.company_id = jp.company_id
            LEFT JOIN locations l ON l.location_id = jp.location_id
            WHERE {where_sql}
            ORDER BY {order_sql}
            LIMIT %s OFFSET %s
            """,
            [*params, page_size, offset],
        )
        skills_map = await self._fetch_skills_for_jobs([int(r["job_id"]) for r in rows])
        for r in rows:
            r["skills"] = skills_map.get(int(r["job_id"]), [])
        return {"total_count": total_int, "items": rows}

    async def get_job_detail(self, job_id: int) -> dict[str, Any] | None:
        row = await self.fetch_one(
            """
            SELECT
                jp.job_id,
                jp.title,
                jp.description,
                jp.company_id,
                comp.name AS company_name,
                comp.website_url AS company_website_url,
                UPPER(TRIM(COALESCE(l.country_code, 'XX'))) AS country_code,
                COALESCE(l.country_name, 'Unknown / Global') AS country_name,
                l.city,
                l.region,
                l.raw_location,
                jp.technology_role,
                jp.employment_type,
                jp.work_mode,
                jp.posted_date,
                jp.first_seen_at,
                jp.last_seen_at,
                jp.is_active,
                jp.salary_min,
                jp.salary_max,
                TRIM(jp.salary_currency) AS salary_currency,
                jp.salary_period,
                jp.source_name,
                jp.job_url,
                jp.experience_level,
                jp.experience_classification_status,
                jp.experience_required_years_min,
                jp.experience_required_years_max,
                jp.experience_classification_reason,
                jp.experience_evidence
            FROM job_postings jp
            JOIN companies comp ON comp.company_id = jp.company_id
            LEFT JOIN locations l ON l.location_id = jp.location_id
            WHERE jp.job_id = %s AND jp.is_active = TRUE
            """,
            (job_id,),
        )
        if row is None:
            return None
        skills_map = await self._fetch_skills_for_jobs([job_id])
        row["skills"] = skills_map.get(job_id, [])
        return row

    async def get_job_filters(self) -> dict[str, Any]:
        countries = await self.fetch_all(
            """
            SELECT UPPER(TRIM(COALESCE(l.country_code, 'XX'))) AS value,
                   COALESCE(l.country_name, 'Unknown / Global') AS label,
                   COUNT(*)::int AS count
            FROM job_postings jp
            LEFT JOIN locations l ON l.location_id = jp.location_id
            WHERE jp.is_active = TRUE
            GROUP BY UPPER(TRIM(COALESCE(l.country_code, 'XX'))), COALESCE(l.country_name, 'Unknown / Global')
            ORDER BY count DESC, label ASC
            """
        )
        cities = await self.fetch_all(
            """
            SELECT l.city AS value, l.city AS label, COUNT(*)::int AS count
            FROM job_postings jp
            JOIN locations l ON l.location_id = jp.location_id
            WHERE jp.is_active = TRUE AND l.city IS NOT NULL AND TRIM(l.city) <> ''
            GROUP BY l.city
            ORDER BY count DESC, l.city ASC
            LIMIT 100
            """
        )
        companies = await self.fetch_all(
            """
            SELECT comp.name AS value, comp.name AS label, COUNT(*)::int AS count
            FROM job_postings jp
            JOIN companies comp ON comp.company_id = jp.company_id
            WHERE jp.is_active = TRUE
            GROUP BY comp.name
            ORDER BY count DESC, comp.name ASC
            LIMIT 100
            """
        )
        skills = await self.fetch_all(
            """
            SELECT s.name AS value, s.name AS label, COUNT(DISTINCT js.job_id)::int AS count
            FROM job_skills js
            JOIN job_postings jp ON jp.job_id = js.job_id
            JOIN skills s ON s.skill_id = js.skill_id
            WHERE jp.is_active = TRUE AND s.is_active = TRUE
            GROUP BY s.name
            ORDER BY count DESC, s.name ASC
            LIMIT 100
            """
        )
        roles = await self.fetch_all(
            "SELECT DISTINCT technology_role FROM job_postings WHERE is_active = TRUE ORDER BY technology_role"
        )
        emp_types = await self.fetch_all(
            "SELECT DISTINCT employment_type FROM job_postings WHERE is_active = TRUE ORDER BY employment_type"
        )
        work_modes = await self.fetch_all(
            "SELECT DISTINCT work_mode FROM job_postings WHERE is_active = TRUE ORDER BY work_mode"
        )
        sources = await self.fetch_all(
            "SELECT DISTINCT source_name FROM job_postings WHERE is_active = TRUE ORDER BY source_name"
        )
        experience_levels = await self.fetch_all(
            """
            SELECT jp.experience_level AS value,
                   jp.experience_level AS label,
                   COUNT(*)::int AS count
            FROM job_postings jp
            WHERE jp.is_active = TRUE
            GROUP BY jp.experience_level
            ORDER BY count DESC, jp.experience_level ASC
            """
        )
        return {
            "countries": countries,
            "cities": cities,
            "companies": companies,
            "skills": skills,
            "roles": [r["technology_role"] for r in roles],
            "employment_types": [r["employment_type"] for r in emp_types],
            "work_modes": [r["work_mode"] for r in work_modes],
            "sources": [r["source_name"] for r in sources],
            "experience_levels": experience_levels,
        }

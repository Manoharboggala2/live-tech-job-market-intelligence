"""PostgreSQL repository for Phase 30.3 saved jobs and application tracking."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from psycopg.rows import dict_row

from app.repositories.base import BaseRepository

_APP_SORT_SQL: dict[str, str] = {
    "updated_desc": "ja.updated_at DESC, ja.created_at DESC",
    "applied_desc": "COALESCE(ja.applied_at, ja.created_at) DESC, ja.updated_at DESC",
    "company_asc": "LOWER(comp.name) ASC, LOWER(jp.title) ASC",
    "status_asc": "ja.application_status ASC, ja.updated_at DESC",
}


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class SavedJobsRepository(BaseRepository):
    """Parameterized persistence for `saved_jobs` and `job_applications`."""

    def __init__(self, conn: Any) -> None:
        super().__init__(conn)

    async def job_exists(self, job_id: int) -> bool:
        row = await self.fetch_one(
            "SELECT 1 AS ok FROM public.job_postings WHERE job_id = %s",
            (job_id,),
        )
        return row is not None

    async def get_saved_job(self, *, user_id: str, job_id: int) -> dict[str, Any] | None:
        return await self.fetch_one(
            """
            SELECT sj.saved_job_id,
                   sj.job_id,
                   jp.title,
                   comp.name AS company_name,
                   COALESCE(
                       NULLIF(TRIM(BOTH ', ' FROM CONCAT_WS(', ', loc.city, loc.state)), ''),
                       NULLIF(loc.raw_location, ''),
                       NULLIF(loc.country_name, ''),
                       'Unspecified'
                   ) AS location_label,
                   COALESCE(loc.country_code, 'XX') AS country_code,
                   jp.work_mode,
                   jp.employment_type,
                   jp.posted_date,
                   jp.source_url AS job_url,
                   jp.is_active,
                   sj.saved_at
            FROM public.saved_jobs sj
            JOIN public.job_postings jp ON jp.job_id = sj.job_id
            JOIN public.companies comp ON comp.company_id = jp.company_id
            LEFT JOIN public.locations loc ON loc.location_id = jp.location_id
            WHERE sj.user_id = %s AND sj.job_id = %s
            """,
            (user_id, job_id),
        )

    async def create_saved_job(self, *, user_id: str, job_id: int) -> dict[str, Any] | None:
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    INSERT INTO public.saved_jobs (user_id, job_id)
                    VALUES (%s, %s)
                    ON CONFLICT (user_id, job_id) DO NOTHING
                    RETURNING saved_job_id
                    """,
                    (user_id, job_id),
                )
                inserted = await cur.fetchone()
        if inserted is None:
            return None
        return await self.get_saved_job(user_id=user_id, job_id=job_id)

    async def list_saved_jobs(
        self,
        *,
        user_id: str,
        q: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        clauses = ["sj.user_id = %s"]
        params: list[Any] = [user_id]
        if q:
            like = f"%{_escape_like(q)}%"
            clauses.append("(jp.title ILIKE %s ESCAPE '\\\\' OR comp.name ILIKE %s ESCAPE '\\\\')")
            params.extend([like, like])
        where_sql = " AND ".join(clauses)

        count_row = await self.fetch_one(
            f"""
            SELECT COUNT(*)::int AS total
            FROM public.saved_jobs sj
            JOIN public.job_postings jp ON jp.job_id = sj.job_id
            JOIN public.companies comp ON comp.company_id = jp.company_id
            WHERE {where_sql}
            """,
            tuple(params),
        )
        total = int(count_row["total"]) if count_row else 0
        offset = (page - 1) * page_size
        rows = await self.fetch_all(
            f"""
            SELECT sj.saved_job_id,
                   sj.job_id,
                   jp.title,
                   comp.name AS company_name,
                   COALESCE(
                       NULLIF(TRIM(BOTH ', ' FROM CONCAT_WS(', ', loc.city, loc.state)), ''),
                       NULLIF(loc.raw_location, ''),
                       NULLIF(loc.country_name, ''),
                       'Unspecified'
                   ) AS location_label,
                   COALESCE(loc.country_code, 'XX') AS country_code,
                   jp.work_mode,
                   jp.employment_type,
                   jp.posted_date,
                   jp.source_url AS job_url,
                   jp.is_active,
                   sj.saved_at
            FROM public.saved_jobs sj
            JOIN public.job_postings jp ON jp.job_id = sj.job_id
            JOIN public.companies comp ON comp.company_id = jp.company_id
            LEFT JOIN public.locations loc ON loc.location_id = jp.location_id
            WHERE {where_sql}
            ORDER BY sj.saved_at DESC, sj.job_id DESC
            LIMIT %s OFFSET %s
            """,
            tuple([*params, page_size, offset]),
        )
        return rows, total

    async def delete_saved_job(self, *, user_id: str, job_id: int) -> bool:
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    DELETE FROM public.saved_jobs
                    WHERE user_id = %s AND job_id = %s
                    RETURNING saved_job_id
                    """,
                    (user_id, job_id),
                )
                row = await cur.fetchone()
                return row is not None

    async def get_application(
        self, *, user_id: str, application_id: str
    ) -> dict[str, Any] | None:
        return await self.fetch_one(
            """
            SELECT ja.application_id,
                   ja.job_id,
                   jp.title,
                   comp.name AS company_name,
                   COALESCE(
                       NULLIF(TRIM(BOTH ', ' FROM CONCAT_WS(', ', loc.city, loc.state)), ''),
                       NULLIF(loc.raw_location, ''),
                       NULLIF(loc.country_name, ''),
                       'Unspecified'
                   ) AS location_label,
                   COALESCE(loc.country_code, 'XX') AS country_code,
                   jp.work_mode,
                   jp.employment_type,
                   jp.source_url AS job_url,
                   ja.application_status,
                   ja.applied_at,
                   ja.notes,
                   ja.created_at,
                   ja.updated_at
            FROM public.job_applications ja
            JOIN public.job_postings jp ON jp.job_id = ja.job_id
            JOIN public.companies comp ON comp.company_id = jp.company_id
            LEFT JOIN public.locations loc ON loc.location_id = jp.location_id
            WHERE ja.user_id = %s AND ja.application_id = %s
            """,
            (user_id, application_id),
        )

    async def create_application(
        self,
        *,
        user_id: str,
        job_id: int,
        application_status: str,
        applied_at: datetime | None,
        notes: str | None,
    ) -> dict[str, Any] | None:
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    INSERT INTO public.job_applications (
                        user_id,
                        job_id,
                        application_status,
                        applied_at,
                        notes
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (user_id, job_id) DO NOTHING
                    RETURNING application_id
                    """,
                    (user_id, job_id, application_status, applied_at, notes),
                )
                inserted = await cur.fetchone()
        if inserted is None:
            return None
        return await self.get_application(
            user_id=user_id, application_id=str(inserted["application_id"])
        )

    async def update_application(
        self,
        *,
        user_id: str,
        application_id: str,
        application_status: str | None,
        applied_at: datetime | None,
        notes: str | None,
        update_notes: bool,
        update_applied_at: bool,
    ) -> dict[str, Any] | None:
        sets = ["updated_at = CURRENT_TIMESTAMP"]
        params: list[Any] = []
        if application_status is not None:
            sets.append("application_status = %s")
            params.append(application_status)
        if update_applied_at:
            sets.append("applied_at = %s")
            params.append(applied_at)
        if update_notes:
            sets.append("notes = %s")
            params.append(notes)

        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    f"""
                    UPDATE public.job_applications
                    SET {', '.join(sets)}
                    WHERE user_id = %s AND application_id = %s
                    RETURNING application_id
                    """,
                    tuple([*params, user_id, application_id]),
                )
                row = await cur.fetchone()
        if row is None:
            return None
        return await self.get_application(user_id=user_id, application_id=application_id)

    async def delete_application(self, *, user_id: str, application_id: str) -> bool:
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    DELETE FROM public.job_applications
                    WHERE user_id = %s AND application_id = %s
                    RETURNING application_id
                    """,
                    (user_id, application_id),
                )
                row = await cur.fetchone()
                return row is not None

    async def list_applications(
        self,
        *,
        user_id: str,
        status_filter: str | None = None,
        q: str | None = None,
        sort: str = "updated_desc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int, dict[str, int]]:
        clauses = ["ja.user_id = %s"]
        params: list[Any] = [user_id]
        if status_filter:
            clauses.append("ja.application_status = %s")
            params.append(status_filter)
        if q:
            like = f"%{_escape_like(q)}%"
            clauses.append("(jp.title ILIKE %s ESCAPE '\\\\' OR comp.name ILIKE %s ESCAPE '\\\\')")
            params.extend([like, like])

        where_sql = " AND ".join(clauses)
        order_sql = _APP_SORT_SQL.get(sort, _APP_SORT_SQL["updated_desc"])

        count_row = await self.fetch_one(
            f"""
            SELECT COUNT(*)::int AS total
            FROM public.job_applications ja
            JOIN public.job_postings jp ON jp.job_id = ja.job_id
            JOIN public.companies comp ON comp.company_id = jp.company_id
            WHERE {where_sql}
            """,
            tuple(params),
        )
        total = int(count_row["total"]) if count_row else 0

        status_rows = await self.fetch_all(
            """
            SELECT application_status, COUNT(*)::int AS cnt
            FROM public.job_applications
            WHERE user_id = %s
            GROUP BY application_status
            """,
            (user_id,),
        )
        status_counts = {str(r["application_status"]): int(r["cnt"]) for r in status_rows}

        offset = (page - 1) * page_size
        rows = await self.fetch_all(
            f"""
            SELECT ja.application_id,
                   ja.job_id,
                   jp.title,
                   comp.name AS company_name,
                   COALESCE(
                       NULLIF(TRIM(BOTH ', ' FROM CONCAT_WS(', ', loc.city, loc.state)), ''),
                       NULLIF(loc.raw_location, ''),
                       NULLIF(loc.country_name, ''),
                       'Unspecified'
                   ) AS location_label,
                   COALESCE(loc.country_code, 'XX') AS country_code,
                   jp.work_mode,
                   jp.employment_type,
                   jp.source_url AS job_url,
                   ja.application_status,
                   ja.applied_at,
                   ja.notes,
                   ja.created_at,
                   ja.updated_at
            FROM public.job_applications ja
            JOIN public.job_postings jp ON jp.job_id = ja.job_id
            JOIN public.companies comp ON comp.company_id = jp.company_id
            LEFT JOIN public.locations loc ON loc.location_id = jp.location_id
            WHERE {where_sql}
            ORDER BY {order_sql}
            LIMIT %s OFFSET %s
            """,
            tuple([*params, page_size, offset]),
        )
        return rows, total, status_counts

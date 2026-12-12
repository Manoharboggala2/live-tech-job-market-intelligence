"""PostgreSQL repository for Phase 30.5 job alerts & user notifications."""

from __future__ import annotations

from typing import Any

from psycopg.rows import dict_row

from app.repositories.base import BaseRepository


class JobAlertsRepository(BaseRepository):
    """Parameterized persistence for `job_alerts` and `user_notifications`."""

    def __init__(self, conn: Any) -> None:
        super().__init__(conn)

    async def validate_skill_ids_exist(self, skill_ids: list[int]) -> set[int]:
        if not skill_ids:
            return set()
        rows = await self.fetch_all(
            "SELECT skill_id FROM public.skills WHERE is_active = TRUE AND skill_id = ANY(%s)",
            (skill_ids,),
        )
        return {int(r["skill_id"]) for r in rows}

    async def create_alert(self, *, user_id: str, data: dict[str, Any]) -> dict[str, Any]:
                async with self._conn.transaction():
                    async with self._conn.cursor(row_factory=dict_row) as cur:
                        await cur.execute(
                    """
                    INSERT INTO public.job_alerts (
                        user_id,
                        alert_name,
                        is_active,
                        keywords,
                        countries,
                        locations,
                        experience_levels,
                        required_skill_ids,
                        min_match_percentage,
                        notify_in_app,
                        notify_email
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING alert_id,
                              user_id,
                              alert_name,
                              is_active,
                              keywords,
                              countries,
                              locations,
                              experience_levels,
                              required_skill_ids,
                              min_match_percentage,
                              notify_in_app,
                              notify_email,
                              last_evaluated_at,
                              created_at,
                              updated_at
                    """,
                    (
                        user_id,
                        data["alert_name"],
                        data["is_active"],
                        data["keywords"],
                        data["countries"],
                        data["locations"],
                        data["experience_levels"],
                        data["required_skill_ids"],
                        data["min_match_percentage"],
                        data["notify_in_app"],
                        data["notify_email"],
                    ),
                )
                row = await cur.fetchone()
                return dict(row) if row else {}

    async def list_alerts(
        self,
        *,
        user_id: str,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        clauses = ["user_id = %s"]
        params: list[Any] = [user_id]
        if is_active is not None:
            clauses.append("is_active = %s")
            params.append(is_active)
        where_sql = " AND ".join(clauses)

        count_row = await self.fetch_one(
            f"SELECT COUNT(*)::int AS total FROM public.job_alerts WHERE {where_sql}",
            tuple(params),
        )
        total = int(count_row["total"]) if count_row else 0
        offset = (page - 1) * page_size
        rows = await self.fetch_all(
            f"""
            SELECT alert_id,
                   user_id,
                   alert_name,
                   is_active,
                   keywords,
                   countries,
                   locations,
                   experience_levels,
                   required_skill_ids,
                   min_match_percentage,
                   notify_in_app,
                   notify_email,
                   last_evaluated_at,
                   created_at,
                   updated_at
            FROM public.job_alerts
            WHERE {where_sql}
            ORDER BY updated_at DESC, created_at DESC
            LIMIT %s OFFSET %s
            """,
            tuple([*params, page_size, offset]),
        )
        return rows, total

    async def get_alert(self, *, user_id: str, alert_id: str) -> dict[str, Any] | None:
        return await self.fetch_one(
            """
            SELECT alert_id,
                   user_id,
                   alert_name,
                   is_active,
                   keywords,
                   countries,
                   locations,
                   experience_levels,
                   required_skill_ids,
                   min_match_percentage,
                   notify_in_app,
                   notify_email,
                   last_evaluated_at,
                   created_at,
                   updated_at
            FROM public.job_alerts
            WHERE user_id = %s AND alert_id = %s
            """,
            (user_id, alert_id),
        )

    async def update_alert(
        self, *, user_id: str, alert_id: str, data: dict[str, Any]
    ) -> dict[str, Any] | None:
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    UPDATE public.job_alerts
                    SET alert_name = %s,
                        is_active = %s,
                        keywords = %s,
                        countries = %s,
                        locations = %s,
                        experience_levels = %s,
                        required_skill_ids = %s,
                        min_match_percentage = %s,
                        notify_in_app = %s,
                        notify_email = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE user_id = %s AND alert_id = %s
                    RETURNING alert_id,
                              user_id,
                              alert_name,
                              is_active,
                              keywords,
                              countries,
                              locations,
                              experience_levels,
                              required_skill_ids,
                              min_match_percentage,
                              notify_in_app,
                              notify_email,
                              last_evaluated_at,
                              created_at,
                              updated_at
                    """,
                    (
                        data["alert_name"],
                        data["is_active"],
                        data["keywords"],
                        data["countries"],
                        data["locations"],
                        data["experience_levels"],
                        data["required_skill_ids"],
                        data["min_match_percentage"],
                        data["notify_in_app"],
                        data["notify_email"],
                        user_id,
                        alert_id,
                    ),
                )
                row = await cur.fetchone()
                return dict(row) if row else None

    async def delete_alert(self, *, user_id: str, alert_id: str) -> bool:
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    DELETE FROM public.job_alerts
                    WHERE user_id = %s AND alert_id = %s
                    RETURNING alert_id
                    """,
                    (user_id, alert_id),
                )
                row = await cur.fetchone()
                return row is not None

    async def list_notifications(
        self,
        *,
        user_id: str,
        unread_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int, int]:
        clauses = ["n.user_id = %s"]
        params: list[Any] = [user_id]
        if unread_only:
            clauses.append("n.is_read = FALSE")
        where_sql = " AND ".join(clauses)

        count_row = await self.fetch_one(
            f"SELECT COUNT(*)::int AS total FROM public.user_notifications n WHERE {where_sql}",
            tuple(params),
        )
        total = int(count_row["total"]) if count_row else 0
        unread = await self.get_unread_count(user_id)
        offset = (page - 1) * page_size

        rows = await self.fetch_all(
            f"""
            SELECT n.notification_id,
                   n.alert_id,
                   n.job_id,
                   jp.title AS job_title,
                   comp.name AS company_name,
                   n.title,
                   n.message,
                   n.match_percentage,
                   n.is_read,
                   n.read_at,
                   n.created_at
            FROM public.user_notifications n
            LEFT JOIN public.job_postings jp ON jp.job_id = n.job_id
            LEFT JOIN public.companies comp ON comp.company_id = jp.company_id
            WHERE {where_sql}
            ORDER BY n.created_at DESC
            LIMIT %s OFFSET %s
            """,
            tuple([*params, page_size, offset]),
        )
        return rows, total, unread

    async def get_unread_count(self, user_id: str) -> int:
        row = await self.fetch_one(
            "SELECT COUNT(*)::int AS cnt FROM public.user_notifications WHERE user_id = %s AND is_read = FALSE",
            (user_id,),
        )
        return int(row["cnt"]) if row else 0

    async def mark_notification_read(
        self, *, user_id: str, notification_id: str
    ) -> dict[str, Any] | None:
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    UPDATE public.user_notifications
                    SET is_read = TRUE,
                        read_at = COALESCE(read_at, CURRENT_TIMESTAMP)
                    WHERE user_id = %s AND notification_id = %s
                    RETURNING notification_id
                    """,
                    (user_id, notification_id),
                )
                row = await cur.fetchone()
        if row is None:
            return None
        return await self.fetch_one(
            """
            SELECT n.notification_id,
                   n.alert_id,
                   n.job_id,
                   jp.title AS job_title,
                   comp.name AS company_name,
                   n.title,
                   n.message,
                   n.match_percentage,
                   n.is_read,
                   n.read_at,
                   n.created_at
            FROM public.user_notifications n
            LEFT JOIN public.job_postings jp ON jp.job_id = n.job_id
            LEFT JOIN public.companies comp ON comp.company_id = jp.company_id
            WHERE n.user_id = %s AND n.notification_id = %s
            """,
            (user_id, notification_id),
        )

    async def mark_all_notifications_read(self, user_id: str) -> int:
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    UPDATE public.user_notifications
                    SET is_read = TRUE,
                        read_at = COALESCE(read_at, CURRENT_TIMESTAMP)
                    WHERE user_id = %s AND is_read = FALSE
                    """,
                    (user_id,),
                )
                return cur.rowcount or 0

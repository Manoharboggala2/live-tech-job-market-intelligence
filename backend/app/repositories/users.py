"""PostgreSQL repository for authenticated user profiles and skills."""

from __future__ import annotations

from typing import Any

from app.repositories.base import BaseRepository


class UsersRepository(BaseRepository):
    """Parameterized persistence for `users`, `user_profiles`, and `user_skills`."""

    def __init__(self, conn: Any) -> None:
        super().__init__(conn)

    async def get_user_profile(self, user_id: str) -> dict[str, Any] | None:
        return await self.fetch_one(
            """
            SELECT u.user_id,
                   u.email,
                   u.full_name,
                   p.phone_number,
                   p.location,
                   p.country,
                   p.headline,
                   p.years_of_experience,
                   COALESCE(p.experience_level, 'not_specified') AS experience_level,
                   p.current_job_title,
                   p.preferred_role AS preferred_job_title,
                   COALESCE(p.preferred_work_mode, 'unknown') AS preferred_work_mode,
                   p.linkedin_url,
                   p.github_url,
                   p.portfolio_url,
                   p.bio AS summary,
                   p.updated_at
            FROM public.users u
            LEFT JOIN public.user_profiles p ON p.user_id = u.user_id
            WHERE u.user_id = %s AND u.is_active = TRUE
            """,
            (user_id,),
        )

    async def upsert_user_profile(
        self,
        *,
        user_id: str,
        full_name: str | None,
        phone_number: str | None,
        location: str | None,
        country: str | None,
        headline: str | None,
        years_of_experience: float | None,
        experience_level: str,
        current_job_title: str | None,
        preferred_job_title: str | None,
        preferred_work_mode: str,
        linkedin_url: str | None,
        github_url: str | None,
        portfolio_url: str | None,
        summary: str | None,
    ) -> dict[str, Any] | None:
        async with self._conn.transaction():
            async with self._conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.users
                    SET full_name = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE user_id = %s AND is_active = TRUE
                    """,
                    (full_name, user_id),
                )
                await cur.execute(
                    """
                    INSERT INTO public.user_profiles (
                        user_id,
                        phone_number,
                        location,
                        country,
                        headline,
                        years_of_experience,
                        experience_level,
                        current_job_title,
                        preferred_role,
                        preferred_work_mode,
                        linkedin_url,
                        github_url,
                        portfolio_url,
                        bio
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (user_id) DO UPDATE SET
                        phone_number = EXCLUDED.phone_number,
                        location = EXCLUDED.location,
                        country = EXCLUDED.country,
                        headline = EXCLUDED.headline,
                        years_of_experience = EXCLUDED.years_of_experience,
                        experience_level = EXCLUDED.experience_level,
                        current_job_title = EXCLUDED.current_job_title,
                        preferred_role = EXCLUDED.preferred_role,
                        preferred_work_mode = EXCLUDED.preferred_work_mode,
                        linkedin_url = EXCLUDED.linkedin_url,
                        github_url = EXCLUDED.github_url,
                        portfolio_url = EXCLUDED.portfolio_url,
                        bio = EXCLUDED.bio,
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    (
                        user_id,
                        phone_number,
                        location,
                        country,
                        headline,
                        years_of_experience,
                        experience_level,
                        current_job_title,
                        preferred_job_title,
                        preferred_work_mode,
                        linkedin_url,
                        github_url,
                        portfolio_url,
                        summary,
                    ),
                )
        return await self.get_user_profile(user_id)

    async def list_canonical_skills(self) -> list[dict[str, Any]]:
        return await self.fetch_all(
            """
            SELECT skill_id, name, category
            FROM public.skills
            WHERE is_active = TRUE
            ORDER BY LOWER(name) ASC
            """
        )

    async def list_user_skills(self, user_id: str) -> list[dict[str, Any]]:
        return await self.fetch_all(
            """
            SELECT us.user_skill_id,
                   us.skill_id,
                   s.name,
                   s.category,
                   us.source,
                   us.status,
                   us.confidence,
                   us.updated_at
            FROM public.user_skills us
            JOIN public.skills s ON s.skill_id = us.skill_id
            WHERE us.user_id = %s AND s.is_active = TRUE
            ORDER BY LOWER(s.name) ASC
            """,
            (user_id,),
        )

    async def find_existing_skill_ids(self, skill_ids: list[int]) -> set[int]:
        if not skill_ids:
            return set()
        rows = await self.fetch_all(
            """
            SELECT skill_id
            FROM public.skills
            WHERE is_active = TRUE AND skill_id = ANY(%s)
            """,
            (skill_ids,),
        )
        return {int(row["skill_id"]) for row in rows}

    async def replace_user_added_skills(
        self,
        *,
        user_id: str,
        selections: list[tuple[int, str]],
    ) -> list[dict[str, Any]]:
        selected_ids = [skill_id for skill_id, _ in selections]
        async with self._conn.transaction():
            async with self._conn.cursor() as cur:
                if selected_ids:
                    await cur.execute(
                        """
                        DELETE FROM public.user_skills
                        WHERE user_id = %s
                          AND source = 'user_added'
                          AND NOT (skill_id = ANY(%s))
                        """,
                        (user_id, selected_ids),
                    )
                else:
                    await cur.execute(
                        """
                        DELETE FROM public.user_skills
                        WHERE user_id = %s
                          AND source = 'user_added'
                        """,
                        (user_id,),
                    )

                for skill_id, status_val in selections:
                    await cur.execute(
                        """
                        INSERT INTO public.user_skills (user_id, skill_id, source, status)
                        VALUES (%s, %s, 'user_added', %s)
                        ON CONFLICT (user_id, skill_id) DO UPDATE SET
                            status = EXCLUDED.status,
                            updated_at = CURRENT_TIMESTAMP
                        """,
                        (user_id, skill_id, status_val),
                    )
        return await self.list_user_skills(user_id)

    async def delete_user_account(self, user_id: str) -> bool:
        async with self._conn.transaction():
            async with self._conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.user_sessions
                    SET revoked_at = CURRENT_TIMESTAMP
                    WHERE user_id = %s AND revoked_at IS NULL
                    """,
                    (user_id,),
                )
                await cur.execute(
                    """
                    DELETE FROM public.users
                    WHERE user_id = %s
                    RETURNING user_id
                    """,
                    (user_id,),
                )
                deleted = await cur.fetchone()
                return deleted is not None

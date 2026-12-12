"""PostgreSQL repository for users and refresh-token sessions (Migration 005)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.repositories.base import BaseRepository


class AuthRepository(BaseRepository):
    """Data-access layer for `public.users`, `public.user_profiles`, and `public.user_sessions`."""

    async def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        return await self.fetch_one(
            """
            SELECT user_id::text AS user_id, email, password_hash, full_name,
                   is_active, email_verified, created_at, last_login_at
            FROM public.users
            WHERE LOWER(email) = LOWER(%s)
            """,
            (email,),
        )

    async def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        return await self.fetch_one(
            """
            SELECT user_id::text AS user_id, email, full_name,
                   is_active, email_verified, created_at, last_login_at
            FROM public.users
            WHERE user_id = %s::uuid
            """,
            (user_id,),
        )

    async def create_user_with_profile(
        self,
        *,
        email: str,
        password_hash: str,
        full_name: str | None,
    ) -> dict[str, Any]:
        async with self._conn.transaction():
            user = await self.fetch_one(
                """
                INSERT INTO public.users (email, password_hash, full_name)
                VALUES (%s, %s, %s)
                RETURNING user_id::text AS user_id, email, full_name,
                          is_active, email_verified, created_at, last_login_at
                """,
                (email, password_hash, full_name),
            )
            assert user is not None
            await self.execute(
                """
                INSERT INTO public.user_profiles (user_id)
                VALUES (%s::uuid)
                ON CONFLICT (user_id) DO NOTHING
                """,
                (user["user_id"],),
            )
            return user

    async def update_last_login(self, user_id: str) -> None:
        await self.execute(
            """
            UPDATE public.users
            SET last_login_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE user_id = %s::uuid
            """,
            (user_id,),
        )

    async def create_session(
        self,
        *,
        user_id: str,
        refresh_token_hash: str,
        expires_at: datetime,
        user_agent: str | None,
        ip_address: str | None,
    ) -> dict[str, Any]:
        row = await self.fetch_one(
            """
            INSERT INTO public.user_sessions (
                user_id, refresh_token_hash, expires_at, user_agent, ip_address
            )
            VALUES (%s::uuid, %s, %s, %s, %s)
            RETURNING session_id::text AS session_id, user_id::text AS user_id,
                      expires_at, revoked_at, created_at
            """,
            (
                user_id,
                refresh_token_hash,
                expires_at,
                user_agent[:255] if user_agent else None,
                ip_address[:64] if ip_address else None,
            ),
        )
        assert row is not None
        return row

    async def get_session_by_token_hash(self, refresh_token_hash: str) -> dict[str, Any] | None:
        return await self.fetch_one(
            """
            SELECT session_id::text AS session_id,
                   user_id::text AS user_id,
                   refresh_token_hash,
                   expires_at,
                   revoked_at,
                   replaced_by_session_id::text AS replaced_by_session_id
            FROM public.user_sessions
            WHERE refresh_token_hash = %s
            """,
            (refresh_token_hash,),
        )

    async def rotate_session(
        self,
        *,
        old_session_id: str,
        user_id: str,
        new_token_hash: str,
        new_expires_at: datetime,
        user_agent: str | None,
        ip_address: str | None,
    ) -> dict[str, Any]:
        async with self._conn.transaction():
            new_sess = await self.fetch_one(
                """
                INSERT INTO public.user_sessions (
                    user_id, refresh_token_hash, expires_at, user_agent, ip_address
                )
                VALUES (%s::uuid, %s, %s, %s, %s)
                RETURNING session_id::text AS session_id, user_id::text AS user_id,
                          expires_at, revoked_at, created_at
                """,
                (
                    user_id,
                    new_token_hash,
                    new_expires_at,
                    user_agent[:255] if user_agent else None,
                    ip_address[:64] if ip_address else None,
                ),
            )
            assert new_sess is not None
            await self.execute(
                """
                UPDATE public.user_sessions
                SET revoked_at = CURRENT_TIMESTAMP,
                    replaced_by_session_id = %s::uuid
                WHERE session_id = %s::uuid AND revoked_at IS NULL
                """,
                (new_sess["session_id"], old_session_id),
            )
            return new_sess

    async def revoke_session_by_token_hash(self, refresh_token_hash: str) -> bool:
        res = await self.fetch_one(
            """
            UPDATE public.user_sessions
            SET revoked_at = CURRENT_TIMESTAMP
            WHERE refresh_token_hash = %s AND revoked_at IS NULL
            RETURNING session_id::text AS session_id
            """,
            (refresh_token_hash,),
        )
        return res is not None

    async def revoke_all_user_sessions(self, user_id: str) -> None:
        await self.execute(
            """
            UPDATE public.user_sessions
            SET revoked_at = CURRENT_TIMESTAMP
            WHERE user_id = %s::uuid AND revoked_at IS NULL
            """,
            (user_id,),
        )

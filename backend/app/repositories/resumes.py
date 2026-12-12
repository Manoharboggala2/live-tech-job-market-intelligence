"""PostgreSQL repository for `user_resumes` and `user_skills` review (Phase 30.2.3)."""

from __future__ import annotations

from typing import Any

from psycopg.rows import dict_row

from app.repositories.base import BaseRepository


class ResumesRepository(BaseRepository):
    """Parameterized persistence for resume metadata and extracted skill review."""

    def __init__(self, conn: Any) -> None:
        super().__init__(conn)

    async def record_resume_consent(self, user_id: str) -> None:
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    INSERT INTO public.user_profiles (
                        user_id,
                        resume_consent_given,
                        resume_consent_at
                    )
                    VALUES (%s, TRUE, CURRENT_TIMESTAMP)
                    ON CONFLICT (user_id) DO UPDATE SET
                        resume_consent_given = TRUE,
                        resume_consent_at = COALESCE(
                            public.user_profiles.resume_consent_at,
                            CURRENT_TIMESTAMP
                        ),
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    (user_id,),
                )

    async def create_resume(
        self,
        *,
        user_id: str,
        original_filename: str,
        content_type: str,
        file_size_bytes: int,
        sha256_hash: str,
        storage_provider: str,
        storage_key: str,
        processing_status: str = "processing",
    ) -> dict[str, Any]:
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    UPDATE public.user_resumes
                    SET is_current = FALSE,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE user_id = %s AND deleted_at IS NULL AND is_current = TRUE
                    """,
                    (user_id,),
                )
                await cur.execute(
                    """
                    INSERT INTO public.user_resumes (
                        user_id,
                        original_filename,
                        content_type,
                        file_size_bytes,
                        sha256_hash,
                        storage_provider,
                        storage_key,
                        processing_status,
                        is_current
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, TRUE)
                    RETURNING resume_id,
                              user_id,
                              original_filename,
                              content_type,
                              file_size_bytes,
                              sha256_hash,
                              storage_provider,
                              storage_key,
                              processing_status,
                              processing_error,
                              is_current,
                              created_at,
                              updated_at
                    """,
                    (
                        user_id,
                        original_filename,
                        content_type,
                        file_size_bytes,
                        sha256_hash,
                        storage_provider,
                        storage_key,
                        processing_status,
                    ),
                )
                row = await cur.fetchone()
                return dict(row) if row else {}

    async def update_resume_status(
        self,
        *,
        resume_id: str,
        user_id: str,
        processing_status: str,
        processing_error: str | None = None,
    ) -> dict[str, Any] | None:
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    UPDATE public.user_resumes
                    SET processing_status = %s,
                        processing_error = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE resume_id = %s AND user_id = %s AND deleted_at IS NULL
                    RETURNING resume_id,
                              user_id,
                              original_filename,
                              content_type,
                              file_size_bytes,
                              processing_status,
                              processing_error,
                              is_current,
                              created_at,
                              updated_at
                    """,
                    (processing_status, processing_error, resume_id, user_id),
                )
                row = await cur.fetchone()
                return dict(row) if row else None

    async def list_resumes(self, user_id: str) -> list[dict[str, Any]]:
        return await self.fetch_all(
            """
            SELECT resume_id,
                   original_filename,
                   content_type,
                   file_size_bytes,
                   processing_status,
                   processing_error,
                   is_current,
                   created_at,
                   updated_at
            FROM public.user_resumes
            WHERE user_id = %s AND deleted_at IS NULL
            ORDER BY created_at DESC
            """,
            (user_id,),
        )

    async def get_resume(self, *, resume_id: str, user_id: str) -> dict[str, Any] | None:
        return await self.fetch_one(
            """
            SELECT resume_id,
                   original_filename,
                   content_type,
                   file_size_bytes,
                   processing_status,
                   processing_error,
                   is_current,
                   created_at,
                   updated_at
            FROM public.user_resumes
            WHERE resume_id = %s AND user_id = %s AND deleted_at IS NULL
            """,
            (resume_id, user_id),
        )

    async def soft_delete_resume(self, *, resume_id: str, user_id: str) -> str | None:
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    UPDATE public.user_resumes
                    SET deleted_at = CURRENT_TIMESTAMP,
                        is_current = FALSE,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE resume_id = %s AND user_id = %s AND deleted_at IS NULL
                    RETURNING storage_key
                    """,
                    (resume_id, user_id),
                )
                row = await cur.fetchone()
                return str(row["storage_key"]) if row else None

    async def list_canonical_skills_with_aliases(self) -> list[dict[str, Any]]:
        return await self.fetch_all(
            """
            SELECT skill_id, name, aliases
            FROM public.skills
            WHERE is_active = TRUE
            ORDER BY skill_id ASC
            """
        )

    async def insert_extracted_skills(
        self,
        *,
        user_id: str,
        detected: list[tuple[int, float]],
    ) -> None:
        if not detected:
            return
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                for skill_id, confidence in detected:
                    await cur.execute(
                        """
                        INSERT INTO public.user_skills (
                            user_id,
                            skill_id,
                            source,
                            status,
                            confidence
                        )
                        VALUES (%s, %s, 'resume_extracted', 'pending_review', %s)
                        ON CONFLICT (user_id, skill_id) DO NOTHING
                        """,
                        (user_id, skill_id, confidence),
                    )

    async def list_resume_extracted_skills(self, user_id: str) -> list[dict[str, Any]]:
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
            WHERE us.user_id = %s
              AND us.source = 'resume_extracted'
              AND s.is_active = TRUE
            ORDER BY LOWER(s.name) ASC
            """,
            (user_id,),
        )

    async def review_user_skill(
        self,
        *,
        user_id: str,
        skill_id: int,
        status: str,
    ) -> dict[str, Any] | None:
        async with self._conn.transaction():
            async with self._conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    UPDATE public.user_skills us
                    SET status = %s,
                        updated_at = CURRENT_TIMESTAMP
                    FROM public.skills s
                    WHERE us.user_id = %s
                      AND us.skill_id = %s
                      AND s.skill_id = us.skill_id
                      AND s.is_active = TRUE
                    RETURNING us.user_skill_id,
                              us.skill_id,
                              s.name,
                              s.category,
                              us.source,
                              us.status,
                              us.confidence,
                              us.updated_at
                    """,
                    (status, user_id, skill_id),
                )
                row = await cur.fetchone()
                return dict(row) if row else None

"""Business logic for Phase 30.2.3 resume upload, extraction, and skill review."""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from app.core.config import Settings
from app.models.resumes import (
    ResumeItem,
    ResumeListResponse,
    ResumeSkillsResponse,
    ResumeUploadResponse,
)
from app.models.users import UserSkillItem
from app.repositories.resumes import ResumesRepository
from app.services.resume_extractor import (
    ResumeExtractionError,
    ResumeValidationError,
    extract_resume_text,
    validate_resume_file,
)
from app.services.resume_storage import ResumeStorage
from app.services.skill_detector import detect_canonical_skills

logger = logging.getLogger(__name__)


class ConsentRequiredError(Exception):
    """Raised when resume upload is attempted without explicit user consent."""


class ResumeNotFoundError(Exception):
    """Raised when the requested resume or skill does not exist for the user."""


def _to_resume_item(row: dict[str, Any]) -> ResumeItem:
    return ResumeItem(
        resume_id=str(row["resume_id"]),
        original_filename=row["original_filename"],
        content_type=row["content_type"],
        file_size_bytes=int(row["file_size_bytes"]),
        processing_status=row["processing_status"],
        processing_error=row.get("processing_error"),
        is_current=bool(row.get("is_current", False)),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _to_skill_item(row: dict[str, Any]) -> UserSkillItem:
    conf = row.get("confidence")
    return UserSkillItem(
        user_skill_id=str(row["user_skill_id"]),
        skill_id=int(row["skill_id"]),
        name=row["name"],
        category=row.get("category"),
        source=row["source"],
        status=row["status"],
        confidence=float(conf) if conf is not None else None,
        updated_at=row.get("updated_at"),
    )


class ResumesService:
    """Coordinates private storage, safe extraction, and canonical skill detection."""

    def __init__(
        self,
        repo: ResumesRepository,
        storage: ResumeStorage,
        settings: Settings,
    ) -> None:
        self._repo = repo
        self._storage = storage
        self._settings = settings

    async def upload_and_process(
        self,
        *,
        user_id: str,
        filename: str | None,
        content_type: str | None,
        data: bytes,
        consent: bool,
    ) -> ResumeUploadResponse:
        if not consent:
            raise ConsentRequiredError(
                "Explicit consent is required before uploading and processing a resume."
            )

        safe_name, ext, normalized_mime = validate_resume_file(
            filename=filename,
            content_type=content_type,
            data=data,
            max_bytes=self._settings.resume_max_bytes,
        )

        sha256_hash = hashlib.sha256(data).hexdigest()
        storage_key = self._storage.generate_key(user_id=user_id, extension=ext)

        await self._repo.record_resume_consent(user_id)
        self._storage.put_object(storage_key=storage_key, data=data)

        created = await self._repo.create_resume(
            user_id=user_id,
            original_filename=safe_name,
            content_type=normalized_mime,
            file_size_bytes=len(data),
            sha256_hash=sha256_hash,
            storage_provider=self._storage.provider_name,
            storage_key=storage_key,
            processing_status="processing",
        )
        resume_id = str(created["resume_id"])

        try:
            extracted_text = extract_resume_text(
                extension=ext,
                data=data,
                max_pages=self._settings.resume_max_pages,
                max_chars=self._settings.resume_max_text_chars,
            )
            canonical_skills = await self._repo.list_canonical_skills_with_aliases()
            detected = detect_canonical_skills(
                text=extracted_text,
                canonical_skills=canonical_skills,
            )
            await self._repo.insert_extracted_skills(user_id=user_id, detected=detected)
            updated = await self._repo.update_resume_status(
                resume_id=resume_id,
                user_id=user_id,
                processing_status="completed",
                processing_error=None,
            )
        except ResumeExtractionError as exc:
            logger.info(
                "Resume extraction failed for resume_id=%s (%s)",
                resume_id,
                type(exc).__name__,
            )
            updated = await self._repo.update_resume_status(
                resume_id=resume_id,
                user_id=user_id,
                processing_status="failed",
                processing_error=str(exc),
            )
        except Exception as exc:
            logger.warning(
                "Unexpected resume processing error for resume_id=%s (%s)",
                resume_id,
                type(exc).__name__,
            )
            updated = await self._repo.update_resume_status(
                resume_id=resume_id,
                user_id=user_id,
                processing_status="failed",
                processing_error="Unable to process resume at this time.",
            )

        final_row = updated or created
        extracted_rows = await self._repo.list_resume_extracted_skills(user_id)
        return ResumeUploadResponse(
            resume=_to_resume_item(final_row),
            extracted_skills=[_to_skill_item(r) for r in extracted_rows],
        )

    async def list_resumes(self, user_id: str) -> ResumeListResponse:
        rows = await self._repo.list_resumes(user_id)
        return ResumeListResponse(resumes=[_to_resume_item(r) for r in rows])

    async def get_resume(self, *, resume_id: str, user_id: str) -> ResumeItem:
        row = await self._repo.get_resume(resume_id=resume_id, user_id=user_id)
        if row is None:
            raise ResumeNotFoundError("Resume not found.")
        return _to_resume_item(row)

    async def delete_resume(self, *, resume_id: str, user_id: str) -> None:
        storage_key = await self._repo.soft_delete_resume(
            resume_id=resume_id, user_id=user_id
        )
        if storage_key is None:
            raise ResumeNotFoundError("Resume not found.")
        self._storage.delete_object(storage_key=storage_key)

    async def get_resume_skills(
        self, *, resume_id: str, user_id: str
    ) -> ResumeSkillsResponse:
        resume = await self._repo.get_resume(resume_id=resume_id, user_id=user_id)
        if resume is None:
            raise ResumeNotFoundError("Resume not found.")
        rows = await self._repo.list_resume_extracted_skills(user_id)
        return ResumeSkillsResponse(
            resume_id=resume_id,
            skills=[_to_skill_item(r) for r in rows],
        )

    async def review_skill(
        self,
        *,
        user_id: str,
        skill_id: int,
        status: str,
    ) -> UserSkillItem:
        row = await self._repo.review_user_skill(
            user_id=user_id, skill_id=skill_id, status=status
        )
        if row is None:
            raise ResumeNotFoundError("User skill not found.")
        return _to_skill_item(row)

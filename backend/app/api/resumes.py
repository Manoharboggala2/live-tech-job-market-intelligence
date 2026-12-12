"""Authenticated resume upload, extraction status, and skill review endpoints (Phase 30.2.3)."""

from __future__ import annotations

from typing import AsyncIterator

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.api.auth import get_current_user
from app.core.config import get_settings
from app.core.database import db_manager
from app.models.auth import UserResponse
from app.models.resumes import (
    DeleteResumeResponse,
    ResumeItem,
    ResumeListResponse,
    ResumeSkillsResponse,
    ResumeUploadResponse,
    SkillReviewRequest,
)
from app.models.users import UserSkillItem
from app.repositories.resumes import ResumesRepository
from app.services.resume_extractor import ResumeValidationError
from app.services.resume_storage import LocalResumeStorage
from app.services.resumes import ConsentRequiredError, ResumeNotFoundError, ResumesService

router = APIRouter(prefix="/api/users/me", tags=["resumes"])


async def get_resumes_service() -> AsyncIterator[ResumesService]:
    settings = get_settings()
    storage = LocalResumeStorage(settings.resume_storage_dir or None)
    async with db_manager.connection() as conn:
        yield ResumesService(ResumesRepository(conn), storage, settings)


@router.post("/resumes", response_model=ResumeUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    consent: bool = Form(default=False),
    current_user: UserResponse = Depends(get_current_user),
    service: ResumesService = Depends(get_resumes_service),
) -> ResumeUploadResponse:
    settings = get_settings()
    data = await file.read(settings.resume_max_bytes + 1)
    if len(data) > settings.resume_max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Resume file exceeds the 5 MB maximum size limit.",
        )

    try:
        return await service.upload_and_process(
            user_id=current_user.user_id,
            filename=file.filename,
            content_type=file.content_type,
            data=data,
            consent=consent,
        )
    except ConsentRequiredError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ResumeValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/resumes", response_model=ResumeListResponse)
async def list_my_resumes(
    current_user: UserResponse = Depends(get_current_user),
    service: ResumesService = Depends(get_resumes_service),
) -> ResumeListResponse:
    return await service.list_resumes(current_user.user_id)


@router.get("/resumes/{resume_id}", response_model=ResumeItem)
async def get_my_resume(
    resume_id: str,
    current_user: UserResponse = Depends(get_current_user),
    service: ResumesService = Depends(get_resumes_service),
) -> ResumeItem:
    try:
        return await service.get_resume(resume_id=resume_id, user_id=current_user.user_id)
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/resumes/{resume_id}", response_model=DeleteResumeResponse)
async def delete_my_resume(
    resume_id: str,
    current_user: UserResponse = Depends(get_current_user),
    service: ResumesService = Depends(get_resumes_service),
) -> DeleteResumeResponse:
    try:
        await service.delete_resume(resume_id=resume_id, user_id=current_user.user_id)
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return DeleteResumeResponse()


@router.get("/resumes/{resume_id}/skills", response_model=ResumeSkillsResponse)
async def get_my_resume_skills(
    resume_id: str,
    current_user: UserResponse = Depends(get_current_user),
    service: ResumesService = Depends(get_resumes_service),
) -> ResumeSkillsResponse:
    try:
        return await service.get_resume_skills(
            resume_id=resume_id, user_id=current_user.user_id
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.put("/skills/{skill_id}/review", response_model=UserSkillItem)
async def review_my_skill(
    skill_id: int,
    body: SkillReviewRequest,
    current_user: UserResponse = Depends(get_current_user),
    service: ResumesService = Depends(get_resumes_service),
) -> UserSkillItem:
    try:
        return await service.review_skill(
            user_id=current_user.user_id,
            skill_id=skill_id,
            status=body.status,
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

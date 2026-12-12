"""Authenticated user profile, skills, and account deletion endpoints (Phase 30.2.2)."""

from __future__ import annotations

from typing import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.auth import _clear_refresh_cookie, get_current_user
from app.core.config import get_settings
from app.core.database import db_manager
from app.models.auth import UserResponse
from app.models.users import (
    DeleteAccountRequest,
    DeleteAccountResponse,
    UpdateUserSkillsRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
    UserSkillsResponse,
)
from app.repositories.users import UsersRepository
from app.services.users import (
    AccountDeletionConfirmationError,
    ProfileNotFoundError,
    SkillValidationError,
    UsersService,
)

router = APIRouter(prefix="/api/users", tags=["users"])


async def get_users_service() -> AsyncIterator[UsersService]:
    async with db_manager.connection() as conn:
        yield UsersService(UsersRepository(conn))


@router.get("/me/profile", response_model=UserProfileResponse)
async def get_my_profile(
    current_user: UserResponse = Depends(get_current_user),
    service: UsersService = Depends(get_users_service),
) -> UserProfileResponse:
    try:
        return await service.get_profile(current_user.user_id)
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.put("/me/profile", response_model=UserProfileResponse)
async def update_my_profile(
    body: UserProfileUpdateRequest,
    current_user: UserResponse = Depends(get_current_user),
    service: UsersService = Depends(get_users_service),
) -> UserProfileResponse:
    try:
        return await service.update_profile(user_id=current_user.user_id, payload=body)
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/me/skills", response_model=UserSkillsResponse)
async def get_my_skills(
    current_user: UserResponse = Depends(get_current_user),
    service: UsersService = Depends(get_users_service),
) -> UserSkillsResponse:
    return await service.get_skills(current_user.user_id)


@router.put("/me/skills", response_model=UserSkillsResponse)
async def update_my_skills(
    body: UpdateUserSkillsRequest,
    current_user: UserResponse = Depends(get_current_user),
    service: UsersService = Depends(get_users_service),
) -> UserSkillsResponse:
    try:
        return await service.update_skills(user_id=current_user.user_id, payload=body)
    except SkillValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete("/me", response_model=DeleteAccountResponse)
async def delete_my_account(
    body: DeleteAccountRequest,
    response: Response,
    current_user: UserResponse = Depends(get_current_user),
    service: UsersService = Depends(get_users_service),
) -> DeleteAccountResponse:
    try:
        await service.delete_account(
            user_id=current_user.user_id,
            user_email=current_user.email,
            confirm_email=body.confirm_email,
        )
    except AccountDeletionConfirmationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ProfileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    _clear_refresh_cookie(response, get_settings())
    return DeleteAccountResponse()

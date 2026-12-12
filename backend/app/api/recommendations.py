"""Authenticated personalized job recommendation endpoints (Phase 30.6)."""

from __future__ import annotations

from typing import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.auth import get_current_user
from app.core.database import db_manager
from app.models.auth import UserResponse
from app.models.recommendations import (
    RecommendationDetailResponse,
    RecommendationFeedbackRequest,
    RecommendationFeedbackResponse,
    RecommendationListResponse,
    RecommendationSort,
    RecommendationSummaryResponse,
)
from app.models.users import ExperienceLevel
from app.repositories.recommendations import RecommendationsRepository
from app.services.recommendations import (
    RecommendationJobNotFoundError,
    RecommendationsService,
)

router = APIRouter(prefix="/api/users/me/recommendations", tags=["recommendations"])


async def get_recommendations_service() -> AsyncIterator[RecommendationsService]:
    async with db_manager.connection() as conn:
        yield RecommendationsService(RecommendationsRepository(conn))


@router.get("/summary", response_model=RecommendationSummaryResponse)
async def get_recommendations_summary(
    current_user: UserResponse = Depends(get_current_user),
    service: RecommendationsService = Depends(get_recommendations_service),
) -> RecommendationSummaryResponse:
    return await service.get_summary(current_user.user_id)


@router.get("", response_model=RecommendationListResponse)
async def list_recommendations(
    country: str | None = Query(default=None, min_length=2, max_length=2),
    experience_level: ExperienceLevel | None = Query(default=None),
    min_score: float = Query(default=0.0, ge=0.0, le=100.0),
    sort: RecommendationSort = Query(default="score_desc"),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: UserResponse = Depends(get_current_user),
    service: RecommendationsService = Depends(get_recommendations_service),
) -> RecommendationListResponse:
    return await service.list_recommendations(
        user_id=current_user.user_id,
        country=country,
        experience_level=experience_level,
        min_score=min_score,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.get("/{job_id}", response_model=RecommendationDetailResponse)
async def get_recommendation_detail(
    job_id: int,
    current_user: UserResponse = Depends(get_current_user),
    service: RecommendationsService = Depends(get_recommendations_service),
) -> RecommendationDetailResponse:
    try:
        return await service.get_recommendation_detail(
            user_id=current_user.user_id, job_id=job_id
        )
    except RecommendationJobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{job_id}/feedback", response_model=RecommendationFeedbackResponse)
async def submit_recommendation_feedback(
    job_id: int,
    body: RecommendationFeedbackRequest,
    current_user: UserResponse = Depends(get_current_user),
    service: RecommendationsService = Depends(get_recommendations_service),
) -> RecommendationFeedbackResponse:
    try:
        return await service.submit_feedback(
            user_id=current_user.user_id, job_id=job_id, feedback=body.feedback
        )
    except RecommendationJobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

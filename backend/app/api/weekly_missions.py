"""Authenticated FastAPI router for Weekly Learning Missions."""

from __future__ import annotations

from datetime import date
from typing import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.api.auth import get_current_user
from app.core.config import get_settings
from app.core.database import db_manager
from app.models.auth import UserResponse
from app.models.weekly_missions import (
    AssignmentDetailResponse,
    CreateSubmissionRequest,
    ExecutionCapabilitiesResponse,
    GenerateWeeklyPlanRequest,
    LearningPreferencesResponse,
    MissionCatalogueResponse,
    MissionDetailResponse,
    MissionDifficulty,
    MissionType,
    SkillEvidenceResponse,
    SkillGapPathwaysResponse,
    SkipAssignmentRequest,
    SkipAssignmentResponse,
    SubmissionCreateResponse,
    SubmissionItem,
    SubmissionListResponse,
    SubmissionStatusResponse,
    TaxonomyResponse,
    UpdateLearningPreferencesRequest,
    WeeklyMissionsSummaryResponse,
    WeeklyPlanResponse,
)
from app.repositories.weekly_missions import WeeklyMissionsRepository
from app.services.execution_provider import SandboxProviderUnavailableError
from app.services.weekly_missions import (
    ExecutionRateLimitError,
    InvalidWeeklyMissionInputError,
    InvalidWeeklyMissionStateError,
    WeeklyMissionNotFoundError,
    WeeklyMissionsService,
)

router = APIRouter(
    prefix="/api/users/me/weekly-missions",
    tags=["weekly-missions"],
)


async def get_weekly_missions_service() -> AsyncIterator[WeeklyMissionsService]:
    settings = get_settings()
    async with db_manager.connection() as conn:
        yield WeeklyMissionsService(WeeklyMissionsRepository(conn), settings)


@router.get("/execution/capabilities", response_model=ExecutionCapabilitiesResponse)
async def get_execution_capabilities(
    _current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> ExecutionCapabilitiesResponse:
    return service.get_execution_capabilities()


@router.get("/taxonomy", response_model=TaxonomyResponse)
async def get_learning_taxonomy(
    category_slug: str | None = Query(default=None, min_length=1, max_length=64),
    _current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> TaxonomyResponse:
    return await service.get_taxonomy(category_slug=category_slug)


@router.get("/preferences", response_model=LearningPreferencesResponse)
async def get_learning_preferences(
    current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> LearningPreferencesResponse:
    return await service.get_preferences(current_user.user_id)


@router.put("/preferences", response_model=LearningPreferencesResponse)
async def update_learning_preferences(
    body: UpdateLearningPreferencesRequest,
    current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> LearningPreferencesResponse:
    try:
        return await service.update_preferences(current_user.user_id, body)
    except InvalidWeeklyMissionInputError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/catalogue", response_model=MissionCatalogueResponse)
async def list_mission_catalogue(
    category_slug: str | None = Query(default=None, min_length=1, max_length=64),
    technology_slug: str | None = Query(default=None, min_length=1, max_length=64),
    difficulty: MissionDifficulty | None = Query(default=None),
    mission_type: MissionType | None = Query(default=None),
    search: str | None = Query(default=None, min_length=1, max_length=100),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=20, ge=1, le=50),
    _current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> MissionCatalogueResponse:
    return await service.list_catalogue(
        category_slug=category_slug,
        technology_slug=technology_slug,
        difficulty=difficulty,
        mission_type=mission_type,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/catalogue/{mission_slug}", response_model=MissionDetailResponse)
async def get_mission_catalogue_detail(
    mission_slug: str,
    _current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> MissionDetailResponse:
    try:
        return await service.get_catalogue_detail(mission_slug)
    except WeeklyMissionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/plan", response_model=WeeklyPlanResponse)
async def get_weekly_plan(
    week_start: date | None = Query(default=None),
    current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> WeeklyPlanResponse:
    return await service.get_weekly_plan(current_user.user_id, target_date=week_start, auto_create=True)


@router.post("/plan/generate", response_model=WeeklyPlanResponse)
async def generate_weekly_plan(
    body: GenerateWeeklyPlanRequest | None = None,
    current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> WeeklyPlanResponse:
    target = body.week_start if body is not None else None
    return await service.generate_weekly_plan(current_user.user_id, target_date=target)


@router.get("/assignments/{assignment_id}", response_model=AssignmentDetailResponse)
async def get_assignment_detail(
    assignment_id: UUID,
    current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> AssignmentDetailResponse:
    try:
        return await service.get_assignment_detail(current_user.user_id, assignment_id)
    except WeeklyMissionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/assignments/{assignment_id}/skip", response_model=SkipAssignmentResponse)
async def skip_assignment(
    assignment_id: UUID,
    _body: SkipAssignmentRequest | None = None,
    current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> SkipAssignmentResponse:
    try:
        return await service.skip_assignment(current_user.user_id, assignment_id)
    except WeeklyMissionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidWeeklyMissionStateError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post(
    "/assignments/{assignment_id}/submissions",
    response_model=SubmissionCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_mission_submission(
    assignment_id: UUID,
    body: CreateSubmissionRequest,
    response: Response,
    current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> SubmissionCreateResponse:
    try:
        result = await service.create_submission(current_user.user_id, assignment_id, body)
    except WeeklyMissionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidWeeklyMissionStateError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except InvalidWeeklyMissionInputError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except ExecutionRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except SandboxProviderUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    if result.submission.evaluation_status == "pending":
        response.status_code = status.HTTP_202_ACCEPTED
    return result


@router.get("/assignments/{assignment_id}/submissions", response_model=SubmissionListResponse)
async def list_assignment_submissions(
    assignment_id: UUID,
    current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> SubmissionListResponse:
    try:
        return await service.list_assignment_submissions(current_user.user_id, assignment_id)
    except WeeklyMissionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/submissions/{submission_id}", response_model=SubmissionItem)
async def get_mission_submission(
    submission_id: UUID,
    current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> SubmissionItem:
    try:
        return await service.get_submission(current_user.user_id, submission_id)
    except WeeklyMissionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/submissions/{submission_id}/status", response_model=SubmissionStatusResponse)
async def poll_mission_submission_status(
    submission_id: UUID,
    current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> SubmissionStatusResponse:
    try:
        return await service.poll_submission_status(current_user.user_id, submission_id)
    except WeeklyMissionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SandboxProviderUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.get("/summary", response_model=WeeklyMissionsSummaryResponse)
async def get_weekly_missions_summary(
    week_start: date | None = Query(default=None),
    current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> WeeklyMissionsSummaryResponse:
    return await service.get_summary(current_user.user_id, target_date=week_start)


@router.get("/skill-evidence", response_model=SkillEvidenceResponse)
async def get_weekly_missions_skill_evidence(
    skill_id: int | None = Query(default=None, ge=1),
    current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> SkillEvidenceResponse:
    return await service.get_skill_evidence(current_user.user_id, skill_id=skill_id)


@router.get("/pathways", response_model=SkillGapPathwaysResponse)
async def get_skill_gap_pathways(
    limit: int = Query(default=8, ge=1, le=20),
    current_user: UserResponse = Depends(get_current_user),
    service: WeeklyMissionsService = Depends(get_weekly_missions_service),
) -> SkillGapPathwaysResponse:
    return await service.get_skill_gap_pathways(current_user.user_id, limit=limit)

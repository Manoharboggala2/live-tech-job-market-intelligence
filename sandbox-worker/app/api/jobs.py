"""Authenticated FastAPI routes for the external sandbox worker."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.models.jobs import CreateJobRequest, CreateJobResponse, JobStatusResponse
from app.security.auth import require_worker_auth
from app.security.sql_guard import UnsafeSqlError
from app.services.job_queue import QueueSaturatedError, SandboxJobManager

router = APIRouter(prefix="/v1", tags=["sandbox-jobs"])


def get_job_manager(request: Request) -> SandboxJobManager:
    return request.app.state.job_manager


@router.post(
    "/jobs",
    response_model=CreateJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_worker_auth)],
)
async def submit_sandbox_job(
    body: CreateJobRequest,
    manager: SandboxJobManager = Depends(get_job_manager),
) -> CreateJobResponse:
    try:
        record = await manager.enqueue(body)
    except (ValueError, UnsafeSqlError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except QueueSaturatedError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    return CreateJobResponse(job_id=record.job_id, status=record.status)


@router.get(
    "/jobs/{job_id}",
    response_model=JobStatusResponse,
    dependencies=[Depends(require_worker_auth)],
)
async def get_sandbox_job(
    job_id: str,
    manager: SandboxJobManager = Depends(get_job_manager),
) -> JobStatusResponse:
    result = manager.get_job(job_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sandbox job not found.")
    return result

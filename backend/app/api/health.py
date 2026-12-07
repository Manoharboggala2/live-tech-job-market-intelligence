"""Health check endpoints for service and database connectivity."""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.core.database import db_manager

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """Liveness check for the FastAPI service."""
    return {"status": "ok"}


@router.get("/healthz/db")
async def healthz_db() -> JSONResponse:
    """Readiness check verifying Neon PostgreSQL connectivity without exposing secrets."""
    try:
        result = await db_manager.check_connectivity()
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "database": "connection_failed"},
        )

    code = (
        status.HTTP_200_OK
        if result["status"] == "ok"
        else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    return JSONResponse(status_code=code, content=result)

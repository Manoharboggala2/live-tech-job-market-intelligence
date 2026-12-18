"""FastAPI application entry point."""

import asyncio
import logging
import sys
import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

from app.core.event_loop import configure_windows_event_loop_policy

# psycopg async requires SelectorEventLoop on Windows instead of ProactorEventLoop
configure_windows_event_loop_policy()

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.analytics import router as analytics_router
from app.api.auth import router as auth_router
from app.api.career_intelligence import router as career_intelligence_router
from app.api.health import router as health_router
from app.api.job_alerts import router as job_alerts_router
from app.api.jobs import router as jobs_router
from app.api.recommendations import router as recommendations_router
from app.api.resumes import router as resumes_router
from app.api.saved_jobs import router as saved_jobs_router
from app.api.skill_match import router as skill_match_router
from app.api.users import router as users_router
from app.api.weekly_missions import router as weekly_missions_router
from app.core.cache import analytics_cache
from app.core.config import get_settings
from app.core.database import DatabaseUnavailableError, db_manager
from app.core.logging import configure_logging, reset_request_id, set_request_id

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage database pool and cache lifecycle across FastAPI startup and shutdown."""
    settings = get_settings()
    analytics_cache.configure(
        max_entries=settings.analytics_cache_max_entries,
        ttl_seconds=settings.analytics_cache_ttl_seconds,
    )
    logger.info(
        "Starting FastAPI application (env=%s, db=%s, cache_ttl=%ds)",
        settings.app_env,
        settings.redacted_database_url,
        settings.analytics_cache_ttl_seconds,
    )
    try:
        await asyncio.wait_for(db_manager.open(), timeout=5.0)
    except Exception as exc:
        logger.warning(
            "Database pool startup did not complete before port bind (%s); continuing in degraded mode.",
            type(exc).__name__,
        )
    try:
        yield
    finally:
        analytics_cache.clear()
        await db_manager.close()
        logger.info("FastAPI application shutdown complete.")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_observability_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        token = set_request_id(request_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
            logger.exception(
                "Unhandled request error",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
                    "duration_ms": duration_ms,
                    "error_type": type(exc).__name__,
                },
            )
            raise
        finally:
            reset_request_id(token)

        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        response.headers["X-Request-ID"] = request_id
        log_fn = (
            logger.debug
            if request.url.path == "/healthz" and response.status_code < 400
            else logger.info
        )
        log_fn(
            "Request completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response

    @app.exception_handler(DatabaseUnavailableError)
    async def handle_database_unavailable(
        request: Request, exc: DatabaseUnavailableError
    ) -> JSONResponse:
        path = request.url.path
        if path.startswith("/api/analytics"):
            detail = "Analytics service temporarily unavailable."
        elif path.startswith("/api/jobs"):
            detail = "Job Explorer service temporarily unavailable."
        else:
            detail = "Database service temporarily unavailable."
        logger.warning(
            "Database unavailable for request",
            extra={
                "method": request.method,
                "path": path,
                "error_type": type(exc).__name__,
            },
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": detail},
        )

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(users_router)
    app.include_router(weekly_missions_router)
    app.include_router(resumes_router)
    app.include_router(saved_jobs_router)
    app.include_router(skill_match_router)
    app.include_router(job_alerts_router)
    app.include_router(recommendations_router)
    app.include_router(career_intelligence_router)
    app.include_router(analytics_router)
    app.include_router(jobs_router)
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        loop="app.core.event_loop:create_event_loop" if sys.platform == "win32" else "auto",
    )

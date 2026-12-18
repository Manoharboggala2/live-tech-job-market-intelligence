"""Entrypoint for the isolated external sandbox execution worker."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.api.jobs import router as jobs_router
from app.config import WorkerSettings, get_worker_settings
from app.executors.gvisor_runner import HardenedContainerRunner
from app.models.jobs import HealthResponse
from app.services.job_queue import SandboxJobManager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("sandbox_worker")


def create_worker_app(
    settings: WorkerSettings | None = None,
    runner: HardenedContainerRunner | None = None,
) -> FastAPI:
    cfg = settings or get_worker_settings()
    container_runner = runner or HardenedContainerRunner(
        required_runtime=cfg.sandbox_runtime,
        enable_pids_limit=cfg.sandbox_enable_pids_limit,
    )
    manager = SandboxJobManager(cfg, runner=container_runner)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.job_manager = manager
        app.state.runner = container_runner
        await manager.start()
        logger.info("Sandbox worker started (runtime=%s, max_concurrent=%d)", cfg.sandbox_runtime, cfg.max_concurrent_jobs)
        try:
            yield
        finally:
            await manager.stop()
            logger.info("Sandbox worker stopped.")

    app = FastAPI(
        title="Isolated Sandbox Execution Worker",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.job_manager = manager
    app.state.runner = container_runner

    @app.middleware("http")
    async def limit_request_size(request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > cfg.max_request_bytes:
                    return JSONResponse(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        content={"detail": "Request body exceeds maximum allowed size."},
                    )
            except ValueError:
                pass
        body = await request.body()
        if len(body) > cfg.max_request_bytes:
            return JSONResponse(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                content={"detail": "Request body exceeds maximum allowed size."},
            )
        return await call_next(request)

    app.include_router(jobs_router)

    @app.get("/healthz", response_model=HealthResponse)
    async def healthz(request: Request) -> HealthResponse:
        r: HardenedContainerRunner = request.app.state.runner
        m: SandboxJobManager = request.app.state.job_manager
        available = await r.is_runtime_available()
        return HealthResponse(
            status="ok" if available else "degraded",
            runtime=cfg.sandbox_runtime,
            runtime_available=available,
            queue_depth=m.queue_depth,
            max_concurrent=cfg.max_concurrent_jobs,
        )

    return app


app = create_worker_app()

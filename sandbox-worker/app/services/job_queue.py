"""Bounded async job queue with concurrency cap, idempotency, and safe cleanup."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
import json
import logging
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.config import WorkerSettings
from app.executors.gvisor_runner import HardenedContainerRunner, RuntimeUnavailableError
from app.executors.harness import parse_harness_output, prepare_code_workspace
from app.executors.sql_runner import UnsupportedDatasetError, execute_disposable_sql
from app.models.jobs import (
    CaseOutcome,
    CreateJobRequest,
    ExecutionLimits,
    ExecutionStatus,
    JobStatusResponse,
)
from app.security.sanitizer import sanitize_output
from app.security.sql_guard import UnsafeSqlError, validate_sql_query
from app.services.state_store import SqliteJobStateStore

logger = logging.getLogger(__name__)


class QueueSaturatedError(RuntimeError):
    """Raised when the bounded job queue is full."""


@dataclass
class JobRecord:
    job_id: str
    submission_ref: str
    status: ExecutionStatus = "queued"
    compile_error: str | None = None
    runtime_error: str | None = None
    stdout_truncated: bool = False
    case_outcomes: list[CaseOutcome] = field(default_factory=list)
    sql_columns: list[str] = field(default_factory=list)
    sql_rows: list[dict[str, Any]] = field(default_factory=list)
    execution_ms: int | None = None
    error_detail: str | None = None


class SandboxJobManager:
    """Manages bounded queueing, worker concurrency, and ephemeral job execution."""

    def __init__(
        self,
        settings: WorkerSettings,
        runner: HardenedContainerRunner | None = None,
        state_store: SqliteJobStateStore | None = None,
    ) -> None:
        self._settings = settings
        self._runner = runner or HardenedContainerRunner(
            required_runtime=settings.sandbox_runtime,
            enable_pids_limit=settings.sandbox_enable_pids_limit,
        )
        self._state_store = state_store or (
            SqliteJobStateStore(settings.sandbox_state_db_path)
            if settings.sandbox_state_db_path
            else None
        )
        self._queue: asyncio.Queue[tuple[str, CreateJobRequest]] = asyncio.Queue(
            maxsize=settings.max_queue_capacity
        )
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_jobs)
        self._jobs: OrderedDict[str, JobRecord] = OrderedDict()
        self._idempotency: dict[tuple[str, str], str] = {}
        self._workers: list[asyncio.Task[None]] = []

    @property
    def queue_depth(self) -> int:
        return self._queue.qsize()

    async def start(self) -> None:
        if self._workers:
            return
        if self._state_store is not None:
            recovered = self._state_store.recover_on_startup()
            for rec_job_id, rec_req in recovered:
                record = JobRecord(
                    job_id=rec_job_id,
                    submission_ref=rec_req.submission_ref,
                    status="queued",
                )
                try:
                    self._queue.put_nowait((rec_job_id, rec_req))
                    self._jobs[rec_job_id] = record
                    if rec_req.idempotency_key:
                        self._idempotency[(rec_req.submission_ref, rec_req.idempotency_key)] = rec_job_id
                except asyncio.QueueFull:
                    self._state_store.save_outcome(
                        job_id=rec_job_id,
                        status="infrastructure_error",
                        error_detail="Worker queue full during restart recovery. Safe to retry.",
                    )
        for _ in range(self._settings.max_concurrent_jobs):
            self._workers.append(asyncio.create_task(self._worker_loop()))

    async def stop(self) -> None:
        for task in self._workers:
            task.cancel()
        if self._workers:
            await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers.clear()

    async def enqueue(self, req: CreateJobRequest) -> JobRecord:
        if req.idempotency_key:
            idem_key = (req.submission_ref, req.idempotency_key)
            existing_id = self._idempotency.get(idem_key)
            if existing_id and existing_id in self._jobs:
                return self._jobs[existing_id]
            if self._state_store is not None:
                persisted_id = self._state_store.get_job_id_by_idempotency(
                    req.submission_ref, req.idempotency_key
                )
                if persisted_id is not None:
                    persisted = self.get_job(persisted_id)
                    if persisted is not None:
                        return JobRecord(
                            job_id=persisted.job_id,
                            submission_ref=req.submission_ref,
                            status=persisted.status,
                        )

        # Validate job inputs before queueing
        if req.kind == "code":
            if not req.language or not req.source_code or not req.source_code.strip():
                raise ValueError("Code job requires non-empty 'language' and 'source_code'.")
            if len(req.source_code.encode("utf-8")) > self._settings.max_source_bytes:
                raise ValueError("Source code exceeds maximum allowed size.")
        else:
            if not req.dialect or not req.dataset or not req.query:
                raise ValueError("SQL job requires 'dialect', 'dataset', and 'query'.")
            validate_sql_query(req.query, max_bytes=self._settings.max_sql_bytes)

        # Clamp caller-supplied limits to worker ceilings and force network_enabled=False
        clamped_limits = ExecutionLimits(
            cpu_seconds=min(req.limits.cpu_seconds, self._settings.default_cpu_seconds),
            memory_mb=min(req.limits.memory_mb, self._settings.default_memory_mb),
            timeout_seconds=min(req.limits.timeout_seconds, self._settings.default_timeout_seconds),
            max_processes=min(req.limits.max_processes, self._settings.default_max_processes),
            max_output_bytes=min(req.limits.max_output_bytes, self._settings.default_max_output_bytes),
            network_enabled=False,
        )
        req = req.model_copy(update={"limits": clamped_limits})

        job_id = str(uuid.uuid4())
        record = JobRecord(job_id=job_id, submission_ref=req.submission_ref, status="queued")
        try:
            self._queue.put_nowait((job_id, req))
        except asyncio.QueueFull as exc:
            raise QueueSaturatedError("Sandbox worker queue is at capacity. Retry shortly.") from exc

        if self._state_store is not None:
            self._state_store.insert_queued(job_id, req)

        self._jobs[job_id] = record
        while len(self._jobs) > self._settings.max_retained_jobs:
            evicted_id, _ = self._jobs.popitem(last=False)
            stale_keys = [k for k, v in self._idempotency.items() if v == evicted_id]
            for k in stale_keys:
                self._idempotency.pop(k, None)
        if req.idempotency_key:
            self._idempotency[(req.submission_ref, req.idempotency_key)] = job_id
        return record

    def get_job(self, job_id: str) -> JobStatusResponse | None:
        rec = self._jobs.get(job_id)
        if rec is None:
            if self._state_store is not None:
                row = self._state_store.get_job(job_id)
                if row is not None:
                    return JobStatusResponse(
                        job_id=str(row["job_id"]),
                        status=row["status"],
                        compile_error=row["compile_error"],
                        runtime_error=row["runtime_error"],
                        stdout_truncated=bool(row["stdout_truncated"]),
                        case_outcomes=[CaseOutcome(**c) for c in json.loads(row["case_outcomes_json"] or "[]")],
                        sql_columns=list(json.loads(row["sql_columns_json"] or "[]")),
                        sql_rows=list(json.loads(row["sql_rows_json"] or "[]")),
                        execution_ms=row["execution_ms"],
                        error_detail=row["error_detail"],
                    )
            return None
        return JobStatusResponse(
            job_id=rec.job_id,
            status=rec.status,
            compile_error=rec.compile_error,
            runtime_error=rec.runtime_error,
            stdout_truncated=rec.stdout_truncated,
            case_outcomes=rec.case_outcomes,
            sql_columns=rec.sql_columns,
            sql_rows=rec.sql_rows,
            execution_ms=rec.execution_ms,
            error_detail=rec.error_detail,
        )

    async def _worker_loop(self) -> None:
        while True:
            job_id, req = await self._queue.get()
            try:
                async with self._semaphore:
                    await self._execute_job(job_id, req)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # pragma: no cover - defensive fallback
                logger.exception("Unexpected worker error", extra={"job_id": job_id, "error_type": type(exc).__name__})
                if job_id in self._jobs:
                    self._jobs[job_id].status = "infrastructure_error"
                    self._jobs[job_id].error_detail = "Internal sandbox execution failure."
            finally:
                self._queue.task_done()

    async def _execute_job(self, job_id: str, req: CreateJobRequest) -> None:
        rec = self._jobs[job_id]
        rec.status = "running"
        if self._state_store is not None:
            self._state_store.mark_running(job_id)
        workspace = Path(tempfile.mkdtemp(prefix=f"sandbox-{job_id[:8]}-"))
        max_out = min(req.limits.max_output_bytes, self._settings.default_max_output_bytes)

        try:
            if req.kind == "code":
                assert req.language is not None and req.source_code is not None
                image = {
                    "python": self._settings.python_image,
                    "javascript": self._settings.javascript_image,
                    "java": self._settings.java_image,
                }[req.language]
                cmd = prepare_code_workspace(
                    language=req.language,
                    source_code=req.source_code,
                    test_cases=req.test_cases,
                    workspace_dir=workspace,
                )
                workspace.chmod(0o755)
                for item in workspace.iterdir():
                    if item.is_file():
                        item.chmod(0o644)
                res = await self._runner.run_ephemeral(
                    image=image,
                    workspace_dir=workspace,
                    command=cmd,
                    limits=req.limits,
                )
                rec.execution_ms = res.duration_ms
                if res.timed_out:
                    rec.status = "timed_out"
                    rec.error_detail = f"Execution exceeded {req.limits.timeout_seconds}s time limit."
                    return

                compile_err, runtime_err, cases = parse_harness_output(res.stdout, res.stderr)
                c_err, c_trunc = sanitize_output(compile_err, max_bytes=max_out)
                r_err, r_trunc = sanitize_output(runtime_err, max_bytes=max_out)
                rec.compile_error = c_err
                rec.runtime_error = r_err
                rec.stdout_truncated = c_trunc or r_trunc
                rec.case_outcomes = cases

                if c_err or r_err:
                    rec.status = "failed"
                elif cases and all(c.passed for c in cases):
                    rec.status = "passed"
                elif res.exit_code == 0 and not cases:
                    rec.status = "passed"
                else:
                    rec.status = "failed"
            else:
                assert req.dialect is not None and req.dataset is not None and req.query is not None
                image = (
                    self._settings.postgres_image
                    if req.dialect == "postgresql"
                    else self._settings.mysql_image
                )
                cols, rows, err, timed_out, duration_ms = await execute_disposable_sql(
                    runner=self._runner,
                    image=image,
                    dialect=req.dialect,
                    dataset=req.dataset,
                    query=req.query,
                    workspace_dir=workspace,
                    limits=req.limits,
                    max_rows=self._settings.max_sql_rows,
                    startup_timeout_seconds=self._settings.sql_startup_timeout_seconds,
                    max_job_timeout_seconds=self._settings.sql_max_job_timeout_seconds,
                )
                rec.execution_ms = duration_ms
                if timed_out:
                    rec.status = "timed_out"
                    rec.error_detail = err
                elif err:
                    s_err, s_trunc = sanitize_output(err, max_bytes=max_out)
                    rec.status = "failed"
                    rec.runtime_error = s_err
                    rec.stdout_truncated = s_trunc
                else:
                    rec.status = "passed"
                    rec.sql_columns = cols
                    rec.sql_rows = rows

        except (UnsafeSqlError, UnsupportedDatasetError) as exc:
            rec.status = "rejected"
            rec.error_detail = str(exc)
        except RuntimeUnavailableError as exc:
            rec.status = "infrastructure_error"
            rec.error_detail = str(exc)
        finally:
            self._runner.cleanup_workspace(workspace)
            if self._state_store is not None:
                self._state_store.save_outcome(
                    job_id=rec.job_id,
                    status=rec.status,
                    compile_error=rec.compile_error,
                    runtime_error=rec.runtime_error,
                    stdout_truncated=rec.stdout_truncated,
                    case_outcomes=rec.case_outcomes,
                    sql_columns=rec.sql_columns,
                    sql_rows=rec.sql_rows,
                    execution_ms=rec.execution_ms,
                    error_detail=rec.error_detail,
                )

"""Pydantic v2 contracts matching backend RemoteSandboxHttpProvider."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ExecutionLanguage = Literal["python", "javascript", "java"]
SqlDialect = Literal["postgresql", "mysql"]
ExecutionStatus = Literal[
    "queued",
    "running",
    "passed",
    "failed",
    "timed_out",
    "rejected",
    "infrastructure_error",
]


class ExecutionLimits(BaseModel):
    cpu_seconds: float = Field(default=2.0, ge=0.5, le=10.0)
    memory_mb: int = Field(default=128, ge=32, le=512)
    timeout_seconds: float = Field(default=5.0, ge=1.0, le=30.0)
    max_processes: int = Field(default=16, ge=4, le=64)
    max_output_bytes: int = Field(default=16_384, ge=1024, le=65_536)
    network_enabled: bool = False


class CreateJobRequest(BaseModel):
    kind: Literal["code", "sql"]
    submission_ref: str = Field(min_length=1, max_length=160)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)
    # Code fields
    language: ExecutionLanguage | None = None
    source_code: str | None = None
    test_cases: list[dict[str, Any]] = Field(default_factory=list, max_length=50)
    # SQL fields
    dialect: SqlDialect | None = None
    dataset: str | None = Field(default=None, min_length=1, max_length=64)
    query: str | None = None
    limits: ExecutionLimits = Field(default_factory=ExecutionLimits)


class CreateJobResponse(BaseModel):
    job_id: str
    status: ExecutionStatus


class CaseOutcome(BaseModel):
    case_index: int
    passed: bool
    category: str
    error_message: str | None = None


class JobStatusResponse(BaseModel):
    job_id: str
    status: ExecutionStatus
    compile_error: str | None = None
    runtime_error: str | None = None
    stdout_truncated: bool = False
    case_outcomes: list[CaseOutcome] = Field(default_factory=list)
    sql_columns: list[str] = Field(default_factory=list)
    sql_rows: list[dict[str, Any]] = Field(default_factory=list)
    execution_ms: int | None = None
    error_detail: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    runtime: str
    runtime_available: bool
    queue_depth: int
    max_concurrent: int

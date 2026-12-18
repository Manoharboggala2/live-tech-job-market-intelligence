"""Provider-independent sandbox execution abstraction and adapters."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import httpx

from app.core.config import Settings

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


class SandboxProviderUnavailableError(RuntimeError):
    """Raised when no isolated execution provider is configured or reachable."""


@dataclass(frozen=True, slots=True)
class ResourceLimits:
    cpu_seconds: float = 2.0
    memory_mb: int = 128
    timeout_seconds: float = 5.0
    max_processes: int = 16
    max_output_bytes: int = 16_384
    network_enabled: bool = False  # Strictly disabled inside sandbox


@dataclass(frozen=True, slots=True)
class CodeExecutionRequest:
    submission_ref: str
    language: ExecutionLanguage
    source_code: str
    test_cases: list[dict[str, Any]]
    limits: ResourceLimits = field(default_factory=ResourceLimits)
    idempotency_key: str | None = None


@dataclass(frozen=True, slots=True)
class SqlExecutionRequest:
    submission_ref: str
    dialect: SqlDialect
    dataset: str
    query: str
    limits: ResourceLimits = field(default_factory=ResourceLimits)
    idempotency_key: str | None = None


@dataclass(frozen=True, slots=True)
class ExecutionJobHandle:
    job_id: str
    provider: str
    status: ExecutionStatus


@dataclass(frozen=True, slots=True)
class ExecutionCaseOutcome:
    case_index: int
    passed: bool
    category: str
    error_message: str | None = None


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    job_id: str
    provider: str
    status: ExecutionStatus
    compile_error: str | None = None
    runtime_error: str | None = None
    stdout_truncated: bool = False
    case_outcomes: list[ExecutionCaseOutcome] = field(default_factory=list)
    sql_columns: list[str] = field(default_factory=list)
    sql_rows: list[dict[str, Any]] = field(default_factory=list)
    execution_ms: int | None = None
    error_detail: str | None = None


class ExecutionProvider(Protocol):
    provider_name: str
    is_configured: bool

    async def submit_code(self, req: CodeExecutionRequest) -> ExecutionJobHandle: ...

    async def submit_sql(self, req: SqlExecutionRequest) -> ExecutionJobHandle: ...

    async def poll_job(self, job_id: str) -> ExecutionResult: ...


class UnconfiguredExecutionProvider:
    """Safe default provider when no isolated sandbox worker is configured."""

    provider_name = "none"
    is_configured = False

    async def submit_code(self, req: CodeExecutionRequest) -> ExecutionJobHandle:
        raise SandboxProviderUnavailableError(
            "Isolated code execution provider is not configured in this environment."
        )

    async def submit_sql(self, req: SqlExecutionRequest) -> ExecutionJobHandle:
        raise SandboxProviderUnavailableError(
            "Isolated SQL execution provider is not configured in this environment."
        )

    async def poll_job(self, job_id: str) -> ExecutionResult:
        raise SandboxProviderUnavailableError(
            "Isolated execution provider is not configured in this environment."
        )


class RemoteSandboxHttpProvider:
    """HTTP adapter for an external isolated sandbox runner (never runs code in FastAPI)."""

    provider_name = "remote_http"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        hmac_secret: str = "",
        timeout_seconds: float = 5.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._hmac_secret = hmac_secret
        self._timeout = timeout_seconds

    def _build_headers(self, body: bytes = b"") -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self._api_key}"}
        if self._hmac_secret:
            ts = str(int(time.time()))
            msg = f"{ts}.".encode("utf-8") + body
            sig = hmac.new(self._hmac_secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
            headers["X-Sandbox-Timestamp"] = ts
            headers["X-Sandbox-Signature"] = sig
        return headers

    @property
    def is_configured(self) -> bool:
        return bool(self._base_url and self._api_key)

    async def submit_code(self, req: CodeExecutionRequest) -> ExecutionJobHandle:
        if not self.is_configured:
            raise SandboxProviderUnavailableError("Remote sandbox URL/key is not configured.")
        payload = {
            "kind": "code",
            "submission_ref": req.submission_ref,
            "language": req.language,
            "source_code": req.source_code,
            "test_cases": req.test_cases,
            "limits": {
                "cpu_seconds": req.limits.cpu_seconds,
                "memory_mb": req.limits.memory_mb,
                "timeout_seconds": req.limits.timeout_seconds,
                "max_processes": req.limits.max_processes,
                "max_output_bytes": req.limits.max_output_bytes,
                "network_enabled": False,
            },
        }
        if req.idempotency_key:
            payload["idempotency_key"] = req.idempotency_key
        return await self._post_job(payload)

    async def submit_sql(self, req: SqlExecutionRequest) -> ExecutionJobHandle:
        if not self.is_configured:
            raise SandboxProviderUnavailableError("Remote sandbox URL/key is not configured.")
        payload = {
            "kind": "sql",
            "submission_ref": req.submission_ref,
            "dialect": req.dialect,
            "dataset": req.dataset,
            "query": req.query,
            "limits": {
                "timeout_seconds": req.limits.timeout_seconds,
                "max_output_bytes": req.limits.max_output_bytes,
                "network_enabled": False,
            },
        }
        if req.idempotency_key:
            payload["idempotency_key"] = req.idempotency_key
        return await self._post_job(payload)

    async def _post_job(self, payload: dict[str, Any]) -> ExecutionJobHandle:
        body_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        headers = self._build_headers(body_bytes)
        headers["Content-Type"] = "application/json"
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(
                    f"{self._base_url}/v1/jobs",
                    content=body_bytes,
                    headers=headers,
                )
        except httpx.HTTPError as exc:
            raise SandboxProviderUnavailableError(
                "Unable to reach external sandbox execution provider."
            ) from exc

        if resp.status_code in {401, 403}:
            raise SandboxProviderUnavailableError(
                f"External sandbox authentication failed ({resp.status_code})."
            )
        if resp.status_code == 429:
            raise SandboxProviderUnavailableError(
                "External sandbox queue is temporarily saturated (429). Retry shortly."
            )
        if resp.status_code >= 500:
            raise SandboxProviderUnavailableError(
                f"External sandbox provider returned status {resp.status_code}."
            )
        if resp.status_code >= 400:
            raise ValueError(f"Sandbox rejected job specification ({resp.status_code}).")

        data = resp.json()
        return ExecutionJobHandle(
            job_id=str(data["job_id"]),
            provider=self.provider_name,
            status=str(data.get("status", "queued")),  # type: ignore[arg-type]
        )

    async def poll_job(self, job_id: str) -> ExecutionResult:
        if not self.is_configured:
            raise SandboxProviderUnavailableError("Remote sandbox URL/key is not configured.")
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.get(
                    f"{self._base_url}/v1/jobs/{job_id}",
                    headers=self._build_headers(b""),
                )
        except httpx.HTTPError:
            return ExecutionResult(
                job_id=job_id,
                provider=self.provider_name,
                status="infrastructure_error",
                error_detail="Sandbox provider unreachable during status poll.",
            )

        if resp.status_code == 404:
            return ExecutionResult(
                job_id=job_id,
                provider=self.provider_name,
                status="infrastructure_error",
                error_detail="Sandbox job state not found or expired on worker. Safe to retry.",
            )
        if resp.status_code >= 400:
            return ExecutionResult(
                job_id=job_id,
                provider=self.provider_name,
                status="infrastructure_error",
                error_detail=f"Sandbox provider error ({resp.status_code}).",
            )
        data = resp.json()
        return ExecutionResult(
            job_id=job_id,
            provider=self.provider_name,
            status=data.get("status", "infrastructure_error"),
            compile_error=data.get("compile_error"),
            runtime_error=data.get("runtime_error"),
            stdout_truncated=bool(data.get("stdout_truncated", False)),
            case_outcomes=[
                ExecutionCaseOutcome(
                    case_index=int(c["case_index"]),
                    passed=bool(c["passed"]),
                    category=str(c.get("category", "unknown")),
                    error_message=c.get("error_message"),
                )
                for c in data.get("case_outcomes", [])
            ],
            sql_columns=list(data.get("sql_columns", [])),
            sql_rows=list(data.get("sql_rows", [])),
            execution_ms=data.get("execution_ms"),
            error_detail=data.get("error_detail"),
        )


class MockExecutionProvider:
    """Deterministic in-memory provider for automated offline tests ONLY."""

    provider_name = "mock"
    is_configured = True

    def __init__(self) -> None:
        self._jobs: dict[str, list[ExecutionResult]] = {}

    def set_job_sequence(self, job_id: str, results: list[ExecutionResult]) -> None:
        self._jobs[job_id] = list(results)

    async def submit_code(self, req: CodeExecutionRequest) -> ExecutionJobHandle:
        job_id = f"mock-code-{uuid.uuid4().hex[:10]}"
        lower = req.source_code.lower()
        if "compile_error" in lower:
            terminal = ExecutionResult(
                job_id=job_id,
                provider=self.provider_name,
                status="failed",
                compile_error="SyntaxError: unexpected token on line 1",
            )
        elif "runtime_error" in lower:
            terminal = ExecutionResult(
                job_id=job_id,
                provider=self.provider_name,
                status="failed",
                runtime_error="ZeroDivisionError: division by zero",
            )
        elif "timeout" in lower:
            terminal = ExecutionResult(
                job_id=job_id,
                provider=self.provider_name,
                status="timed_out",
                error_detail="Execution exceeded 5.0s time limit.",
            )
        elif "infra_error" in lower:
            terminal = ExecutionResult(
                job_id=job_id,
                provider=self.provider_name,
                status="infrastructure_error",
                error_detail="Sandbox container failed to start.",
            )
        elif "wrong_answer" in lower:
            n = max(1, len(req.test_cases))
            terminal = ExecutionResult(
                job_id=job_id,
                provider=self.provider_name,
                status="failed",
                case_outcomes=[
                    ExecutionCaseOutcome(
                        case_index=i + 1,
                        passed=(i == 0 and n > 1),
                        category="passed" if (i == 0 and n > 1) else "wrong_answer",
                    )
                    for i in range(n)
                ],
            )
        else:
            n = max(1, len(req.test_cases))
            terminal = ExecutionResult(
                job_id=job_id,
                provider=self.provider_name,
                status="passed",
                case_outcomes=[
                    ExecutionCaseOutcome(case_index=i + 1, passed=True, category="passed")
                    for i in range(n)
                ],
                execution_ms=42,
            )

        self._jobs[job_id] = [
            ExecutionResult(job_id=job_id, provider=self.provider_name, status="running"),
            terminal,
        ]
        return ExecutionJobHandle(job_id=job_id, provider=self.provider_name, status="queued")

    async def submit_sql(self, req: SqlExecutionRequest) -> ExecutionJobHandle:
        job_id = f"mock-sql-{uuid.uuid4().hex[:10]}"
        lower = req.query.lower()
        if "timeout" in lower:
            terminal = ExecutionResult(
                job_id=job_id,
                provider=self.provider_name,
                status="timed_out",
                error_detail="Query exceeded 5.0s statement timeout.",
            )
        elif "syntax_error" in lower:
            terminal = ExecutionResult(
                job_id=job_id,
                provider=self.provider_name,
                status="failed",
                runtime_error='ERROR: syntax error at or near "FROM"',
            )
        else:
            terminal = ExecutionResult(
                job_id=job_id,
                provider=self.provider_name,
                status="passed",
                sql_columns=["job_id", "company_name", "skill_count"],
                sql_rows=[
                    {"job_id": 1, "company_name": "Acme", "skill_count": 3},
                    {"job_id": 2, "company_name": "Beta", "skill_count": 0},
                ],
                execution_ms=18,
            )

        self._jobs[job_id] = [terminal]
        return ExecutionJobHandle(job_id=job_id, provider=self.provider_name, status="queued")

    async def poll_job(self, job_id: str) -> ExecutionResult:
        seq = self._jobs.get(job_id)
        if not seq:
            return ExecutionResult(
                job_id=job_id,
                provider=self.provider_name,
                status="infrastructure_error",
                error_detail="Execution job not found.",
            )
        if len(seq) > 1:
            return seq.pop(0)
        return seq[0]


def build_execution_provider(settings: Settings) -> ExecutionProvider:
    """Instantiate the configured execution provider without holding DB resources."""
    if settings.sandbox_provider == "mock":
        if settings.app_env.strip().lower() == "production":
            raise RuntimeError("MockExecutionProvider cannot be enabled in production.")
        return MockExecutionProvider()
    if settings.sandbox_provider == "remote_http":
        api_key = (
            settings.sandbox_api_key.get_secret_value().strip()
            if settings.sandbox_api_key is not None
            else ""
        )
        hmac_secret = (
            settings.sandbox_hmac_secret.get_secret_value().strip()
            if settings.sandbox_hmac_secret is not None
            else ""
        )
        return RemoteSandboxHttpProvider(
            base_url=settings.sandbox_api_url,
            api_key=api_key,
            hmac_secret=hmac_secret,
            timeout_seconds=settings.sandbox_timeout_seconds,
        )
    return UnconfiguredExecutionProvider()

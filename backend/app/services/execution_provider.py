"""Provider-independent sandbox execution abstraction and adapters."""

from __future__ import annotations

from collections import OrderedDict
import hashlib
import hmac
import json
import math
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.config import Settings
from app.core.database import db_manager
from app.services.quota_guard import (
    GlobalQuotaGuard,
    PostgresGlobalQuotaGuard,
    QuotaExceededOrUnavailableError,
    QuotaGuardProtocol,
)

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
    entry_point: str | None = None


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
    unavailable_reason = "No isolated execution provider is configured (SANDBOX_PROVIDER=none)."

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

    @property
    def unavailable_reason(self) -> str | None:
        if not self._base_url:
            return "Remote gVisor worker URL (SANDBOX_API_URL) is not configured."
        if not self._api_key:
            return "Remote gVisor worker key (SANDBOX_API_KEY) is not configured."
        return None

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
        elif not req.test_cases:
            terminal = ExecutionResult(
                job_id=job_id,
                provider=self.provider_name,
                status="failed",
            )
        elif "wrong_answer" in lower:
            n = len(req.test_cases)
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
            n = len(req.test_cases)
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


class SandboxApiExecuteResponse(BaseModel):
    """Validated response schema from SandboxAPI /v1/execute."""

    id: str = Field(min_length=1)
    status: Literal["completed", "error", "timeout"]
    language: str = Field(min_length=1)
    stdout: str = ""
    stderr: str = ""
    exit_code: int
    execution_time_ms: int | float | None = None
    memory_used_kb: int | float | None = None
    timeout: int | float | None = None


def _truncate_utf8(text: str, max_bytes: int) -> tuple[str, bool]:
    encoded = text.encode("utf-8", errors="replace")
    if len(encoded) <= max_bytes:
        return text, False
    truncated = encoded[:max_bytes].decode("utf-8", errors="ignore")
    return f"{truncated}\n...[output truncated]", True


def _build_sandboxapi_code(
    *,
    language: ExecutionLanguage,
    source_code: str,
    test_cases: list[dict[str, Any]],
    entry_point: str | None = None,
) -> str:
    """Wrap learner code with a self-contained deterministic test harness when test cases exist."""
    if not test_cases:
        return source_code

    cases_json = json.dumps(test_cases)
    if language == "python":
        return (
            "import io, json, sys, types\n"
            f"_CASES = json.loads({json.dumps(cases_json)})\n"
            f"_SRC = {json.dumps(source_code)}\n"
            "_real_stdout = sys.stdout\n"
            "sys.stdout = io.StringIO()\n"
            "_mod = types.ModuleType('solution')\n"
            "try:\n"
            "    exec(compile(_SRC, 'solution.py', 'exec'), _mod.__dict__)\n"
            "except SyntaxError as exc:\n"
            "    sys.stdout = _real_stdout\n"
            "    print(json.dumps({'compile_error': f'SyntaxError: {exc.msg} (line {exc.lineno})'}))\n"
            "    sys.exit(2)\n"
            "except Exception as exc:\n"
            "    sys.stdout = _real_stdout\n"
            "    print(json.dumps({'runtime_error': f'{type(exc).__name__}: {exc}'}))\n"
            "    sys.exit(3)\n"
            "_fn = None\n"
            "for _name in dir(_mod):\n"
            "    if not _name.startswith('_') and callable(getattr(_mod, _name)):\n"
            "        _fn = getattr(_mod, _name)\n"
            "        break\n"
            "if _fn is None:\n"
            "    sys.stdout = _real_stdout\n"
            "    print(json.dumps({'runtime_error': 'No callable solution function found.'}))\n"
            "    sys.exit(3)\n"
            "_outcomes = []\n"
            "for _idx, _tc in enumerate(_CASES, start=1):\n"
            "    try:\n"
            "        _inp = _tc.get('input', {})\n"
            "        _exp = _tc.get('expected')\n"
            "        _act = _fn(**_inp) if isinstance(_inp, dict) else _fn(_inp)\n"
            "        _ok = (list(_act) if isinstance(_act, tuple) else _act) == _exp\n"
            "        _outcomes.append({'case_index': _idx, 'passed': bool(_ok), 'category': 'passed' if _ok else 'wrong_answer'})\n"
            "    except Exception as exc:\n"
            "        _outcomes.append({'case_index': _idx, 'passed': False, 'category': 'runtime_error', 'error_message': type(exc).__name__})\n"
            "sys.stdout = _real_stdout\n"
            "print(json.dumps({'cases': _outcomes}))\n"
        )

    if language == "javascript":
        entry_point_return = (
            f"; return typeof {entry_point} === 'function' ? {entry_point} : null;"
            if entry_point
            else ""
        )
        return (
            f"const _CASES = {cases_json};\n"
            f"const _SRC = {json.dumps(source_code)};\n"
            "const _realWrite = process.stdout.write.bind(process.stdout);\n"
            "process.stdout.write = () => true;\n"
            "let _mod = { exports: {} };\n"
            "let _entryPoint = null;\n"
            "try {\n"
            f"  const _fnWrap = new Function('module', 'exports', _SRC + {json.dumps(entry_point_return)});\n"
            "  _entryPoint = _fnWrap(_mod, _mod.exports);\n"
            "} catch (err) {\n"
            "  process.stdout.write = _realWrite;\n"
            "  console.log(JSON.stringify({ compile_error: err.name + ': ' + err.message }));\n"
            "  process.exit(2);\n"
            "}\n"
            "const _fn = typeof _mod.exports === 'function'\n"
            "  ? _mod.exports\n"
            "  : Object.values(_mod.exports).find((v) => typeof v === 'function') || _entryPoint;\n"
            "if (!_fn) {\n"
            "  process.stdout.write = _realWrite;\n"
            "  console.log(JSON.stringify({ runtime_error: 'No exported solution function found.' }));\n"
            "  process.exit(3);\n"
            "}\n"
            "const _outcomes = _CASES.map((tc, i) => {\n"
            "  try {\n"
            "    const inp = tc.input;\n"
            "    const args = inp && typeof inp === 'object' && !Array.isArray(inp) ? Object.values(inp) : [inp];\n"
            "    const actual = _fn(...args);\n"
            "    const passed = JSON.stringify(actual) === JSON.stringify(tc.expected);\n"
            "    return { case_index: i + 1, passed, category: passed ? 'passed' : 'wrong_answer' };\n"
            "  } catch (err) {\n"
            "    return { case_index: i + 1, passed: false, category: 'runtime_error', error_message: err.name };\n"
            "  }\n"
            "});\n"
            "process.stdout.write = _realWrite;\n"
            "console.log(JSON.stringify({ cases: _outcomes }));\n"
        )

    return source_code


def _parse_sandboxapi_output(
    *,
    job_id: str,
    provider_name: str,
    resp: SandboxApiExecuteResponse,
    language: ExecutionLanguage,
    has_test_cases: bool,
    max_output_bytes: int,
) -> ExecutionResult:
    exec_ms = int(resp.execution_time_ms) if resp.execution_time_ms is not None else None
    if resp.status == "timeout":
        return ExecutionResult(
            job_id=job_id,
            provider=provider_name,
            status="timed_out",
            execution_ms=exec_ms,
            error_detail="Execution exceeded time limit.",
        )

    stdout_capped, out_trunc = _truncate_utf8(resp.stdout or "", max_output_bytes)
    stderr_capped, err_trunc = _truncate_utf8(resp.stderr or "", max_output_bytes)
    truncated = out_trunc or err_trunc

    # Parse structured JSON from trusted harness if present
    lines = [ln.strip() for ln in (resp.stdout or "").splitlines() if ln.strip()]
    for line in reversed(lines):
        if line.startswith("{"):
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            if parsed.get("compile_error"):
                c_err, c_trunc = _truncate_utf8(str(parsed["compile_error"]), max_output_bytes)
                return ExecutionResult(
                    job_id=job_id,
                    provider=provider_name,
                    status="failed",
                    compile_error=c_err,
                    stdout_truncated=truncated or c_trunc,
                    execution_ms=exec_ms,
                )
            if parsed.get("runtime_error"):
                r_err, r_trunc = _truncate_utf8(str(parsed["runtime_error"]), max_output_bytes)
                return ExecutionResult(
                    job_id=job_id,
                    provider=provider_name,
                    status="failed",
                    runtime_error=r_err,
                    stdout_truncated=truncated or r_trunc,
                    execution_ms=exec_ms,
                )
            if isinstance(parsed.get("cases"), list):
                outcomes = [
                    ExecutionCaseOutcome(
                        case_index=int(c["case_index"]),
                        passed=bool(c["passed"]),
                        category=str(c.get("category", "unknown")),
                        error_message=c.get("error_message"),
                    )
                    for c in parsed["cases"]
                ]
                all_passed = bool(outcomes) and all(o.passed for o in outcomes) and resp.exit_code == 0
                return ExecutionResult(
                    job_id=job_id,
                    provider=provider_name,
                    status="passed" if all_passed else "failed",
                    stdout_truncated=truncated,
                    case_outcomes=outcomes,
                    execution_ms=exec_ms,
                )

    # Unstructured output / non-zero exit (e.g. Java compilation/runtime error or truncated JSON)
    if resp.status == "error" or resp.exit_code != 0:
        err_text = stderr_capped.strip() or stdout_capped.strip() or f"Process exited with code {resp.exit_code}."
        is_compile = (
            language == "java" and ("error:" in err_text.lower() or "javac" in err_text.lower())
        ) or ("syntaxerror" in err_text.lower())
        return ExecutionResult(
            job_id=job_id,
            provider=provider_name,
            status="failed",
            compile_error=err_text if is_compile else None,
            runtime_error=None if is_compile else err_text,
            stdout_truncated=truncated,
            execution_ms=exec_ms,
        )

    # Never treat exit_code == 0 as passed if test cases were expected but no harness outcomes arrived
    if has_test_cases and language in {"python", "javascript"}:
        return ExecutionResult(
            job_id=job_id,
            provider=provider_name,
            status="failed",
            runtime_error="Test harness did not produce structured case outcomes.",
            stdout_truncated=truncated,
            execution_ms=exec_ms,
        )

    return ExecutionResult(
        job_id=job_id,
        provider=provider_name,
        status="passed",
        stdout_truncated=truncated,
        execution_ms=exec_ms,
    )


class SandboxApiProvider:
    """Remote code execution provider backed by SandboxAPI (/v1/execute) for Python, JS, and Java."""

    provider_name = "sandboxapi"
    _LANGUAGE_MAP: dict[ExecutionLanguage, str] = {
        "python": "python3",
        "javascript": "javascript",
        "java": "java",
    }

    def __init__(
        self,
        *,
        base_url: str = "https://api.sandboxapi.dev/v1/execute",
        api_key: str,
        timeout_seconds: float = 5.0,
        max_source_bytes: int = 50_000,
        max_output_bytes: int = 16_384,
        max_cached_results: int = 1024,
        quota_guard: QuotaGuardProtocol | None = None,
    ) -> None:
        self._base_url = base_url.strip()
        self._api_key = api_key.strip()
        self._timeout = timeout_seconds
        self._max_source_bytes = max_source_bytes
        self._max_output_bytes = max_output_bytes
        self._max_cached = max_cached_results
        self._quota_guard = quota_guard or GlobalQuotaGuard()
        self._results: OrderedDict[str, ExecutionResult] = OrderedDict()
        self._idempotency: dict[tuple[str, str], str] = {}

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key and self._base_url and self._quota_guard.is_enabled)

    @property
    def unavailable_reason(self) -> str | None:
        if not self._api_key:
            return "SandboxAPI is selected, but SANDBOXAPI_API_KEY is missing."
        if not self._base_url:
            return "SandboxAPI is selected, but SANDBOXAPI_API_URL is missing."
        if not self._quota_guard.is_enabled:
            return "SandboxAPI execution is administratively disabled (SANDBOXAPI_ENABLED=false or quota limit is 0)."
        return None

    async def submit_code(self, req: CodeExecutionRequest) -> ExecutionJobHandle:
        if not self.is_configured:
            raise SandboxProviderUnavailableError("SandboxAPI API key or URL is not configured.")
        if req.language not in self._LANGUAGE_MAP:
            raise ValueError(f"Unsupported SandboxAPI language: {req.language}")
        if len(req.source_code.encode("utf-8")) > self._max_source_bytes:
            raise ValueError("Source code exceeds maximum allowed size.")

        if req.idempotency_key:
            existing_id = self._idempotency.get((req.submission_ref, req.idempotency_key))
            if existing_id and existing_id in self._results:
                return ExecutionJobHandle(job_id=existing_id, provider=self.provider_name, status="queued")

        reservation_id = (
            f"{req.submission_ref}:{req.idempotency_key}"
            if req.idempotency_key
            else str(uuid.uuid4())
        )
        try:
            reservation = await self._quota_guard.reserve_one(reservation_id)
        except QuotaExceededOrUnavailableError as exc:
            raise SandboxProviderUnavailableError(str(exc)) from exc

        timeout_s = min(float(req.limits.timeout_seconds), float(self._timeout))
        max_out = min(int(req.limits.max_output_bytes), int(self._max_output_bytes))
        wrapped_code = _build_sandboxapi_code(
            language=req.language,
            source_code=req.source_code,
            test_cases=req.test_cases,
            entry_point=req.entry_point,
        )
        payload = {
            "language": self._LANGUAGE_MAP[req.language],
            "code": wrapped_code,
            "timeout": max(1, int(math.ceil(timeout_s))),
        }

        http_timeout = httpx.Timeout(timeout=timeout_s + 5.0, connect=5.0)
        try:
            async with httpx.AsyncClient(timeout=http_timeout) as client:
                resp = await client.post(
                    self._base_url,
                    json=payload,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                )
        except httpx.ConnectError as exc:
            await self._quota_guard.release_one(
                reservation.reservation_id, error_detail="ConnectError"
            )
            raise SandboxProviderUnavailableError("Unable to reach SandboxAPI execution provider.") from exc
        except httpx.HTTPError as exc:
            await self._quota_guard.mark_uncertain(
                reservation.reservation_id, error_detail=type(exc).__name__
            )
            raise SandboxProviderUnavailableError("Unable to reach SandboxAPI execution provider.") from exc

        if resp.status_code in {401, 403}:
            await self._quota_guard.release_one(
                reservation.reservation_id,
                http_status=resp.status_code,
                error_detail="Authentication failed",
            )
            raise SandboxProviderUnavailableError(
                f"SandboxAPI authentication failed ({resp.status_code})."
            )
        if resp.status_code == 429:
            await self._quota_guard.mark_consumed(reservation.reservation_id, http_status=429)
            await self._quota_guard.trip_circuit_breaker(cooldown_seconds=300.0, reason="HTTP 429")
            raise SandboxProviderUnavailableError(
                "SandboxAPI rate limit or allowance exceeded (429). Retry shortly."
            )
        if resp.status_code >= 500:
            await self._quota_guard.mark_uncertain(
                reservation.reservation_id,
                http_status=resp.status_code,
                error_detail=f"HTTP {resp.status_code}",
            )
            raise SandboxProviderUnavailableError(
                f"SandboxAPI returned server error ({resp.status_code})."
            )
        if resp.status_code >= 400:
            await self._quota_guard.mark_consumed(
                reservation.reservation_id, http_status=resp.status_code
            )
            raise ValueError(f"SandboxAPI rejected request ({resp.status_code}).")

        try:
            raw = resp.json()
            parsed = SandboxApiExecuteResponse.model_validate(raw)
        except (ValueError, ValidationError) as exc:
            await self._quota_guard.mark_uncertain(
                reservation.reservation_id,
                http_status=resp.status_code,
                error_detail="Malformed response payload",
            )
            raise SandboxProviderUnavailableError(
                "SandboxAPI returned malformed or invalid response payload."
            ) from exc

        job_id = str(parsed.id or uuid.uuid4())
        await self._quota_guard.mark_consumed(
            reservation.reservation_id,
            provider_job_id=job_id,
            http_status=resp.status_code,
        )
        result = _parse_sandboxapi_output(
            job_id=job_id,
            provider_name=self.provider_name,
            resp=parsed,
            language=req.language,
            has_test_cases=bool(req.test_cases),
            max_output_bytes=max_out,
        )
        self._results[job_id] = result
        while len(self._results) > self._max_cached:
            evicted_id, _ = self._results.popitem(last=False)
            stale = [k for k, v in self._idempotency.items() if v == evicted_id]
            for k in stale:
                self._idempotency.pop(k, None)
        if req.idempotency_key:
            self._idempotency[(req.submission_ref, req.idempotency_key)] = job_id

        return ExecutionJobHandle(job_id=job_id, provider=self.provider_name, status="queued")

    async def submit_sql(self, req: SqlExecutionRequest) -> ExecutionJobHandle:
        raise SandboxProviderUnavailableError(
            "SandboxAPI does not support SQL execution; isolated gVisor SQL worker is required."
        )

    async def poll_job(self, job_id: str) -> ExecutionResult:
        res = self._results.get(job_id)
        if res is None:
            return ExecutionResult(
                job_id=job_id,
                provider=self.provider_name,
                status="infrastructure_error",
                error_detail="SandboxAPI execution result expired or not found. Safe to retry.",
            )
        return res


class RoutedExecutionProvider:
    """Technology-aware provider routing code (Python/JS/Java) and SQL (PostgreSQL/MySQL) separately."""

    def __init__(
        self,
        *,
        code_provider: ExecutionProvider,
        sql_provider: ExecutionProvider,
        max_tracked_jobs: int = 2048,
    ) -> None:
        self._code_provider = code_provider
        self._sql_provider = sql_provider
        self._job_routes: OrderedDict[str, ExecutionProvider] = OrderedDict()
        self._max_tracked = max_tracked_jobs

    @property
    def supports_code(self) -> bool:
        return self._code_provider.is_configured

    @property
    def supports_sql(self) -> bool:
        return self._sql_provider.is_configured

    @property
    def is_configured(self) -> bool:
        return self.supports_code or self.supports_sql

    @property
    def provider_name(self) -> str:
        if self.supports_code and self.supports_sql:
            return f"{self._code_provider.provider_name}+{self._sql_provider.provider_name}"
        if self.supports_code:
            return self._code_provider.provider_name
        if self.supports_sql:
            return self._sql_provider.provider_name
        if self._code_provider.provider_name != "none":
            return self._code_provider.provider_name
        return self._sql_provider.provider_name

    @property
    def code_unavailable_reason(self) -> str | None:
        if self.supports_code:
            return None
        return getattr(
            self._code_provider,
            "unavailable_reason",
            "Code execution provider is unavailable.",
        )

    @property
    def sql_unavailable_reason(self) -> str | None:
        if self.supports_sql:
            return None
        if self._sql_provider.provider_name == "none" and self._code_provider.provider_name == "sandboxapi":
            return "PostgreSQL/MySQL execution requires an isolated gVisor SQL worker (SANDBOX_API_URL)."
        return getattr(
            self._sql_provider,
            "unavailable_reason",
            "SQL execution provider is unavailable.",
        )

    def _track(self, job_id: str, provider: ExecutionProvider) -> None:
        self._job_routes[job_id] = provider
        while len(self._job_routes) > self._max_tracked:
            self._job_routes.popitem(last=False)

    async def submit_code(self, req: CodeExecutionRequest) -> ExecutionJobHandle:
        handle = await self._code_provider.submit_code(req)
        self._track(handle.job_id, self._code_provider)
        return handle

    async def submit_sql(self, req: SqlExecutionRequest) -> ExecutionJobHandle:
        handle = await self._sql_provider.submit_sql(req)
        self._track(handle.job_id, self._sql_provider)
        return handle

    async def poll_job(self, job_id: str) -> ExecutionResult:
        target = self._job_routes.get(job_id)
        if target is not None:
            return await target.poll_job(job_id)
        if isinstance(self._code_provider, SandboxApiProvider) and job_id in self._code_provider._results:
            return await self._code_provider.poll_job(job_id)
        if self._sql_provider.is_configured:
            return await self._sql_provider.poll_job(job_id)
        return await self._code_provider.poll_job(job_id)


_PROVIDER_CACHE: dict[tuple[Any, ...], ExecutionProvider] = {}


def get_cached_execution_provider(settings: Settings) -> ExecutionProvider:
    """Return a process-wide shared provider instance for the given configuration."""
    if settings.sandbox_provider == "mock":
        return build_execution_provider(settings)
    key = (
        settings.app_env.strip().lower(),
        settings.sandbox_provider,
        settings.sandbox_api_url,
        settings.sandbox_api_key.get_secret_value().strip() if settings.sandbox_api_key else "",
        settings.sandbox_hmac_secret.get_secret_value().strip() if settings.sandbox_hmac_secret else "",
        settings.sandboxapi_api_url,
        settings.sandboxapi_api_key.get_secret_value().strip() if settings.sandboxapi_api_key else "",
        settings.sandboxapi_enabled,
        settings.sandboxapi_daily_limit,
        settings.sandboxapi_monthly_limit,
        settings.sandboxapi_usage_db_path or "",
        settings.sandbox_timeout_seconds,
        settings.sandbox_max_source_bytes,
        settings.sandbox_max_output_bytes,
    )
    cached = _PROVIDER_CACHE.get(key)
    if cached is None:
        cached = build_execution_provider(settings)
        _PROVIDER_CACHE[key] = cached
    return cached


def build_execution_provider(settings: Settings) -> ExecutionProvider:
    """Instantiate the configured execution provider without holding DB resources."""
    if settings.sandbox_provider == "mock":
        if settings.app_env.strip().lower() == "production":
            raise RuntimeError("MockExecutionProvider cannot be enabled in production.")
        return MockExecutionProvider()
    if settings.sandbox_provider == "sandboxapi":
        sandboxapi_key = (
            settings.sandboxapi_api_key.get_secret_value().strip()
            if settings.sandboxapi_api_key is not None
            else ""
        )
        is_prod = settings.app_env.strip().lower() == "production"
        quota_guard: QuotaGuardProtocol
        if is_prod:
            quota_guard = PostgresGlobalQuotaGuard(
                db=db_manager,
                provider_name="sandboxapi",
                enabled=settings.sandboxapi_enabled,
                daily_limit=settings.sandboxapi_daily_limit,
                monthly_limit=settings.sandboxapi_monthly_limit,
            )
        else:
            try:
                quota_guard = GlobalQuotaGuard(
                    enabled=settings.sandboxapi_enabled,
                    daily_limit=settings.sandboxapi_daily_limit,
                    monthly_limit=settings.sandboxapi_monthly_limit,
                    usage_db_path=settings.sandboxapi_usage_db_path,
                )
            except QuotaExceededOrUnavailableError:
                quota_guard = GlobalQuotaGuard(enabled=False, daily_limit=0, monthly_limit=0)
        code_provider: ExecutionProvider = SandboxApiProvider(
            base_url=settings.sandboxapi_api_url,
            api_key=sandboxapi_key,
            timeout_seconds=settings.sandbox_timeout_seconds,
            max_source_bytes=settings.sandbox_max_source_bytes,
            max_output_bytes=settings.sandbox_max_output_bytes,
            quota_guard=quota_guard,
        )
        gvisor_key = (
            settings.sandbox_api_key.get_secret_value().strip()
            if settings.sandbox_api_key is not None
            else ""
        )
        gvisor_hmac = (
            settings.sandbox_hmac_secret.get_secret_value().strip()
            if settings.sandbox_hmac_secret is not None
            else ""
        )
        sql_provider: ExecutionProvider = (
            RemoteSandboxHttpProvider(
                base_url=settings.sandbox_api_url,
                api_key=gvisor_key,
                hmac_secret=gvisor_hmac,
                timeout_seconds=settings.sandbox_timeout_seconds,
            )
            if (settings.sandbox_api_url.strip() and gvisor_key)
            else UnconfiguredExecutionProvider()
        )
        return RoutedExecutionProvider(code_provider=code_provider, sql_provider=sql_provider)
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

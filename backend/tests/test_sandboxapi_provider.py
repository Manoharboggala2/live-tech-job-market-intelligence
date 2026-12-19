"""Mocked unit and integration tests for SandboxApiProvider and technology-aware routing."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import date
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

import app.services.weekly_missions as wm_svc
from app.core.config import Settings
from app.models.weekly_missions import CreateSubmissionRequest
from app.services.execution_provider import (
    CodeExecutionRequest,
    ResourceLimits,
    RoutedExecutionProvider,
    SandboxApiProvider,
    SandboxProviderUnavailableError,
    SqlExecutionRequest,
    _build_sandboxapi_code,
    build_execution_provider,
)
from app.services.quota_guard import GlobalQuotaGuard
from app.services.weekly_missions import WeeklyMissionsService
from tests.test_weekly_missions_api import _InMemoryWeeklyMissionsRepo


class _MockResponse:
    def __init__(self, status_code: int, body: Any = None, raw_text: str | None = None) -> None:
        self.status_code = status_code
        self._body = body
        self._raw_text = raw_text

    def json(self) -> Any:
        if self._raw_text is not None:
            return json.loads(self._raw_text)
        return self._body


def _patch_httpx(monkeypatch: pytest.MonkeyPatch, responder):
    calls: list[dict[str, Any]] = []

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            self.timeout = kwargs.get("timeout")

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url: str, json: dict | None = None, content: bytes | None = None, headers: dict | None = None, **kwargs):
            calls.append({"url": url, "json": json, "content": content, "headers": dict(headers or {}), "timeout": self.timeout})
            res = responder(url, json, headers)
            if isinstance(res, Exception):
                raise res
            return res

        async def get(self, url: str, headers: dict | None = None, **kwargs):
            calls.append({"url": url, "method": "GET", "headers": dict(headers or {})})
            res = responder(url, None, headers)
            if isinstance(res, Exception):
                raise res
            return res

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)
    return calls


def _sandboxapi_ok_payload(lang: str, stdout: str = "", stderr: str = "", status: str = "completed", exit_code: int = 0) -> dict:
    return {
        "id": f"sbapi-{uuid.uuid4().hex[:8]}",
        "status": status,
        "language": lang,
        "stdout": stdout,
        "stderr": stderr,
        "exit_code": exit_code,
        "execution_time_ms": 42,
        "memory_used_kb": 12000,
        "timeout": 5,
    }


def test_sandboxapi_python_js_java_success_and_evidence_via_service(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wm_svc, "_today_utc", lambda: date(2026, 12, 14))
    calls = _patch_httpx(
        monkeypatch,
        lambda url, payload, headers: _MockResponse(
            200,
            _sandboxapi_ok_payload(
                payload["language"],
                stdout=json.dumps({"cases": [{"case_index": 1, "passed": True, "category": "passed"}]}),
            ),
        ),
    )

    settings = Settings(
        sandbox_provider="sandboxapi",
        sandboxapi_api_key=SecretStr("test-sbapi-secret"),
        execution_rate_limit_max_attempts=50,
    )
    repo = _InMemoryWeeklyMissionsRepo()
    svc = WeeklyMissionsService(repository=repo, settings=settings)

    async def _run() -> None:
        uid = uuid.uuid4()
        plan = await svc.generate_weekly_plan(uid)
        py_assign = next(a for a in plan.assignments if a.slug == "dsa-py-two-sum")
        repo.assignments[py_assign.assignment_id]["evaluation_config"]["supported_languages"] = [
            "python",
            "javascript",
            "java",
        ]

        for idx, (lang, code) in enumerate(
            [
                ("python", "def two_sum(nums, target): return [0, 1]"),
                ("javascript", "module.exports = function twoSum(nums, target) { return [0, 1]; };"),
                ("java", 'public class Solution { public static void main(String[] a) { System.out.println("{\\"cases\\":[{\\"case_index\\":1,\\"passed\\":true,\\"category\\":\\"passed\\"}]}"); } }'),
            ],
            start=1,
        ):
            repo.assignments[py_assign.assignment_id]["status"] = "in_progress"
            sub = await svc.create_submission(
                uid,
                py_assign.assignment_id,
                CreateSubmissionRequest(
                    submission_type="code",
                    payload={"language": lang, "code": code},
                    idempotency_key=f"lang-ok-{idx}",
                ),
            )
            polled = await svc.poll_submission_status(uid, sub.submission.submission_id)
            assert polled.submission.evaluation_status == "passed"
            assert polled.evidence_recorded is True
            assert polled.evidence_level == "automated_verified"

        assert [c["json"]["language"] for c in calls] == ["python3", "javascript", "java"]
        assert all(c["headers"]["Authorization"] == "Bearer test-sbapi-secret" for c in calls)

    asyncio.run(_run())


def test_sandboxapi_javascript_harness_calls_named_function_and_compares_expected_output() -> None:
    cases = [
        {"input": {"s": "anagram", "t": "nagaram"}, "expected": True},
        {"input": {"s": "rat", "t": "car"}, "expected": False},
    ]
    wrapped = _build_sandboxapi_code(
        language="javascript",
        source_code="function isAnagram(s, t) { return s.length === t.length; }",
        test_cases=cases,
        entry_point="isAnagram",
    )

    assert "_SRC = \"function isAnagram" in wrapped
    assert "typeof isAnagram === 'function' ? isAnagram : null" in wrapped
    assert "const actual = _fn(...args);" in wrapped
    assert "JSON.stringify(actual) === JSON.stringify(tc.expected)" in wrapped
    assert '"s": "anagram"' in wrapped
    assert '"expected": true' in wrapped


def test_sandboxapi_runtime_error_java_compile_error_timeout_and_output_truncation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wm_svc, "_today_utc", lambda: date(2026, 12, 14))
    responses = [
        _MockResponse(200, _sandboxapi_ok_payload("python3", stderr="Traceback...\nZeroDivisionError", status="error", exit_code=1)),
        _MockResponse(200, _sandboxapi_ok_payload("java", stderr="Solution.java:1: error: ';' expected", status="error", exit_code=1)),
        _MockResponse(200, _sandboxapi_ok_payload("python3", status="timeout", exit_code=-1)),
        _MockResponse(200, _sandboxapi_ok_payload("java", stderr="E" * 5000, status="error", exit_code=1)),
    ]
    _patch_httpx(monkeypatch, lambda *args: responses.pop(0))

    provider = SandboxApiProvider(api_key="k", max_output_bytes=1024)

    async def _run() -> None:
        r_rt = await provider.poll_job(
            (await provider.submit_code(CodeExecutionRequest("s1", "python", "1/0", []))).job_id
        )
        assert r_rt.status == "failed" and r_rt.runtime_error is not None

        r_ce = await provider.poll_job(
            (await provider.submit_code(CodeExecutionRequest("s2", "java", "class Solution { x }", []))).job_id
        )
        assert r_ce.status == "failed" and r_ce.compile_error is not None

        r_to = await provider.poll_job(
            (await provider.submit_code(CodeExecutionRequest("s3", "python", "while True: pass", []))).job_id
        )
        assert r_to.status == "timed_out"

        r_trunc = await provider.poll_job(
            (await provider.submit_code(CodeExecutionRequest("s4", "java", "bad", [], limits=ResourceLimits(max_output_bytes=1024)))).job_id
        )
        assert r_trunc.stdout_truncated is True
        assert "...[output truncated]" in (r_trunc.runtime_error or r_trunc.compile_error or "")

    asyncio.run(_run())


def test_sandboxapi_http_errors_malformed_json_and_no_false_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wm_svc, "_today_utc", lambda: date(2026, 12, 14))
    responses: list[Any] = [
        _MockResponse(401, {"detail": "unauthorized"}),
        _MockResponse(403, {"detail": "forbidden"}),
        _MockResponse(502, {"detail": "bad gateway"}),
        httpx.ReadTimeout("network timeout"),
        _MockResponse(200, raw_text="{invalid-json"),
        _MockResponse(200, {"unexpected": "schema"}),
        _MockResponse(200, _sandboxapi_ok_payload("python3", stdout="hello", exit_code=0)),
        _MockResponse(429, {"detail": "rate limit"}),
    ]
    _patch_httpx(monkeypatch, lambda *args: responses.pop(0))

    provider = SandboxApiProvider(api_key="k")

    async def _run() -> None:
        req = CodeExecutionRequest("s1", "python", "print('hello')", [{"input": {"a": 1}, "expected": 2}])
        for _ in range(6):
            with pytest.raises(SandboxProviderUnavailableError):
                await provider.submit_code(req)

        h = await provider.submit_code(req)
        res = await provider.poll_job(h.job_id)
        assert res.status == "failed"

        # 429 trips circuit breaker
        with pytest.raises(SandboxProviderUnavailableError):
            await provider.submit_code(req)

    asyncio.run(_run())


def test_sandboxapi_idempotency_concurrency_unavailable_and_sql_routing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wm_svc, "_today_utc", lambda: date(2026, 12, 14))
    calls = _patch_httpx(
        monkeypatch,
        lambda url, payload, headers: (
            _MockResponse(202, {"job_id": "gvisor-sql-1", "status": "queued"})
            if "/v1/jobs" in url
            else _MockResponse(
                200,
                _sandboxapi_ok_payload(
                    payload["language"],
                    stdout=json.dumps({"cases": [{"case_index": 1, "passed": True, "category": "passed"}]}),
                ),
            )
        ),
    )

    unconf = build_execution_provider(Settings(sandbox_provider="sandboxapi"))
    assert isinstance(unconf, RoutedExecutionProvider)
    assert unconf.supports_code is False
    assert unconf.supports_sql is False

    settings = Settings(
        sandbox_provider="sandboxapi",
        sandboxapi_api_key=SecretStr("sbapi-key"),
        sandbox_api_url="https://gvisor.example.invalid",
        sandbox_api_key=SecretStr("gvisor-key"),
        execution_rate_limit_max_attempts=50,
    )
    repo = _InMemoryWeeklyMissionsRepo()
    svc = WeeklyMissionsService(repository=repo, settings=settings)

    caps = svc.get_execution_capabilities()
    assert caps.provider_configured is True
    assert caps.supported_languages == ["python", "javascript", "java"]
    assert caps.supported_sql_dialects == ["postgresql", "mysql"]

    async def _run() -> None:
        uid = uuid.uuid4()
        plan = await svc.generate_weekly_plan(uid)
        py_assign = next(a for a in plan.assignments if a.slug == "dsa-py-two-sum")

        body = CreateSubmissionRequest(
            submission_type="code",
            payload={"language": "python", "code": "def two_sum(n, t): return [0, 1]"},
            idempotency_key="sbapi-conc-1",
        )
        results = await asyncio.gather(*[svc.create_submission(uid, py_assign.assignment_id, body) for _ in range(8)])
        assert len({r.submission.submission_id for r in results}) == 1
        assert len(calls) == 1
        assert calls[0]["url"] == "https://api.sandboxapi.dev/v1/execute"

        routed = svc._execution_provider
        assert isinstance(routed, RoutedExecutionProvider)
        sql_handle = await routed.submit_sql(
            SqlExecutionRequest("s-sql", "postgresql", "jobs_sample_v1", "SELECT 1")
        )
        assert sql_handle.provider == "remote_http"
        assert calls[-1]["url"] == "https://gvisor.example.invalid/v1/jobs"

        no_sql_svc = WeeklyMissionsService(
            repository=repo,
            settings=Settings(sandbox_provider="sandboxapi", sandboxapi_api_key=SecretStr("sbapi-key")),
        )
        assert no_sql_svc.get_execution_capabilities().supported_sql_dialects == []
        with pytest.raises(SandboxProviderUnavailableError):
            await no_sql_svc._execution_provider.submit_sql(
                SqlExecutionRequest("s-sql-2", "mysql", "jobs_sample_v1", "SELECT 1")
            )
        assert repo.evidence == []

    asyncio.run(_run())


def test_global_quota_guard_concurrency_fail_closed_circuit_breaker_and_no_attempt_charge(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    monkeypatch.setattr(wm_svc, "_today_utc", lambda: date(2026, 12, 14))
    calls = _patch_httpx(
        monkeypatch,
        lambda url, payload, headers: _MockResponse(
            200,
            _sandboxapi_ok_payload(
                payload["language"],
                stdout=json.dumps({"cases": [{"case_index": 1, "passed": True, "category": "passed"}]}),
            ),
        ),
    )

    usage_db = tmp_path / "usage.db"
    guard = GlobalQuotaGuard(enabled=True, daily_limit=3, monthly_limit=10, usage_db_path=usage_db)
    provider = SandboxApiProvider(api_key="k", quota_guard=guard)

    async def _run_concurrent() -> None:
        outcomes = await asyncio.gather(
            *[
                provider.submit_code(CodeExecutionRequest(f"ref-{i}", "python", "def f(): return 1", []))
                for i in range(12)
            ],
            return_exceptions=True,
        )
        ok = [o for o in outcomes if not isinstance(o, Exception)]
        blocked = [o for o in outcomes if isinstance(o, SandboxProviderUnavailableError)]
        assert len(ok) == 3
        assert len(blocked) == 9
        assert len(calls) == 3
        status = guard.get_status()
        assert status["locally_tracked_daily_used"] == 3
        assert "authoritative" in status["note"].lower()

    asyncio.run(_run_concurrent())

    disabled_provider = build_execution_provider(
        Settings(
            sandbox_provider="sandboxapi",
            sandboxapi_api_key=SecretStr("k"),
            sandboxapi_enabled=False,
        )
    )
    assert disabled_provider.is_configured is False

    bad_db = tmp_path / "bad_usage.db"
    bad_db.write_bytes(b"not-a-sqlite-file")
    bad_provider = build_execution_provider(
        Settings(
            sandbox_provider="sandboxapi",
            sandboxapi_api_key=SecretStr("k"),
            sandboxapi_usage_db_path=str(bad_db),
        )
    )
    assert bad_provider.is_configured is False

    calls_429 = _patch_httpx(monkeypatch, lambda *args: _MockResponse(429, {"detail": "limit"}))
    repo = _InMemoryWeeklyMissionsRepo()
    svc = WeeklyMissionsService(
        repository=repo,
        settings=Settings(
            sandbox_provider="sandboxapi",
            sandboxapi_api_key=SecretStr("k"),
            sandboxapi_daily_limit=50,
            execution_rate_limit_max_attempts=50,
        ),
    )

    async def _run_429() -> None:
        uid = uuid.uuid4()
        plan = await svc.generate_weekly_plan(uid)
        py_assign = next(a for a in plan.assignments if a.slug == "dsa-py-two-sum")

        with pytest.raises(SandboxProviderUnavailableError):
            await svc.create_submission(
                uid,
                py_assign.assignment_id,
                CreateSubmissionRequest(
                    submission_type="code",
                    payload={"language": "python", "code": "def f(): return 1"},
                    idempotency_key="cb-1",
                ),
            )
        assert repo.assignments[py_assign.assignment_id]["attempts_count"] == 0
        assert repo.assignments[py_assign.assignment_id]["status"] == "in_progress"
        assert repo.evidence == []
        assert len(calls_429) == 1

        with pytest.raises(SandboxProviderUnavailableError):
            await svc.create_submission(
                uid,
                py_assign.assignment_id,
                CreateSubmissionRequest(
                    submission_type="code",
                    payload={"language": "python", "code": "def f(): return 1"},
                    idempotency_key="cb-2",
                ),
            )
        assert len(calls_429) == 1
        assert repo.assignments[py_assign.assignment_id]["attempts_count"] == 0

    asyncio.run(_run_429())


def test_per_request_service_instances_share_cached_provider_and_sqlite_persists_across_restarts(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    monkeypatch.setattr(wm_svc, "_today_utc", lambda: date(2026, 12, 14))
    _patch_httpx(
        monkeypatch,
        lambda url, payload, headers: _MockResponse(
            200,
            _sandboxapi_ok_payload(
                payload["language"],
                stdout=json.dumps({"cases": [{"case_index": 1, "passed": True, "category": "passed"}]}),
            ),
        ),
    )

    usage_db = tmp_path / "shared_usage.db"
    settings = Settings(
        sandbox_provider="sandboxapi",
        sandboxapi_api_key=SecretStr("shared-k"),
        sandboxapi_daily_limit=2,
        sandboxapi_usage_db_path=str(usage_db),
        execution_rate_limit_max_attempts=50,
    )
    repo = _InMemoryWeeklyMissionsRepo()
    svc_req1 = WeeklyMissionsService(repository=repo, settings=settings)
    svc_req2 = WeeklyMissionsService(repository=repo, settings=settings)

    async def _run() -> None:
        uid = uuid.uuid4()
        plan = await svc_req1.generate_weekly_plan(uid)
        py_assign = next(a for a in plan.assignments if a.slug == "dsa-py-two-sum")

        # Submit on request 1, poll on request 2 -> must find result in shared provider cache
        sub = await svc_req1.create_submission(
            uid,
            py_assign.assignment_id,
            CreateSubmissionRequest(
                submission_type="code",
                payload={"language": "python", "code": "def f(): return 1"},
                idempotency_key="cross-req-1",
            ),
        )
        polled = await svc_req2.poll_submission_status(uid, sub.submission.submission_id)
        assert polled.submission.evaluation_status == "passed"

        # Simulate process restart with a fresh GlobalQuotaGuard pointing to same SQLite file
        restarted_guard = GlobalQuotaGuard(enabled=True, daily_limit=2, monthly_limit=10, usage_db_path=usage_db)
        assert restarted_guard.get_status()["locally_tracked_daily_used"] == 1
        await restarted_guard.reserve_one()
        assert restarted_guard.get_status()["locally_tracked_daily_used"] == 2

        from app.services.quota_guard import QuotaExceededOrUnavailableError
        with pytest.raises(QuotaExceededOrUnavailableError):
            await restarted_guard.reserve_one()

    asyncio.run(_run())


def test_execution_capabilities_diagnostics_for_none_missing_key_and_disabled() -> None:
    repo = _InMemoryWeeklyMissionsRepo()

    none_caps = WeeklyMissionsService(repository=repo, settings=Settings(sandbox_provider="none")).get_execution_capabilities()
    assert none_caps.provider_configured is False
    assert none_caps.provider_name == "none"
    assert "SANDBOX_PROVIDER=none" in (none_caps.code_unavailable_reason or "")

    missing_key_caps = WeeklyMissionsService(
        repository=repo,
        settings=Settings(sandbox_provider="sandboxapi"),
    ).get_execution_capabilities()
    assert missing_key_caps.provider_configured is False
    assert missing_key_caps.provider_name == "sandboxapi"
    assert "SANDBOXAPI_API_KEY" in (missing_key_caps.code_unavailable_reason or "")

    disabled_caps = WeeklyMissionsService(
        repository=repo,
        settings=Settings(
            sandbox_provider="sandboxapi",
            sandboxapi_api_key=SecretStr("k"),
            sandboxapi_enabled=False,
        ),
    ).get_execution_capabilities()
    assert disabled_caps.provider_configured is False
    assert disabled_caps.provider_name == "sandboxapi"
    assert "SANDBOXAPI_ENABLED=false" in (disabled_caps.code_unavailable_reason or "")

    code_only_caps = WeeklyMissionsService(
        repository=repo,
        settings=Settings(
            sandbox_provider="sandboxapi",
            sandboxapi_api_key=SecretStr("k"),
            sandboxapi_enabled=True,
        ),
    ).get_execution_capabilities()
    assert code_only_caps.provider_configured is True
    assert code_only_caps.provider_name == "sandboxapi"
    assert code_only_caps.code_unavailable_reason is None
    assert "gVisor" in (code_only_caps.sql_unavailable_reason or "")


def test_production_mandates_postgres_quota_guard_and_fails_closed_without_db(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services import execution_provider as ep_mod
    from app.services.quota_guard import PostgresGlobalQuotaGuard

    class _DummyDb:
        def __init__(self, configured: bool) -> None:
            self.is_configured = configured

    # When db_manager.is_configured is False in production, SandboxApiProvider MUST fail closed
    # and MUST NOT silently fall back to SQLite/in-memory quota tracking.
    monkeypatch.setattr(ep_mod, "db_manager", _DummyDb(configured=False))
    prod_no_db = build_execution_provider(
        Settings(
            app_env="production",
            sandbox_provider="sandboxapi",
            sandboxapi_api_key=SecretStr("k"),
            sandboxapi_enabled=True,
        )
    )
    assert isinstance(prod_no_db, RoutedExecutionProvider)
    assert isinstance(prod_no_db._code_provider, SandboxApiProvider)
    assert isinstance(prod_no_db._code_provider._quota_guard, PostgresGlobalQuotaGuard)
    assert prod_no_db.is_configured is False

    # When db_manager.is_configured is True in production, PostgresGlobalQuotaGuard is enabled.
    monkeypatch.setattr(ep_mod, "db_manager", _DummyDb(configured=True))
    prod_with_db = build_execution_provider(
        Settings(
            app_env="production",
            sandbox_provider="sandboxapi",
            sandboxapi_api_key=SecretStr("k"),
            sandboxapi_enabled=True,
        )
    )
    assert isinstance(prod_with_db, RoutedExecutionProvider)
    assert isinstance(prod_with_db._code_provider, SandboxApiProvider)
    assert isinstance(prod_with_db._code_provider._quota_guard, PostgresGlobalQuotaGuard)
    assert prod_with_db.is_configured is True

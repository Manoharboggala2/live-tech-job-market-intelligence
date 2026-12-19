"""Comprehensive tests for Phase 4 Sandbox Execution & Automated Evaluation Engine."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.api.auth import get_auth_service
from app.api.weekly_missions import get_weekly_missions_service
from app.core.config import Settings
from app.main import create_app
from app.models.weekly_missions import CreateSubmissionRequest
from app.services.auth import AuthService
from app.services.execution_evaluator import evaluate_code_execution, evaluate_sql_execution
from app.services.execution_provider import (
    CodeExecutionRequest,
    ExecutionCaseOutcome,
    ExecutionResult,
    MockExecutionProvider,
    RemoteSandboxHttpProvider,
    ResourceLimits,
    SandboxProviderUnavailableError,
    UnconfiguredExecutionProvider,
)
from app.services.sql_safety import UnsafeSqlQueryError, validate_learner_sql
from app.services.weekly_missions import (
    InvalidWeeklyMissionInputError,
    WeeklyMissionsService,
    execution_rate_limiter,
)
from tests.test_auth_api import _InMemoryAuthRepo
from tests.test_weekly_missions_api import _InMemoryWeeklyMissionsRepo


def _client_with_provider(
    *,
    sandbox_provider: str = "mock",
    rate_limit_max: int = 10,
):
    execution_rate_limiter.clear()
    settings = Settings(
        jwt_secret_key="test-secret-key-for-execution-engine-1234",
        sandbox_provider=sandbox_provider,  # type: ignore[arg-type]
        execution_rate_limit_max_attempts=rate_limit_max,
    )
    auth_repo = _InMemoryAuthRepo()
    missions_repo = _InMemoryWeeklyMissionsRepo()
    # Enrich in-memory templates with hidden tests and SQL expected rows
    for t in missions_repo.templates:
        if t["slug"] == "dsa-py-two-sum":
            t["evaluation_config"] = {
                "language": "python",
                "supported_languages": ["python", "javascript", "java"],
                "pass_score": 100,
                "hidden_tests": [
                    {"id": "h1", "input": {"nums": [2, 7], "target": 9}, "expected": [0, 1]},
                    {"id": "h2", "input": {"nums": [3, 3], "target": 6}, "expected": [0, 1]},
                ],
            }
    missions_repo.templates.append(
        {
            "template_id": uuid.UUID("30000000-0000-0000-0000-000000000006"),
            "slug": "db-pg-joins-test",
            "category_slug": "databases",
            "category_name": "Databases",
            "technology_id": missions_repo.tech_pg,
            "technology_slug": "postgresql",
            "technology_name": "PostgreSQL",
            "canonical_skill_id": 7,
            "title": "PostgreSQL Joins Practice",
            "description": "LEFT JOIN practice.",
            "mission_type": "sql",
            "difficulty": "beginner",
            "estimated_minutes": 20,
            "learning_objectives": ["LEFT JOIN"],
            "prerequisites": ["SELECT"],
            "instructions_md": "Write a LEFT JOIN query.",
            "hints": ["Use LEFT JOIN"],
            "resources": ["https://www.postgresql.org/docs/"],
            "acceptance_criteria": ["Matches expected rows"],
            "evaluation_mode": "deferred_sandbox",
            "evaluation_config": {
                "dialect": "postgresql",
                "dataset": "jobs_sample_v1",
                "pass_score": 100,
                "ordered": False,
                "expected_columns": ["job_id", "company_name", "skill_count"],
                "expected_rows": [
                    {"job_id": 1, "company_name": "Acme", "skill_count": 3},
                    {"job_id": 2, "company_name": "Beta", "skill_count": 0},
                ],
            },
            "is_weekly_project": False,
        }
    )

    from app.services.execution_provider import build_execution_provider

    provider = build_execution_provider(settings)
    app = create_app()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(auth_repo, settings)
    app.dependency_overrides[get_weekly_missions_service] = lambda: WeeklyMissionsService(
        missions_repo, settings, execution_provider=provider
    )
    return TestClient(app), missions_repo


def _register(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": "StrongPassword!123"},
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_sql_safety_rejects_dangerous_operations_and_allows_select_cte() -> None:
    assert validate_learner_sql("SELECT job_id FROM jobs;", dialect="postgresql") == "SELECT job_id FROM jobs"
    assert validate_learner_sql("WITH cte AS (SELECT 1) SELECT * FROM cte", dialect="mysql").startswith("WITH")

    for bad_sql in [
        "DROP TABLE job_postings",
        "DELETE FROM users",
        "SELECT pg_sleep(10)",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT 1; DROP TABLE users",
        "SELECT * FROM mysql.user INTO OUTFILE '/tmp/x'",
        "SELECT * FROM pg_catalog.pg_tables",
        "SELECT * FROM information_schema.tables",
    ]:
        with pytest.raises(UnsafeSqlQueryError):
            validate_learner_sql(bad_sql, dialect="postgresql")


@pytest.mark.anyio
async def test_execution_provider_isolation_defaults_and_unconfigured_guard() -> None:
    limits = ResourceLimits()
    assert limits.network_enabled is False

    unconfigured = UnconfiguredExecutionProvider()
    assert unconfigured.is_configured is False
    with pytest.raises(SandboxProviderUnavailableError):
        await unconfigured.submit_code(
            CodeExecutionRequest(
                submission_ref="ref1",
                language="python",
                source_code="print(1)",
                test_cases=[],
            )
        )

    remote = RemoteSandboxHttpProvider(base_url="", api_key="")
    assert remote.is_configured is False

    from app.services.execution_provider import build_execution_provider

    with pytest.raises(RuntimeError, match="cannot be enabled in production"):
        build_execution_provider(
            Settings(app_env="production", sandbox_provider="mock")
        )


def test_evaluators_protect_hidden_tests_and_handle_infra_errors_without_penalty() -> None:
    cfg = {
        "pass_score": 100,
        "hidden_tests": [
            {"id": "h1", "input": [1, 2], "expected": 3},
            {"id": "h2", "input": [2, 3], "expected": 5},
        ],
    }
    infra = evaluate_code_execution(
        result=ExecutionResult(
            job_id="j1",
            provider="mock",
            status="infrastructure_error",
            error_detail="internal host ip 10.0.0.5",
        ),
        config=cfg,
    )
    assert infra.evaluation_status == "error"
    assert infra.assignment_status == "in_progress"
    assert infra.evidence_level is None
    assert "10.0.0.5" not in str(infra.feedback)

    partial = evaluate_code_execution(
        result=ExecutionResult(
            job_id="j2",
            provider="mock",
            status="failed",
            case_outcomes=[
                ExecutionCaseOutcome(case_index=1, passed=True, category="passed"),
                ExecutionCaseOutcome(case_index=2, passed=False, category="wrong_answer"),
            ],
        ),
        config=cfg,
    )
    assert partial.score == 50.0
    assert "expected" not in str(partial.feedback)

    sql_mismatch = evaluate_sql_execution(
        result=ExecutionResult(
            job_id="j3",
            provider="mock",
            status="passed",
            sql_columns=["wrong_col"],
            sql_rows=[{"wrong_col": 1}],
        ),
        config={"expected_columns": ["job_id", "company_name"], "expected_rows": [{"job_id": 99, "company_name": "SecretCorp"}]},
    )
    assert sql_mismatch.evaluation_status == "failed"
    assert "SecretCorp" not in str(sql_mismatch.feedback)


@pytest.mark.parametrize(
    "config",
    [
        {"language": "javascript"},
        {"language": "javascript", "hidden_tests": []},
        {"language": "javascript", "hidden_tests": [{"input": {"s": "a"}}]},
    ],
)
def test_code_evaluator_rejects_missing_or_invalid_test_cases(config: dict) -> None:
    outcome = evaluate_code_execution(
        result=ExecutionResult(job_id="j-empty", provider="mock", status="passed"),
        config=config,
    )

    assert outcome.evaluation_status == "failed"
    assert outcome.assignment_status == "in_progress"
    assert outcome.score == 0.0
    assert outcome.evidence_level is None
    assert outcome.feedback["passed_cases"] == 0
    assert outcome.feedback["total_cases"] == 0


def test_code_evaluator_handles_runtime_errors_and_requires_all_expected_cases() -> None:
    cases = [
        {"input": {"s": "anagram", "t": "nagaram"}, "expected": True},
        {"input": {"s": "rat", "t": "car"}, "expected": False},
        {"input": {"s": "", "t": ""}, "expected": True},
        {"input": {"s": "a", "t": "a"}, "expected": True},
        {"input": {"s": "a", "t": "b"}, "expected": False},
    ]
    config = {"language": "javascript", "hidden_tests": cases, "pass_score": 100}

    runtime_error = evaluate_code_execution(
        result=ExecutionResult(
            job_id="j-runtime",
            provider="mock",
            status="failed",
            runtime_error="TypeError: isAnagram is not a function",
        ),
        config=config,
    )
    assert runtime_error.evaluation_status == "failed"
    assert runtime_error.score == 0.0
    assert runtime_error.evidence_level is None
    assert runtime_error.feedback["error_category"] == "runtime_error"

    incomplete = evaluate_code_execution(
        result=ExecutionResult(
            job_id="j-incomplete",
            provider="mock",
            status="passed",
            case_outcomes=[
                ExecutionCaseOutcome(case_index=1, passed=True, category="passed"),
            ],
        ),
        config=config,
    )
    assert incomplete.evaluation_status == "failed"
    assert incomplete.score == 20.0
    assert incomplete.feedback["total_cases"] == 5
    assert incomplete.evidence_level is None

    successful = evaluate_code_execution(
        result=ExecutionResult(
            job_id="j-success",
            provider="mock",
            status="passed",
            case_outcomes=[
                ExecutionCaseOutcome(case_index=index, passed=True, category="passed")
                for index in range(1, 6)
            ],
        ),
        config=config,
    )
    assert successful.evaluation_status == "passed"
    assert successful.assignment_status == "verified"
    assert successful.score == 100.0
    assert successful.feedback["passed_cases"] == 5
    assert successful.feedback["total_cases"] == 5
    assert successful.evidence_level == "automated_verified"


@pytest.mark.anyio
async def test_code_submission_without_valid_tests_is_rejected_before_execution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import date
    import app.services.weekly_missions as wm_svc

    monkeypatch.setattr(wm_svc, "_today_utc", lambda: date(2026, 12, 14))
    repo = _InMemoryWeeklyMissionsRepo()
    provider = MockExecutionProvider()
    settings = Settings(sandbox_provider="mock")
    service = WeeklyMissionsService(repo, settings, execution_provider=provider)
    user_id = uuid.uuid4()
    plan = await service.generate_weekly_plan(user_id)
    assignment = next(a for a in plan.assignments if a.slug == "dsa-py-two-sum")
    repo.assignments[assignment.assignment_id]["evaluation_config"]["hidden_tests"] = []

    with pytest.raises(InvalidWeeklyMissionInputError, match="requires non-empty 'hidden_tests'"):
        await service.create_submission(
            user_id,
            assignment.assignment_id,
            CreateSubmissionRequest(
                submission_type="code",
                payload={"language": "python", "code": "def two_sum(nums, target): return [0, 1]"},
            ),
        )

    assert repo.submissions == {}
    assert repo.assignments[assignment.assignment_id]["attempts_count"] == 0


def test_code_and_sql_async_polling_lifecycle_idempotency_and_isolation(monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import date
    import app.services.weekly_missions as wm_svc

    monkeypatch.setattr(wm_svc, "_today_utc", lambda: date(2026, 12, 14))
    client, _repo = _client_with_provider(sandbox_provider="mock")
    headers_a = _register(client, "execa@example.com")
    headers_b = _register(client, "execb@example.com")

    caps = client.get("/api/users/me/weekly-missions/execution/capabilities", headers=headers_a)
    assert caps.status_code == 200
    assert caps.json()["provider_configured"] is True

    plan = client.post("/api/users/me/weekly-missions/plan/generate", headers=headers_a).json()
    code_assign = next(a for a in plan["assignments"] if a["slug"] == "dsa-py-two-sum")
    sql_assign = next(a for a in plan["assignments"] if a["slug"] == "db-pg-joins-test")

    # Submit code with idempotency key -> queued (202)
    sub1 = client.post(
        f"/api/users/me/weekly-missions/assignments/{code_assign['assignment_id']}/submissions",
        headers=headers_a,
        json={
            "submission_type": "code",
            "payload": {"code": "def two_sum(nums, target): return (0, 1)", "language": "python"},
            "idempotency_key": "idem-key-1",
        },
    )
    assert sub1.status_code == 202
    sub_id = sub1.json()["submission"]["submission_id"]
    assert sub1.json()["submission"]["execution_status"] == "queued"

    # Re-sending same idempotency_key returns existing submission without duplicate execution
    sub_dup = client.post(
        f"/api/users/me/weekly-missions/assignments/{code_assign['assignment_id']}/submissions",
        headers=headers_a,
        json={
            "submission_type": "code",
            "payload": {"code": "def two_sum(nums, target): return (0, 1)", "language": "python"},
            "idempotency_key": "idem-key-1",
        },
    )
    assert sub_dup.status_code == 202
    assert sub_dup.json()["submission"]["submission_id"] == sub_id

    # Cross-user cannot poll User A's submission
    assert (
        client.get(
            f"/api/users/me/weekly-missions/submissions/{sub_id}/status",
            headers=headers_b,
        ).status_code
        == 404
    )

    # Simultaneous second execution while queued -> 409 Conflict
    concurrent_sub = client.post(
        f"/api/users/me/weekly-missions/assignments/{code_assign['assignment_id']}/submissions",
        headers=headers_a,
        json={
            "submission_type": "code",
            "payload": {"code": "def two_sum(nums, target): return (0, 1)", "language": "python"},
        },
    )
    assert concurrent_sub.status_code == 409

    # Poll 1: running
    poll1 = client.get(
        f"/api/users/me/weekly-missions/submissions/{sub_id}/status",
        headers=headers_a,
    )
    assert poll1.status_code == 200
    assert poll1.json()["submission"]["execution_status"] == "running"
    assert poll1.json()["evidence_recorded"] is False

    # Poll 2: passed -> verified + automated_verified evidence
    poll2 = client.get(
        f"/api/users/me/weekly-missions/submissions/{sub_id}/status",
        headers=headers_a,
    )
    assert poll2.status_code == 200
    assert poll2.json()["submission"]["execution_status"] == "passed"
    assert poll2.json()["assignment_status"] == "verified"
    assert poll2.json()["evidence_recorded"] is True
    assert poll2.json()["evidence_level"] == "automated_verified"

    # Unsafe SQL rejected at validation gate (422)
    bad_sql = client.post(
        f"/api/users/me/weekly-missions/assignments/{sql_assign['assignment_id']}/submissions",
        headers=headers_a,
        json={"submission_type": "sql", "payload": {"sql": "DROP TABLE job_postings"}},
    )
    assert bad_sql.status_code == 422

    # Valid SQL queued & polled to pass
    sql_sub = client.post(
        f"/api/users/me/weekly-missions/assignments/{sql_assign['assignment_id']}/submissions",
        headers=headers_a,
        json={"submission_type": "sql", "payload": {"sql": "SELECT job_id, company_name, 0 AS skill_count FROM jobs"}},
    )
    assert sql_sub.status_code == 202
    sql_poll = client.get(
        f"/api/users/me/weekly-missions/submissions/{sql_sub.json()['submission']['submission_id']}/status",
        headers=headers_a,
    )
    assert sql_poll.status_code == 200
    assert sql_poll.json()["submission"]["execution_status"] == "passed"


def test_unconfigured_provider_returns_503_and_rate_limit_returns_429(monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import date
    import app.services.weekly_missions as wm_svc

    monkeypatch.setattr(wm_svc, "_today_utc", lambda: date(2026, 12, 14))
    client, _repo = _client_with_provider(sandbox_provider="none")
    headers = _register(client, "unconf@example.com")
    caps = client.get("/api/users/me/weekly-missions/execution/capabilities", headers=headers)
    assert caps.json()["provider_configured"] is False

    plan = client.post("/api/users/me/weekly-missions/plan/generate", headers=headers).json()
    code_assign = next(a for a in plan["assignments"] if a["slug"] == "dsa-py-two-sum")
    resp = client.post(
        f"/api/users/me/weekly-missions/assignments/{code_assign['assignment_id']}/submissions",
        headers=headers,
        json={"submission_type": "code", "payload": {"code": "def f(): pass"}},
    )
    assert resp.status_code == 503

    # Rate limit test with mock provider
    rl_client, _ = _client_with_provider(sandbox_provider="mock", rate_limit_max=1)
    rl_headers = _register(rl_client, "rl@example.com")
    rl_plan = rl_client.post("/api/users/me/weekly-missions/plan/generate", headers=rl_headers).json()
    rl_assign = next(a for a in rl_plan["assignments"] if a["slug"] == "dsa-py-two-sum")
    first = rl_client.post(
        f"/api/users/me/weekly-missions/assignments/{rl_assign['assignment_id']}/submissions",
        headers=rl_headers,
        json={"submission_type": "code", "payload": {"code": "compile_error"}},
    )
    assert first.status_code == 202
    second = rl_client.post(
        f"/api/users/me/weekly-missions/assignments/{rl_assign['assignment_id']}/submissions",
        headers=rl_headers,
        json={"submission_type": "code", "payload": {"code": "compile_error"}},
    )
    assert second.status_code == 429


def test_concurrent_idempotent_submissions_dispatch_worker_once_and_recover_from_dispatch_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio
    from datetime import date
    import uuid
    import app.services.weekly_missions as wm_svc
    from app.models.weekly_missions import CreateSubmissionRequest
    from app.services.execution_provider import (
        ExecutionJobHandle,
        SandboxProviderUnavailableError,
    )
    from app.services.weekly_missions import WeeklyMissionsService
    from tests.test_weekly_missions_api import _InMemoryWeeklyMissionsRepo

    monkeypatch.setattr(wm_svc, "_today_utc", lambda: date(2026, 12, 14))
    repo = _InMemoryWeeklyMissionsRepo()

    class _CountingProvider:
        provider_name = "remote_http"
        is_configured = True

        def __init__(self) -> None:
            self.dispatch_calls: list[str | None] = []
            self.fail_next = False

        async def submit_code(self, req):
            if self.fail_next:
                raise SandboxProviderUnavailableError("Worker temporarily unreachable.")
            self.dispatch_calls.append(req.idempotency_key)
            return ExecutionJobHandle(
                job_id=f"job-{len(self.dispatch_calls)}",
                provider="remote_http",
                status="queued",
            )

        async def submit_sql(self, req):
            if self.fail_next:
                raise SandboxProviderUnavailableError("Worker temporarily unreachable.")
            self.dispatch_calls.append(req.idempotency_key)
            return ExecutionJobHandle(
                job_id=f"job-{len(self.dispatch_calls)}",
                provider="remote_http",
                status="queued",
            )

        async def poll_job(self, job_id: str):  # pragma: no cover
            raise NotImplementedError

    async def _run() -> None:
        provider = _CountingProvider()
        settings = Settings(
            sandbox_provider="remote_http",
            sandbox_api_url="http://127.0.0.1:8090",
            execution_rate_limit_max_attempts=50,
        )
        svc = WeeklyMissionsService(repository=repo, settings=settings, execution_provider=provider)
        uid = uuid.uuid4()
        plan = await svc.generate_weekly_plan(uid)
        code_assign = next(a for a in plan.assignments if a.slug == "dsa-py-two-sum")

        body = CreateSubmissionRequest(
            submission_type="code",
            payload={"code": "def two_sum(nums, target): return [0, 1]", "language": "python"},
            idempotency_key="concurrent-idem-1",
        )
        results = await asyncio.gather(
            *[svc.create_submission(uid, code_assign.assignment_id, body) for _ in range(10)]
        )

        assert len(provider.dispatch_calls) == 1
        assert provider.dispatch_calls[0] == "concurrent-idem-1"
        sub_ids = {r.submission.submission_id for r in results}
        assert len(sub_ids) == 1
        assert all(r.submission.execution_job_id == "job-1" for r in results)
        assert repo.assignments[code_assign.assignment_id]["attempts_count"] == 1
        assert repo.evidence == []

        uid2 = uuid.uuid4()
        plan2 = await svc.generate_weekly_plan(uid2)
        code_assign2 = next(a for a in plan2.assignments if a.slug == "dsa-py-two-sum")
        provider.fail_next = True
        with pytest.raises(SandboxProviderUnavailableError):
            await svc.create_submission(
                uid2,
                code_assign2.assignment_id,
                CreateSubmissionRequest(
                    submission_type="code",
                    payload={"code": "def two_sum(nums, target): return [0, 1]", "language": "python"},
                    idempotency_key="fail-key-1",
                ),
            )

        assert repo.assignments[code_assign2.assignment_id]["status"] == "in_progress"
        assert repo.evidence == []
        provider.fail_next = False
        retry_res = await svc.create_submission(
            uid2,
            code_assign2.assignment_id,
            CreateSubmissionRequest(
                submission_type="code",
                payload={"code": "def two_sum(nums, target): return [0, 1]", "language": "python"},
                idempotency_key="retry-key-2",
            ),
        )
        assert retry_res.submission.execution_job_id == "job-2"
        assert len(provider.dispatch_calls) == 2

    asyncio.run(_run())


def test_remote_http_provider_signs_hmac_and_maps_404_poll_to_infrastructure_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio
    import hashlib
    import hmac
    import httpx
    from pydantic import SecretStr
    from app.services.execution_provider import CodeExecutionRequest, build_execution_provider

    captured: list[tuple[str, dict[str, str], bytes]] = []

    class _FakeResp:
        def __init__(self, status_code: int, body: dict) -> None:
            self.status_code = status_code
            self._body = body

        def json(self) -> dict:
            return self._body

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url: str, content: bytes = b"", headers: dict | None = None, **kwargs):
            captured.append((url, dict(headers or {}), content))
            return _FakeResp(202, {"job_id": "job-hmac-1", "status": "queued"})

        async def get(self, url: str, headers: dict | None = None, **kwargs):
            captured.append((url, dict(headers or {}), b""))
            return _FakeResp(404, {"detail": "Sandbox job not found."})

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)

    settings = Settings(
        sandbox_provider="remote_http",
        sandbox_api_url="https://worker.example.invalid",
        sandbox_api_key=SecretStr("api-secret"),
        sandbox_hmac_secret=SecretStr("hmac-secret"),
    )
    provider = build_execution_provider(settings)

    async def _run() -> None:
        handle = await provider.submit_code(
            CodeExecutionRequest(
                submission_ref="a1:u1",
                language="python",
                source_code="def f(): return 1",
                test_cases=[],
                idempotency_key="hmac-idem-1",
            )
        )
        assert handle.job_id == "job-hmac-1"
        post_url, post_headers, post_body = captured[0]
        assert post_url == "https://worker.example.invalid/v1/jobs"
        assert post_headers["Authorization"] == "Bearer api-secret"
        ts = post_headers["X-Sandbox-Timestamp"]
        expected = hmac.new(b"hmac-secret", f"{ts}.".encode("utf-8") + post_body, hashlib.sha256).hexdigest()
        assert post_headers["X-Sandbox-Signature"] == expected
        assert b'"idempotency_key":"hmac-idem-1"' in post_body

        poll_res = await provider.poll_job("job-hmac-1")
        assert poll_res.status == "infrastructure_error"
        assert "not found" in (poll_res.error_detail or "").lower()

    asyncio.run(_run())


def test_remote_http_provider_error_mapping_for_401_422_429_503_and_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio
    import httpx
    from pydantic import SecretStr
    from app.services.execution_provider import (
        CodeExecutionRequest,
        SandboxProviderUnavailableError,
        build_execution_provider,
    )

    next_behavior: list[object] = []

    class _FakeResp:
        def __init__(self, status_code: int, body: dict) -> None:
            self.status_code = status_code
            self._body = body

        def json(self) -> dict:
            return self._body

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url: str, content: bytes = b"", headers: dict | None = None, **kwargs):
            item = next_behavior.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        async def get(self, url: str, headers: dict | None = None, **kwargs):
            item = next_behavior.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)

    settings = Settings(
        sandbox_provider="remote_http",
        sandbox_api_url="https://worker.example.invalid",
        sandbox_api_key=SecretStr("api-secret"),
    )
    provider = build_execution_provider(settings)
    req = CodeExecutionRequest(
        submission_ref="a1:u1",
        language="python",
        source_code="def f(): return 1",
        test_cases=[],
    )

    async def _run() -> None:
        for code in (401, 429, 503):
            next_behavior.append(_FakeResp(code, {"detail": "err"}))
            try:
                await provider.submit_code(req)
                raise AssertionError(f"Expected SandboxProviderUnavailableError for {code}")
            except SandboxProviderUnavailableError:
                pass

        next_behavior.append(httpx.ReadTimeout("timed out"))
        try:
            await provider.submit_code(req)
            raise AssertionError("Expected SandboxProviderUnavailableError for ReadTimeout")
        except SandboxProviderUnavailableError:
            pass

        next_behavior.append(_FakeResp(422, {"detail": "bad payload"}))
        try:
            await provider.submit_code(req)
            raise AssertionError("Expected ValueError for 422")
        except ValueError:
            pass

        next_behavior.append(httpx.ConnectError("unreachable"))
        poll_err = await provider.poll_job("job-1")
        assert poll_err.status == "infrastructure_error"

    asyncio.run(_run())

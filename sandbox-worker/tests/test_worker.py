"""Comprehensive unit, security, and API tests for the external sandbox worker."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.config import WorkerSettings, get_worker_settings
from app.executors.gvisor_runner import (
    ContainerExecResult,
    HardenedContainerRunner,
    RuntimeUnavailableError,
)
from app.executors.harness import parse_harness_output, prepare_code_workspace
from app.executors.sql_runner import (
    UnsupportedDatasetError,
    load_approved_dataset_sql,
    parse_tsv_result,
)
from app.main import create_worker_app
from app.models.jobs import ExecutionLimits
from app.security.sanitizer import sanitize_output
from app.security.sql_guard import UnsafeSqlError, validate_sql_query


class _FakeHardenedRunner(HardenedContainerRunner):
    def __init__(self, *, available: bool = True, handler=None) -> None:
        super().__init__(required_runtime="runsc")
        self._available = available
        self._handler = handler
        self.cleaned_workspaces: list[Path] = []

    async def is_runtime_available(self) -> bool:
        return self._available

    async def run_ephemeral(self, *, image, workspace_dir, command, limits):
        if not self._available:
            raise RuntimeUnavailableError("Required hardened runtime 'runsc' is unavailable.")
        if self._handler is not None:
            return await self._handler(image=image, workspace_dir=workspace_dir, command=command, limits=limits)
        return ContainerExecResult(
            exit_code=0,
            stdout='{"cases":[{"case_index":1,"passed":true,"category":"passed"}]}',
            stderr="",
            timed_out=False,
            duration_ms=25,
        )

    @staticmethod
    def cleanup_workspace(workspace_dir: Path) -> None:
        HardenedContainerRunner.cleanup_workspace(workspace_dir)


def _make_client(
    *,
    api_key: str = "worker-test-secret-123",
    hmac_secret: str | None = None,
    max_concurrent: int = 2,
    max_queue: int = 8,
    runner: HardenedContainerRunner | None = None,
):
    settings = WorkerSettings(
        sandbox_api_key=api_key,
        sandbox_hmac_secret=hmac_secret,
        max_concurrent_jobs=max_concurrent,
        max_queue_capacity=max_queue,
    )
    get_worker_settings.cache_clear()
    import app.security.auth as auth_mod

    auth_mod.get_worker_settings = lambda: settings  # type: ignore[assignment]
    app = create_worker_app(settings=settings, runner=runner or _FakeHardenedRunner())
    return TestClient(app)


def test_hardened_docker_flags_enforce_gvisor_no_net_nonroot_and_caps(tmp_path: Path) -> None:
    runner = HardenedContainerRunner(required_runtime="runsc")
    args = runner.build_docker_args(
        container_name="sb-test",
        image="python:3.11.11-alpine3.20",
        workspace_dir=tmp_path,
        command=["python3", "-I", "/work/_runner.py"],
        limits=ExecutionLimits(),
    )
    joined = " ".join(args)
    assert "--runtime=runsc" in joined
    assert "--network=none" in joined
    assert "--read-only" in joined
    assert "--cap-drop=ALL" in joined
    assert "--security-opt=no-new-privileges:true" in joined
    assert "--user=65534:65534" in joined
    assert "--pids-limit=16" in joined
    assert "--memory=128m" in joined
    assert "docker.sock" not in joined


def test_output_sanitizer_strips_host_paths_and_caps_bytes() -> None:
    msg, trunc = sanitize_output("Error in C:\\Users\\admin\\secret\\file.py", max_bytes=100)
    assert trunc is False
    assert "C:\\Users" not in (msg or "")
    assert "<sandbox>" in (msg or "")

    big, trunc2 = sanitize_output("A" * 500, max_bytes=100)
    assert trunc2 is True
    assert "truncated" in (big or "")


def test_sql_guard_and_approved_datasets() -> None:
    assert validate_sql_query("SELECT job_id FROM jobs;") == "SELECT job_id FROM jobs"
    for bad in [
        "DROP TABLE jobs",
        "SELECT 1; DELETE FROM jobs",
        "SELECT * FROM pg_catalog.pg_tables",
        "SELECT pg_sleep(5)",
        "\\! id",
        "\\. /etc/passwd",
    ]:
        with pytest.raises(UnsafeSqlError):
            validate_sql_query(bad)

    with pytest.raises(ValueError):
        WorkerSettings(sandbox_runtime="runc")  # type: ignore[arg-type]

    pg_sql = load_approved_dataset_sql("postgresql", "jobs_sample_v1")
    assert "Senior Backend Engineer" in pg_sql
    mysql_sql = load_approved_dataset_sql("mysql", "jobs_sample_v1")
    assert "CREATE DATABASE" in mysql_sql
    with pytest.raises(UnsupportedDatasetError):
        load_approved_dataset_sql("postgresql", "prod_neondb")

    cols, rows = parse_tsv_result("job_id\tcompany_name\tskill_count\n1\tAcme\t3\n2\tBeta\t0\n")
    assert cols == ["job_id", "company_name", "skill_count"]
    assert rows == [
        {"job_id": 1, "company_name": "Acme", "skill_count": 3},
        {"job_id": 2, "company_name": "Beta", "skill_count": 0},
    ]


def test_language_harnesses_and_output_parsing(tmp_path: Path) -> None:
    py_cmd = prepare_code_workspace(
        language="python",
        source_code="def two_sum(nums, target): return [0, 1]",
        test_cases=[{"input": {"nums": [2, 7], "target": 9}, "expected": [0, 1]}],
        workspace_dir=tmp_path / "py",
    )
    assert py_cmd[0] == "python3"
    assert (tmp_path / "py" / "_runner.py").exists()

    js_cmd = prepare_code_workspace(
        language="javascript",
        source_code="module.exports = (s, t) => true;",
        test_cases=[{"input": {"s": "anagram", "t": "nagaram"}, "expected": True}],
        workspace_dir=tmp_path / "js",
    )
    assert js_cmd[0] == "node"

    java_cmd = prepare_code_workspace(
        language="java",
        source_code="public class Solution { public static void main(String[] a){} }",
        test_cases=[],
        workspace_dir=tmp_path / "java",
    )
    assert "javac" in " ".join(java_cmd)

    c_err, r_err, cases = parse_harness_output(
        '{"cases":[{"case_index":1,"passed":false,"category":"wrong_answer"}]}',
        "",
    )
    assert c_err is None and r_err is None
    assert len(cases) == 1 and cases[0].passed is False


def test_worker_api_auth_hmac_idempotency_queue_saturation_and_fail_closed() -> None:
    with _make_client() as client:
        # Unauthenticated rejected
        assert client.post("/v1/jobs", json={"kind": "code", "submission_ref": "r1"}).status_code == 401
        assert (
            client.post(
                "/v1/jobs",
                headers={"Authorization": "Bearer wrong-key"},
                json={"kind": "code", "submission_ref": "r1"},
            ).status_code
            == 401
        )

        headers = {"Authorization": "Bearer worker-test-secret-123"}

        # Oversized request body -> 413
        oversized = {"kind": "code", "submission_ref": "r1", "language": "python", "source_code": "x" * 300_000}
        assert client.post("/v1/jobs", headers=headers, json=oversized).status_code == 413

        # Invalid language -> 422
        assert (
            client.post(
                "/v1/jobs",
                headers=headers,
                json={"kind": "code", "submission_ref": "r1", "language": "ruby", "source_code": "puts 1"},
            ).status_code
            == 422
        )

        # Idempotent submission
        body = {
            "kind": "code",
            "submission_ref": "assign1:user1",
            "idempotency_key": "idem-1",
            "language": "python",
            "source_code": "def f(x): return x",
            "test_cases": [{"input": 1, "expected": 1}],
        }
        r1 = client.post("/v1/jobs", headers=headers, json=body)
        r2 = client.post("/v1/jobs", headers=headers, json=body)
        assert r1.status_code == 202
        assert r2.status_code == 202
        assert r1.json()["job_id"] == r2.json()["job_id"]

        # Poll job result
        time.sleep(0.05)
        poll = client.get(f"/v1/jobs/{r1.json()['job_id']}", headers=headers)
        assert poll.status_code == 200
        assert poll.json()["status"] == "passed"
        assert poll.json()["case_outcomes"][0]["passed"] is True

        # Unknown job -> 404
        assert client.get("/v1/jobs/nonexistent-id", headers=headers).status_code == 404

    # Fail-closed when gVisor runtime is unavailable
    with _make_client(runner=_FakeHardenedRunner(available=False)) as fc_client:
        headers = {"Authorization": "Bearer worker-test-secret-123"}
        hz = fc_client.get("/healthz")
        assert hz.json()["runtime_available"] is False
        assert hz.json()["status"] == "degraded"

        resp = fc_client.post(
            "/v1/jobs",
            headers=headers,
            json={
                "kind": "code",
                "submission_ref": "assign2:user1",
                "language": "python",
                "source_code": "def f(): return 1",
                "test_cases": [],
            },
        )
        assert resp.status_code == 202
        time.sleep(0.05)
        poll = fc_client.get(f"/v1/jobs/{resp.json()['job_id']}", headers=headers)
        assert poll.json()["status"] == "infrastructure_error"

    # HMAC signature check
    with _make_client(hmac_secret="hmac-secret-xyz") as hmac_client:
        payload = json.dumps(
            {
                "kind": "code",
                "submission_ref": "assign3:user1",
                "language": "python",
                "source_code": "def f(): return 1",
                "test_cases": [],
            }
        ).encode("utf-8")
        ts = str(int(time.time()))
        sig = hmac.new(b"hmac-secret-xyz", f"{ts}.".encode("utf-8") + payload, hashlib.sha256).hexdigest()
        ok = hmac_client.post(
            "/v1/jobs",
            content=payload,
            headers={
                "Authorization": "Bearer worker-test-secret-123",
                "Content-Type": "application/json",
                "X-Sandbox-Timestamp": ts,
                "X-Sandbox-Signature": sig,
            },
        )
        assert ok.status_code == 202

        # Expired timestamp (>300s) and invalid HMAC signature must be rejected with 401
        stale_ts = str(int(time.time()) - 400)
        stale_sig = hmac.new(b"hmac-secret-xyz", f"{stale_ts}.".encode("utf-8") + payload, hashlib.sha256).hexdigest()
        expired = hmac_client.post(
            "/v1/jobs",
            content=payload,
            headers={
                "Authorization": "Bearer worker-test-secret-123",
                "Content-Type": "application/json",
                "X-Sandbox-Timestamp": stale_ts,
                "X-Sandbox-Signature": stale_sig,
            },
        )
        assert expired.status_code == 401
        bad_sig = hmac_client.post(
            "/v1/jobs",
            content=payload,
            headers={
                "Authorization": "Bearer worker-test-secret-123",
                "Content-Type": "application/json",
                "X-Sandbox-Timestamp": ts,
                "X-Sandbox-Signature": "0" * 64,
            },
        )
        assert bad_sig.status_code == 401


@pytest.mark.asyncio
async def test_sqlite_state_store_recovers_interrupted_and_queued_jobs_and_preserves_idempotency(
    tmp_path: Path,
) -> None:
    import asyncio
    from app.models.jobs import CreateJobRequest
    from app.services.job_queue import SandboxJobManager
    from app.services.state_store import SqliteJobStateStore

    db_file = tmp_path / "worker_state.db"
    settings = WorkerSettings(
        sandbox_api_key="worker-test-secret-123",
        sandbox_state_db_path=str(db_file),
    )

    store1 = SqliteJobStateStore(db_file)
    # Simulate an interrupted 'running' job and a still-'queued' job from a crashed worker
    req_running = CreateJobRequest(
        kind="code",
        submission_ref="a1:u1",
        idempotency_key="k-running",
        language="python",
        source_code="def f(): return 1",
    )
    req_queued = CreateJobRequest(
        kind="code",
        submission_ref="a2:u1",
        idempotency_key="k-queued",
        language="python",
        source_code="def f(): return 2",
    )
    store1.insert_queued("job-running-crash", req_running)
    store1.mark_running("job-running-crash")
    store1.insert_queued("job-queued-survive", req_queued)

    # Restarted manager recovers both
    mgr2 = SandboxJobManager(settings, runner=_FakeHardenedRunner(available=True))
    await mgr2.start()
    try:
        # Wait briefly for re-enqueued job to complete
        for _ in range(20):
            q_res = mgr2.get_job("job-queued-survive")
            if q_res is not None and q_res.status == "passed":
                break
            await asyncio.sleep(0.05)

        crashed_res = mgr2.get_job("job-running-crash")
        assert crashed_res is not None
        assert crashed_res.status == "infrastructure_error"
        assert "restarted" in (crashed_res.error_detail or "").lower()

        survived_res = mgr2.get_job("job-queued-survive")
        assert survived_res is not None
        assert survived_res.status == "passed"

        # Duplicate idempotency_key after restart returns original job_id
        dup = await mgr2.enqueue(req_queued)
        assert dup.job_id == "job-queued-survive"
    finally:
        await mgr2.stop()

"""Hardened ephemeral container runner requiring gVisor (runsc) isolation."""

from __future__ import annotations

import asyncio
import json
import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.models.jobs import ExecutionLimits


class RuntimeUnavailableError(RuntimeError):
    """Raised when the required hardened isolation runtime (gVisor) is unavailable."""


@dataclass(frozen=True, slots=True)
class ContainerExecResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool
    duration_ms: int


class HardenedContainerRunner:
    """Runs ephemeral, network-disabled, non-root containers with strict gVisor isolation."""

    def __init__(self, *, required_runtime: str = "runsc", enable_pids_limit: bool = True) -> None:
        self._runtime = required_runtime
        self._enable_pids_limit = enable_pids_limit

    async def is_runtime_available(self) -> bool:
        """Verify Docker daemon is reachable and required isolation runtime is registered."""
        try:
            proc = await asyncio.create_subprocess_exec(
                "docker",
                "info",
                "--format",
                "{{json .Runtimes}}",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=3.0)
            if proc.returncode != 0:
                return False
            runtimes = json.loads(stdout.decode("utf-8", errors="replace") or "{}")
            return isinstance(runtimes, dict) and self._runtime in runtimes
        except (OSError, asyncio.TimeoutError, json.JSONDecodeError):
            return False

    def build_docker_args(
        self,
        *,
        container_name: str,
        image: str,
        workspace_dir: Path,
        command: list[str],
        limits: ExecutionLimits,
        read_only_root: bool = True,
        user_flag: str = "65534:65534",
        tmpfs_size_mb: int = 32,
        fsize_limit_bytes: int = 1_048_576,
    ) -> list[str]:
        """Construct hardened container arguments without privileges, network, or host mounts."""
        args = [
            "docker",
            "run",
            f"--runtime={self._runtime}",
            "--name",
            container_name,
            "--rm",
            "--network=none",
            f"--user={user_flag}",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true",
            *(
                [f"--pids-limit={limits.max_processes}"]
                if self._enable_pids_limit
                else []
            ),
            f"--memory={limits.memory_mb}m",
            f"--memory-swap={limits.memory_mb}m",
            f"--cpus={limits.cpu_seconds}",
            f"--ulimit=fsize={fsize_limit_bytes}:{fsize_limit_bytes}",
            f"--ulimit=nproc={limits.max_processes}:{limits.max_processes}",
            f"--tmpfs=/tmp:rw,noexec,nosuid,size={tmpfs_size_mb}m",
            "-v",
            f"{workspace_dir.resolve()}:/work:ro",
            "-w",
            "/work",
        ]
        if read_only_root:
            args.append("--read-only")
        args.append(image)
        args.extend(command)
        return args

    async def run_ephemeral(
        self,
        *,
        image: str,
        workspace_dir: Path,
        command: list[str],
        limits: ExecutionLimits,
        tmpfs_size_mb: int = 32,
        fsize_limit_bytes: int = 1_048_576,
    ) -> ContainerExecResult:
        """Execute a command inside a fresh gVisor container; fail closed if unavailable."""
        if not await self.is_runtime_available():
            raise RuntimeUnavailableError(
                f"Required hardened runtime '{self._runtime}' is unavailable. Refusing unisolated execution."
            )

        container_name = f"sb-{uuid.uuid4().hex[:12]}"
        cmd = self.build_docker_args(
            container_name=container_name,
            image=image,
            workspace_dir=workspace_dir,
            command=command,
            limits=limits,
            tmpfs_size_mb=tmpfs_size_mb,
            fsize_limit_bytes=fsize_limit_bytes,
        )
        start = time.perf_counter()
        timed_out = False
        max_capture = limits.max_output_bytes + 4096
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout_b, stderr_b = await asyncio.wait_for(
                asyncio.gather(
                    self._read_bounded(proc.stdout, max_capture),
                    self._read_bounded(proc.stderr, max_capture),
                ),
                timeout=limits.timeout_seconds,
            )
            await asyncio.wait_for(proc.wait(), timeout=1.0)
            exit_code = proc.returncode if proc.returncode is not None else 1
        except asyncio.TimeoutError:
            timed_out = True
            exit_code = 124
            await self._force_remove_container(container_name)
            try:
                proc.kill()
                await proc.wait()
            except ProcessLookupError:
                pass
            stdout_b, stderr_b = b"", b"Execution timed out."
        finally:
            if timed_out:
                await self._force_remove_container(container_name)

        duration_ms = int((time.perf_counter() - start) * 1000)
        return ContainerExecResult(
            exit_code=exit_code,
            stdout=stdout_b.decode("utf-8", errors="replace"),
            stderr=stderr_b.decode("utf-8", errors="replace"),
            timed_out=timed_out,
            duration_ms=duration_ms,
        )

    @staticmethod
    async def _read_bounded(stream: asyncio.StreamReader | None, limit: int) -> bytes:
        if stream is None:
            return b""
        chunks: list[bytes] = []
        total = 0
        while total < limit:
            chunk = await stream.read(min(4096, limit - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        # Drain any remaining bytes so the container process never deadlocks on a full pipe.
        while True:
            discard = await stream.read(4096)
            if not discard:
                break
        return b"".join(chunks)

    @staticmethod
    async def _force_remove_container(container_name: str) -> None:
        try:
            rm_proc = await asyncio.create_subprocess_exec(
                "docker",
                "rm",
                "-f",
                container_name,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait_for(rm_proc.communicate(), timeout=2.0)
        except (OSError, asyncio.TimeoutError):
            pass

    @staticmethod
    def cleanup_workspace(workspace_dir: Path) -> None:
        shutil.rmtree(workspace_dir, ignore_errors=True)

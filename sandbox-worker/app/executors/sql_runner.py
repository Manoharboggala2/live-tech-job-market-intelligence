"""Disposable mission-specific SQL sandbox executor for PostgreSQL and MySQL."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.executors.gvisor_runner import HardenedContainerRunner
from app.models.jobs import ExecutionLimits
from app.security.sql_guard import validate_sql_query

ALLOWED_DATASETS = {"jobs_sample_v1"}
_RUNTIMES_DIR = Path(__file__).resolve().parents[2] / "runtimes"


class UnsupportedDatasetError(ValueError):
    """Raised when an unknown or unapproved SQL mission dataset is requested."""


def load_approved_dataset_sql(dialect: str, dataset: str) -> str:
    if dataset not in ALLOWED_DATASETS:
        raise UnsupportedDatasetError(f"Unapproved SQL dataset: '{dataset}'.")
    dataset_path = _RUNTIMES_DIR / dialect / f"{dataset}.sql"
    if not dataset_path.exists():
        raise UnsupportedDatasetError(f"Dataset fixture missing for {dialect}/{dataset}.")
    return dataset_path.read_text(encoding="utf-8")


async def execute_disposable_sql(
    *,
    runner: HardenedContainerRunner,
    image: str,
    dialect: str,
    dataset: str,
    query: str,
    workspace_dir: Path,
    limits: ExecutionLimits,
    max_rows: int = 100,
    startup_timeout_seconds: float = 20.0,
    max_job_timeout_seconds: float = 35.0,
) -> tuple[list[str], list[dict[str, Any]], str | None, bool, int]:
    """Provision an ephemeral database container, load synthetic dataset, run read-only SQL, and destroy."""
    safe_query = validate_sql_query(query)
    dataset_sql = load_approved_dataset_sql(dialect, dataset)

    workspace_dir.mkdir(parents=True, exist_ok=True)
    (workspace_dir / "dataset.sql").write_text(dataset_sql, encoding="utf-8")
    (workspace_dir / "query.sql").write_text(safe_query, encoding="utf-8")
    workspace_dir.chmod(0o755)
    (workspace_dir / "dataset.sql").chmod(0o644)
    (workspace_dir / "query.sql").chmod(0o644)

    query_timeout_s = max(1.0, float(limits.timeout_seconds))
    overall_deadline_s = min(startup_timeout_seconds + query_timeout_s, max_job_timeout_seconds)

    if dialect == "postgresql":
        timeout_ms = int(query_timeout_s * 1000)
        cmd = [
            "sh",
            "-c",
            (
                "initdb -D /tmp/pgdata >/dev/null 2>&1 && "
                "pg_ctl -D /tmp/pgdata -o '-k /tmp -p 5432' -l /tmp/pg.log start >/dev/null && "
                "psql --no-psqlrc -h /tmp -d postgres -v ON_ERROR_STOP=1 -f /work/dataset.sql >/dev/null && "
                "psql --no-psqlrc -h /tmp -d postgres -v ON_ERROR_STOP=1 -c "
                "\"CREATE ROLE learner LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE; "
                "GRANT USAGE ON SCHEMA public TO learner; "
                "GRANT SELECT ON ALL TABLES IN SCHEMA public TO learner;\" >/dev/null && "
                f"PGOPTIONS='-c statement_timeout={timeout_ms}' "
                f"timeout {int(query_timeout_s + 1)} "
                "psql --no-psqlrc -h /tmp -U learner -d postgres -v ON_ERROR_STOP=1 -A -F '\t' -f /work/query.sql"
            ),
        ]
        sql_limits = limits.model_copy(
            update={
                "timeout_seconds": overall_deadline_s,
                "max_processes": max(limits.max_processes, 32),
                "memory_mb": max(limits.memory_mb, 256),
            }
        )
        tmpfs_mb = 128
        fsize_bytes = 67_108_864
    else:
        cmd = [
            "sh",
            "-c",
            (
                "mkdir -p /tmp/mydata /tmp/mytmp && "
                "mysqld --initialize-insecure --datadir=/tmp/mydata --tmpdir=/tmp/mytmp --innodb-use-native-aio=0 >/dev/null 2>&1 && "
                "mysqld --datadir=/tmp/mydata --tmpdir=/tmp/mytmp --socket=/tmp/mysql.sock --pid-file=/tmp/mysqld.pid "
                "--skip-networking --innodb-use-native-aio=0 --mysqlx=0 --performance-schema=0 --log-error=/tmp/mysql.log & "
                "for i in $(seq 1 60); do mysqladmin --socket=/tmp/mysql.sock ping >/dev/null 2>&1 && break; sleep 0.25; done && "
                "mysql -u root --socket=/tmp/mysql.sock < /work/dataset.sql >/dev/null && "
                "mysql -u root --socket=/tmp/mysql.sock -e "
                "\"CREATE USER 'learner'@'localhost'; GRANT SELECT ON mission_db.* TO 'learner'@'localhost';\" >/dev/null && "
                f"timeout {int(query_timeout_s + 1)} "
                "mysql -u learner --socket=/tmp/mysql.sock --database=mission_db --batch < /work/query.sql"
            ),
        ]
        sql_limits = limits.model_copy(
            update={
                "timeout_seconds": overall_deadline_s,
                "max_processes": max(limits.max_processes, 64),
                "memory_mb": max(limits.memory_mb, 512),
            }
        )
        tmpfs_mb = 256
        fsize_bytes = 134_217_728

    res = await runner.run_ephemeral(
        image=image,
        workspace_dir=workspace_dir,
        command=cmd,
        limits=sql_limits,
        tmpfs_size_mb=tmpfs_mb,
        fsize_limit_bytes=fsize_bytes,
    )
    if res.timed_out or res.exit_code == 124:
        return [], [], "SQL query exceeded execution timeout.", True, res.duration_ms
    if res.exit_code != 0:
        err_msg = res.stderr.strip() or "SQL execution failed."
        if "canceling statement due to statement timeout" in err_msg.lower():
            return [], [], "SQL query exceeded execution timeout.", True, res.duration_ms
        return [], [], err_msg, False, res.duration_ms

    columns, rows = parse_tsv_result(res.stdout, max_rows=max_rows)
    return columns, rows, None, False, res.duration_ms


def parse_tsv_result(stdout: str, *, max_rows: int = 100) -> tuple[list[str], list[dict[str, Any]]]:
    """Parse bounded TSV output from psql/mysql batch execution."""
    lines = [ln for ln in stdout.splitlines() if ln.strip() and not ln.startswith("SET")]
    if not lines:
        return [], []
    headers = [h.strip() for h in lines[0].split("\t")]
    rows: list[dict[str, Any]] = []
    for line in lines[1 : 1 + max_rows]:
        if line.startswith("(") and line.endswith(")"):
            continue
        vals = line.split("\t")
        row: dict[str, Any] = {}
        for col, raw in zip(headers, vals):
            row[col] = _coerce_scalar(raw)
        rows.append(row)
    return headers, rows


def _coerce_scalar(raw: str) -> Any:
    if raw in {"NULL", "\\N", ""}:
        return None
    try:
        return int(raw)
    except ValueError:
        pass
    try:
        return float(raw)
    except ValueError:
        return raw

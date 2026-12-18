"""Zero-cost SQLite WAL state store for durable sandbox worker job recovery."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from app.models.jobs import CaseOutcome, CreateJobRequest, ExecutionStatus


class SqliteJobStateStore:
    """Persists worker job states and idempotency keys in a local SQLite WAL database."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS worker_jobs (
                    job_id TEXT PRIMARY KEY,
                    submission_ref TEXT NOT NULL,
                    idempotency_key TEXT,
                    status TEXT NOT NULL,
                    request_json TEXT,
                    compile_error TEXT,
                    runtime_error TEXT,
                    stdout_truncated INTEGER NOT NULL DEFAULT 0,
                    case_outcomes_json TEXT NOT NULL DEFAULT '[]',
                    sql_columns_json TEXT NOT NULL DEFAULT '[]',
                    sql_rows_json TEXT NOT NULL DEFAULT '[]',
                    execution_ms INTEGER,
                    error_detail TEXT,
                    created_at REAL NOT NULL DEFAULT (unixepoch('now')),
                    updated_at REAL NOT NULL DEFAULT (unixepoch('now'))
                )
                """
            )
            conn.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS uq_worker_jobs_idem
                ON worker_jobs (submission_ref, idempotency_key)
                WHERE idempotency_key IS NOT NULL
                """
            )

    def get_job_id_by_idempotency(self, submission_ref: str, idempotency_key: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT job_id FROM worker_jobs
                WHERE submission_ref = ? AND idempotency_key = ?
                """,
                (submission_ref, idempotency_key),
            ).fetchone()
            return str(row["job_id"]) if row is not None else None

    def insert_queued(self, job_id: str, req: CreateJobRequest) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO worker_jobs (job_id, submission_ref, idempotency_key, status, request_json)
                VALUES (?, ?, ?, 'queued', ?)
                """,
                (job_id, req.submission_ref, req.idempotency_key, req.model_dump_json()),
            )

    def mark_running(self, job_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE worker_jobs
                SET status = 'running',
                    request_json = NULL,
                    updated_at = unixepoch('now')
                WHERE job_id = ?
                """,
                (job_id,),
            )

    def save_outcome(
        self,
        *,
        job_id: str,
        status: ExecutionStatus,
        compile_error: str | None = None,
        runtime_error: str | None = None,
        stdout_truncated: bool = False,
        case_outcomes: list[CaseOutcome] | None = None,
        sql_columns: list[str] | None = None,
        sql_rows: list[dict[str, Any]] | None = None,
        execution_ms: int | None = None,
        error_detail: str | None = None,
    ) -> None:
        outcomes_json = json.dumps([c.model_dump() for c in (case_outcomes or [])])
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE worker_jobs
                SET status = ?,
                    request_json = NULL,
                    compile_error = ?,
                    runtime_error = ?,
                    stdout_truncated = ?,
                    case_outcomes_json = ?,
                    sql_columns_json = ?,
                    sql_rows_json = ?,
                    execution_ms = ?,
                    error_detail = ?,
                    updated_at = unixepoch('now')
                WHERE job_id = ?
                """,
                (
                    status,
                    compile_error,
                    runtime_error,
                    1 if stdout_truncated else 0,
                    outcomes_json,
                    json.dumps(sql_columns or []),
                    json.dumps(sql_rows or []),
                    execution_ms,
                    error_detail,
                    job_id,
                ),
            )

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM worker_jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            return dict(row) if row is not None else None

    def recover_on_startup(self) -> list[tuple[str, CreateJobRequest]]:
        """Mark interrupted 'running' jobs as infrastructure_error and return 'queued' jobs to re-enqueue."""
        requeue: list[tuple[str, CreateJobRequest]] = []
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE worker_jobs
                SET status = 'infrastructure_error',
                    request_json = NULL,
                    error_detail = 'Worker restarted while job was executing. Safe to retry.',
                    updated_at = unixepoch('now')
                WHERE status = 'running'
                """
            )
            rows = conn.execute(
                """
                SELECT job_id, request_json
                FROM worker_jobs
                WHERE status = 'queued' AND request_json IS NOT NULL
                ORDER BY created_at ASC
                """
            ).fetchall()
            for r in rows:
                try:
                    req = CreateJobRequest.model_validate_json(str(r["request_json"]))
                    requeue.append((str(r["job_id"]), req))
                except Exception:
                    conn.execute(
                        """
                        UPDATE worker_jobs
                        SET status = 'infrastructure_error',
                            request_json = NULL,
                            error_detail = 'Recovered job payload was invalid. Safe to retry.',
                            updated_at = unixepoch('now')
                        WHERE job_id = ?
                        """,
                        (str(r["job_id"]),),
                    )
        return requeue

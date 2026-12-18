"""Configuration for the isolated external sandbox execution worker."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerSettings(BaseSettings):
    """Worker settings; intentionally excludes any main-app DATABASE_URL."""

    model_config = SettingsConfigDict(
        env_file=(".env",),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    worker_env: str = Field(default="development")
    worker_host: str = Field(default="127.0.0.1")
    worker_port: int = Field(default=8090, ge=1, le=65535)

    # Service-to-service authentication credential (never logged)
    sandbox_api_key: SecretStr = Field(default=SecretStr(""))
    sandbox_hmac_secret: SecretStr | None = Field(default=None)

    # Isolation runtime (only hardened runtimes allowed; never 'runc')
    sandbox_runtime: Literal["runsc", "kata-runtime"] = Field(default="runsc")
    sandbox_enable_pids_limit: bool = Field(default=True)
    sandbox_state_db_path: str | None = Field(default=None)

    # Bounded queue & resource ceilings
    max_concurrent_jobs: int = Field(default=4, ge=1, le=32)
    max_queue_capacity: int = Field(default=32, ge=1, le=256)
    max_retained_jobs: int = Field(default=1000, ge=50, le=10_000)
    max_request_bytes: int = Field(default=262_144, ge=4096, le=1_048_576)
    max_source_bytes: int = Field(default=50_000, ge=1024, le=200_000)
    max_sql_bytes: int = Field(default=20_000, ge=512, le=50_000)
    default_timeout_seconds: float = Field(default=5.0, ge=1.0, le=30.0)
    default_memory_mb: int = Field(default=128, ge=32, le=512)
    default_cpu_seconds: float = Field(default=2.0, ge=0.5, le=10.0)
    default_max_processes: int = Field(default=16, ge=4, le=64)
    default_max_output_bytes: int = Field(default=16_384, ge=1024, le=65_536)
    max_sql_rows: int = Field(default=100, ge=1, le=500)
    sql_startup_timeout_seconds: float = Field(default=20.0, ge=5.0, le=30.0)
    sql_max_job_timeout_seconds: float = Field(default=35.0, ge=10.0, le=60.0)

    # Pinned runtime container images
    python_image: str = Field(default="python:3.11.11-alpine3.20")
    javascript_image: str = Field(default="node:20.18.1-alpine3.20")
    java_image: str = Field(default="eclipse-temurin:17.0.13_11-jdk-alpine")
    postgres_image: str = Field(default="postgres:16.6-alpine3.20")
    mysql_image: str = Field(default="mysql:8.0.40")


@lru_cache
def get_worker_settings() -> WorkerSettings:
    return WorkerSettings()

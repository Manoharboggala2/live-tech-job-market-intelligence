"""Application settings loaded from environment variables."""

from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized backend configuration backed by environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Live Tech Job Market & Skill-Gap Intelligence API"
    app_env: str = Field(default="development")
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(
        default=8000,
        ge=1,
        le=65535,
        validation_alias=AliasChoices("API_PORT", "PORT"),
    )
    cors_origins: str = Field(default="http://localhost:5173")

    # Stored as SecretStr so credentials never leak in repr(), logs, or tracebacks
    database_url: SecretStr | None = Field(default=None)

    db_pool_min_size: int = Field(default=1, ge=1, le=20)
    db_pool_max_size: int = Field(default=5, ge=1, le=50)
    db_connect_timeout_seconds: int = Field(default=10, ge=1, le=60)
    db_pool_wait_timeout_seconds: float = Field(default=15.0, ge=1.0, le=120.0)
    db_pool_max_idle_seconds: float = Field(default=300.0, ge=10.0, le=3600.0)
    db_pool_max_lifetime_seconds: float = Field(default=1800.0, ge=60.0, le=7200.0)
    db_pool_reconnect_timeout_seconds: float = Field(default=30.0, ge=5.0, le=300.0)
    db_statement_timeout_ms: int = Field(default=15000, ge=1000, le=60000)

    analytics_cache_ttl_seconds: int = Field(default=300, ge=0, le=86400)
    analytics_cache_max_entries: int = Field(default=256, ge=1, le=4096)
    log_level: str = Field(default="INFO")

    # Authentication & session settings (Phase 30.2.1)
    jwt_secret_key: SecretStr | None = Field(default=None)
    jwt_access_ttl_minutes: int = Field(default=15, ge=1, le=120)
    jwt_refresh_ttl_days: int = Field(default=14, ge=1, le=90)
    auth_cookie_name: str = Field(default="ltj_refresh_token")
    auth_cookie_samesite: Literal["lax", "strict", "none"] = Field(default="none")
    auth_cookie_secure: bool | None = Field(default=None)
    auth_rate_limit_max_attempts: int = Field(default=10, ge=1, le=100)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=10, le=3600)

    # Resume storage & extraction limits (Phase 30.2.3)
    resume_storage_dir: str = Field(default="")
    resume_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1024, le=10 * 1024 * 1024)
    resume_max_pages: int = Field(default=25, ge=1, le=100)
    resume_max_text_chars: int = Field(default=200_000, ge=1000, le=1_000_000)

    # Weekly Missions planning & sandbox execution configuration (Phase 2 & 4)
    weekly_missions_hybrid_personalized_ratio: float = Field(default=0.60, ge=0.0, le=1.0)
    sandbox_provider: Literal["none", "remote_http", "mock", "sandboxapi"] = Field(default="none")
    sandbox_api_url: str = Field(default="")
    sandbox_api_key: SecretStr | None = Field(default=None)
    sandbox_hmac_secret: SecretStr | None = Field(default=None)
    sandboxapi_api_url: str = Field(default="https://api.sandboxapi.dev/v1/execute")
    sandboxapi_api_key: SecretStr | None = Field(default=None)
    sandboxapi_enabled: bool = Field(default=True)
    sandboxapi_daily_limit: int = Field(default=100, ge=0, le=100_000)
    sandboxapi_monthly_limit: int = Field(default=1000, ge=0, le=1_000_000)
    sandboxapi_usage_db_path: str | None = Field(default=None)
    sandbox_max_source_bytes: int = Field(default=50_000, ge=1024, le=200_000)
    sandbox_timeout_seconds: float = Field(default=5.0, ge=1.0, le=30.0)
    sandbox_max_output_bytes: int = Field(default=16_384, ge=1024, le=131_072)
    execution_rate_limit_max_attempts: int = Field(default=10, ge=1, le=100)
    execution_rate_limit_window_seconds: int = Field(default=60, ge=10, le=3600)

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        raw = value.get_secret_value().strip()
        if not raw:
            return None
        parsed = urlparse(raw)
        if parsed.scheme not in {"postgresql", "postgres", "postgresql+psycopg"}:
            raise ValueError(
                "DATABASE_URL must use a PostgreSQL scheme (postgresql:// or postgres://)."
            )
        if not parsed.hostname:
            raise ValueError("DATABASE_URL must include a valid database host.")
        return SecretStr(raw)

    @property
    def cors_origin_list(self) -> list[str]:
        normalized = [
            origin.strip().rstrip("/")
            for origin in self.cors_origins.split(",")
            if origin.strip().rstrip("/")
        ]
        return list(dict.fromkeys(normalized))

    def get_normalized_database_url(self) -> str:
        """Return a psycopg-compatible PostgreSQL URL with sslmode=require for remote hosts."""
        if self.database_url is None:
            raise RuntimeError("DATABASE_URL environment variable is not configured.")

        raw = self.database_url.get_secret_value()
        parsed = urlparse(raw)
        scheme = "postgresql" if parsed.scheme in {"postgres", "postgresql+psycopg"} else parsed.scheme

        query_params = parse_qs(parsed.query, keep_blank_values=True)
        is_local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        if not is_local and "sslmode" not in query_params:
            query_params["sslmode"] = ["require"]

        normalized_query = urlencode(query_params, doseq=True)
        return urlunparse(
            (
                scheme,
                parsed.netloc,
                parsed.path,
                parsed.params,
                normalized_query,
                parsed.fragment,
            )
        )

    @property
    def redacted_database_url(self) -> str:
        """Return a log-safe connection string with the password masked."""
        if self.database_url is None:
            return "<not configured>"
        parsed = urlparse(self.database_url.get_secret_value())
        host_port = parsed.hostname or ""
        if parsed.port:
            host_port = f"{host_port}:{parsed.port}"
        if parsed.username:
            auth = f"{parsed.username}:***@" if parsed.password is not None else f"{parsed.username}@"
        else:
            auth = ""
        return urlunparse((parsed.scheme, f"{auth}{host_port}", parsed.path, "", "", ""))


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()

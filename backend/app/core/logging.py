"""Structured, secret-safe logging configuration for Render and local development."""

from __future__ import annotations

import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

_request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


def get_request_id() -> str | None:
    """Return the active request ID for the current async context, if any."""
    return _request_id_var.get()


def set_request_id(request_id: str | None) -> Any:
    """Bind a request ID to the current async context and return its reset token."""
    return _request_id_var.set(request_id)


def reset_request_id(token: Any) -> None:
    """Restore the previous request ID context."""
    _request_id_var.reset(token)

_DSN_CREDENTIAL_PATTERN = re.compile(
    r"(?i)\b((?:postgres|postgresql)(?:\+[a-z0-9_]+)?://[^:\s/@]+:)([^@\s]+)(@)"
)
_KV_SECRET_PATTERN = re.compile(
    r"(?i)\b(password|passwd|secret|token|api_key)\s*([=:])\s*([^\s,;'\"]+)"
)


def redact_secrets(text: str) -> str:
    """Mask database passwords and credential values from log strings."""
    masked = _DSN_CREDENTIAL_PATTERN.sub(r"\1***\3", text)
    return _KV_SECRET_PATTERN.sub(r"\1\2***", masked)


class SecretRedactingFilter(logging.Filter):
    """Logging filter that scrubs credentials from rendered log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(arg) if isinstance(arg, str) else arg for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


class StructuredJsonFormatter(logging.Formatter):
    """Single-line JSON formatter compatible with Render stdout log ingestion."""

    _EXTRA_FIELDS = (
        "request_id",
        "method",
        "path",
        "status_code",
        "duration_ms",
        "cache_status",
        "error_type",
        "sqlstate",
        "db_failure_kind",
        "db_acquire_ms",
        "db_hold_ms",
        "db_query_ms",
        "pool_size",
        "pool_available",
        "requests_waiting",
    )

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
        }
        ctx_request_id = get_request_id()
        if ctx_request_id is not None:
            payload["request_id"] = ctx_request_id
        for field in self._EXTRA_FIELDS:
            val = getattr(record, field, None)
            if val is not None:
                payload[field] = val
        if record.exc_info and record.exc_info[0] is not None:
            payload["exception_type"] = record.exc_info[0].__name__
        return json.dumps(payload, default=str)


def configure_logging(level_name: str = "INFO") -> None:
    """Configure root/app logging once with structured formatting and secret redaction."""
    level = getattr(logging, level_name.upper(), logging.INFO)
    app_logger = logging.getLogger("app")
    app_logger.setLevel(level)

    if not any(isinstance(h, logging.StreamHandler) for h in app_logger.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(StructuredJsonFormatter())
        handler.addFilter(SecretRedactingFilter())
        app_logger.addHandler(handler)
    else:
        for handler in app_logger.handlers:
            handler.setFormatter(StructuredJsonFormatter())
            if not any(isinstance(f, SecretRedactingFilter) for f in handler.filters):
                handler.addFilter(SecretRedactingFilter())
    app_logger.propagate = False

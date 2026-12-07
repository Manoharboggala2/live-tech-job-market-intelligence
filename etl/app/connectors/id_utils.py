"""Shared connector utilities for bounded deterministic source IDs and board reporting."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib


def normalize_source_job_id(raw_id: str, max_len: int = 100) -> str:
    """Return raw_id trimmed, or compact deterministically with SHA-256 suffix if > max_len."""
    if max_len < 35:
        raise ValueError("max_len must be >= 35 to hold deterministic hash suffix")
    cleaned = str(raw_id or "").strip()
    if not cleaned:
        raise ValueError("raw_id must not be empty")
    if len(cleaned) <= max_len:
        return cleaned
    digest = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:32]
    prefix_len = max_len - 33
    return f"{cleaned[:prefix_len]}-{digest}"


@dataclass(frozen=True)
class BoardFetchReport:
    """Per-board or per-company extraction outcome recorded by multi-board connectors."""

    source_name: str
    board_token: str
    status: str  # "success" | "empty" | "error" | "skipped_circuit_breaker"
    raw_count: int = 0
    pages_fetched: int = 1
    http_status: int | None = None
    error: str | None = None

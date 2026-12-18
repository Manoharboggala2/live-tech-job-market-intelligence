"""Output sanitization helpers to strip host paths and cap output size."""

from __future__ import annotations

import re

_HOST_PATH_RE = re.compile(r"([A-Za-z]:\\[^\s'\"]+|/tmp/sandbox-[^\s'\"]+)")


def sanitize_output(text: str | None, *, max_bytes: int = 16_384) -> tuple[str | None, bool]:
    """Strip host filesystem paths and enforce strict UTF-8 byte output cap."""
    if not text:
        return None, False
    cleaned = _HOST_PATH_RE.sub("<sandbox>", text)
    raw = cleaned.encode("utf-8", errors="replace")
    if len(raw) <= max_bytes:
        return cleaned, False
    truncated = raw[:max_bytes].decode("utf-8", errors="ignore") + "\n...[output truncated]"
    return truncated, True

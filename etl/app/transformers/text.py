"""Text cleaning, company normalization, and URL sanitization."""

from __future__ import annotations

import re

_WHITESPACE_RE = re.compile(r"\s+")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_LEGAL_SUFFIX_RE = re.compile(r"\b(inc|llc|ltd|corp|corporation|gmbh|plc|pvt)\b\.?", re.IGNORECASE)


def clean_text(value: str | None) -> str | None:
    """Trim and collapse whitespace; return None for blank strings."""
    if value is None:
        return None
    cleaned = _WHITESPACE_RE.sub(" ", str(value)).strip()
    return cleaned or None


def normalize_company_name(name: str | None) -> str:
    """Produce a canonical lowercase company key for matching/uniqueness."""
    cleaned = clean_text(name)
    if not cleaned:
        return "unknown"
    stripped = _LEGAL_SUFFIX_RE.sub("", cleaned.lower())
    normalized = _NON_ALNUM_RE.sub("-", stripped).strip("-")
    return normalized or "unknown"


def normalize_url(url: str | None) -> str | None:
    """Return a trimmed http/https URL or None if empty/invalid."""
    cleaned = clean_text(url)
    if not cleaned:
        return None
    if cleaned.lower().startswith(("http://", "https://")):
        return cleaned
    return None

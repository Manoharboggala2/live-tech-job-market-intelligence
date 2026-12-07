"""Source-level uniqueness, canonical dedup hash normalization, and ATS source precedence."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re

from app.models.canonical import CanonicalJobRecord

_SOURCE_PRECEDENCE: dict[str, int] = {
    "greenhouse": 1,
    "lever": 1,
    "ashby": 1,
    "smartrecruiters": 1,
    "remotive": 2,
    "arbeitnow": 2,
    "adzuna": 3,
}

_CITY_ALIASES: dict[str, str] = {
    "bangalore": "bengaluru",
    "münchen": "munich",
    "muenchen": "munich",
    "köln": "cologne",
    "koeln": "cologne",
    "frankfurt am main": "frankfurt",
}

_GENDER_TAG_RE = re.compile(r"\(\s*(?:m/w/d|w/m/d|m/f/d|f/m/d|all genders)\s*\)", re.IGNORECASE)
_TRAILING_WORKMODE_RE = re.compile(
    r"\s*(?:\(|\[|\-|\|)\s*(?:remote|hybrid|on[- ]?site)\s*(?:\)|\])?\s*$",
    re.IGNORECASE,
)
_MULTI_SPACE_RE = re.compile(r"\s+")


def source_priority(source_name: str) -> int:
    """Lower rank wins precedence (1 = direct ATS board, 2 = public aggregator)."""
    return _SOURCE_PRECEDENCE.get(source_name.strip().lower(), 99)


def is_ats_source(source_name: str) -> bool:
    return source_priority(source_name) == 1


def normalize_dedup_title(title: str) -> str:
    """Normalize minor gender/remote suffix formatting before computing semantic hash."""
    cleaned = _GENDER_TAG_RE.sub("", title.strip().lower())
    cleaned = _TRAILING_WORKMODE_RE.sub("", cleaned)
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip(" -|")
    return cleaned or title.strip().lower()


def normalize_dedup_city(city: str | None) -> str:
    if not city:
        return ""
    cleaned = _MULTI_SPACE_RE.sub(" ", city.strip().lower())
    return _CITY_ALIASES.get(cleaned, cleaned)


def compute_dedup_hash(record: CanonicalJobRecord) -> str:
    """Compute deterministic SHA-256 hash from normalized title, company, country, and city."""
    parts = [
        normalize_dedup_title(record.title),
        record.company_normalized_name.strip().lower(),
        record.country_code.strip().upper(),
        normalize_dedup_city(record.city),
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class DeduplicationOutcome:
    is_source_duplicate: bool
    is_cross_source_candidate: bool
    dedup_hash: str


class DeduplicationDetector:
    """Tracks source-level (source_name, source_job_id) uniqueness and candidate cross-source hashes."""

    def __init__(self) -> None:
        self._seen_source_keys: set[tuple[str, str]] = set()
        self._seen_hashes: dict[str, tuple[str, str]] = {}

    def evaluate(self, record: CanonicalJobRecord) -> DeduplicationOutcome:
        source_key = (record.source_name, record.source_job_id)
        is_source_dup = source_key in self._seen_source_keys
        self._seen_source_keys.add(source_key)

        dedup_hash = compute_dedup_hash(record)
        record.dedup_hash = dedup_hash

        existing = self._seen_hashes.get(dedup_hash)
        is_candidate = existing is not None and existing != source_key
        if existing is None:
            self._seen_hashes[dedup_hash] = source_key

        return DeduplicationOutcome(
            is_source_duplicate=is_source_dup,
            is_cross_source_candidate=is_candidate,
            dedup_hash=dedup_hash,
        )

"""Source-level uniqueness and cross-source candidate deduplication."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from app.models.canonical import CanonicalJobRecord


def compute_dedup_hash(record: CanonicalJobRecord) -> str:
    """Compute a deterministic SHA-256 candidate hash from title, normalized company, and location."""
    parts = [
        record.title.strip().lower(),
        record.company_normalized_name.strip().lower(),
        record.country_code.strip().upper(),
        (record.city or "").strip().lower(),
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

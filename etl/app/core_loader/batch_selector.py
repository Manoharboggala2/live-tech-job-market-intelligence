"""Deterministic, quality-first batch selector for controlled Phase 24 core ingestion."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from app.models.canonical import CanonicalJobRecord
from app.models.enums import WorkMode
from app.transformers.roles import RoleCategory

DEFAULT_SOURCE_PRECEDENCE: dict[str, int] = {
    "greenhouse": 4,
    "lever": 4,
    "ashby": 4,
    "remotive": 2,
    "arbeitnow": 1,
}

_CONFIRMED_TECH_ROLES: frozenset[str] = frozenset(
    cat.value
    for cat in RoleCategory
    if cat not in {RoleCategory.UNKNOWN, RoleCategory.NON_TECHNICAL}
)


@dataclass
class BatchSelectionResult:
    """Result of deterministic batch selection with full funnel & rejection accounting."""

    total_candidates: int
    eligible_pool_count: int
    selected: list[CanonicalJobRecord] = field(default_factory=list)
    rejected_counts: dict[str, int] = field(default_factory=dict)
    selected_by_source: dict[str, int] = field(default_factory=dict)
    selected_by_role: dict[str, int] = field(default_factory=dict)
    selected_by_country: dict[str, int] = field(default_factory=dict)
    selected_with_skills: int = 0
    selected_with_salary: int = 0
    overflow_excluded_count: int = 0


def _is_valid_http_url(url: str | None) -> bool:
    if not url:
        return False
    stripped = url.strip().lower()
    return stripped.startswith("https://") or stripped.startswith("http://")


def _location_completeness_tier(record: CanonicalJobRecord) -> int:
    if record.country_code and record.country_code != "XX":
        return 3 if record.city else 2
    if record.region:
        return 1
    return 0


def _candidate_sort_key(
    record: CanonicalJobRecord,
    source_precedence: dict[str, int],
) -> tuple[int, int, int, int, int, int, int, int, str, str]:
    """Return a deterministic sort key (higher priority comes first when negating numeric fields)."""
    loc_tier = _location_completeness_tier(record)
    has_skills = 1 if record.skills else 0
    skill_bonus = min(len(record.skills), 5)
    has_posted_date = 1 if record.posted_date is not None else 0
    posted_ordinal = record.posted_date.toordinal() if isinstance(record.posted_date, date) else 0
    has_salary = 1 if (record.salary_min is not None or record.salary_max is not None) else 0
    has_work_mode = 1 if record.work_mode != WorkMode.UNKNOWN else 0
    src_rank = source_precedence.get(record.source_name.lower(), 0)
    return (
        -has_skills,
        -loc_tier,
        -has_posted_date,
        -posted_ordinal,
        -skill_bonus,
        -has_salary,
        -has_work_mode,
        -src_rank,
        record.source_name,
        record.source_job_id,
    )


def select_controlled_batch(
    candidates: list[CanonicalJobRecord],
    *,
    target_limit: int = 1000,
    existing_dedup_hashes: set[str] | None = None,
    existing_source_keys: set[tuple[str, str]] | None = None,
    source_precedence: dict[str, int] | None = None,
) -> BatchSelectionResult:
    """Select up to `target_limit` high-quality, deduplicated, confirmed technology jobs.

    Never forces or pads count toward `target_limit` if fewer candidates pass quality gates.
    """
    existing_hashes = existing_dedup_hashes or set()
    existing_keys = existing_source_keys or set()
    precedence = source_precedence or DEFAULT_SOURCE_PRECEDENCE

    rejected: Counter[str] = Counter()
    eligible_pre_dedup: list[CanonicalJobRecord] = []

    for rec in candidates:
        if not rec.title or not rec.title.strip() or not rec.company_name or not rec.company_name.strip():
            rejected["missing_title_or_company"] += 1
            continue
        if not _is_valid_http_url(rec.job_url):
            rejected["missing_or_invalid_url"] += 1
            continue
        if not rec.dedup_hash:
            rejected["missing_dedup_hash"] += 1
            continue
        if rec.technology_role == RoleCategory.NON_TECHNICAL.value:
            rejected["non_technical_role"] += 1
            continue
        if rec.technology_role not in _CONFIRMED_TECH_ROLES:
            rejected["unvetted_unknown_role"] += 1
            continue
        if (rec.source_name, rec.source_job_id) in existing_keys:
            rejected["already_in_core_source_id"] += 1
            continue
        if rec.dedup_hash in existing_hashes:
            rejected["already_in_core_dedup"] += 1
            continue
        eligible_pre_dedup.append(rec)

    # Collapse duplicates across and within sources keeping the highest-precedence / highest-quality row
    best_by_hash: dict[str, CanonicalJobRecord] = {}
    for rec in eligible_pre_dedup:
        assert rec.dedup_hash is not None
        prev = best_by_hash.get(rec.dedup_hash)
        if prev is None:
            best_by_hash[rec.dedup_hash] = rec
            continue
        rec_key = (
            -precedence.get(rec.source_name.lower(), 0),
            *_candidate_sort_key(rec, precedence),
        )
        prev_key = (
            -precedence.get(prev.source_name.lower(), 0),
            *_candidate_sort_key(prev, precedence),
        )
        if rec_key < prev_key:
            best_by_hash[rec.dedup_hash] = rec
        rejected["candidate_duplicate_dedup_hash"] += 1

    deduped_pool = sorted(
        best_by_hash.values(),
        key=lambda r: _candidate_sort_key(r, precedence),
    )

    cap = max(0, target_limit)
    selected = deduped_pool[:cap]
    overflow = max(0, len(deduped_pool) - len(selected))

    by_source = Counter(r.source_name for r in selected)
    by_role = Counter(r.technology_role for r in selected)
    by_country = Counter(r.country_code for r in selected)

    return BatchSelectionResult(
        total_candidates=len(candidates),
        eligible_pool_count=len(deduped_pool),
        selected=selected,
        rejected_counts=dict(sorted(rejected.items())),
        selected_by_source=dict(sorted(by_source.items())),
        selected_by_role=dict(sorted(by_role.items())),
        selected_by_country=dict(sorted(by_country.items())),
        selected_with_skills=sum(1 for r in selected if r.skills),
        selected_with_salary=sum(
            1 for r in selected if r.salary_min is not None or r.salary_max is not None
        ),
        overflow_excluded_count=overflow,
    )

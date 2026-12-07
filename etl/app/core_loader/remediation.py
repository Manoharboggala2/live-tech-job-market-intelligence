"""Read-only legacy pilot job remediation analyzer (before/after audit & lifecycle preview)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.deduplication.detector import compute_dedup_hash, is_ats_source
from app.models.raw import RawJobRecord
from app.transformers.normalizer import JobNormalizer
from app.transformers.roles import RoleCategory, classify_role
from app.transformers.text import normalize_url


@dataclass(frozen=True)
class LegacyCoreJobRow:
    """Snapshot of an existing core `job_postings` row + staged payload for remediation review."""

    job_id: int
    source_name: str
    source_job_id: str
    title: str
    company_name: str
    country_code: str | None
    city: str | None
    technology_role: str
    work_mode: str
    employment_type: str
    job_url: str | None
    dedup_hash: str | None
    is_active: bool
    last_seen_at: datetime
    current_skills: list[str] = field(default_factory=list)
    raw_payload: dict[str, Any] | None = None
    fetched_at: datetime | None = None


@dataclass(frozen=True)
class LiveAvailabilityResult:
    """Observed live availability check for an existing job posting."""

    status: str  # "live_active" | "unavailable" | "unknown"
    http_status: int | None = None
    final_url: str | None = None
    notes: str = ""


@dataclass(frozen=True)
class RemediationDiff:
    """Auditable before/after remediation assessment for a single legacy core posting."""

    job_id: int
    source_name: str
    source_job_id: str
    title: str
    company_name: str
    before_role: str
    after_role: str
    role_category: str
    before_skills: list[str]
    after_skills: list[str]
    before_country: str | None
    after_country: str
    before_city: str | None
    after_city: str | None
    before_employment_type: str
    after_employment_type: str
    before_work_mode: str
    after_work_mode: str
    job_url: str | None
    url_valid: bool
    availability_status: str
    availability_notes: str
    cross_source_match: str | None
    recommended_action: str
    changes: list[str]


def evaluate_legacy_job(
    row: LegacyCoreJobRow,
    *,
    source_payload: dict[str, Any] | None = None,
    availability: LiveAvailabilityResult | None = None,
    ats_dedup_hashes: dict[str, tuple[str, str]] | None = None,
    normalizer: JobNormalizer | None = None,
) -> RemediationDiff:
    """Evaluate a legacy core posting against current transformers without mutating DB state."""
    norm = normalizer or JobNormalizer()
    payload = source_payload if source_payload is not None else (row.raw_payload or {})
    fetched = row.fetched_at or row.last_seen_at or datetime.now(timezone.utc)
    avail = availability or LiveAvailabilityResult(status="unknown", notes="Not checked live")

    if payload:
        raw = RawJobRecord(
            source_name=row.source_name,
            source_job_id=row.source_job_id,
            raw_payload=payload,
            fetched_at=fetched,
        )
        canonical = norm.normalize(raw)
        role_cls = classify_role(canonical.title, canonical.source_role, canonical.description)
        after_role = role_cls.canonical_role
        role_category = role_cls.category.value
        after_skills = sorted(canonical.skills)
        after_country = canonical.country_code
        after_city = canonical.city
        after_emp = canonical.employment_type.value
        after_work_mode = canonical.work_mode.value
        after_url = canonical.job_url or normalize_url(row.job_url)
        recomputed_hash = compute_dedup_hash(canonical)
    else:
        role_cls = classify_role(row.title, None, None)
        after_role = role_cls.canonical_role
        role_category = role_cls.category.value
        after_skills = sorted(row.current_skills)
        after_country = (row.country_code or "XX").strip() or "XX"
        after_city = row.city
        after_emp = row.employment_type
        after_work_mode = row.work_mode
        after_url = normalize_url(row.job_url)
        recomputed_hash = row.dedup_hash or ""

    before_skills = sorted(row.current_skills)
    before_cc = (row.country_code or "XX").strip() if row.country_code else None
    url_valid = after_url is not None

    cross_match: str | None = None
    if ats_dedup_hashes and recomputed_hash and recomputed_hash in ats_dedup_hashes:
        m_source, m_id = ats_dedup_hashes[recomputed_hash]
        if (m_source, m_id) != (row.source_name, row.source_job_id) and is_ats_source(m_source):
            cross_match = f"{m_source}:{m_id}"

    changes: list[str] = []
    if row.technology_role != after_role:
        changes.append(f"role: {row.technology_role!r} -> {after_role!r}")
    if before_skills != after_skills:
        changes.append(f"skills: {len(before_skills)} -> {len(after_skills)}")
    if before_cc != after_country or (row.city or None) != after_city:
        changes.append(
            f"location: ({before_cc}, {row.city}) -> ({after_country}, {after_city})"
        )
    if row.employment_type != after_emp:
        changes.append(f"employment_type: {row.employment_type} -> {after_emp}")
    if row.work_mode != after_work_mode:
        changes.append(f"work_mode: {row.work_mode} -> {after_work_mode}")
    if cross_match:
        changes.append(f"cross_source_ats_match: {cross_match}")

    if avail.status == "unavailable":
        action = "EXPIRE_UNAVAILABLE"
    elif role_cls.category == RoleCategory.NON_TECHNICAL:
        action = "RECLASSIFY_NON_TECH_REVIEW"
    elif cross_match is not None:
        action = "SUPPRESS_CROSS_SOURCE_DUPLICATE"
    elif changes:
        action = "ENRICH_IN_PLACE"
    else:
        action = "KEEP_UNCHANGED"

    return RemediationDiff(
        job_id=row.job_id,
        source_name=row.source_name,
        source_job_id=row.source_job_id,
        title=row.title,
        company_name=row.company_name,
        before_role=row.technology_role,
        after_role=after_role,
        role_category=role_category,
        before_skills=before_skills,
        after_skills=after_skills,
        before_country=before_cc,
        after_country=after_country,
        before_city=row.city,
        after_city=after_city,
        before_employment_type=row.employment_type,
        after_employment_type=after_emp,
        before_work_mode=row.work_mode,
        after_work_mode=after_work_mode,
        job_url=after_url,
        url_valid=url_valid,
        availability_status=avail.status,
        availability_notes=avail.notes,
        cross_source_match=cross_match,
        recommended_action=action,
        changes=changes,
    )

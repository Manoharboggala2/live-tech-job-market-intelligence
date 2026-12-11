"""Modular core loader transforming validated staging rows into canonical core entities."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Callable

from app.core.logging import get_etl_logger
from app.core_loader.models import (
    CoreExclusion,
    CoreLoadReport,
    ExistingCompany,
    ExistingJobState,
    ExistingLocation,
    ExistingSkill,
    LifecycleConfig,
    LifecycleDecision,
    PlannedJobPosting,
    SourceObservation,
)
from app.core_loader.repository import CoreRepository
from app.deduplication.detector import compute_dedup_hash, source_priority
from app.models.enums import RunCompleteness, StagingStatus, WorkMode
from app.models.raw import RawJobRecord
from app.transformers.experience import (
    CLASSIFIER_VERSION as EXPERIENCE_CLASSIFIER_VERSION,
    classify_experience,
)
from app.transformers.normalizer import JobNormalizer
from app.transformers.roles import RoleCategory, classify_role
from app.transformers.skills import classify_skill_tags, extract_skills
from app.validators.job_validator import JobValidator


class CoreLoader:
    """Loads eligible (`validated`) staging rows into core tables with dry-run support."""

    def __init__(
        self,
        repository: CoreRepository,
        normalizer: JobNormalizer | None = None,
        validator: JobValidator | None = None,
        conn: Any | None = None,
    ) -> None:
        self._repo = repository
        self._normalizer = normalizer or JobNormalizer()
        self._validator = validator or JobValidator()
        self._conn = conn
        self._logger = get_etl_logger("etl.core_loader")

    def run(
        self,
        *,
        dry_run: bool = True,
        limit: int | None = None,
        source_observations: dict[str, SourceObservation] | None = None,
        lifecycle_config: LifecycleConfig | None = None,
        extract_skills_from_description: bool = True,
        supplement_skills_from_description: bool = False,
        batch_size: int = 250,
        normalize_roles: bool = True,
        include_non_technical: bool = True,
        skip_same_source_duplicate_hashes: bool = False,
        skip_cross_source_duplicates: bool = False,
        prefer_ats_precedence: bool = False,
        include_unknown_roles: bool = True,
        update_existing_changed_fields: bool = False,
        require_experience_classification: bool = True,
        availability_checker: Callable[[str | None], bool | None] | None = None,
    ) -> CoreLoadReport:
        """Execute staging-to-core mapping and lifecycle updates in dry-run or live mode."""
        if batch_size < 1:
            raise ValueError("batch_size must be >= 1")
        cfg = lifecycle_config or LifecycleConfig()
        report = CoreLoadReport(
            dry_run=dry_run,
            core_url_column_available=self._repo.supports_job_url_column(),
            batch_size_used=batch_size,
        )
        missing_exp_cols = self._repo.get_missing_experience_columns()
        exp_cols_available = len(missing_exp_cols) == 0
        if not exp_cols_available and require_experience_classification:
            raise RuntimeError(
                "Experience classification requires Migration 004 columns on job_postings; "
                f"missing columns: {', '.join(missing_exp_cols)}. "
                "Apply sql/postgresql/09_migrations/004_add_experience_classification.sql "
                "before running CoreLoader (or pass require_experience_classification=False "
                "for explicit legacy schema compatibility)."
            )

        staging_rows = self._repo.fetch_staging_rows(limit=limit)
        if prefer_ats_precedence:
            staging_rows = sorted(
                staging_rows,
                key=lambda s: (source_priority(s.source_name), s.stg_id),
            )
        report.total_staging_scanned = len(staging_rows)

        companies_cache = self._repo.fetch_existing_companies()
        locations_cache = self._repo.fetch_existing_locations()
        location_country_by_id = {
            loc.location_id: (loc.country_code or "XX") for loc in locations_cache.values()
        }
        skills_cache = self._repo.fetch_existing_skills()
        existing_job_states = self._repo.fetch_existing_job_states()
        existing_hashes = self._repo.fetch_existing_dedup_hashes()

        seen_companies_inserted: set[str] = set()
        seen_locations_inserted: set[tuple[str | None, str | None, str | None, str | None, str]] = set()
        seen_skills_inserted: set[str] = set()
        temp_id = {"company": -1, "location": -1, "skill": -1, "job": -1}
        pending_refreshes: dict[int, tuple[datetime, bool]] = {}
        pending_updates: dict[int, dict[str, Any]] = {}
        pending_update_skills: list[tuple[int, int, Decimal]] = []
        pending_job_buffer: list[tuple[dict[str, Any], list[int], tuple[str, str], datetime, str]] = []
        pending_buffer_keys: set[tuple[str, str]] = set()

        def _ensure_company(company_name: str, norm_co: str) -> int:
            if norm_co in companies_cache:
                cid = companies_cache[norm_co].company_id
                report.companies_reused.append(norm_co)
                return cid
            if dry_run:
                temp_id["company"] -= 1
                cid = temp_id["company"]
            else:
                cid = self._repo.insert_company(company_name, norm_co)
            companies_cache[norm_co] = ExistingCompany(cid, company_name, norm_co)
            if norm_co not in seen_companies_inserted:
                seen_companies_inserted.add(norm_co)
                report.companies_inserted.append(norm_co)
            return cid

        def _ensure_location(canonical: Any) -> int:
            loc_key = (
                canonical.country_code,
                canonical.country_name,
                canonical.city,
                canonical.region,
                canonical.work_mode.value,
            )
            loc_summary = (
                canonical.country_code,
                canonical.city,
                canonical.region,
                canonical.work_mode.value,
            )
            if loc_key in locations_cache:
                lid = locations_cache[loc_key].location_id
                report.locations_reused.append(loc_summary)
                return lid
            if dry_run:
                temp_id["location"] -= 1
                lid = temp_id["location"]
            else:
                lid = self._repo.insert_location(
                    canonical.raw_location,
                    canonical.country_code,
                    canonical.country_name,
                    canonical.city,
                    canonical.region,
                    canonical.work_mode.value,
                )
            locations_cache[loc_key] = ExistingLocation(
                lid,
                canonical.country_code,
                canonical.country_name,
                canonical.city,
                canonical.region,
                canonical.work_mode.value,
            )
            location_country_by_id[lid] = canonical.country_code or "XX"
            if loc_key not in seen_locations_inserted:
                seen_locations_inserted.add(loc_key)
                report.locations_inserted.append(loc_summary)
            return lid

        def _extract_canonical_skills(
            raw_payload: dict[str, Any], description: str | None
        ) -> tuple[list[str], Any, Any]:
            raw_skills = (
                raw_payload.get("skills")
                if isinstance(raw_payload.get("skills"), list)
                else raw_payload.get("tags")
            )
            explicit_skills = (
                [str(s) for s in raw_skills] if isinstance(raw_skills, list) else []
            )
            if extract_skills_from_description:
                ext_res = extract_skills(
                    explicit_skills=explicit_skills,
                    description=description,
                    supplement_from_description=supplement_skills_from_description,
                )
                return ext_res.skills, ext_res.classified_explicit, ext_res
            skill_cls = classify_skill_tags(explicit_skills)
            return skill_cls.technical_skills, skill_cls, None

        def _ensure_skills(skill_names: list[str]) -> list[int]:
            sids: list[int] = []
            seen_job_sids: set[int] = set()
            for skill_name in skill_names:
                skey = skill_name.lower()
                if skey in skills_cache:
                    sid = skills_cache[skey].skill_id
                    report.skills_reused.append(skills_cache[skey].name)
                else:
                    if dry_run:
                        temp_id["skill"] -= 1
                        sid = temp_id["skill"]
                    else:
                        sid = self._repo.insert_skill(skill_name)
                    skills_cache[skey] = ExistingSkill(sid, skill_name, None)
                    if skey not in seen_skills_inserted:
                        seen_skills_inserted.add(skey)
                        report.skills_inserted.append(skill_name)
                if sid in seen_job_sids:
                    report.duplicate_job_skill_prevented += 1
                else:
                    seen_job_sids.add(sid)
                    sids.append(sid)
            return sids

        def _flush_job_buffer() -> None:
            if not pending_job_buffer:
                return
            payloads = [item[0] for item in pending_job_buffer]
            job_id_map = self._repo.insert_job_postings_batch(payloads, batch_size=batch_size)
            bulk_skills: list[tuple[int, int, Decimal]] = []
            for _payload, skill_ids, j_key, fetched_at, d_hash in pending_job_buffer:
                jid = job_id_map[j_key]
                report.persisted_changed_job_ids.append(jid)
                existing_job_states[j_key] = ExistingJobState(
                    job_id=jid,
                    source_name=j_key[0],
                    source_job_id=j_key[1],
                    last_seen_at=fetched_at,
                    is_active=True,
                    dedup_hash=d_hash,
                )
                for sid in skill_ids:
                    bulk_skills.append((jid, sid, Decimal("1.00")))
            if bulk_skills:
                self._repo.insert_job_skills_bulk(
                    bulk_skills, batch_size=max(batch_size * 4, 1000)
                )
            pending_job_buffer.clear()
            pending_buffer_keys.clear()
            report.batch_flushes += 1

        def _execute_load() -> None:
            for stg in staging_rows:
                if stg.status != StagingStatus.VALIDATED.value:
                    report.excluded_records.append(
                        CoreExclusion(
                            stg_id=stg.stg_id,
                            source_name=stg.source_name,
                            source_job_id=stg.source_job_id,
                            reason=f"Ineligible staging status: {stg.status}",
                        )
                    )
                    continue

                report.eligible_staging_count += 1
                job_key = (stg.source_name, stg.source_job_id)
                if job_key in pending_buffer_keys:
                    _flush_job_buffer()
                if job_key in existing_job_states:
                    report.job_postings_skipped_duplicate.append(job_key)
                    state = existing_job_states[job_key]
                    reactivate = (not state.is_active) and cfg.reactivate_inactive
                    should_refresh = stg.fetched_at > state.last_seen_at or reactivate
                    updated_existing = False

                    if update_existing_changed_fields and state.title is not None:
                        try:
                            raw_upd = RawJobRecord(
                                source_name=stg.source_name,
                                source_job_id=stg.source_job_id,
                                raw_payload=stg.raw_payload,
                                fetched_at=stg.fetched_at,
                            )
                            cand = self._normalizer.normalize(raw_upd)
                            if normalize_roles:
                                r_cls = classify_role(cand.title, cand.source_role, cand.description)
                                cand.technology_role = r_cls.canonical_role
                            cand.skills, _upd_skill_cls, _upd_ext = _extract_canonical_skills(
                                stg.raw_payload, cand.description
                            )

                            if self._validator.validate(cand).is_valid:
                                new_cid = _ensure_company(cand.company_name, cand.company_normalized_name)
                                new_lid = _ensure_location(cand)
                                new_sids = _ensure_skills(cand.skills)
                                new_hash = compute_dedup_hash(cand)

                                merged_title = cand.title.strip() if cand.title and cand.title.strip() else state.title
                                merged_desc = (
                                    cand.description
                                    if (cand.description and cand.description.strip())
                                    else state.description
                                )
                                merged_cid = new_cid if new_cid is not None else state.company_id
                                existing_cc = location_country_by_id.get(state.location_id or -1, "XX")
                                if state.location_id is not None and existing_cc != "XX" and cand.country_code == "XX":
                                    merged_lid = state.location_id
                                else:
                                    merged_lid = new_lid
                                merged_role = (
                                    cand.technology_role
                                    if (
                                        cand.technology_role != "Unknown"
                                        or not state.technology_role
                                        or state.technology_role == "Unknown"
                                    )
                                    else state.technology_role
                                )
                                merged_emp = (
                                    cand.employment_type.value
                                    if (
                                        cand.employment_type.value != "Unknown"
                                        or not state.employment_type
                                        or state.employment_type == "Unknown"
                                    )
                                    else state.employment_type
                                )
                                merged_wm = (
                                    cand.work_mode.value
                                    if (
                                        cand.work_mode.value != "unknown"
                                        or not state.work_mode
                                        or state.work_mode == "unknown"
                                    )
                                    else state.work_mode
                                )
                                merged_posted = cand.posted_date if cand.posted_date is not None else state.posted_date
                                has_new_salary = cand.salary_min is not None or cand.salary_max is not None
                                merged_sal_min = cand.salary_min if has_new_salary else state.salary_min
                                merged_sal_max = cand.salary_max if has_new_salary else state.salary_max
                                merged_sal_curr = cand.salary_currency if has_new_salary else state.salary_currency
                                merged_sal_period = (
                                    cand.salary_period.value
                                    if (has_new_salary or not state.salary_period)
                                    else state.salary_period
                                )
                                merged_url = (
                                    cand.job_url
                                    if (cand.job_url and cand.job_url.strip())
                                    else state.job_url
                                )

                                exp_source_changed = (
                                    merged_title != state.title
                                    or merged_desc != state.description
                                    or state.experience_classifier_version != EXPERIENCE_CLASSIFIER_VERSION
                                )
                                exp_cls = (
                                    classify_experience(merged_title, merged_desc)
                                    if (exp_cols_available and exp_source_changed)
                                    else None
                                )
                                exp_fields_changed = (
                                    exp_cls is not None
                                    and (
                                        exp_cls.experience_level != state.experience_level
                                        or exp_cls.classification_status != state.experience_classification_status
                                        or exp_cls.required_years_min != state.experience_required_years_min
                                        or exp_cls.required_years_max != state.experience_required_years_max
                                        or exp_cls.classification_reason != state.experience_classification_reason
                                        or exp_cls.evidence != state.experience_evidence
                                        or exp_cls.classifier_version != state.experience_classifier_version
                                    )
                                )

                                field_changed = (
                                    merged_title != state.title
                                    or merged_desc != state.description
                                    or (not dry_run and (merged_cid != state.company_id or merged_lid != state.location_id))
                                    or merged_role != state.technology_role
                                    or merged_emp != state.employment_type
                                    or merged_wm != state.work_mode
                                    or merged_posted != state.posted_date
                                    or merged_sal_min != state.salary_min
                                    or merged_sal_max != state.salary_max
                                    or merged_sal_curr != state.salary_currency
                                    or merged_sal_period != state.salary_period
                                    or merged_url != state.job_url
                                    or exp_fields_changed
                                )
                                if field_changed:
                                    new_seen = max(state.last_seen_at, stg.fetched_at)
                                    upd_payload: dict[str, Any] = {
                                        "job_id": state.job_id,
                                        "title": merged_title,
                                        "description": merged_desc,
                                        "company_id": merged_cid,
                                        "location_id": merged_lid,
                                        "technology_role": merged_role,
                                        "employment_type": merged_emp,
                                        "work_mode": merged_wm,
                                        "posted_date": merged_posted,
                                        "salary_min": merged_sal_min,
                                        "salary_max": merged_sal_max,
                                        "salary_currency": merged_sal_curr,
                                        "salary_period": merged_sal_period,
                                        "job_url": merged_url,
                                        "dedup_hash": new_hash or state.dedup_hash,
                                        "last_seen_at": new_seen,
                                        "reactivate": reactivate,
                                    }
                                    if exp_cls is not None:
                                        upd_payload.update(
                                            {
                                                "experience_level": exp_cls.experience_level,
                                                "experience_classification_status": exp_cls.classification_status,
                                                "experience_required_years_min": exp_cls.required_years_min,
                                                "experience_required_years_max": exp_cls.required_years_max,
                                                "experience_classification_reason": exp_cls.classification_reason,
                                                "experience_evidence": exp_cls.evidence,
                                                "experience_classifier_version": exp_cls.classifier_version,
                                            }
                                        )
                                    pending_updates[state.job_id] = upd_payload
                                    if new_sids:
                                        for sid in new_sids:
                                            pending_update_skills.append((state.job_id, sid, Decimal("1.00")))
                                    report.job_postings_updated.append(job_key)
                                    existing_job_states[job_key] = ExistingJobState(
                                        job_id=state.job_id,
                                        source_name=state.source_name,
                                        source_job_id=state.source_job_id,
                                        last_seen_at=new_seen,
                                        is_active=True if reactivate else state.is_active,
                                        dedup_hash=new_hash or state.dedup_hash,
                                        title=merged_title,
                                        description=merged_desc,
                                        company_id=merged_cid,
                                        location_id=merged_lid,
                                        technology_role=merged_role,
                                        employment_type=merged_emp,
                                        work_mode=merged_wm,
                                        posted_date=merged_posted,
                                        salary_min=merged_sal_min,
                                        salary_max=merged_sal_max,
                                        salary_currency=merged_sal_curr,
                                        salary_period=merged_sal_period,
                                        job_url=merged_url,
                                        first_seen_at=state.first_seen_at,
                                        consecutive_missing_runs=0,
                                        expired_at=None if reactivate else state.expired_at,
                                        experience_level=(
                                            exp_cls.experience_level if exp_cls is not None else state.experience_level
                                        ),
                                        experience_classification_status=(
                                            exp_cls.classification_status
                                            if exp_cls is not None
                                            else state.experience_classification_status
                                        ),
                                        experience_required_years_min=(
                                            exp_cls.required_years_min
                                            if exp_cls is not None
                                            else state.experience_required_years_min
                                        ),
                                        experience_required_years_max=(
                                            exp_cls.required_years_max
                                            if exp_cls is not None
                                            else state.experience_required_years_max
                                        ),
                                        experience_classification_reason=(
                                            exp_cls.classification_reason
                                            if exp_cls is not None
                                            else state.experience_classification_reason
                                        ),
                                        experience_evidence=(
                                            exp_cls.evidence if exp_cls is not None else state.experience_evidence
                                        ),
                                        experience_classifier_version=(
                                            exp_cls.classifier_version
                                            if exp_cls is not None
                                            else state.experience_classifier_version
                                        ),
                                    )
                                    report.lifecycle_decisions.append(
                                        LifecycleDecision(
                                            stg.source_name,
                                            stg.source_job_id,
                                            "reactivate" if reactivate else "update",
                                            "Existing job source metadata updated safely preserving first_seen_at",
                                        )
                                    )
                                    if reactivate:
                                        report.job_postings_reactivated.append(job_key)
                                    updated_existing = True
                        except Exception as exc:
                            report.mapping_errors.append(
                                CoreExclusion(
                                    stg_id=stg.stg_id,
                                    source_name=stg.source_name,
                                    source_job_id=stg.source_job_id,
                                    reason=f"Incremental update error: {type(exc).__name__}",
                                )
                            )
                            updated_existing = False

                    if not updated_existing and should_refresh:
                        new_seen = max(state.last_seen_at, stg.fetched_at)
                        prev_pending = pending_refreshes.get(state.job_id)
                        if prev_pending is not None:
                            new_seen = max(new_seen, prev_pending[0])
                            reactivate = reactivate or prev_pending[1]
                        pending_refreshes[state.job_id] = (new_seen, reactivate)
                        existing_job_states[job_key] = ExistingJobState(
                            job_id=state.job_id,
                            source_name=state.source_name,
                            source_job_id=state.source_job_id,
                            last_seen_at=new_seen,
                            is_active=True if reactivate else state.is_active,
                            dedup_hash=state.dedup_hash,
                            title=state.title,
                            description=state.description,
                            company_id=state.company_id,
                            location_id=state.location_id,
                            technology_role=state.technology_role,
                            employment_type=state.employment_type,
                            work_mode=state.work_mode,
                            posted_date=state.posted_date,
                            salary_min=state.salary_min,
                            salary_max=state.salary_max,
                            salary_currency=state.salary_currency,
                            salary_period=state.salary_period,
                            job_url=state.job_url,
                            first_seen_at=state.first_seen_at,
                            consecutive_missing_runs=0,
                            expired_at=None if reactivate else state.expired_at,
                        )
                        if reactivate:
                            report.job_postings_reactivated.append(job_key)
                            report.lifecycle_decisions.append(
                                LifecycleDecision(
                                    source_name=stg.source_name,
                                    source_job_id=stg.source_job_id,
                                    action="reactivate",
                                    reason="Inactive job re-observed; last_seen_at refreshed and is_active restored",
                                )
                            )
                        else:
                            report.job_postings_refreshed.append(job_key)
                            report.lifecycle_decisions.append(
                                LifecycleDecision(
                                    source_name=stg.source_name,
                                    source_job_id=stg.source_job_id,
                                    action="refresh",
                                    reason="Active job re-observed; last_seen_at refreshed",
                                )
                            )
                    continue

                try:
                    raw = RawJobRecord(
                        source_name=stg.source_name,
                        source_job_id=stg.source_job_id,
                        raw_payload=stg.raw_payload,
                        fetched_at=stg.fetched_at,
                    )
                    canonical = self._normalizer.normalize(raw)
                    if normalize_roles:
                        role_cls = classify_role(
                            canonical.title,
                            canonical.source_role,
                            canonical.description,
                        )
                        canonical.technology_role = role_cls.canonical_role
                        if role_cls.category == RoleCategory.NON_TECHNICAL:
                            report.non_technical_role_count += 1
                        elif role_cls.category == RoleCategory.UNKNOWN:
                            report.unknown_role_count += 1
                        else:
                            report.technical_role_count += 1
                        if not include_non_technical and role_cls.category == RoleCategory.NON_TECHNICAL:
                            report.excluded_non_technical_count += 1
                            report.excluded_records.append(
                                CoreExclusion(
                                    stg_id=stg.stg_id,
                                    source_name=stg.source_name,
                                    source_job_id=stg.source_job_id,
                                    reason=f"Excluded non-technical role ({role_cls.reason}): {canonical.title}",
                                )
                            )
                            continue
                        if not include_unknown_roles and role_cls.category == RoleCategory.UNKNOWN:
                            report.unknown_role_excluded_count += 1
                            report.excluded_records.append(
                                CoreExclusion(
                                    stg_id=stg.stg_id,
                                    source_name=stg.source_name,
                                    source_job_id=stg.source_job_id,
                                    reason=f"Excluded unvetted unknown role ({role_cls.reason}): {canonical.title}",
                                )
                            )
                            continue

                    canonical.skills, skill_cls, ext_res = _extract_canonical_skills(
                        stg.raw_payload, canonical.description
                    )
                    if extract_skills_from_description and ext_res is not None:
                        if not canonical.skills:
                            report.jobs_with_zero_skills += 1
                        else:
                            explicit_n = sum(
                                1 for m in ext_res.matches if m.source in {"explicit_tag", "both"}
                            )
                            desc_n = sum(1 for m in ext_res.matches if m.source == "description")
                            if explicit_n > 0:
                                report.jobs_with_explicit_skills += 1
                                report.skills_from_explicit_count += explicit_n
                            if ext_res.used_description_fallback:
                                report.jobs_with_description_fallback_skills += 1
                                report.skills_from_description_fallback_count += desc_n
                            if ext_res.used_supplementation:
                                report.jobs_with_supplemented_skills += 1
                                report.skills_from_supplementation_count += desc_n
                    else:
                        if not canonical.skills:
                            report.jobs_with_zero_skills += 1
                        else:
                            report.jobs_with_explicit_skills += 1
                            report.skills_from_explicit_count += len(canonical.skills)
                    report.excluded_skill_tags.extend(skill_cls.excluded_tags)
                    report.ambiguous_skill_tags.extend(skill_cls.ambiguous_tags)
                    report.duplicate_skill_tags.extend(skill_cls.duplicate_tags)
                    exp_cls = (
                        classify_experience(canonical.title, canonical.description)
                        if exp_cols_available
                        else None
                    )
                except Exception as exc:
                    report.mapping_errors.append(
                        CoreExclusion(
                            stg_id=stg.stg_id,
                            source_name=stg.source_name,
                            source_job_id=stg.source_job_id,
                            reason=f"Normalization error: {type(exc).__name__}",
                        )
                    )
                    continue

                validation = self._validator.validate(canonical)
                if not validation.is_valid:
                    report.excluded_records.append(
                        CoreExclusion(
                            stg_id=stg.stg_id,
                            source_name=stg.source_name,
                            source_job_id=stg.source_job_id,
                            reason="; ".join(validation.reasons),
                        )
                    )
                    continue

                if canonical.job_url:
                    report.urls_preserved_in_staging += 1
                else:
                    report.urls_missing += 1
                if canonical.country_code == "XX":
                    report.xx_country_mappings += 1
                if canonical.work_mode == WorkMode.REMOTE:
                    report.remote_jobs_count += 1
                if canonical.salary_min is not None or canonical.salary_max is not None:
                    report.salary_parsed_count += 1

                dedup_hash = compute_dedup_hash(canonical)
                canonical.dedup_hash = dedup_hash
                if dedup_hash in existing_hashes and existing_hashes[dedup_hash] != job_key:
                    report.cross_source_duplicate_candidates.append(
                        (stg.source_name, stg.source_job_id, dedup_hash)
                    )
                    existing_source, existing_source_job_id = existing_hashes[dedup_hash]
                    if skip_same_source_duplicate_hashes and existing_source == stg.source_name:
                        report.same_source_duplicates_excluded += 1
                        report.excluded_records.append(
                            CoreExclusion(
                                stg_id=stg.stg_id,
                                source_name=stg.source_name,
                                source_job_id=stg.source_job_id,
                                reason=(
                                    f"Confirmed same-source duplicate of "
                                    f"{existing_source}:{existing_source_job_id} "
                                    f"(dedup_hash={dedup_hash[:12]})"
                                ),
                            )
                        )
                        continue
                    if skip_cross_source_duplicates and existing_source != stg.source_name:
                        report.cross_source_duplicates_excluded += 1
                        report.excluded_records.append(
                            CoreExclusion(
                                stg_id=stg.stg_id,
                                source_name=stg.source_name,
                                source_job_id=stg.source_job_id,
                                reason=(
                                    f"Cross-source duplicate suppressed in favor of "
                                    f"{existing_source}:{existing_source_job_id} "
                                    f"(dedup_hash={dedup_hash[:12]})"
                                ),
                            )
                        )
                        continue
                else:
                    existing_hashes[dedup_hash] = job_key

                # 1. Company mapping
                norm_co = canonical.company_normalized_name
                company_id = _ensure_company(canonical.company_name, norm_co)

                # 2. Location mapping (includes region; never fabricates city/country)
                location_id = _ensure_location(canonical)

                if (
                    canonical.raw_location
                    and canonical.country_code == "XX"
                    and canonical.region not in {"Worldwide", "Global"}
                ):
                    report.manual_review_notes.append(
                        f"stg_id={stg.stg_id} ({stg.source_name}): raw_location={canonical.raw_location!r} resolved to XX"
                    )

                # 3. Skills mapping (technical skills only)
                skill_ids = _ensure_skills(canonical.skills)

                # 4. Job posting mapping (batched in live mode, simulated in dry-run)
                if dry_run:
                    temp_id["job"] -= 1
                    job_id = temp_id["job"]
                    existing_job_states[job_key] = ExistingJobState(
                        job_id=job_id,
                        source_name=canonical.source_name,
                        source_job_id=canonical.source_job_id,
                        last_seen_at=stg.fetched_at,
                        is_active=True,
                        dedup_hash=dedup_hash,
                        experience_level=(exp_cls.experience_level if exp_cls is not None else None),
                        experience_classification_status=(
                            exp_cls.classification_status if exp_cls is not None else None
                        ),
                        experience_required_years_min=(
                            exp_cls.required_years_min if exp_cls is not None else None
                        ),
                        experience_required_years_max=(
                            exp_cls.required_years_max if exp_cls is not None else None
                        ),
                        experience_classification_reason=(
                            exp_cls.classification_reason if exp_cls is not None else None
                        ),
                        experience_evidence=(exp_cls.evidence if exp_cls is not None else None),
                        experience_classifier_version=(
                            exp_cls.classifier_version if exp_cls is not None else None
                        ),
                    )
                else:
                    job_payload: dict[str, Any] = {
                        "source_name": canonical.source_name,
                        "source_job_id": canonical.source_job_id,
                        "dedup_hash": dedup_hash,
                        "title": canonical.title,
                        "description": canonical.description,
                        "company_id": company_id,
                        "location_id": location_id,
                        "technology_role": canonical.technology_role,
                        "employment_type": canonical.employment_type.value,
                        "work_mode": canonical.work_mode.value,
                        "posted_date": canonical.posted_date,
                        "last_seen_at": stg.fetched_at,
                        "is_active": True,
                        "salary_min": canonical.salary_min,
                        "salary_max": canonical.salary_max,
                        "salary_currency": canonical.salary_currency,
                        "salary_period": canonical.salary_period.value,
                    }
                    if report.core_url_column_available:
                        job_payload["job_url"] = canonical.job_url
                    if exp_cls is not None:
                        job_payload.update(
                            {
                                "experience_level": exp_cls.experience_level,
                                "experience_classification_status": exp_cls.classification_status,
                                "experience_required_years_min": exp_cls.required_years_min,
                                "experience_required_years_max": exp_cls.required_years_max,
                                "experience_classification_reason": exp_cls.classification_reason,
                                "experience_evidence": exp_cls.evidence,
                                "experience_classifier_version": exp_cls.classifier_version,
                            }
                        )
                    pending_job_buffer.append(
                        (job_payload, skill_ids, job_key, stg.fetched_at, dedup_hash)
                    )
                    pending_buffer_keys.add(job_key)
                    if len(pending_job_buffer) >= batch_size:
                        _flush_job_buffer()

                report.lifecycle_decisions.append(
                    LifecycleDecision(
                        source_name=canonical.source_name,
                        source_job_id=canonical.source_job_id,
                        action="insert",
                        reason="New source_name + source_job_id inserted as active",
                    )
                )
                report.job_postings_inserted.append(
                    PlannedJobPosting(
                        stg_id=stg.stg_id,
                        source_name=canonical.source_name,
                        source_job_id=canonical.source_job_id,
                        title=canonical.title,
                        company_normalized_name=norm_co,
                        country_code=canonical.country_code,
                        work_mode=canonical.work_mode,
                        employment_type=canonical.employment_type.value,
                        salary_min=canonical.salary_min,
                        salary_max=canonical.salary_max,
                        salary_currency=canonical.salary_currency,
                        salary_period=canonical.salary_period,
                        dedup_hash=dedup_hash,
                        skills_count=len(skill_ids),
                        job_url=canonical.job_url,
                    )
                )
                report.job_skills_created += len(skill_ids)

            if not dry_run:
                _flush_job_buffer()

            # 6. Batch refresh and incremental update re-observed jobs
            if not dry_run and pending_updates:
                self._repo.update_existing_jobs_batch(
                    list(pending_updates.values()), batch_size=batch_size
                )
                for upd in pending_updates.values():
                    report.persisted_changed_job_ids.append(int(upd["job_id"]))
            if not dry_run and pending_update_skills:
                self._repo.insert_job_skills_bulk(
                    pending_update_skills, batch_size=max(batch_size * 4, 1000)
                )
            if not dry_run and pending_refreshes:
                self._repo.refresh_job_observations_batch(
                    [(jid, seen_at, reactivate) for jid, (seen_at, reactivate) in pending_refreshes.items()]
                )

            # 7. Source-scoped expiry evaluation (strictly gated on complete, non-empty runs & consecutive threshold)
            pending_expiry_ids: list[int] = []
            pending_expiry_at: datetime | None = None
            pending_missing_increments: list[tuple[int, int, datetime]] = []
            if cfg.enable_expiry and source_observations:
                for source_name, obs in source_observations.items():
                    active_for_source = [
                        st
                        for st in existing_job_states.values()
                        if st.source_name == source_name and st.is_active
                    ]
                    if cfg.require_complete_run and obs.completeness != RunCompleteness.COMPLETE:
                        reason = f"Protected: run completeness is '{obs.completeness.value}', not 'complete'"
                        for st in active_for_source:
                            report.job_postings_protected_from_expiry.append(
                                (st.source_name, st.source_job_id, reason)
                            )
                            report.lifecycle_decisions.append(
                                LifecycleDecision(st.source_name, st.source_job_id, "protected", reason)
                            )
                        continue
                    if not obs.observed_job_ids:
                        reason = "Protected: empty observed_job_ids set"
                        for st in active_for_source:
                            report.job_postings_protected_from_expiry.append(
                                (st.source_name, st.source_job_id, reason)
                            )
                            report.lifecycle_decisions.append(
                                LifecycleDecision(st.source_name, st.source_job_id, "protected", reason)
                            )
                        continue

                    min_missing_threshold = max(1, cfg.consecutive_missing_threshold)
                    for st in active_for_source:
                        if st.source_job_id in obs.observed_job_ids:
                            continue
                        age_days = (obs.observed_at - st.last_seen_at).total_seconds() / 86400.0
                        new_missing_count = st.consecutive_missing_runs + 1
                        if new_missing_count >= min_missing_threshold and age_days >= cfg.expiry_after_days:
                            if cfg.verify_before_expiry and availability_checker is not None:
                                live_ok = availability_checker(st.job_url)
                                if live_ok is True:
                                    report.expiry_verification_live_protected += 1
                                    reason = (
                                        f"Protected: availability check verified job still active "
                                        f"(missing={new_missing_count}, age={age_days:.1f}d)"
                                    )
                                    report.job_postings_protected_from_expiry.append(
                                        (st.source_name, st.source_job_id, reason)
                                    )
                                    report.lifecycle_decisions.append(
                                        LifecycleDecision(st.source_name, st.source_job_id, "protected", reason)
                                    )
                                    continue

                            pending_expiry_ids.append(st.job_id)
                            pending_expiry_at = obs.observed_at
                            report.job_postings_expired.append((st.source_name, st.source_job_id))
                            report.lifecycle_decisions.append(
                                LifecycleDecision(
                                    st.source_name,
                                    st.source_job_id,
                                    "expire",
                                    (
                                        f"Missing from {new_missing_count}/{min_missing_threshold} complete "
                                        f"'{source_name}' run(s) for {age_days:.1f}d (>= {cfg.expiry_after_days}d)"
                                    ),
                                )
                            )
                        else:
                            pending_missing_increments.append((st.job_id, new_missing_count, obs.observed_at))
                            report.expiry_candidates_incremented += 1
                            reason = (
                                f"Protected: missing_runs={new_missing_count}/{min_missing_threshold}, "
                                f"age={age_days:.1f}d/{cfg.expiry_after_days}d"
                            )
                            report.job_postings_protected_from_expiry.append(
                                (st.source_name, st.source_job_id, reason)
                            )
                            report.lifecycle_decisions.append(
                                LifecycleDecision(st.source_name, st.source_job_id, "protected", reason)
                            )

            if not dry_run and pending_missing_increments:
                self._repo.increment_missing_runs_batch(pending_missing_increments)
            if not dry_run and pending_expiry_ids:
                self._repo.expire_jobs_batch(pending_expiry_ids, expired_at=pending_expiry_at)

        if not dry_run and self._conn is not None:
            with self._conn.transaction():
                _execute_load()
        else:
            _execute_load()

        self._logger.info(
            "CoreLoader completed (dry_run=%s): eligible=%d, jobs=%d, skipped_dup=%d, skills=%d",
            dry_run,
            report.eligible_staging_count,
            len(report.job_postings_inserted),
            len(report.job_postings_skipped_duplicate),
            report.job_skills_created,
        )
        return report

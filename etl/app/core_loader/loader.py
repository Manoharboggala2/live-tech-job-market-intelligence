"""Modular core loader transforming validated staging rows into canonical core entities."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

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

        staging_rows = self._repo.fetch_staging_rows(limit=limit)
        if prefer_ats_precedence:
            staging_rows = sorted(
                staging_rows,
                key=lambda s: (source_priority(s.source_name), s.stg_id),
            )
        report.total_staging_scanned = len(staging_rows)

        companies_cache = self._repo.fetch_existing_companies()
        locations_cache = self._repo.fetch_existing_locations()
        skills_cache = self._repo.fetch_existing_skills()
        existing_job_states = self._repo.fetch_existing_job_states()
        existing_hashes = self._repo.fetch_existing_dedup_hashes()

        seen_companies_inserted: set[str] = set()
        seen_locations_inserted: set[tuple[str | None, str | None, str | None, str | None, str]] = set()
        seen_skills_inserted: set[str] = set()
        temp_id = {"company": -1, "location": -1, "skill": -1, "job": -1}
        pending_refreshes: dict[int, tuple[datetime, bool]] = {}
        pending_job_buffer: list[tuple[dict[str, Any], list[int], tuple[str, str], datetime, str]] = []
        pending_buffer_keys: set[tuple[str, str]] = set()

        def _flush_job_buffer() -> None:
            if not pending_job_buffer:
                return
            payloads = [item[0] for item in pending_job_buffer]
            job_id_map = self._repo.insert_job_postings_batch(payloads, batch_size=batch_size)
            bulk_skills: list[tuple[int, int, Decimal]] = []
            for _payload, skill_ids, j_key, fetched_at, d_hash in pending_job_buffer:
                jid = job_id_map[j_key]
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
                    if should_refresh:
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

                    raw_skills = (
                        stg.raw_payload.get("skills")
                        if isinstance(stg.raw_payload.get("skills"), list)
                        else stg.raw_payload.get("tags")
                    )
                    explicit_skills = (
                        [str(s) for s in raw_skills] if isinstance(raw_skills, list) else []
                    )
                    if extract_skills_from_description:
                        ext_res = extract_skills(
                            explicit_skills=explicit_skills,
                            description=canonical.description,
                            supplement_from_description=supplement_skills_from_description,
                        )
                        skill_cls = ext_res.classified_explicit
                        canonical.skills = ext_res.skills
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
                        skill_cls = classify_skill_tags(explicit_skills)
                        canonical.skills = skill_cls.technical_skills
                        if not canonical.skills:
                            report.jobs_with_zero_skills += 1
                        else:
                            report.jobs_with_explicit_skills += 1
                            report.skills_from_explicit_count += len(canonical.skills)
                    report.excluded_skill_tags.extend(skill_cls.excluded_tags)
                    report.ambiguous_skill_tags.extend(skill_cls.ambiguous_tags)
                    report.duplicate_skill_tags.extend(skill_cls.duplicate_tags)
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
                if norm_co in companies_cache:
                    company_id = companies_cache[norm_co].company_id
                    report.companies_reused.append(norm_co)
                else:
                    if dry_run:
                        temp_id["company"] -= 1
                        company_id = temp_id["company"]
                    else:
                        company_id = self._repo.insert_company(canonical.company_name, norm_co)
                    companies_cache[norm_co] = ExistingCompany(
                        company_id, canonical.company_name, norm_co
                    )
                    if norm_co not in seen_companies_inserted:
                        seen_companies_inserted.add(norm_co)
                        report.companies_inserted.append(norm_co)

                # 2. Location mapping (includes region; never fabricates city/country)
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
                    location_id = locations_cache[loc_key].location_id
                    report.locations_reused.append(loc_summary)
                else:
                    if dry_run:
                        temp_id["location"] -= 1
                        location_id = temp_id["location"]
                    else:
                        location_id = self._repo.insert_location(
                            canonical.raw_location,
                            canonical.country_code,
                            canonical.country_name,
                            canonical.city,
                            canonical.region,
                            canonical.work_mode.value,
                        )
                    locations_cache[loc_key] = ExistingLocation(
                        location_id,
                        canonical.country_code,
                        canonical.country_name,
                        canonical.city,
                        canonical.region,
                        canonical.work_mode.value,
                    )
                    if loc_key not in seen_locations_inserted:
                        seen_locations_inserted.add(loc_key)
                        report.locations_inserted.append(loc_summary)

                if (
                    canonical.raw_location
                    and canonical.country_code == "XX"
                    and canonical.region not in {"Worldwide", "Global"}
                ):
                    report.manual_review_notes.append(
                        f"stg_id={stg.stg_id} ({stg.source_name}): raw_location={canonical.raw_location!r} resolved to XX"
                    )

                # 3. Skills mapping (technical skills only)
                skill_ids: list[int] = []
                seen_job_skill_ids: set[int] = set()
                for skill_name in canonical.skills:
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
                    if sid in seen_job_skill_ids:
                        report.duplicate_job_skill_prevented += 1
                    else:
                        seen_job_skill_ids.add(sid)
                        skill_ids.append(sid)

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

            # 6. Batch refresh re-observed jobs
            if not dry_run and pending_refreshes:
                self._repo.refresh_job_observations_batch(
                    [(jid, seen_at, reactivate) for jid, (seen_at, reactivate) in pending_refreshes.items()]
                )

            # 7. Source-scoped expiry evaluation (strictly gated on complete, non-empty runs)
            pending_expiry_ids: list[int] = []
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

                    for st in active_for_source:
                        if st.source_job_id in obs.observed_job_ids:
                            continue
                        age_days = (obs.observed_at - st.last_seen_at).total_seconds() / 86400.0
                        if age_days >= cfg.expiry_after_days:
                            pending_expiry_ids.append(st.job_id)
                            report.job_postings_expired.append((st.source_name, st.source_job_id))
                            report.lifecycle_decisions.append(
                                LifecycleDecision(
                                    st.source_name,
                                    st.source_job_id,
                                    "expire",
                                    f"Missing from complete '{source_name}' run for {age_days:.1f}d (>= {cfg.expiry_after_days}d)",
                                )
                            )
                        else:
                            reason = f"Protected: within grace window ({age_days:.1f}d < {cfg.expiry_after_days}d)"
                            report.job_postings_protected_from_expiry.append(
                                (st.source_name, st.source_job_id, reason)
                            )
                            report.lifecycle_decisions.append(
                                LifecycleDecision(st.source_name, st.source_job_id, "protected", reason)
                            )

            if not dry_run and pending_expiry_ids:
                self._repo.expire_jobs_batch(pending_expiry_ids)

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

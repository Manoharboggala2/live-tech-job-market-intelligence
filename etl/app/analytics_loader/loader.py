"""Analytics star-schema loader (dimensions, daily snapshot facts, and skill bridges)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from app.analytics_loader.models import AnalyticsLoadReport
from app.analytics_loader.repository import AnalyticsRepository
from app.core.logging import get_etl_logger


class AnalyticsLoader:
    """Synchronizes dimensions and loads daily snapshot facts/bridges for a snapshot date."""

    def __init__(self, repository: AnalyticsRepository, conn: Any | None = None) -> None:
        self._repo = repository
        self._conn = conn
        self._logger = get_etl_logger("etl.analytics_loader")

    def run(
        self,
        *,
        snapshot_date: date | None = None,
        dry_run: bool = True,
        limit: int | None = None,
        batch_size: int = 250,
    ) -> AnalyticsLoadReport:
        if batch_size < 1:
            raise ValueError("batch_size must be >= 1")
        snap_date = snapshot_date or datetime.now(timezone.utc).date()
        report = AnalyticsLoadReport(
            dry_run=dry_run,
            snapshot_date=snap_date,
            batch_size_used=batch_size,
        )

        if not self._repo.date_exists(snap_date):
            report.errors.append(f"snapshot_date {snap_date.isoformat()} not found in dim_date")
            return report

        core_jobs = self._repo.fetch_core_jobs(limit=limit)
        report.core_jobs_scanned = len(core_jobs)

        skills_by_job: dict[int, list[tuple[int, Decimal]]] = defaultdict(list)
        for js in self._repo.fetch_core_job_skills():
            skills_by_job[js.job_id].append((js.skill_id, js.confidence))

        roles_cache = self._repo.fetch_existing_roles()
        emp_cache = self._repo.fetch_existing_employment_types()
        countries_cache = self._repo.fetch_existing_countries()
        dim_skills = self._repo.fetch_existing_dim_skills()
        existing_facts = self._repo.fetch_existing_facts_for_date(snap_date)

        seen_roles_ins: set[str] = set()
        seen_emp_ins: set[str] = set()
        seen_countries_ins: set[str] = set()
        temp_id = {"role": -1, "emp": -1, "fact": -1}
        pending_fact_buffer: list[tuple[dict[str, Any], list[tuple[int, Decimal]], bool]] = []

        def _flush_fact_buffer() -> None:
            if not pending_fact_buffer:
                return
            payloads = [item[0] for item in pending_fact_buffer]
            fact_id_map = self._repo.upsert_fact_job_postings_batch(
                payloads, batch_size=batch_size
            )
            bulk_bridges: list[tuple[int, int, Decimal]] = []
            for payload, bridge_items, is_update in pending_fact_buffer:
                jid = payload["job_id"]
                fid = fact_id_map[jid]
                if is_update:
                    report.facts_updated += 1
                else:
                    existing_facts[jid] = fid
                    report.facts_inserted += 1
                for sid, conf in bridge_items:
                    bulk_bridges.append((fid, sid, conf))
            if bulk_bridges:
                self._repo.upsert_bridge_job_skills_bulk(
                    bulk_bridges, batch_size=max(batch_size * 4, 1000)
                )
            pending_fact_buffer.clear()
            report.batch_flushes += 1

        def _execute() -> None:
            for job in core_jobs:
                role_name = (job.technology_role or "").strip()
                emp_name = (job.employment_type or "").strip()
                if not role_name or not emp_name:
                    report.invalid_jobs.append((job.job_id, "Missing technology_role or employment_type"))
                    continue

                report.eligible_jobs += 1

                # 1. Country dimension
                cc = (job.country_code or "XX").strip() or "XX"
                cn = (job.country_name or "Unknown / Global").strip() or "Unknown / Global"
                if cc in countries_cache:
                    report.countries_reused.append(cc)
                else:
                    if not dry_run:
                        self._repo.upsert_country(cc, cn)
                    countries_cache.add(cc)
                    if cc not in seen_countries_ins:
                        seen_countries_ins.add(cc)
                        report.countries_inserted.append(cc)

                # 2. Role dimension
                if role_name in roles_cache:
                    role_id = roles_cache[role_name]
                    report.roles_reused.append(role_name)
                else:
                    if dry_run:
                        temp_id["role"] -= 1
                        role_id = temp_id["role"]
                    else:
                        role_id = self._repo.upsert_role(role_name)
                    roles_cache[role_name] = role_id
                    if role_name not in seen_roles_ins:
                        seen_roles_ins.add(role_name)
                        report.roles_inserted.append(role_name)

                # 3. Employment type dimension (includes 'Unknown' if present)
                if emp_name in emp_cache:
                    emp_type_id = emp_cache[emp_name]
                    report.employment_types_reused.append(emp_name)
                else:
                    if dry_run:
                        temp_id["emp"] -= 1
                        emp_type_id = temp_id["emp"]
                    else:
                        emp_type_id = self._repo.upsert_employment_type(emp_name)
                    emp_cache[emp_name] = emp_type_id
                    if emp_name not in seen_emp_ins:
                        seen_emp_ins.add(emp_name)
                        report.employment_types_inserted.append(emp_name)

                # 4. Bridge items preparation (deduplicated per fact_id, skill_id)
                bridge_items: list[tuple[int, Decimal]] = []
                seen_sids: set[int] = set()
                for sid, conf in skills_by_job.get(job.job_id, []):
                    if sid not in dim_skills:
                        report.errors.append(f"skill_id={sid} missing from dim_skill (job_id={job.job_id})")
                        continue
                    if sid in seen_sids:
                        report.bridges_deduplicated += 1
                        continue
                    seen_sids.add(sid)
                    report.skills_reused_count += 1
                    bridge_items.append((sid, conf))

                # 5. Fact upsert on (job_id, date_key) (batched in live mode, simulated in dry-run)
                is_update = job.job_id in existing_facts
                if dry_run:
                    if is_update:
                        fact_id = existing_facts[job.job_id]
                        report.facts_updated += 1
                    else:
                        temp_id["fact"] -= 1
                        fact_id = temp_id["fact"]
                        existing_facts[job.job_id] = fact_id
                        report.facts_inserted += 1
                else:
                    fact_payload = {
                        "job_id": job.job_id,
                        "date_key": snap_date,
                        "country_code": cc,
                        "role_id": role_id,
                        "employment_type_id": emp_type_id,
                        "work_mode": job.work_mode,
                        "salary_min": job.salary_min,
                        "salary_max": job.salary_max,
                        "salary_currency": job.salary_currency,
                        "salary_period": job.salary_period,
                        "posted_date": job.posted_date,
                        "is_active": job.is_active,
                    }
                    pending_fact_buffer.append((fact_payload, bridge_items, is_update))
                    if len(pending_fact_buffer) >= batch_size:
                        _flush_fact_buffer()

                report.bridges_planned += len(bridge_items)

            if not dry_run:
                _flush_fact_buffer()

        if not dry_run and self._conn is not None:
            with self._conn.transaction():
                _execute()
        else:
            _execute()

        self._logger.info(
            "AnalyticsLoader completed (dry_run=%s, date=%s): facts_ins=%d, facts_upd=%d, bridges=%d",
            dry_run,
            snap_date,
            report.facts_inserted,
            report.facts_updated,
            report.bridges_planned,
        )
        return report

"""Alert matching & notification delivery engine (Phase 30.5)."""

from __future__ import annotations

import importlib.util
import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

if __package__ and __package__.startswith("app."):
    from app.services.email_provider import EmailProvider, MockEmailProvider
    from app.services.skill_match import compute_skill_match
else:
    _ep_name = "_shared_backend_email_provider"
    _ep_mod = sys.modules.get(_ep_name)
    if _ep_mod is None:
        _ep_path = Path(__file__).with_name("email_provider.py")
        _ep_spec = importlib.util.spec_from_file_location(_ep_name, _ep_path)
        if _ep_spec is None or _ep_spec.loader is None:
            raise ImportError(f"Unable to load email_provider from {_ep_path}")
        _ep_mod = importlib.util.module_from_spec(_ep_spec)
        sys.modules[_ep_name] = _ep_mod
        _ep_spec.loader.exec_module(_ep_mod)
    EmailProvider = _ep_mod.EmailProvider  # type: ignore[misc,assignment]
    MockEmailProvider = _ep_mod.MockEmailProvider  # type: ignore[misc,assignment]

    @dataclass(frozen=True)
    class _StandaloneSkillMatch:
        match_percentage: float
        has_skill_requirements: bool

    def compute_skill_match(  # type: ignore[no-redef]
        *,
        confirmed_user_skills: list[dict[str, Any]],
        job_required_skills: list[dict[str, Any]],
    ) -> _StandaloneSkillMatch:
        user_ids = {int(r["skill_id"]) for r in confirmed_user_skills}
        req_ids = {int(r["skill_id"]) for r in job_required_skills}
        total_req = len(req_ids)
        matched = len(req_ids & user_ids)
        pct = round((matched / total_req) * 100.0, 1) if total_req > 0 else 0.0
        return _StandaloneSkillMatch(
            match_percentage=pct,
            has_skill_requirements=total_req > 0,
        )

logger = logging.getLogger(__name__)


@dataclass
class AlertEvaluationReport:
    jobs_evaluated: int = 0
    alerts_evaluated: int = 0
    matches_found: int = 0
    in_app_notifications_created: int = 0
    duplicate_notifications_skipped: int = 0
    emails_sent: int = 0
    emails_skipped_duplicate: int = 0
    emails_failed: int = 0
    errors: list[str] = field(default_factory=list)
    skipped_reason: str | None = None


class AlertEvaluationStorage(Protocol):
    """Persistence contract for evaluating active alerts against changed jobs."""

    def fetch_active_alerts(self) -> list[dict[str, Any]]: ...

    def fetch_jobs_by_ids(self, job_ids: list[int]) -> list[dict[str, Any]]: ...

    def fetch_job_skills_map(self, job_ids: list[int]) -> dict[int, list[dict[str, Any]]]: ...

    def fetch_confirmed_user_skills_map(
        self, user_ids: list[str]
    ) -> dict[str, list[dict[str, Any]]]: ...

    def insert_in_app_notification(
        self,
        *,
        user_id: str,
        alert_id: str,
        job_id: int,
        title: str,
        message: str,
        match_percentage: float | None,
    ) -> bool: ...

    def has_successful_delivery(
        self, *, alert_id: str, job_id: int, channel: str
    ) -> bool: ...

    def record_delivery(
        self,
        *,
        alert_id: str,
        user_id: str,
        job_id: int,
        channel: str,
        delivery_status: str,
        error_message: str | None = None,
    ) -> None: ...

    def mark_alerts_evaluated(self, alert_ids: list[str]) -> None: ...


def does_job_match_alert(
    *,
    job: dict[str, Any],
    job_skills: list[dict[str, Any]],
    alert: dict[str, Any],
    confirmed_user_skills: list[dict[str, Any]],
) -> tuple[bool, float | None]:
    """Evaluate a single job against an alert's filters and skill-match threshold."""
    keywords = [str(k).strip().lower() for k in (alert.get("keywords") or []) if str(k).strip()]
    if keywords:
        haystack = " ".join(
            [
                str(job.get("title") or ""),
                str(job.get("company_name") or ""),
                str(job.get("description") or ""),
            ]
        ).lower()
        if not any(kw in haystack for kw in keywords):
            return False, None

    countries = {str(c).strip().upper() for c in (alert.get("countries") or []) if str(c).strip()}
    if countries:
        job_country = str(job.get("country_code") or "").strip().upper()
        if job_country not in countries:
            return False, None

    locations = [str(l).strip().lower() for l in (alert.get("locations") or []) if str(l).strip()]
    if locations:
        job_loc = str(job.get("location_label") or "").lower()
        if not any(loc in job_loc for loc in locations):
            return False, None

    exp_levels = {
        str(e).strip().lower()
        for e in (alert.get("experience_levels") or [])
        if str(e).strip()
    }
    if exp_levels:
        job_exp = str(job.get("experience_level") or "not_specified").strip().lower()
        if job_exp not in exp_levels:
            return False, None

    req_skill_ids = {int(s) for s in (alert.get("required_skill_ids") or [])}
    job_skill_ids = {int(s["skill_id"]) for s in job_skills}
    if req_skill_ids and not req_skill_ids.issubset(job_skill_ids):
        return False, None

    comp = compute_skill_match(
        confirmed_user_skills=confirmed_user_skills,
        job_required_skills=job_skills,
    )
    min_match = alert.get("min_match_percentage")
    if min_match is not None:
        if not comp.has_skill_requirements or comp.match_percentage < float(min_match):
            return False, comp.match_percentage

    return True, comp.match_percentage if comp.has_skill_requirements else None


class AlertEvaluator:
    """Batch-evaluates newly inserted/updated jobs against active user alerts."""

    def __init__(
        self,
        storage: AlertEvaluationStorage,
        email_provider: EmailProvider | None = None,
        batch_size: int = 100,
    ) -> None:
        self._storage = storage
        self._email_provider = email_provider or MockEmailProvider()
        self._batch_size = max(1, batch_size)

    def evaluate_changed_jobs(self, changed_job_ids: list[int]) -> AlertEvaluationReport:
        report = AlertEvaluationReport()
        unique_job_ids = list(dict.fromkeys(int(jid) for jid in changed_job_ids if jid))
        if not unique_job_ids:
            return report

        alerts = self._storage.fetch_active_alerts()
        if not alerts:
            return report
        report.alerts_evaluated = len(alerts)

        user_ids = list({str(a["user_id"]) for a in alerts})
        confirmed_map = self._storage.fetch_confirmed_user_skills_map(user_ids)

        for start in range(0, len(unique_job_ids), self._batch_size):
            batch_ids = unique_job_ids[start : start + self._batch_size]
            jobs = self._storage.fetch_jobs_by_ids(batch_ids)
            job_skills_map = self._storage.fetch_job_skills_map(batch_ids)
            report.jobs_evaluated += len(jobs)

            for job in jobs:
                jid = int(job["job_id"])
                jskills = job_skills_map.get(jid, [])
                for alert in alerts:
                    try:
                        self._process_alert_for_job(
                            alert=alert,
                            job=job,
                            job_skills=jskills,
                            confirmed_user_skills=confirmed_map.get(str(alert["user_id"]), []),
                            report=report,
                        )
                    except Exception as exc:
                        report.errors.append(
                            f"alert={alert.get('alert_id')} job={jid}: {type(exc).__name__}"
                        )
                        logger.warning(
                            "Partial alert evaluation failure (alert=%s, job=%s, err=%s)",
                            alert.get("alert_id"),
                            jid,
                            type(exc).__name__,
                        )

        self._storage.mark_alerts_evaluated([str(a["alert_id"]) for a in alerts])
        return report

    def _process_alert_for_job(
        self,
        *,
        alert: dict[str, Any],
        job: dict[str, Any],
        job_skills: list[dict[str, Any]],
        confirmed_user_skills: list[dict[str, Any]],
        report: AlertEvaluationReport,
    ) -> None:
        matched, match_pct = does_job_match_alert(
            job=job,
            job_skills=job_skills,
            alert=alert,
            confirmed_user_skills=confirmed_user_skills,
        )
        if not matched:
            return

        report.matches_found += 1
        alert_id = str(alert["alert_id"])
        user_id = str(alert["user_id"])
        jid = int(job["job_id"])
        alert_name = str(alert["alert_name"])
        job_title = str(job["title"])
        company_name = str(job["company_name"])

        if alert.get("notify_in_app", True):
            pct_label = f" ({match_pct}% skill match)" if match_pct is not None else ""
            inserted = self._storage.insert_in_app_notification(
                user_id=user_id,
                alert_id=alert_id,
                job_id=jid,
                title=f"New match for '{alert_name}': {job_title}",
                message=f"{job_title} at {company_name}{pct_label} matched your alert.",
                match_percentage=match_pct,
            )
            if inserted:
                report.in_app_notifications_created += 1
                self._storage.record_delivery(
                    alert_id=alert_id,
                    user_id=user_id,
                    job_id=jid,
                    channel="in_app",
                    delivery_status="sent",
                )
            else:
                report.duplicate_notifications_skipped += 1

        if alert.get("notify_email", False):
            if self._storage.has_successful_delivery(
                alert_id=alert_id, job_id=jid, channel="email"
            ):
                report.emails_skipped_duplicate += 1
                return

            user_email = str(alert.get("user_email") or "").strip()
            if not user_email:
                self._storage.record_delivery(
                    alert_id=alert_id,
                    user_id=user_id,
                    job_id=jid,
                    channel="email",
                    delivery_status="skipped",
                    error_message="Missing user email",
                )
                return

            result = self._email_provider.send_job_alert_email(
                to_email=user_email,
                subject=f"[{alert_name}] {job_title} at {company_name}",
                body_text=(
                    f"A new job matched your alert '{alert_name}':\n"
                    f"Role: {job_title}\n"
                    f"Company: {company_name}\n"
                    f"Location: {job.get('location_label', 'Unspecified')}\n"
                ),
            )
            if result.success:
                report.emails_sent += 1
                self._storage.record_delivery(
                    alert_id=alert_id,
                    user_id=user_id,
                    job_id=jid,
                    channel="email",
                    delivery_status="sent",
                )
            else:
                report.emails_failed += 1
                self._storage.record_delivery(
                    alert_id=alert_id,
                    user_id=user_id,
                    job_id=jid,
                    channel="email",
                    delivery_status="failed",
                    error_message=result.error_message,
                )

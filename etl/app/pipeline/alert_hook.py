"""Non-fatal post-ETL job alert evaluation hook (Phase 30.5)."""

from __future__ import annotations

from collections import defaultdict
import importlib.util
import os
from pathlib import Path
import sys
from types import ModuleType
from typing import Any

from app.core.logging import get_etl_logger

logger = get_etl_logger("etl.alert_hook")


def _load_backend_service_module(module_name: str, filename: str) -> ModuleType:
    """Load a backend/app/services module in isolation without touching sys.modules['app']."""
    existing = sys.modules.get(module_name)
    if existing is not None:
        return existing

    service_path = (
        Path(__file__).resolve().parents[3]
        / "backend"
        / "app"
        / "services"
        / filename
    )
    if not service_path.is_file():
        raise FileNotFoundError(f"Backend service module not found at {service_path}")

    spec = importlib.util.spec_from_file_location(module_name, service_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to create module spec for {service_path}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(module_name, None)
        raise
    return module


class PsycopgAlertEvaluationStorage:
    """Synchronous psycopg3 storage adapter for post-ETL alert evaluation."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def tables_ready(self) -> bool:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*)::int
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name = ANY(%s)
                """,
                (["job_alerts", "user_notifications", "job_alert_deliveries"],),
            )
            row = cur.fetchone()
            return bool(row and int(row[0]) == 3)

    def fetch_active_alerts(self) -> list[dict[str, Any]]:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT a.alert_id,
                       a.user_id,
                       u.email AS user_email,
                       a.alert_name,
                       a.keywords,
                       a.countries,
                       a.locations,
                       a.experience_levels,
                       a.required_skill_ids,
                       a.min_match_percentage,
                       a.notify_in_app,
                       a.notify_email
                FROM public.job_alerts a
                JOIN public.users u ON u.user_id = a.user_id
                WHERE a.is_active = TRUE AND u.is_active = TRUE
                """
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]

    def fetch_jobs_by_ids(self, job_ids: list[int]) -> list[dict[str, Any]]:
        if not job_ids:
            return []
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT jp.job_id,
                       jp.title,
                       comp.name AS company_name,
                       jp.description,
                       COALESCE(
                           NULLIF(TRIM(BOTH ', ' FROM CONCAT_WS(', ', loc.city, loc.state)), ''),
                           NULLIF(loc.raw_location, ''),
                           NULLIF(loc.country_name, ''),
                           'Unspecified'
                       ) AS location_label,
                       COALESCE(loc.country_code, 'XX') AS country_code,
                       jp.experience_level
                FROM public.job_postings jp
                JOIN public.companies comp ON comp.company_id = jp.company_id
                LEFT JOIN public.locations loc ON loc.location_id = jp.location_id
                WHERE jp.job_id = ANY(%s) AND jp.is_active = TRUE
                """,
                (job_ids,),
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]

    def fetch_job_skills_map(self, job_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
        if not job_ids:
            return {}
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT DISTINCT js.job_id, s.skill_id, s.name, s.category
                FROM public.job_skills js
                JOIN public.skills s ON s.skill_id = js.skill_id
                WHERE js.job_id = ANY(%s) AND s.is_active = TRUE
                """,
                (job_ids,),
            )
            grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
            for jid, sid, name, cat in cur.fetchall():
                grouped[int(jid)].append(
                    {"skill_id": int(sid), "name": name, "category": cat}
                )
            return grouped

    def fetch_confirmed_user_skills_map(
        self, user_ids: list[str]
    ) -> dict[str, list[dict[str, Any]]]:
        if not user_ids:
            return {}
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT DISTINCT us.user_id::text, s.skill_id, s.name, s.category
                FROM public.user_skills us
                JOIN public.skills s ON s.skill_id = us.skill_id
                WHERE us.user_id = ANY(%s::uuid[])
                  AND us.status = 'confirmed'
                  AND s.is_active = TRUE
                """,
                (user_ids,),
            )
            grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for uid, sid, name, cat in cur.fetchall():
                grouped[str(uid)].append(
                    {"skill_id": int(sid), "name": name, "category": cat}
                )
            return grouped

    def insert_in_app_notification(
        self,
        *,
        user_id: str,
        alert_id: str,
        job_id: int,
        title: str,
        message: str,
        match_percentage: float | None,
    ) -> bool:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.user_notifications (
                    user_id, alert_id, job_id, title, message, match_percentage
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (user_id, alert_id, job_id) DO NOTHING
                RETURNING notification_id
                """,
                (user_id, alert_id, job_id, title, message, match_percentage),
            )
            return cur.fetchone() is not None

    def has_successful_delivery(
        self, *, alert_id: str, job_id: int, channel: str
    ) -> bool:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT 1
                FROM public.job_alert_deliveries
                WHERE alert_id = %s
                  AND job_id = %s
                  AND channel = %s
                  AND delivery_status = 'sent'
                """,
                (alert_id, job_id, channel),
            )
            return cur.fetchone() is not None

    def record_delivery(
        self,
        *,
        alert_id: str,
        user_id: str,
        job_id: int,
        channel: str,
        delivery_status: str,
        error_message: str | None = None,
    ) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.job_alert_deliveries (
                    alert_id,
                    user_id,
                    job_id,
                    channel,
                    delivery_status,
                    attempt_count,
                    error_message,
                    delivered_at
                )
                VALUES (
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    1,
                    %s,
                    CASE WHEN %s = 'sent' THEN CURRENT_TIMESTAMP ELSE NULL END
                )
                ON CONFLICT (alert_id, job_id, channel) DO UPDATE SET
                    delivery_status = EXCLUDED.delivery_status,
                    attempt_count = public.job_alert_deliveries.attempt_count + 1,
                    error_message = EXCLUDED.error_message,
                    delivered_at = COALESCE(
                        public.job_alert_deliveries.delivered_at,
                        EXCLUDED.delivered_at
                    )
                """,
                (
                    alert_id,
                    user_id,
                    job_id,
                    channel,
                    delivery_status,
                    error_message,
                    delivery_status,
                ),
            )

    def mark_alerts_evaluated(self, alert_ids: list[str]) -> None:
        if not alert_ids:
            return
        with self._conn.cursor() as cur:
            cur.execute(
                """
                UPDATE public.job_alerts
                SET last_evaluated_at = CURRENT_TIMESTAMP
                WHERE alert_id = ANY(%s::uuid[])
                """,
                (alert_ids,),
            )


def run_post_etl_alert_evaluation(
    conn: Any,
    changed_job_ids: list[int],
    *,
    email_provider: Any | None = None,
) -> dict[str, Any]:
    """Evaluate active job alerts for newly inserted/updated jobs without failing ETL."""
    if not changed_job_ids:
        return {"jobs_evaluated": 0, "skipped_reason": "no_changed_jobs"}

    try:
        storage = PsycopgAlertEvaluationStorage(conn)
        if not storage.tables_ready():
            logger.info("Job alert tables not present yet; skipping post-ETL alert evaluation")
            return {"jobs_evaluated": 0, "skipped_reason": "migration_007_not_applied"}

        email_mod = _load_backend_service_module(
            "_shared_backend_email_provider", "email_provider.py"
        )
        eval_mod = _load_backend_service_module(
            "_shared_backend_alert_evaluator", "alert_evaluator.py"
        )
        AlertEvaluator = eval_mod.AlertEvaluator
        MockEmailProvider = email_mod.MockEmailProvider
        SmtpEmailProvider = email_mod.SmtpEmailProvider

        provider = email_provider
        if provider is None:
            smtp_host = os.getenv("ALERT_SMTP_HOST", "").strip()
            if smtp_host:
                provider = SmtpEmailProvider(
                    host=smtp_host,
                    port=int(os.getenv("ALERT_SMTP_PORT", "587")),
                    username=os.getenv("ALERT_SMTP_USER") or None,
                    password=os.getenv("ALERT_SMTP_PASSWORD") or None,
                    from_email=os.getenv("ALERT_FROM_EMAIL", "no-reply@techjobmarket.local"),
                )
            else:
                provider = MockEmailProvider()

        report = AlertEvaluator(storage=storage, email_provider=provider).evaluate_changed_jobs(
            changed_job_ids
        )
        conn.commit()
        return {
            "jobs_evaluated": report.jobs_evaluated,
            "alerts_evaluated": report.alerts_evaluated,
            "matches_found": report.matches_found,
            "in_app_notifications_created": report.in_app_notifications_created,
            "emails_sent": report.emails_sent,
            "emails_failed": report.emails_failed,
            "errors": report.errors,
        }
    except Exception as exc:
        try:
            conn.rollback()
        except Exception:
            pass
        logger.warning("Post-ETL alert evaluation failed non-fatally (%s)", type(exc).__name__)
        return {"jobs_evaluated": 0, "error": type(exc).__name__}

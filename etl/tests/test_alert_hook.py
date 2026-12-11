"""Tests for Phase 30.5 non-fatal post-ETL job alert evaluation hook and import isolation."""

from __future__ import annotations

from datetime import datetime, timezone
import sys
from unittest.mock import patch

import app as etl_app_pkg
from app.core_loader.loader import CoreLoader
from app.core_loader.models import LifecycleConfig, SourceObservation, StagingRowInput
from app.core_loader.repository import InMemoryCoreRepository
from app.models.enums import RunCompleteness
from app.pipeline.alert_hook import run_post_etl_alert_evaluation


def test_core_loader_tracks_persisted_changed_job_ids() -> None:
    repo = InMemoryCoreRepository()
    now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    repo.staging_rows.append(
        StagingRowInput(
            stg_id=1,
            source_name="remoteok",
            source_job_id="rk-901",
            raw_payload={
                "source_name": "remoteok",
                "source_job_id": "rk-901",
                "title": "Senior Python Backend Engineer",
                "description": "3-5 years Python and PostgreSQL experience.",
                "company_name": "Acme Cloud",
                "location": "Remote",
                "work_mode": "remote",
                "employment_type": "full_time",
                "technology_role": "Backend Engineer",
                "skills": ["Python"],
                "job_url": "https://acme.example/901",
                "dedup_hash": "hash-901",
            },
            fetched_at=now,
            status="validated",
        )
    )
    obs = {
        "remoteok": SourceObservation(
            source_name="remoteok",
            completeness=RunCompleteness.COMPLETE,
            observed_job_ids={"rk-901"},
            observed_at=now,
        )
    }
    report = CoreLoader(repo, conn=None).run(
        dry_run=False,
        source_observations=obs,
        lifecycle_config=LifecycleConfig(enable_expiry=False),
    )
    assert len(report.persisted_changed_job_ids) == 1


class _MissingTablesCursor:
    def execute(self, *_args, **_kwargs) -> None:
        return None

    def fetchone(self):
        return (0,)

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        return None


class _MissingTablesConn:
    def cursor(self):
        return _MissingTablesCursor()

    def rollback(self) -> None:
        return None


class _BrokenConn:
    def cursor(self):
        raise RuntimeError("Simulated cursor error")

    def rollback(self) -> None:
        return None


class _AlertTablesReadyCursor:
    def __init__(self, state: dict) -> None:
        self._state = state
        self._rows: list = []
        self._one = None
        self.description: list[tuple[str]] = []

    def execute(self, sql: str, params=None) -> None:
        norm = " ".join(sql.split())
        self._rows = []
        self._one = None
        self.description = []

        if "FROM information_schema.tables" in norm:
            self._one = (3,)
        elif "FROM public.job_alerts a" in norm:
            self.description = [
                ("alert_id",),
                ("user_id",),
                ("user_email",),
                ("alert_name",),
                ("keywords",),
                ("countries",),
                ("locations",),
                ("experience_levels",),
                ("required_skill_ids",),
                ("min_match_percentage",),
                ("notify_in_app",),
                ("notify_email",),
            ]
            self._rows = [
                (
                    "00000000-0000-0000-0000-000000000001",
                    "00000000-0000-0000-0000-000000000010",
                    "user@example.com",
                    "Python Remote",
                    ["Python"],
                    ["IN"],
                    [],
                    ["mid"],
                    [1],
                    50.0,
                    True,
                    True,
                )
            ]
        elif "FROM public.user_skills us" in norm:
            self._rows = [
                ("00000000-0000-0000-0000-000000000010", 1, "Python", "Language")
            ]
        elif "FROM public.job_postings jp" in norm:
            self.description = [
                ("job_id",),
                ("title",),
                ("company_name",),
                ("description",),
                ("location_label",),
                ("country_code",),
                ("experience_level",),
            ]
            self._rows = [
                (
                    101,
                    "Python Backend Engineer",
                    "Acme",
                    "Python & PostgreSQL",
                    "Bengaluru",
                    "IN",
                    "mid",
                )
            ]
        elif "FROM public.job_skills js" in norm:
            self._rows = [(101, 1, "Python", "Language")]
        elif "INSERT INTO public.user_notifications" in norm:
            self._state["notifications"] += 1
            self._one = ("notif-1",)
        elif "FROM public.job_alert_deliveries" in norm:
            self._one = None
        elif "INSERT INTO public.job_alert_deliveries" in norm:
            self._state["deliveries"].append(params[3])
        elif "UPDATE public.job_alerts" in norm:
            self._state["evaluated_marked"] += 1

    def fetchone(self):
        return self._one

    def fetchall(self):
        return self._rows

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        return None


class _AlertTablesReadyConn:
    def __init__(self) -> None:
        self.state = {"notifications": 0, "deliveries": [], "evaluated_marked": 0}
        self.committed = False

    def cursor(self):
        return _AlertTablesReadyCursor(self.state)

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        return None


def test_post_etl_alert_hook_skips_when_missing_empty_or_broken() -> None:
    res_empty = run_post_etl_alert_evaluation(_MissingTablesConn(), [])
    assert res_empty["skipped_reason"] == "no_changed_jobs"

    res_skip = run_post_etl_alert_evaluation(_MissingTablesConn(), [101])
    assert res_skip["skipped_reason"] == "migration_007_not_applied"

    res_err = run_post_etl_alert_evaluation(_BrokenConn(), [101])
    assert res_err["error"] == "RuntimeError"


def test_post_etl_alert_hook_loads_backend_without_app_package_collision() -> None:
    # Reproduce collision preconditions: sys.modules['app'] is the ETL package
    assert sys.modules["app"] is etl_app_pkg
    conn = _AlertTablesReadyConn()

    res = run_post_etl_alert_evaluation(conn, [101])

    # sys.modules['app'] must remain untouched ETL package
    assert sys.modules["app"] is etl_app_pkg
    assert conn.committed is True
    assert res["jobs_evaluated"] == 1
    assert res["alerts_evaluated"] == 1
    assert res["matches_found"] == 1
    assert res["in_app_notifications_created"] == 1
    assert res["emails_sent"] == 1
    assert conn.state["notifications"] == 1
    assert conn.state["deliveries"] == ["in_app", "email"]
    assert conn.state["evaluated_marked"] == 1


def test_post_etl_alert_hook_handles_missing_backend_evaluator_non_fatally() -> None:
    conn = _AlertTablesReadyConn()
    with patch(
        "app.pipeline.alert_hook._load_backend_service_module",
        side_effect=FileNotFoundError("Missing backend evaluator"),
    ):
        res = run_post_etl_alert_evaluation(conn, [101])

    assert res["jobs_evaluated"] == 0
    assert res["error"] == "FileNotFoundError"

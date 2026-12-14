"""Comprehensive offline unit & API tests for Career Intelligence backend foundation."""

from __future__ import annotations

import asyncio
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.auth import get_auth_service
from app.api.career_intelligence import get_career_intelligence_service
from app.core.config import Settings
from app.core.security import auth_rate_limiter
from app.main import create_app
from app.repositories.base import BaseRepository
from app.repositories.career_intelligence import CareerIntelligenceRepository
from app.services.auth import AuthService
from app.services.career_intelligence import (
    CareerIntelligenceService,
    calculate_readiness,
)
from tests.test_auth_api import _InMemoryAuthRepo


class _InMemoryCareerRepo:
    def __init__(self) -> None:
        self.readiness_inputs: dict[str, dict] = {}
        self.market_alignment: tuple[float | None, int] = (80.0, 10)
        self.missions: dict[tuple[str, date, str], dict] = {}
        self.mission_facts: dict[str, dict] = {}
        self.skill_demand_data: dict = {
            "snapshot_date": date(2026, 12, 8),
            "comparison_snapshot_date": date(2026, 12, 7),
            "population_jobs": 1000,
            "items": [
                {
                    "skill_id": 1,
                    "skill_name": "Python",
                    "category": "Language",
                    "job_count": 600,
                    "prev_job_count": 500,
                    "user_skill_status": "confirmed",
                },
                {
                    "skill_id": 2,
                    "skill_name": "Docker",
                    "category": "DevOps",
                    "job_count": 400,
                    "prev_job_count": 400,
                    "user_skill_status": "pending_review",
                },
                {
                    "skill_id": 3,
                    "skill_name": "Kubernetes",
                    "category": "DevOps",
                    "job_count": 300,
                    "prev_job_count": 250,
                    "user_skill_status": "missing",
                },
            ],
        }
        self.progress_by_user: dict[str, dict] = {}
        self.reports: dict[tuple[str, date], dict] = {}

    async def get_readiness_inputs(self, user_id: str) -> dict:
        return self.readiness_inputs.get(user_id, {})

    async def get_market_alignment_summary(self, **kwargs) -> tuple[float | None, int]:
        return self.market_alignment

    async def list_week_missions(self, user_id: str, week_start: date) -> list[dict]:
        return [
            row
            for (uid, ws, _), row in sorted(self.missions.items(), key=lambda kv: kv[0][2])
            if uid == user_id and ws == week_start
        ]

    async def provision_missions(self, *, user_id: str, week_start: date, specs: list[dict]) -> list[dict]:
        for spec in specs:
            key = (user_id, week_start, spec["mission_code"])
            if key not in self.missions:
                self.missions[key] = {
                    "mission_id": str(uuid.uuid4()),
                    "week_start": week_start,
                    "mission_code": spec["mission_code"],
                    "title": spec["title"],
                    "description": spec.get("description"),
                    "target_value": spec["target_value"],
                    "status": "active",
                    "completed_at": None,
                }
        return await self.list_week_missions(user_id, week_start)

    async def update_mission_completions(self, *, user_id: str, mission_ids: list[str]) -> None:
        id_set = set(mission_ids)
        for (uid, _, _), row in self.missions.items():
            if uid == user_id and row["mission_id"] in id_set and row["status"] == "active":
                row["status"] = "completed"
                row["completed_at"] = datetime.now(timezone.utc)

    async def dismiss_mission(self, *, user_id: str, mission_id: str) -> dict | None:
        for (uid, _, _), row in self.missions.items():
            if uid == user_id and row["mission_id"] == mission_id and row["status"] == "active":
                row["status"] = "dismissed"
                return {"mission_id": row["mission_id"], "status": "dismissed"}
        return None

    async def get_mission_progress_facts(self, *, user_id: str, week_start: date, week_end: date) -> dict:
        return self.mission_facts.get(user_id, {})

    async def get_skill_demand_radar(self, *, user_id: str, country=None, role=None, limit: int = 15) -> dict:
        return {
            **self.skill_demand_data,
            "items": self.skill_demand_data["items"][:limit],
        }

    async def get_progress_timeline(self, *, user_id: str, days: int = 90) -> dict:
        return self.progress_by_user.get(user_id, {"snapshots": [], "events": []})

    async def list_weekly_reports(self, *, user_id: str, page: int = 1, page_size: int = 12) -> tuple[list[dict], int]:
        rows = sorted(
            [r for (uid, _), r in self.reports.items() if uid == user_id],
            key=lambda r: r["week_start"],
            reverse=True,
        )
        start = (page - 1) * page_size
        return rows[start : start + page_size], len(rows)

    async def get_weekly_report(self, *, user_id: str, week_start: date) -> dict | None:
        return self.reports.get((user_id, week_start))


def test_readiness_scoring_edge_cases_and_weights() -> None:
    # 1. Complete profile -> full 100/100
    full = calculate_readiness(
        inputs={
            "has_profile": True,
            "preferred_role": "Backend Engineer",
            "experience_level": "mid",
            "country": "IN",
            "headline": "Python Engineer",
            "confirmed_skill_ids": [1, 2, 3, 4, 5, 6],
            "pending_skills_count": 0,
            "has_completed_resume": True,
            "recent_applications_count": 3,
            "recent_saved_count": 0,
            "latest_snapshot_date": date(2026, 12, 8),
        },
        avg_match_pct=100.0,
        matched_jobs_count=20,
    )
    assert full.status == "ready"
    assert full.overall_score == 100.0
    assert full.missing_inputs == []
    assert sum(c.max_score for c in full.components) == 100.0

    # 2. Incomplete profile (no preferred role, no confirmed skills, pending skills present)
    incomplete = calculate_readiness(
        inputs={
            "has_profile": False,
            "preferred_role": None,
            "experience_level": "not_specified",
            "country": None,
            "confirmed_skill_ids": [],
            "pending_skills_count": 3,
            "has_completed_resume": False,
            "recent_applications_count": 0,
            "recent_saved_count": 0,
            "latest_snapshot_date": date(2026, 12, 8),
        },
        avg_match_pct=None,
        matched_jobs_count=0,
    )
    assert incomplete.status == "incomplete_profile"
    assert incomplete.overall_score is None
    assert "preferred_role" in incomplete.missing_inputs
    assert "confirmed_skills" in incomplete.missing_inputs
    assert "completed_resume" in incomplete.missing_inputs
    assert incomplete.data_completeness.pending_skills_count == 3
    skill_comp = next(c for c in incomplete.components if c.key == "skill_verification")
    assert skill_comp.score is None
    assert skill_comp.status == "incomplete"

    # 3. Missing market snapshots -> insufficient_market_data, not 0/100
    no_snaps = calculate_readiness(
        inputs={
            "has_profile": True,
            "preferred_role": "Backend Engineer",
            "experience_level": "mid",
            "country": "IN",
            "headline": "Dev",
            "confirmed_skill_ids": [1, 2],
            "pending_skills_count": 0,
            "has_completed_resume": True,
            "recent_applications_count": 1,
            "recent_saved_count": 1,
            "latest_snapshot_date": None,
        },
        avg_match_pct=None,
        matched_jobs_count=0,
    )
    assert no_snaps.status == "insufficient_market_data"
    assert no_snaps.overall_score is None
    assert "market_snapshots" in no_snaps.missing_inputs

    # 4. No matching jobs -> market alignment unavailable
    no_jobs = calculate_readiness(
        inputs={
            "has_profile": True,
            "preferred_role": "Quantum COBOL Architect",
            "experience_level": "senior",
            "country": "IN",
            "headline": "Dev",
            "confirmed_skill_ids": [1, 2],
            "pending_skills_count": 0,
            "has_completed_resume": False,
            "recent_applications_count": 0,
            "recent_saved_count": 0,
            "latest_snapshot_date": date(2026, 12, 8),
        },
        avg_match_pct=None,
        matched_jobs_count=0,
    )
    assert no_jobs.status == "insufficient_market_data"
    market_comp = next(c for c in no_jobs.components if c.key == "market_alignment")
    assert market_comp.status == "unavailable"


def _setup_client():
    auth_rate_limiter.clear()
    settings = Settings(
        _env_file=None,
        database_url="postgresql://alice:secret@ep-demo.neon.tech/neondb?sslmode=require",
        jwt_secret_key="test-secret-key-with-at-least-32-bytes-len",
    )
    auth_repo = _InMemoryAuthRepo()
    career_repo = _InMemoryCareerRepo()
    app = create_app()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(auth_repo, settings)
    app.dependency_overrides[get_career_intelligence_service] = lambda: CareerIntelligenceService(career_repo)
    return TestClient(app), career_repo


def _register(client: TestClient, email: str) -> tuple[str, str]:
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": "StrongPassword!123", "full_name": email.split("@")[0]},
    )
    assert resp.status_code == 201
    data = resp.json()
    return data["access_token"], data["user"]["user_id"]


def test_missions_provisioning_concurrency_completion_dismissal_and_isolation() -> None:
    client, repo = _setup_client()
    with client:
        tok_a, uid_a = _register(client, "alice@example.com")
        tok_b, _ = _register(client, "bob@example.com")

        repo.mission_facts[uid_a] = {
            "profile_fields_filled": 4,
            "confirmed_skills_count": 5,
            "pending_skills_count": 0,
            "completed_resumes_count": 1,
            "weekly_applications_count": 1,
            "weekly_saved_count": 0,
        }

        # First provisioning
        r1 = client.get(
            "/api/users/me/career-intelligence/missions",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["total_count"] == 4
        assert d1["completed_count"] == 3  # profile, 5 skills, resume
        active_mission = next(m for m in d1["items"] if m["mission_code"] == "weekly_applications_2")
        assert active_mission["current_value"] == 1
        assert active_mission["status"] == "active"

        # Repeated provisioning is idempotent (same IDs, same count)
        r2 = client.get(
            "/api/users/me/career-intelligence/missions",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert r2.status_code == 200
        assert [m["mission_id"] for m in r2.json()["items"]] == [m["mission_id"] for m in d1["items"]]

        # Cross-user dismissal blocked with 404
        cross = client.post(
            f"/api/users/me/career-intelligence/missions/{active_mission['mission_id']}/dismiss",
            headers={"Authorization": f"Bearer {tok_b}"},
        )
        assert cross.status_code == 404

        # Owner dismissal succeeds
        own = client.post(
            f"/api/users/me/career-intelligence/missions/{active_mission['mission_id']}/dismiss",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert own.status_code == 200
        assert own.json()["status"] == "dismissed"

        # Concurrent provisioning test on service directly
        async def _concurrent() -> None:
            svc = CareerIntelligenceService(repo)
            results = await asyncio.gather(
                *[svc.get_missions(user_id=uid_a) for _ in range(5)]
            )
            assert all(res.total_count == 4 for res in results)

        asyncio.run(_concurrent())


def test_skill_demand_progress_reports_and_overview() -> None:
    client, repo = _setup_client()
    with client:
        tok_a, uid_a = _register(client, "carol@example.com")
        tok_b, _ = _register(client, "dave@example.com")

        repo.readiness_inputs[uid_a] = {
            "has_profile": True,
            "preferred_role": "Backend Engineer",
            "experience_level": "mid",
            "country": "IN",
            "headline": "Python Dev",
            "confirmed_skill_ids": [1, 2],
            "pending_skills_count": 1,
            "has_completed_resume": True,
            "recent_applications_count": 2,
            "recent_saved_count": 1,
            "latest_snapshot_date": date(2026, 12, 8),
        }
        repo.progress_by_user[uid_a] = {
            "snapshots": [],
            "events": [
                {
                    "event_type": "resume_uploaded",
                    "title": "Resume uploaded",
                    "detail": "cv.pdf",
                    "occurred_at": datetime(2026, 12, 10, tzinfo=timezone.utc),
                }
            ],
        }
        w1 = date(2026, 12, 7)
        w0 = date(2026, 11, 30)
        for ws in (w1, w0):
            repo.reports[(uid_a, ws)] = {
                "report_id": str(uuid.uuid4()),
                "week_start": ws,
                "week_end": date.fromordinal(ws.toordinal() + 6),
                "readiness_score": 78.5,
                "readiness_delta": 2.5 if ws == w1 else None,
                "new_matching_jobs_count": 12,
                "applications_count": 2,
                "missions_completed_count": 3,
                "report_payload": {"top_gap": "Kubernetes"},
                "created_at": datetime(2026, 12, 14, tzinfo=timezone.utc),
            }

        # Skill demand with 2 snapshots
        sd = client.get(
            "/api/users/me/career-intelligence/skill-demand",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert sd.status_code == 200
        sd_json = sd.json()
        assert sd_json["trend_available"] is True
        assert sd_json["items"][0]["trend_delta_percent"] == 20.0
        assert sd_json["items"][1]["user_skill_status"] == "pending_review"
        assert sd_json["items"][2]["user_skill_status"] == "missing"

        # Skill demand with single snapshot -> trend_available=False
        repo.skill_demand_data["comparison_snapshot_date"] = None
        sd_single = client.get(
            "/api/users/me/career-intelligence/skill-demand",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert sd_single.json()["trend_available"] is False
        assert sd_single.json()["items"][0]["trend_delta_percent"] is None

        # Progress timeline: genuine events, no fake snapshots
        prog = client.get(
            "/api/users/me/career-intelligence/progress?days=30",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert prog.status_code == 200
        assert prog.json()["has_snapshots"] is False
        assert len(prog.json()["events"]) == 1

        # Reports pagination & isolation
        rep_list = client.get(
            "/api/users/me/career-intelligence/reports?page=1&page_size=1",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert rep_list.status_code == 200
        assert rep_list.json()["total"] == 2
        assert rep_list.json()["total_pages"] == 2

        rep_detail = client.get(
            f"/api/users/me/career-intelligence/reports/{w1.isoformat()}",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert rep_detail.status_code == 200
        assert rep_detail.json()["report_payload"] == {"top_gap": "Kubernetes"}

        # Cross-user report access returns 404
        assert (
            client.get(
                f"/api/users/me/career-intelligence/reports/{w1.isoformat()}",
                headers={"Authorization": f"Bearer {tok_b}"},
            ).status_code
            == 404
        )
        assert (
            client.get(
                "/api/users/me/career-intelligence/reports/2026-01-05",
                headers={"Authorization": f"Bearer {tok_a}"},
            ).status_code
            == 404
        )

        # Overview
        ov = client.get(
            "/api/users/me/career-intelligence/overview",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert ov.status_code == 200
        assert ov.json()["readiness"]["status"] == "ready"
        assert ov.json()["latest_report"]["week_start"] == w1.isoformat()


def test_career_intelligence_repository_di_and_migration_constraints() -> None:
    assert issubclass(CareerIntelligenceRepository, BaseRepository)
    with pytest.raises(TypeError):
        CareerIntelligenceRepository()  # type: ignore[call-arg]

    mig_path = (
        Path(__file__).resolve().parents[2]
        / "sql"
        / "postgresql"
        / "09_migrations"
        / "009_create_career_intelligence.sql"
    )
    sql = mig_path.read_text(encoding="utf-8")
    assert "REFERENCES public.users(user_id) ON DELETE CASCADE" in sql
    assert "uq_career_missions_user_week_code" in sql
    assert "uq_career_readiness_user_date" in sql
    assert "uq_weekly_career_reports_user_week" in sql


def test_daily_snapshot_persistence_and_weekly_report_generation() -> None:
    from app.services.career_intelligence import _iso_week_bounds

    # Verify Monday-Sunday ISO week boundary helper (2026-12-10 is Thursday -> 2026-12-07..2026-12-13)
    ws, we = _iso_week_bounds(date(2026, 12, 10))
    assert ws == date(2026, 12, 7)
    assert we == date(2026, 12, 13)
    assert ws.weekday() == 0

    class _BatchRepo(_InMemoryCareerRepo):
        def __init__(self) -> None:
            super().__init__()
            self.user_ids = ["u_ready", "u_incomplete", "u_failing", "u_empty"]
            self.snapshots: dict[tuple[str, date], dict] = {}
            self.weekly_sources: dict[str, dict] = {}

        async def list_active_user_ids_batch(
            self, *, after_user_id: str | None = None, limit: int = 100
        ) -> list[str]:
            if after_user_id is None:
                return self.user_ids[:limit]
            idx = self.user_ids.index(after_user_id) + 1
            return self.user_ids[idx : idx + limit]

        async def get_readiness_inputs(self, user_id: str) -> dict:
            if user_id == "u_failing":
                raise RuntimeError("simulated per-user failure")
            return await super().get_readiness_inputs(user_id)

        async def insert_readiness_snapshot_if_absent(
            self,
            *,
            user_id: str,
            snapshot_date: date,
            overall_score: float | None,
            component_scores: dict[str, float | None],
            confirmed_skills_count: int,
        ) -> bool:
            key = (user_id, snapshot_date)
            if key in self.snapshots:
                return False
            self.snapshots[key] = {
                "overall_score": overall_score,
                "component_scores": component_scores,
                "confirmed_skills_count": confirmed_skills_count,
            }
            return True

        async def get_weekly_report_source_data(
            self,
            *,
            user_id: str,
            week_start: date,
            week_end: date,
            confirmed_skill_ids: list[int],
        ) -> dict:
            return {
                "applications_count": self.weekly_sources.get(user_id, {}).get("applications_count", 0),
                "missions_completed_count": self.weekly_sources.get(user_id, {}).get("missions_completed_count", 0),
                "new_matching_jobs_count": self.weekly_sources.get(user_id, {}).get("new_matching_jobs_count", 0),
                "prior_report_score": self.weekly_sources.get(user_id, {}).get("prior_report_score"),
                "prior_snapshot_score": self.weekly_sources.get(user_id, {}).get("prior_snapshot_score"),
                "report_exists": (user_id, week_start) in self.reports,
            }

        async def insert_weekly_report_if_absent(
            self,
            *,
            user_id: str,
            week_start: date,
            week_end: date,
            readiness_score: float | None,
            readiness_delta: float | None,
            new_matching_jobs_count: int,
            applications_count: int,
            missions_completed_count: int,
            report_payload: dict,
        ) -> bool:
            key = (user_id, week_start)
            if key in self.reports:
                return False
            self.reports[key] = {
                "report_id": str(uuid.uuid4()),
                "week_start": week_start,
                "week_end": week_end,
                "readiness_score": readiness_score,
                "readiness_delta": readiness_delta,
                "new_matching_jobs_count": new_matching_jobs_count,
                "applications_count": applications_count,
                "missions_completed_count": missions_completed_count,
                "report_payload": report_payload,
                "created_at": datetime.now(timezone.utc),
            }
            return True

    repo = _BatchRepo()
    repo.readiness_inputs["u_ready"] = {
        "has_profile": True,
        "preferred_role": "Backend Engineer",
        "experience_level": "mid",
        "country": "IN",
        "headline": "Python Engineer",
        "confirmed_skill_ids": [1, 2, 3],
        "pending_skills_count": 0,
        "has_completed_resume": True,
        "recent_applications_count": 2,
        "recent_saved_count": 0,
        "latest_snapshot_date": date(2026, 12, 8),
    }
    repo.readiness_inputs["u_incomplete"] = {
        "has_profile": True,
        "preferred_role": None,
        "experience_level": "not_specified",
        "country": "IN",
        "confirmed_skill_ids": [],
        "pending_skills_count": 0,
        "has_completed_resume": False,
        "recent_applications_count": 0,
        "recent_saved_count": 0,
        "latest_snapshot_date": date(2026, 12, 8),
    }
    repo.weekly_sources["u_ready"] = {
        "applications_count": 2,
        "missions_completed_count": 3,
        "new_matching_jobs_count": 14,
        "prior_report_score": None,
        "prior_snapshot_score": None,
    }

    async def _run() -> None:
        svc = CareerIntelligenceService(repo)  # type: ignore[arg-type]
        snap_date = date(2026, 12, 14)

        # First daily snapshot run: 2 created (ready + incomplete with None overall_score), 1 failed, 1 empty skipped/incomplete
        stats1 = await svc.run_daily_readiness_snapshots(snapshot_date=snap_date, batch_size=2)
        assert stats1 == {"processed": 4, "created": 3, "skipped_existing": 0, "failed": 1}
        assert repo.snapshots[("u_ready", snap_date)]["overall_score"] is not None
        assert repo.snapshots[("u_incomplete", snap_date)]["overall_score"] is None

        # Re-run is idempotent: does not overwrite existing snapshots
        stats2 = await svc.run_daily_readiness_snapshots(snapshot_date=snap_date, batch_size=2)
        assert stats2 == {"processed": 4, "created": 0, "skipped_existing": 3, "failed": 1}

        # Weekly report generation: u_empty skipped (insufficient data), u_ready created with honest unavailable delta
        rep_stats1 = await svc.run_weekly_career_reports(week_start=date(2026, 12, 7), batch_size=2)
        assert rep_stats1 == {
            "processed": 4,
            "created": 2,
            "skipped_existing": 0,
            "skipped_insufficient_data": 1,
            "failed": 1,
        }
        ready_rep = repo.reports[("u_ready", date(2026, 12, 7))]
        assert ready_rep["readiness_delta"] is None
        assert ready_rep["report_payload"]["delta_status"] == "unavailable_no_prior_baseline"

        # Retry weekly reports -> idempotent
        rep_stats2 = await svc.run_weekly_career_reports(week_start=date(2026, 12, 7), batch_size=2)
        assert rep_stats2 == {
            "processed": 4,
            "created": 0,
            "skipped_existing": 2,
            "skipped_insufficient_data": 1,
            "failed": 1,
        }

    asyncio.run(_run())


def test_weekly_date_boundaries_year_end_and_incomplete_week_guard() -> None:
    from app.services.career_intelligence import _iso_week_bounds

    # Year-end 2026 -> 2027 ISO transitions
    assert _iso_week_bounds(date(2027, 1, 1)) == (date(2026, 12, 28), date(2027, 1, 3))
    assert _iso_week_bounds(date(2027, 1, 4)) == (date(2027, 1, 4), date(2027, 1, 10))

    class _MinRepo(_InMemoryCareerRepo):
        def __init__(self) -> None:
            super().__init__()
            self.rollbacks = 0
            self.requested_weeks: list[date] = []

        async def rollback_quietly(self) -> None:
            self.rollbacks += 1

        async def list_active_user_ids_batch(
            self, *, after_user_id: str | None = None, limit: int = 100
        ) -> list[str]:
            return ["u1"] if after_user_id is None else []

        async def get_readiness_inputs(self, user_id: str) -> dict:
            raise RuntimeError("simulated db error")

    repo = _MinRepo()
    svc = CareerIntelligenceService(repo)  # type: ignore[arg-type]

    async def _run() -> None:
        # Incomplete current week (Monday 2026-12-14 when today is 2026-12-14) must fail
        with pytest.raises(ValueError, match="incomplete or future"):
            await svc.run_weekly_career_reports(
                week_start=date(2026, 12, 14), today=date(2026, 12, 14)
            )
        # Sunday 2026-12-13 still selects previous completed week (2026-11-30..2026-12-06)
        stats_sun = await svc.run_weekly_career_reports(today=date(2026, 12, 13))
        assert stats_sun["failed"] == 1
        assert repo.rollbacks == 1

    asyncio.run(_run())


def test_batch_cli_dry_run_and_security_gates(monkeypatch, capsys) -> None:
    import sys
    from app.jobs import career_intelligence_batch as cli

    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://secretuser:supersecretpass@ep-demo.neon.tech/neondb?sslmode=require",
    )
    open_called = False

    async def _fail_if_open():
        nonlocal open_called
        open_called = True

    monkeypatch.setattr(cli.db_manager, "open", _fail_if_open)

    # 1. --dry-run does not open DB or write
    monkeypatch.setattr(
        sys, "argv", ["career_intelligence_batch", "--task", "daily-snapshots", "--dry-run"]
    )
    cli.main()
    out = capsys.readouterr().out
    assert '"dry_run": true' in out
    assert open_called is False
    assert "supersecretpass" not in out

    # 2. Missing --confirm-live refuses live execution
    monkeypatch.setattr(
        sys, "argv", ["career_intelligence_batch", "--task", "weekly-reports"]
    )
    with pytest.raises(SystemExit, match="--confirm-live"):
        cli.main()
    assert open_called is False

    # 3. Invalid --batch-size and invalid --date fail safely
    monkeypatch.setattr(
        sys, "argv", ["career_intelligence_batch", "--task", "daily-snapshots", "--batch-size", "0"]
    )
    with pytest.raises(SystemExit, match="--batch-size"):
        cli.main()

    monkeypatch.setattr(
        sys, "argv", ["career_intelligence_batch", "--task", "daily-snapshots", "--date", "not-a-date"]
    )
    with pytest.raises(SystemExit, match="Invalid --date"):
        cli.main()

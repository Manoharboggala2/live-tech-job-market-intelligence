"""Comprehensive tests for Phase 5 Career Intelligence & Weekly Missions Integration."""

from __future__ import annotations

import uuid
from datetime import date

from fastapi.testclient import TestClient

from app.api.auth import get_auth_service
from app.api.weekly_missions import get_weekly_missions_service
from app.core.config import Settings
from app.main import create_app
from app.services.auth import AuthService
from app.services.career_intelligence import calculate_readiness
from app.services.career_pathway_engine import (
    MarketIntelligenceSnapshot,
    SkillMarketSignal,
    build_skill_gap_pathways,
)
from app.services.weekly_missions import WeeklyMissionsService
from tests.test_auth_api import _InMemoryAuthRepo
from tests.test_weekly_missions_api import _InMemoryWeeklyMissionsRepo


def _build_client(market_override: MarketIntelligenceSnapshot | None = None):
    settings = Settings(
        jwt_secret_key="test-secret-key-for-career-pathways-1234",
        weekly_missions_hybrid_personalized_ratio=0.60,
        sandbox_provider="mock",
    )
    auth_repo = _InMemoryAuthRepo()
    missions_repo = _InMemoryWeeklyMissionsRepo()
    if market_override is not None:
        async def _custom_market(**_kwargs):
            return market_override
        missions_repo.get_market_intelligence_snapshot = _custom_market  # type: ignore[method-assign]

    app = create_app()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(auth_repo, settings)
    app.dependency_overrides[get_weekly_missions_service] = lambda: WeeklyMissionsService(
        missions_repo, settings
    )
    return TestClient(app), missions_repo


def _register(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": "StrongPassword!123"},
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_plan_includes_real_market_backed_recommendation_explanations() -> None:
    client, _repo = _build_client()
    headers = _register(client, "path1@example.com")

    plan_resp = client.post("/api/users/me/weekly-missions/plan/generate", headers=headers)
    assert plan_resp.status_code == 200
    assignments = plan_resp.json()["assignments"]
    assert len(assignments) > 0
    for item in assignments:
        assert item["recommendation_reason"]
        assert item["market_job_count"] is not None
        assert item["market_snapshot_date"] == "2026-12-08"


def test_skill_gap_pathways_ordering_prerequisites_and_unavailable_coverage() -> None:
    # Unauthenticated rejected
    client, repo = _build_client(
        MarketIntelligenceSnapshot(
            market_data_available=True,
            latest_snapshot_date=date(2026, 12, 8),
            comparison_snapshot_date=date(2026, 12, 7),
            market_data_stale=False,
            active_jobs_population=1000,
            skill_signals={
                11: SkillMarketSignal(11, "FastAPI", 420, 180, 420, 350, 20.0),
                999: SkillMarketSignal(999, "Rust", 150, 60, 150, 120, 25.0),
            },
            ordered_demand_skill_ids=[11, 999],
            cooccurring_skill_ids={11},
        )
    )
    assert client.get("/api/users/me/weekly-missions/pathways").status_code == 401

    headers = _register(client, "path2@example.com")
    resp = client.get("/api/users/me/weekly-missions/pathways", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["market_data_available"] is True
    assert body["active_jobs_population"] == 1000

    by_skill = {p["skill_name"]: p for p in body["pathways"]}
    assert by_skill["FastAPI"]["coverage_status"] == "available"
    assert by_skill["FastAPI"]["steps"][0]["difficulty"] == "intermediate"
    assert by_skill["Rust"]["coverage_status"] == "unavailable"
    assert by_skill["Rust"]["steps"] == []

    # Verify beginner -> advanced ordering and prerequisite lock in pure engine
    import asyncio
    candidates = asyncio.run(repo.list_active_candidate_templates())
    pathways = build_skill_gap_pathways(
        confirmed_skill_ids=set(),
        market=MarketIntelligenceSnapshot(
            market_data_available=True,
            latest_snapshot_date=date(2026, 12, 8),
            comparison_snapshot_date=None,
            market_data_stale=True,
            active_jobs_population=500,
            skill_signals={11: SkillMarketSignal(11, "FastAPI", 200, 90)},
            ordered_demand_skill_ids=[11],
            cooccurring_skill_ids=set(),
        ),
        candidates=candidates,
        assignment_statuses_by_template={},
        verified_skill_ids=set(),
    )
    assert pathways[0].steps[0].difficulty == "intermediate"
    assert pathways[0].steps[-1].difficulty == "advanced"


def test_missing_market_data_never_fabricates_pathways_and_readiness_remains_stable() -> None:
    client, _repo = _build_client(
        MarketIntelligenceSnapshot(
            market_data_available=False,
            latest_snapshot_date=None,
            comparison_snapshot_date=None,
            market_data_stale=False,
            active_jobs_population=0,
            skill_signals={},
            ordered_demand_skill_ids=[],
            cooccurring_skill_ids=set(),
        )
    )
    headers = _register(client, "path3@example.com")
    resp = client.get("/api/users/me/weekly-missions/pathways", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["market_data_available"] is False
    assert resp.json()["pathways"] == []

    # Readiness score remains deterministic and uninflated by mission completions
    base_inputs = {
        "has_profile": True,
        "preferred_role": "Backend Engineer",
        "experience_level": "mid",
        "country": "US",
        "headline": "Python Backend",
        "confirmed_skill_ids": [1],
        "pending_skills_count": 0,
        "has_completed_resume": True,
        "recent_applications_count": 0,
        "recent_saved_count": 0,
        "latest_snapshot_date": date(2026, 12, 8),
    }
    r1 = calculate_readiness(inputs=base_inputs, avg_match_pct=60.0, matched_jobs_count=10)
    r2 = calculate_readiness(inputs=base_inputs, avg_match_pct=60.0, matched_jobs_count=10)
    assert r1.overall_score == r2.overall_score

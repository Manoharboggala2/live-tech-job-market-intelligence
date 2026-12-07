"""Offline unit and API contract tests for Phase 15.0 read-only analytics endpoints."""

from datetime import date, datetime, timezone
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.api.analytics import get_analytics_service
from app.core import database as db_module
from app.main import create_app
from app.repositories.analytics import AnalyticsRepository
from app.services.analytics import AnalyticsService


def _build_mock_repo() -> AsyncMock:
    repo = AsyncMock(spec=AnalyticsRepository)
    snap = date(2026, 11, 30)
    repo.get_latest_snapshot_date.return_value = snap
    repo.snapshot_exists.return_value = True

    repo.get_overview_counts.return_value = {
        "total_jobs": 20,
        "by_source": [{"label": "remotive", "count": 10}, {"label": "arbeitnow", "count": 10}],
        "by_work_mode": [{"label": "remote", "count": 10}, {"label": "on_site", "count": 10}],
        "by_employment_type": [{"label": "Unknown", "count": 10}, {"label": "Full-time", "count": 7}],
        "by_location": [{"country_code": "DE", "country_name": "Germany", "count": 11}],
        "by_company": [{"label": "Canonical_Managed_Posts", "count": 10}],
        "snapshot_dates_available": 1,
        "latest_etl_run_at": datetime(2026, 11, 30, 8, 0, tzinfo=timezone.utc),
        "source_freshness": [
            {
                "source_name": "remotive",
                "last_success_at": datetime(2026, 11, 30, 8, 0, tzinfo=timezone.utc),
                "records_extracted": 10,
            }
        ],
    }
    repo.get_skills_demand.return_value = {
        "population_jobs": 20,
        "total_skills": 2,
        "items": [
            {"skill_id": 1, "skill_name": "Python", "category": "Language", "job_count": 5},
            {"skill_id": 6, "skill_name": "SQL", "category": "Database", "job_count": 4},
        ],
    }
    repo.get_skill_detail.return_value = {
        "skill": {"skill_id": 1, "skill_name": "Python", "category": "Language"},
        "demand_count": 5,
        "jobs": [
            {
                "job_id": 17,
                "title": "Senior Software Engineer - Python",
                "company_name": "Canonical_Managed_Posts",
                "source_name": "arbeitnow",
                "country_code": "DE",
                "country_name": "Germany",
                "work_mode": "on_site",
                "employment_type": "Unknown",
                "posted_date": date(2026, 11, 29),
                "job_url": "https://www.arbeitnow.com/jobs/17",
            }
        ],
    }
    repo.get_locations_summary.return_value = [
        {
            "country_code": "DE",
            "country_name": "Germany",
            "location_category": "Country",
            "total_jobs": 11,
            "remote_jobs": 1,
            "hybrid_jobs": 0,
            "on_site_jobs": 10,
        }
    ]
    repo.get_companies_summary.return_value = [
        {
            "company_id": 10,
            "company_name": "Canonical_Managed_Posts",
            "job_count": 10,
            "top_skills": ["Python", "Go"],
        }
    ]
    repo.get_data_quality_metrics.return_value = {
        "total_core_jobs": 20,
        "jobs_with_valid_url": 20,
        "jobs_missing_location": 2,
        "jobs_missing_skills": 0,
        "cross_source_duplicate_candidates": 0,
        "salary_coverage_count": 0,
        "snapshot_dates_count": 1,
        "latest_snapshot_date": snap,
        "latest_snapshot_jobs": 20,
        "source_coverage": [{"source_name": "arbeitnow", "core_jobs": 10}],
    }
    repo.get_filters_metadata.return_value = {
        "sources": ["arbeitnow", "remotive"],
        "work_modes": ["on_site", "remote"],
        "employment_types": ["Contract", "Full-time", "Unknown"],
        "countries": [{"code": "DE", "name": "Germany"}],
        "snapshot_dates": [snap],
        "skill_categories": ["Database", "Language"],
    }
    return repo


def _client_with_repo(monkeypatch, repo: AsyncMock) -> TestClient:
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock(return_value=None))
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock(return_value=None))
    app = create_app()
    app.dependency_overrides[get_analytics_service] = lambda: AnalyticsService(repo)
    return TestClient(app)


def test_overview_and_filters_endpoints(monkeypatch) -> None:
    repo = _build_mock_repo()
    with _client_with_repo(monkeypatch, repo) as client:
        r_ov = client.get("/api/analytics/overview")
        assert r_ov.status_code == 200
        body = r_ov.json()
        assert body["snapshot_date"] == "2026-11-30"
        assert body["total_jobs"] == 20
        assert body["freshness"]["snapshot_dates_available"] == 1

        r_flt = client.get("/api/analytics/filters")
        assert r_flt.status_code == 200
        assert r_flt.json()["sources"] == ["arbeitnow", "remotive"]


def test_skills_filtering_pagination_and_detail(monkeypatch) -> None:
    repo = _build_mock_repo()
    with _client_with_repo(monkeypatch, repo) as client:
        r = client.get("/api/analytics/skills?country=DE&work_mode=remote&page=1&page_size=10")
        assert r.status_code == 200
        data = r.json()
        assert data["population_jobs"] == 20
        assert data["items"][0]["skill_name"] == "Python"
        assert data["items"][0]["demand_percentage"] == 25.0

        r_det = client.get("/api/analytics/skills/1")
        assert r_det.status_code == 200
        assert r_det.json()["jobs"][0]["job_url"] == "https://www.arbeitnow.com/jobs/17"

        repo.get_skill_detail.return_value = None
        r_404 = client.get("/api/analytics/skills/9999")
        assert r_404.status_code == 404


def test_locations_companies_and_data_quality(monkeypatch) -> None:
    repo = _build_mock_repo()
    with _client_with_repo(monkeypatch, repo) as client:
        r_loc = client.get("/api/analytics/locations")
        assert r_loc.status_code == 200
        assert r_loc.json()["items"][0]["country_code"] == "DE"

        r_co = client.get("/api/analytics/companies")
        assert r_co.status_code == 200
        assert r_co.json()["items"][0]["top_skills"] == ["Python", "Go"]

        r_dq = client.get("/api/analytics/data-quality")
        assert r_dq.status_code == 200
        dq = r_dq.json()
        assert dq["total_core_jobs"] == 20
        assert dq["jobs_with_valid_url"] == 20
        assert any("Single snapshot" in n for n in dq["summary_notes"])


def test_invalid_params_missing_snapshot_and_db_error_safety(monkeypatch) -> None:
    repo = _build_mock_repo()
    with _client_with_repo(monkeypatch, repo) as client:
        # SQL injection / invalid parameter patterns rejected by FastAPI validation (422)
        assert client.get("/api/analytics/skills?country=DE;DROP").status_code == 422
        assert client.get("/api/analytics/skills?work_mode=invalid").status_code == 422
        assert client.get("/api/analytics/skills?page=0").status_code == 422
        assert client.get("/api/analytics/skills?page_size=500").status_code == 422
        assert client.get("/api/analytics/skills/0").status_code == 422

        # Missing snapshot -> 404
        repo.snapshot_exists.return_value = False
        assert client.get("/api/analytics/overview?snapshot_date=2025-01-01").status_code == 404

        # DB failure -> 503 without leaking credentials or internal stacktrace
        repo.get_data_quality_metrics.side_effect = RuntimeError(
            "postgresql://user:SECRET_PW@host/db crashed"
        )
        r_err = client.get("/api/analytics/data-quality")
        assert r_err.status_code == 503
        assert "SECRET_PW" not in r_err.text
        assert r_err.json() == {"detail": "Analytics service temporarily unavailable."}

"""Offline API, repository SQL, and security tests for Phase 30.1.1 Public Job Explorer."""

from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from app.api.jobs import get_jobs_service
from app.core import database as db_module
from app.main import create_app
from app.repositories.jobs import JobsRepository, _SORT_SQL_MAP
from app.services.jobs import JobsService


def _sample_job_row(
    *,
    job_id: int = 101,
    title: str = "Senior Backend Engineer",
    job_url: str | None = "https://boards.greenhouse.io/acme/jobs/101",
    salary_min: float | None = 140000.0,
    salary_max: float | None = 180000.0,
    salary_period: str | None = "annual",
    posted_date: date | None = date(2026, 12, 8),
) -> dict:
    return {
        "job_id": job_id,
        "title": title,
        "description": "<p>Build scalable <b>Python</b> and PostgreSQL APIs.</p>",
        "company_id": 10,
        "company_name": "AcmeTech",
        "company_website_url": "https://acmetech.example.com",
        "country_code": "US",
        "country_name": "United States",
        "city": "San Francisco",
        "region": "CA",
        "raw_location": "San Francisco, CA",
        "technology_role": "Backend Engineering",
        "employment_type": "Full-time",
        "work_mode": "remote",
        "posted_date": posted_date,
        "first_seen_at": datetime(2026, 12, 8, 6, 55, tzinfo=timezone.utc),
        "last_seen_at": datetime(2026, 12, 8, 6, 55, tzinfo=timezone.utc),
        "is_active": True,
        "salary_min": salary_min,
        "salary_max": salary_max,
        "salary_currency": "USD" if salary_min is not None else None,
        "salary_period": salary_period if salary_min is not None else None,
        "source_name": "greenhouse",
        "job_url": job_url,
        "experience_level": "senior",
        "experience_classification_status": "confirmed",
        "experience_required_years_min": 5,
        "experience_required_years_max": None,
        "experience_classification_reason": "Job description explicitly states more than 5 years (or 5+ years) of required experience.",
        "experience_evidence": "5+ years of experience",
        "skills": [{"skill_id": 1, "name": "Python", "category": "Language"}],
    }


def _client_with_repo(monkeypatch, repo: AsyncMock) -> TestClient:
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock(return_value=None))
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock(return_value=None))
    app = create_app()
    app.dependency_overrides[get_jobs_service] = lambda: JobsService(repo)
    return TestClient(app)


def test_jobs_list_filters_sorting_pagination_and_url_sanitization(monkeypatch) -> None:
    repo = AsyncMock(spec=JobsRepository)
    repo.search_jobs.return_value = {
        "total_count": 45,
        "items": [
            _sample_job_row(job_id=101),
            _sample_job_row(
                job_id=102,
                title="Data Engineer",
                job_url="javascript:alert(1)",
                salary_min=None,
                salary_max=None,
                posted_date=None,
            ),
        ],
    }

    with _client_with_repo(monkeypatch, repo) as client:
        resp = client.get(
            "/api/jobs?q=Python&include_descriptions=true&country=us&city=San&company=Acme&skills=Python&skills=SQL"
            "&role=Backend+Engineering&work_mode=remote&employment_type=Full-time"
            "&source=greenhouse&experience_level=fresher&posted_within_days=7"
            "&sort=company_asc&page=2&page_size=20"
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["total_count"] == 45
        assert body["page"] == 2
        assert body["page_size"] == 20
        assert body["total_pages"] == 3
        assert body["items"][0]["job_url"] == "https://boards.greenhouse.io/acme/jobs/101"
        assert body["items"][1]["job_url"] is None
        assert body["items"][1]["salary_min"] is None
        assert body["items"][1]["posted_date"] is None

        call_kwargs = repo.search_jobs.await_args.kwargs
        assert call_kwargs["include_descriptions"] is True
        assert call_kwargs["country"] == "US"
        assert call_kwargs["skills"] == ["Python", "SQL"]
        assert call_kwargs["experience_level"] == "fresher"
        assert call_kwargs["sort"] == "company_asc"


def test_jobs_rejects_misleading_salary_sorting_and_filtering(monkeypatch) -> None:
    repo = AsyncMock(spec=JobsRepository)
    with _client_with_repo(monkeypatch, repo) as client:
        # Unsupported salary_desc sort -> 422
        assert client.get("/api/jobs?sort=salary_desc").status_code == 422
        # Unsupported salary range filters -> 422
        assert client.get("/api/jobs?salary_min=100000").status_code == 422
        assert client.get("/api/jobs?salary_currency=USD").status_code == 422
        assert repo.search_jobs.await_count == 0


def test_jobs_detail_filters_empty_and_validation_safety(monkeypatch) -> None:
    repo = AsyncMock(spec=JobsRepository)
    repo.get_job_detail.return_value = _sample_job_row(job_id=101, salary_period="unknown")
    repo.get_job_filters.return_value = {
        "countries": [{"value": "US", "label": "United States", "count": 100}],
        "cities": [{"value": "San Francisco", "label": "San Francisco", "count": 40}],
        "companies": [{"value": "AcmeTech", "label": "AcmeTech", "count": 10}],
        "skills": [{"value": "Python", "label": "Python", "count": 90}],
        "roles": ["Backend Engineering"],
        "employment_types": ["Full-time"],
        "work_modes": ["remote"],
        "sources": ["greenhouse"],
    }

    with _client_with_repo(monkeypatch, repo) as client:
        r_det = client.get("/api/jobs/101")
        assert r_det.status_code == 200
        assert r_det.json()["salary_period"] == "unknown"
        assert r_det.json()["description"].startswith("<p>Build scalable")

        r_flt = client.get("/api/jobs/filters")
        assert r_flt.status_code == 200
        assert r_flt.json()["countries"][0]["value"] == "US"
        assert "salary_currencies" not in r_flt.json()

        repo.get_job_detail.return_value = None
        assert client.get("/api/jobs/999999").status_code == 404

        assert client.get("/api/jobs?country=DE;DROP").status_code == 422
        assert client.get("/api/jobs?include_descriptions=notabool").status_code == 422
        assert client.get("/api/jobs?sort=invalid_sort").status_code == 422
        assert client.get("/api/jobs?work_mode=teleport").status_code == 422
        assert client.get("/api/jobs?source=bad;sql").status_code == 422
        assert client.get("/api/jobs?experience_level=fresher;DROP").status_code == 422
        assert client.get("/api/jobs?experience_level=executive").status_code == 422
        assert client.get("/api/jobs?page=0").status_code == 422
        assert client.get("/api/jobs?page_size=200").status_code == 422
        assert client.get("/api/jobs/0").status_code == 422

        repo.search_jobs.return_value = {"total_count": 0, "items": []}
        r_empty = client.get("/api/jobs?q=nonexistent_xyz")
        assert r_empty.status_code == 200
        assert r_empty.json() == {
            "items": [],
            "total_count": 0,
            "page": 1,
            "page_size": 20,
            "total_pages": 0,
        }

        repo.search_jobs.side_effect = RuntimeError("postgresql://u:SECRET_PW@host/db down")
        r_err = client.get("/api/jobs")
        assert r_err.status_code == 503
        assert "SECRET_PW" not in r_err.text


def test_jobs_repository_enforces_active_rows_no_salary_sort_and_deterministic_sort() -> None:
    assert "salary_desc" not in _SORT_SQL_MAP
    where_std, params_std = JobsRepository._build_filters(
        q="100%_test",
        include_descriptions=False,
        country="DE",
        skills=["Python", "PostgreSQL"],
        experience_level="fresher",
    )

    assert "jp.is_active = TRUE" in where_std
    assert "jp.experience_level = %s" in where_std
    assert "fresher" in params_std
    assert "jp.job_id IN (" in where_std
    assert "UNION" in where_std
    assert "websearch_to_tsquery" not in where_std
    assert "to_tsvector" not in where_std
    assert "100\\%\\_test" in params_std[0]
    assert "salary_min" not in where_std

    where_deep, params_deep = JobsRepository._build_filters(
        q="Python microservices",
        include_descriptions=True,
    )
    assert "to_tsvector('english', COALESCE(jp_d.description, ''))" in where_deep
    assert "@@ websearch_to_tsquery('english', %s)" in where_deep
    assert params_deep[-1] == "Python microservices"
    for sort_key, order_sql in _SORT_SQL_MAP.items():
        assert "jp.job_id" in order_sql, f"Missing deterministic tie-breaker on {sort_key}"

    import asyncio

    mock_conn = MagicMock()
    repo = JobsRepository(mock_conn)
    repo.fetch_val = AsyncMock(return_value=1)
    repo.fetch_all = AsyncMock(
        side_effect=[
            [_sample_job_row(job_id=55)],
            [{"job_id": 55, "skill_id": 1, "name": "Python", "category": "Language"}],
        ]
    )
    res = asyncio.run(repo.search_jobs(page=1, page_size=20))
    assert res["total_count"] == 1
    assert res["items"][0]["skills"][0]["name"] == "Python"
    assert repo.fetch_all.await_count == 2

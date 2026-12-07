"""Offline unit and integration tests for RemotiveConnector, ArbeitnowConnector, and PoliteHttpClient."""

from datetime import date
import httpx
import pytest

from app.connectors.arbeitnow import ArbeitnowConnector
from app.connectors.config import ArbeitnowConfig, ETLSourceSettings, RemotiveConfig
from app.connectors.factory import build_enabled_connectors
from app.connectors.http_client import ConnectorHttpError, PoliteHttpClient
from app.connectors.remotive import RemotiveConnector
from app.models.enums import EmploymentType, ETLRunStatus, SourceLogStatus, WorkMode
from app.pipeline.orchestrator import ETLOrchestrator
from app.staging.writer import InMemoryStagingWriter
from app.transformers.normalizer import JobNormalizer
from app.validators.job_validator import JobValidator


def _mock_client(
    handler,
    *,
    max_retries: int = 2,
    min_interval: float = 0.0,
    sleep_calls: list[float] | None = None,
) -> PoliteHttpClient:
    transport = httpx.MockTransport(handler)
    raw_client = httpx.Client(transport=transport)
    ticks = {"t": 0.0}

    def fake_monotonic() -> float:
        return ticks["t"]

    def fake_sleep(seconds: float) -> None:
        if sleep_calls is not None:
            sleep_calls.append(seconds)
        ticks["t"] += seconds

    return PoliteHttpClient(
        max_retries=max_retries,
        backoff_base_seconds=0.5,
        min_request_interval_seconds=min_interval,
        client=raw_client,
        sleep_fn=fake_sleep,
        monotonic_fn=fake_monotonic,
    )


def test_remotive_connector_maps_synthetic_response_and_normalizes() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/remote-jobs"
        assert request.url.params["category"] == "software-dev"
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 9001,
                        "url": "https://remotive.com/remote-jobs/software-dev/test-9001",
                        "title": "Backend Python Developer",
                        "company_name": "Synthetic Labs",
                        "category": "Software Development",
                        "tags": ["python", "docker"],
                        "job_type": "full_time",
                        "publication_date": "2026-11-25T10:00:00",
                        "candidate_required_location": "USA",
                        "description": "FastAPI and PostgreSQL experience.",
                    },
                    {"id": "", "title": "Skipped missing id"},
                ]
            },
        )

    client = _mock_client(handler)
    connector = RemotiveConnector(
        config=RemotiveConfig(category="software-dev", limit=50),
        http_client=client,
    )
    records = list(connector.fetch_raw_jobs())
    assert len(records) == 1
    assert records[0].source_name == "remotive"
    assert records[0].source_job_id == "9001"

    canonical = JobNormalizer().normalize(records[0])
    assert canonical.company_name == "Synthetic Labs"
    assert canonical.country_code == "US"
    assert canonical.work_mode == WorkMode.REMOTE
    assert canonical.is_remote is True
    assert canonical.employment_type == EmploymentType.FULL_TIME
    assert canonical.posted_date == date(2026, 11, 25)
    assert "Python" in canonical.skills
    assert "PostgreSQL" in canonical.skills
    assert JobValidator().validate(canonical).is_valid is True


def test_remotive_connector_handles_empty_and_malformed_responses() -> None:
    empty_client = _mock_client(lambda _r: httpx.Response(200, json={"jobs": []}))
    assert list(RemotiveConnector(http_client=empty_client).fetch_raw_jobs()) == []

    bad_json_client = _mock_client(lambda _r: httpx.Response(200, content=b"not-json"))
    with pytest.raises(ConnectorHttpError, match="Malformed JSON"):
        list(RemotiveConnector(http_client=bad_json_client).fetch_raw_jobs())

    missing_key_client = _mock_client(lambda _r: httpx.Response(200, json={"unexpected": []}))
    with pytest.raises(ConnectorHttpError, match="missing 'jobs'"):
        list(RemotiveConnector(http_client=missing_key_client).fetch_raw_jobs())


def test_arbeitnow_connector_paginates_and_stops_on_next_null() -> None:
    pages_seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        page = request.url.params["page"]
        pages_seen.append(page)
        if page == "1":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "slug": "synth-eng-1",
                            "company_name": "EuroTech GmbH",
                            "title": "Data Engineer",
                            "remote": False,
                            "url": "https://www.arbeitnow.com/jobs/companies/synth-eng-1",
                            "tags": ["SQL", "Spark"],
                            "job_types": ["Full-time"],
                            "location": "Berlin, Germany",
                            "created_at": 1700000000,
                        }
                    ],
                    "links": {"next": "https://www.arbeitnow.com/api/job-board-api?page=2"},
                },
            )
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "slug": "synth-eng-2",
                        "company_name": "Nordic Cloud",
                        "title": "DevOps Engineer",
                        "remote": True,
                        "url": "https://www.arbeitnow.com/jobs/companies/synth-eng-2",
                        "tags": ["Kubernetes"],
                        "job_types": ["Contract"],
                        "location": "Remote",
                        "created_at": 1700000000,
                    }
                ],
                "links": {"next": None},
            },
        )

    client = _mock_client(handler)
    connector = ArbeitnowConnector(config=ArbeitnowConfig(max_pages=5), http_client=client)
    records = list(connector.fetch_raw_jobs())

    assert pages_seen == ["1", "2"]
    assert len(records) == 2
    assert records[0].source_job_id == "synth-eng-1"
    assert records[1].source_job_id == "synth-eng-2"

    c1 = JobNormalizer().normalize(records[0])
    assert c1.country_code == "DE"
    assert c1.work_mode == WorkMode.ON_SITE
    assert c1.is_remote is False


def test_http_client_retries_transient_errors_and_respects_rate_limit() -> None:
    attempts = {"n": 0}
    sleeps: list[float] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] < 2:
            return httpx.Response(503, json={"error": "busy"})
        return httpx.Response(200, json={"jobs": []})

    client = _mock_client(handler, max_retries=2, min_interval=2.0, sleep_calls=sleeps)
    data = client.get_json("https://example.test/jobs")
    assert data == {"jobs": []}
    assert attempts["n"] == 2
    assert sleeps == [0.5, 1.5]


def test_http_client_does_not_retry_permanent_404_and_handles_timeouts() -> None:
    attempts_404 = {"n": 0}

    def handler_404(_request: httpx.Request) -> httpx.Response:
        attempts_404["n"] += 1
        return httpx.Response(404)

    c404 = _mock_client(handler_404, max_retries=2)
    with pytest.raises(ConnectorHttpError, match="404"):
        c404.get_json("https://example.test/missing")
    assert attempts_404["n"] == 1

    attempts_timeout = {"n": 0}

    def handler_timeout(request: httpx.Request) -> httpx.Response:
        attempts_timeout["n"] += 1
        raise httpx.ReadTimeout("timed out", request=request)

    ctime = _mock_client(handler_timeout, max_retries=1)
    with pytest.raises(ConnectorHttpError, match="ReadTimeout"):
        ctime.get_json("https://example.test/slow")
    assert attempts_timeout["n"] == 2


def test_orchestrator_integrates_connectors_with_failure_isolation() -> None:
    remotive_client = _mock_client(lambda _r: httpx.Response(500))
    arbeitnow_client = _mock_client(
        lambda _r: httpx.Response(
            200,
            json={
                "data": [
                    {
                        "slug": "ok-1",
                        "company_name": "ValidCo",
                        "title": "Platform Engineer",
                        "remote": True,
                        "url": "https://www.arbeitnow.com/jobs/ok-1",
                        "location": "Germany",
                    }
                ],
                "links": {"next": None},
            },
        )
    )

    writer = InMemoryStagingWriter()
    orchestrator = ETLOrchestrator(staging_writer=writer)
    summary = orchestrator.run(
        [
            RemotiveConnector(http_client=remotive_client),
            ArbeitnowConnector(http_client=arbeitnow_client),
        ]
    )

    assert summary.run.status == ETLRunStatus.PARTIAL_SUCCESS
    assert summary.run.source_logs[0].status == SourceLogStatus.FAILED
    assert summary.run.source_logs[1].status == SourceLogStatus.SUCCESS
    assert summary.run.records_validated == 1
    assert len(writer.staging_records) == 1


def test_connector_factory_respects_enabled_flags() -> None:
    settings = ETLSourceSettings(
        remotive=RemotiveConfig(enabled=True),
        arbeitnow=ArbeitnowConfig(enabled=False),
    )
    connectors = build_enabled_connectors(settings)
    assert [c.source_name for c in connectors] == ["remotive"]


def test_http_client_honors_retry_after_on_429() -> None:
    attempts = {"n": 0}
    sleeps: list[float] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "3"})
        return httpx.Response(200, json={"jobs": []})

    client = _mock_client(handler, max_retries=2, min_interval=0.0, sleep_calls=sleeps)
    assert client.get_json("https://example.test/rate-limited") == {"jobs": []}
    assert attempts["n"] == 2
    assert sleeps == [3.0]


def test_arbeitnow_connector_enforces_max_pages_cap() -> None:
    pages_seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        page = request.url.params["page"]
        pages_seen.append(page)
        return httpx.Response(
            200,
            json={
                "data": [{"slug": f"job-{page}", "title": "Engineer", "company_name": "Co"}],
                "links": {"next": f"https://www.arbeitnow.com/api/job-board-api?page={int(page) + 1}"},
            },
        )

    client = _mock_client(handler)
    connector = ArbeitnowConnector(config=ArbeitnowConfig(max_pages=2), http_client=client)
    records = list(connector.fetch_raw_jobs())
    assert pages_seen == ["1", "2"]
    assert len(records) == 2


def test_polite_http_client_context_manager_closes_owned_client() -> None:
    with PoliteHttpClient(timeout_seconds=5.0) as client:
        assert client._client.is_closed is False
    assert client._client.is_closed is True


def test_arbeitnow_connector_bounds_overlong_slug_to_100_chars() -> None:
    long_slug = "a-" * 70 + "end"
    assert len(long_slug) > 100
    client = _mock_client(
        lambda _r: httpx.Response(
            200,
            json={
                "data": [{"slug": long_slug, "title": "Linux Engineer", "company_name": "Co"}],
                "links": {"next": None},
            },
        )
    )
    records = list(ArbeitnowConnector(http_client=client).fetch_raw_jobs())
    assert len(records) == 1
    assert len(records[0].source_job_id) == 100
    assert records[0].raw_payload["slug"] == long_slug

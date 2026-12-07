"""Offline unit and integration tests for GreenhouseConnector and LeverConnector."""

from datetime import date
from decimal import Decimal
import httpx
import pytest

from app.connectors.config import (
    ArbeitnowConfig,
    CURATED_GREENHOUSE_BOARD_TOKENS,
    CURATED_LEVER_COMPANY_SLUGS,
    ETLSourceSettings,
    GreenhouseConfig,
    LeverConfig,
    RemotiveConfig,
    build_curated_source_settings,
)
from app.connectors.factory import build_enabled_connectors
from app.connectors.greenhouse import GreenhouseConnector
from app.connectors.http_client import ConnectorHttpError, PoliteHttpClient
from app.connectors.lever import LeverConnector
from app.models.enums import EmploymentType, ETLRunStatus, SalaryPeriod, SourceLogStatus, WorkMode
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


# ---------------------------------------------------------------------------
# Greenhouse tests
# ---------------------------------------------------------------------------


def test_greenhouse_retrieval_mapping_and_normalization() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/boards/synthboard/jobs"
        assert request.url.params["content"] == "true"
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 1001,
                        "title": "Staff Backend Engineer",
                        "absolute_url": "https://boards.greenhouse.io/synthboard/jobs/1001",
                        "updated_at": "2026-11-21T14:30:00-05:00",
                        "location": {"name": "Remote - US"},
                        "departments": [{"name": "Platform Engineering"}],
                        "content": "<p>Python, FastAPI, PostgreSQL</p>",
                    },
                    {
                        "id": 1002,
                        "title": "QA Engineer",
                        # missing optional location, departments, content
                    },
                ],
                "meta": {"total": 2},
            },
        )

    connector = GreenhouseConnector(
        config=GreenhouseConfig(board_tokens=["synthboard"]),
        http_client=_mock_client(handler),
    )
    records = list(connector.fetch_raw_jobs())
    assert len(records) == 2
    assert records[0].source_name == "greenhouse"
    assert records[0].source_job_id == "synthboard:1001"

    c0 = JobNormalizer().normalize(records[0])
    assert c0.company_name == "synthboard"
    assert c0.job_url == "https://boards.greenhouse.io/synthboard/jobs/1001"
    assert c0.work_mode == WorkMode.REMOTE
    assert c0.is_remote is True
    assert c0.technology_role == "Platform Engineering"
    assert c0.posted_date == date(2026, 11, 21)
    assert "Python" in c0.skills
    assert JobValidator().validate(c0).is_valid is True

    c1 = JobNormalizer().normalize(records[1])
    assert c1.country_code == "XX"
    assert JobValidator().validate(c1).is_valid is True


def test_greenhouse_empty_malformed_http_error_and_board_isolation() -> None:
    empty_conn = GreenhouseConnector(
        config=GreenhouseConfig(board_tokens=["emptyboard"]),
        http_client=_mock_client(lambda _r: httpx.Response(200, json={"jobs": []})),
    )
    assert list(empty_conn.fetch_raw_jobs()) == []

    bad_conn = GreenhouseConnector(
        config=GreenhouseConfig(board_tokens=["badboard"]),
        http_client=_mock_client(lambda _r: httpx.Response(200, json={"unexpected": []})),
    )
    with pytest.raises(ConnectorHttpError, match="missing valid 'jobs'"):
        list(bad_conn.fetch_raw_jobs())

    # Board-level isolation: board1 returns 404, board2 succeeds
    def partial_handler(request: httpx.Request) -> httpx.Response:
        if "board1" in request.url.path:
            return httpx.Response(404)
        return httpx.Response(
            200,
            json={"jobs": [{"id": 7, "title": "Data Engineer", "location": {"name": "Germany"}}]},
        )

    partial_conn = GreenhouseConnector(
        config=GreenhouseConfig(board_tokens=["board1", "board2"]),
        http_client=_mock_client(partial_handler),
    )
    records = list(partial_conn.fetch_raw_jobs())
    assert len(records) == 1
    assert records[0].source_job_id == "board2:7"


def test_greenhouse_retries_rate_limit_and_max_boards_cap() -> None:
    calls: list[str] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(200, json={"jobs": [{"id": 1, "title": "SRE"}]})

    conn = GreenhouseConnector(
        config=GreenhouseConfig(
            board_tokens=["b1", "b2", "b3"],
            max_boards_per_run=2,
        ),
        http_client=_mock_client(handler, max_retries=2, min_interval=1.0, sleep_calls=sleeps),
    )
    records = list(conn.fetch_raw_jobs())
    assert len(records) == 2
    assert len(calls) == 3  # b1 (429 -> retry 200), b2 (200); b3 skipped by max_boards_per_run=2
    assert 2.0 in sleeps


# ---------------------------------------------------------------------------
# Lever tests
# ---------------------------------------------------------------------------


def test_lever_retrieval_pagination_mapping_and_normalization() -> None:
    skips_seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v0/postings/synthco"
        assert request.url.params["mode"] == "json"
        skip = request.url.params["skip"]
        skips_seen.append(skip)
        if skip == "0":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "uuid-1",
                        "text": "ML Engineer",
                        "hostedUrl": "https://jobs.lever.co/synthco/uuid-1",
                        "createdAt": 1700000000000,
                        "workplaceType": "hybrid",
                        "categories": {
                            "team": "Applied AI",
                            "location": "London, United Kingdom",
                            "commitment": "Full-time",
                        },
                        "descriptionPlain": "PyTorch and Python required.",
                        "salaryRange": {
                            "min": 95000,
                            "max": 125000,
                            "currency": "gbp",
                            "interval": "annual",
                        },
                    },
                    {
                        "id": "uuid-2",
                        "text": "Junior Analyst",
                        # missing optional categories, workplaceType, salaryRange
                    },
                ],
            )
        return httpx.Response(200, json=[])

    conn = LeverConnector(
        config=LeverConfig(company_slugs=["synthco"], page_size=2, max_pages_per_company=3),
        http_client=_mock_client(handler),
    )
    records = list(conn.fetch_raw_jobs())
    assert skips_seen == ["0", "2"]
    assert len(records) == 2
    assert records[0].source_name == "lever"
    assert records[0].source_job_id == "synthco:uuid-1"

    c0 = JobNormalizer().normalize(records[0])
    assert c0.title == "ML Engineer"
    assert c0.company_name == "synthco"
    assert c0.country_code == "GB"
    assert c0.city == "London"
    assert c0.work_mode == WorkMode.HYBRID
    assert c0.is_remote is False
    assert c0.employment_type == EmploymentType.FULL_TIME
    assert c0.technology_role == "Applied AI"
    assert c0.salary_min == Decimal("95000.00")
    assert c0.salary_max == Decimal("125000.00")
    assert c0.salary_currency == "GBP"
    assert c0.salary_period == SalaryPeriod.ANNUAL
    assert c0.posted_date == date(2023, 11, 14)
    assert c0.job_url == "https://jobs.lever.co/synthco/uuid-1"
    assert JobValidator().validate(c0).is_valid is True

    c1 = JobNormalizer().normalize(records[1])
    assert c1.country_code == "XX"
    assert JobValidator().validate(c1).is_valid is True


def test_lever_empty_malformed_timeout_retry_and_company_limits() -> None:
    empty_conn = LeverConnector(
        config=LeverConfig(company_slugs=["emptyco"]),
        http_client=_mock_client(lambda _r: httpx.Response(200, json=[])),
    )
    assert list(empty_conn.fetch_raw_jobs()) == []

    bad_conn = LeverConnector(
        config=LeverConfig(company_slugs=["badco"]),
        http_client=_mock_client(lambda _r: httpx.Response(200, json={"not": "a-list"})),
    )
    with pytest.raises(ConnectorHttpError, match="expected JSON array"):
        list(bad_conn.fetch_raw_jobs())

    # Timeout retry -> failure when all companies fail
    attempts = {"n": 0}

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        raise httpx.ReadTimeout("timeout", request=request)

    timeout_conn = LeverConnector(
        config=LeverConfig(company_slugs=["slowco"]),
        http_client=_mock_client(timeout_handler, max_retries=1),
    )
    with pytest.raises(ConnectorHttpError, match="ReadTimeout"):
        list(timeout_conn.fetch_raw_jobs())
    assert attempts["n"] == 2

    # max_companies_per_run cap
    seen_companies: list[str] = []

    def cap_handler(request: httpx.Request) -> httpx.Response:
        seen_companies.append(request.url.path.split("/")[-1])
        return httpx.Response(200, json=[{"id": "1", "text": "Dev"}])

    cap_conn = LeverConnector(
        config=LeverConfig(company_slugs=["c1", "c2", "c3"], max_companies_per_run=2),
        http_client=_mock_client(cap_handler),
    )
    list(cap_conn.fetch_raw_jobs())
    assert seen_companies == ["c1", "c2"]


# ---------------------------------------------------------------------------
# Factory, Orchestrator, Dedup, Staging & Cleanup
# ---------------------------------------------------------------------------


def test_factory_and_orchestrator_with_greenhouse_and_lever_isolation() -> None:
    settings = ETLSourceSettings(
        remotive=RemotiveConfig(enabled=False),
        arbeitnow=ArbeitnowConfig(enabled=False),
        greenhouse=GreenhouseConfig(enabled=True, board_tokens=["gh1"]),
        lever=LeverConfig(enabled=True, company_slugs=["lv1"]),
    )
    connectors = build_enabled_connectors(settings)
    assert [c.source_name for c in connectors] == ["greenhouse", "lever"]

    gh_fail = GreenhouseConnector(
        config=GreenhouseConfig(board_tokens=["gh1"]),
        http_client=_mock_client(lambda _r: httpx.Response(500), max_retries=0),
    )
    lv_ok = LeverConnector(
        config=LeverConfig(company_slugs=["lv1"]),
        http_client=_mock_client(
            lambda _r: httpx.Response(
                200,
                json=[
                    {
                        "id": "x1",
                        "text": "Cloud Engineer",
                        "hostedUrl": "https://jobs.lever.co/lv1/x1",
                        "workplaceType": "remote",
                        "categories": {"location": "Germany"},
                    }
                ],
            )
        ),
    )

    writer = InMemoryStagingWriter()
    summary = ETLOrchestrator(staging_writer=writer).run([gh_fail, lv_ok])
    assert summary.run.status == ETLRunStatus.PARTIAL_SUCCESS
    assert summary.run.source_logs[0].status == SourceLogStatus.FAILED
    assert summary.run.source_logs[1].status == SourceLogStatus.SUCCESS
    assert summary.run.records_validated == 1
    assert summary.valid_records[0].dedup_hash is not None
    assert len(writer.staging_records) == 1


def test_curated_allowlists_and_builder_configuration() -> None:
    assert len(CURATED_GREENHOUSE_BOARD_TOKENS) >= 15
    assert len(CURATED_LEVER_COMPANY_SLUGS) >= 10
    assert len(set(CURATED_GREENHOUSE_BOARD_TOKENS)) == len(CURATED_GREENHOUSE_BOARD_TOKENS)
    assert len(set(CURATED_LEVER_COMPANY_SLUGS)) == len(CURATED_LEVER_COMPANY_SLUGS)
    assert all(tok.strip() == tok and " " not in tok for tok in CURATED_GREENHOUSE_BOARD_TOKENS)
    assert all(slug.strip() == slug and " " not in slug for slug in CURATED_LEVER_COMPANY_SLUGS)

    curated = build_curated_source_settings(
        include_remotive=False,
        include_arbeitnow=False,
        max_greenhouse_boards=5,
        max_lever_companies=5,
    )
    connectors = build_enabled_connectors(curated)
    assert [c.source_name for c in connectors] == ["greenhouse", "lever"]
    assert curated.greenhouse.max_boards_per_run == 5
    assert curated.lever.max_companies_per_run == 5


def test_invalid_allowlist_entries_and_disabled_sources() -> None:
    disabled = build_curated_source_settings(
        include_remotive=False,
        include_arbeitnow=False,
        include_greenhouse=False,
        include_lever=False,
    )
    assert build_enabled_connectors(disabled) == []

    # Blank entries in board_tokens / company_slugs are safely ignored
    gh_blank = GreenhouseConnector(config=GreenhouseConfig(board_tokens=["", "   "]))
    assert list(gh_blank.fetch_raw_jobs()) == []

    lv_blank = LeverConnector(config=LeverConfig(company_slugs=["", "   "]))
    assert list(lv_blank.fetch_raw_jobs()) == []


def test_lever_extracts_skills_from_structured_lists() -> None:
    from datetime import datetime, timezone
    from app.models.raw import RawJobRecord

    raw = RawJobRecord(
        source_name="lever",
        source_job_id="meesho:risk-1",
        fetched_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
        raw_payload={
            "id": "risk-1",
            "text": "AM/M - Risk Analytics - User Lending",
            "hostedUrl": "https://jobs.lever.co/meesho/risk-1",
            "descriptionPlain": "Own risk analytics across lending portfolios.",
            "lists": [
                {
                    "text": "What you will do",
                    "content": "<li>Perform data mining using SQL, Python, and Hive.</li>",
                },
                {
                    "text": "What you will need",
                    "content": "<li>Degree in Data Science or Statistics.</li>",
                },
            ],
        },
    )
    canonical = JobNormalizer().normalize(raw)
    assert "What you will do" in (canonical.description or "")
    assert set(canonical.skills) == {"SQL", "Python", "Data Science"}

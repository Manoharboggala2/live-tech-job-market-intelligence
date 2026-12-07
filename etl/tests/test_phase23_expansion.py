"""Offline tests for Phase 23 connectors, Ashby compensation, dedup precedence, and legacy remediation."""

from datetime import date, datetime, timezone
from decimal import Decimal
import httpx
import pytest

from app.connectors.arbeitnow import ArbeitnowConnector
from app.connectors.ashby import AshbyConnector
from app.connectors.config import (
    ArbeitnowConfig,
    AshbyConfig,
    CURATED_ASHBY_BOARD_NAMES,
    CURATED_GREENHOUSE_BOARD_TOKENS,
    GreenhouseConfig,
    LeverConfig,
    RemotiveConfig,
    build_curated_source_settings,
    build_phase1_expansion_settings,
)
from app.connectors.factory import build_enabled_connectors
from app.connectors.greenhouse import GreenhouseConnector
from app.connectors.http_client import ConnectorHttpError, PoliteHttpClient
from app.connectors.id_utils import normalize_source_job_id
from app.connectors.lever import LeverConnector
from app.connectors.remotive import RemotiveConnector
from app.core_loader.loader import CoreLoader
from app.core_loader.models import LifecycleConfig, StagingRowInput
from app.core_loader.remediation import LegacyCoreJobRow, LiveAvailabilityResult, evaluate_legacy_job
from app.core_loader.repository import InMemoryCoreRepository
from app.deduplication.detector import compute_dedup_hash, normalize_dedup_title
from app.models.enums import EmploymentType, RunCompleteness, SalaryPeriod, StagingStatus, WorkMode
from app.models.raw import RawJobRecord
from app.transformers.normalizer import JobNormalizer
from app.transformers.salary import parse_ashby_compensation


def _mock_client(
    handler,
    *,
    max_retries: int = 2,
    min_interval: float = 0.0,
    jitter_ratio: float = 0.0,
    sleep_calls: list[float] | None = None,
) -> PoliteHttpClient:
    raw_client = httpx.Client(transport=httpx.MockTransport(handler))
    ticks = {"t": 0.0}

    def fake_sleep(seconds: float) -> None:
        if sleep_calls is not None:
            sleep_calls.append(seconds)
        ticks["t"] += seconds

    return PoliteHttpClient(
        max_retries=max_retries,
        backoff_base_seconds=0.5,
        min_request_interval_seconds=min_interval,
        jitter_ratio=jitter_ratio,
        rand_fn=lambda: 0.75,
        client=raw_client,
        sleep_fn=fake_sleep,
        monotonic_fn=lambda: ticks["t"],
    )


def test_normalize_source_job_id_bounds_long_ids_deterministically() -> None:
    short = "databricks:12345"
    assert normalize_source_job_id(short) == short

    long_id = "canonical:" + ("very-long-slug-segment-" * 6)
    compacted_a = normalize_source_job_id(long_id)
    compacted_b = normalize_source_job_id(long_id)
    assert len(compacted_a) == 100
    assert compacted_a == compacted_b
    assert normalize_source_job_id(long_id + "-x") != compacted_a


def test_greenhouse_all_24_curated_tokens_and_circuit_breaker() -> None:
    settings = build_phase1_expansion_settings()
    assert len(settings.greenhouse.board_tokens) == 24
    assert settings.greenhouse.max_boards_per_run >= len(CURATED_GREENHOUSE_BOARD_TOKENS)
    assert len(CURATED_ASHBY_BOARD_NAMES) >= 6
    assert [c.source_name for c in build_enabled_connectors(settings)] == [
        "remotive",
        "arbeitnow",
        "greenhouse",
        "lever",
        "ashby",
    ]
    assert [c.source_name for c in build_enabled_connectors(build_curated_source_settings())] == [
        "remotive",
        "arbeitnow",
        "greenhouse",
        "lever",
    ]

    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if "okboard" in request.url.path:
            return httpx.Response(200, json={"jobs": [{"id": 1, "title": "Platform Engineer"}]})
        return httpx.Response(503)

    conn = GreenhouseConnector(
        config=GreenhouseConfig(
            board_tokens=["okboard", "bad1", "bad2", "bad3", "nevercalled"],
            max_consecutive_failures=3,
        ),
        http_client=_mock_client(handler, max_retries=0),
    )
    records = list(conn.fetch_raw_jobs())
    assert len(records) == 1
    assert conn.last_fetch_completeness == RunCompleteness.PARTIAL
    assert not any("nevercalled" in c for c in calls)
    assert [r.status for r in conn.last_board_reports] == [
        "success",
        "error",
        "error",
        "error",
        "skipped_circuit_breaker",
    ]


def test_lever_page_size_100_and_eu_host_support() -> None:
    hosts_seen: list[tuple[str, str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        hosts_seen.append((request.url.host, request.url.path, request.url.params["limit"]))
        return httpx.Response(
            200,
            json=[{"id": "id-1", "text": "Backend Engineer", "hostedUrl": "https://jobs.lever.co/co/id-1"}],
        )

    conn = LeverConnector(
        config=LeverConfig(company_slugs=["usco"], eu_company_slugs=["euco"]),
        http_client=_mock_client(handler),
    )
    assert conn._config.page_size == 100
    records = list(conn.fetch_raw_jobs())
    assert len(records) == 2
    assert ("api.lever.co", "/v0/postings/usco", "100") in hosts_seen
    assert ("api.eu.lever.co", "/v0/postings/euco", "100") in hosts_seen
    assert records[1].raw_payload["_lever_region"] == "eu"


def test_ashby_connector_pagination_compensation_and_unlisted_filter() -> None:
    cursors_seen: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["includeCompensation"] == "true"
        cursor = request.url.params.get("cursor")
        cursors_seen.append(cursor)
        if cursor is None:
            return httpx.Response(
                200,
                json={
                    "apiVersion": "1",
                    "moreDataAvailable": True,
                    "nextCursor": "page-2",
                    "jobs": [
                        {
                            "id": "ash-1",
                            "title": "Senior Backend Engineer",
                            "department": "Engineering",
                            "location": "San Francisco",
                            "isRemote": False,
                            "workplaceType": "Hybrid",
                            "employmentType": "FullTime",
                            "isListed": True,
                            "publishedAt": "2026-12-01T10:00:00Z",
                            "jobUrl": "https://jobs.ashbyhq.com/ramp/ash-1",
                            "descriptionPlain": "Python, FastAPI, PostgreSQL, Docker.",
                            "shouldDisplayCompensationOnJobPostings": True,
                            "compensation": {
                                "summaryComponents": [
                                    {"compensationType": "EquityPercentage", "interval": "NONE"},
                                    {
                                        "compensationType": "Salary",
                                        "interval": "1 YEAR",
                                        "currencyCode": "USD",
                                        "minValue": 210000,
                                        "maxValue": 275000,
                                    },
                                ]
                            },
                        },
                        {
                            "id": "ash-unlisted",
                            "title": "Hidden Role",
                            "isListed": False,
                        },
                    ],
                },
            )
        return httpx.Response(
            200,
            json={
                "apiVersion": "1",
                "jobs": [
                    {
                        "id": "ash-2",
                        "title": "Staff Data Engineer",
                        "department": "Data",
                        "isListed": True,
                        "jobUrl": "https://jobs.ashbyhq.com/ramp/ash-2",
                        "shouldDisplayCompensationOnJobPostings": False,
                        "compensation": {
                            "summaryComponents": [
                                {"compensationType": "Salary", "interval": "1 YEAR", "currencyCode": "USD", "minValue": 1, "maxValue": 2}
                            ]
                        },
                    }
                ],
            },
        )

    conn = AshbyConnector(
        config=AshbyConfig(board_names=["ramp"]),
        http_client=_mock_client(handler),
    )
    records = list(conn.fetch_raw_jobs())
    assert cursors_seen == [None, "page-2"]
    assert [r.source_job_id for r in records] == ["ramp:ash-1", "ramp:ash-2"]
    assert conn.last_fetch_completeness == RunCompleteness.COMPLETE

    c0 = JobNormalizer().normalize(records[0])
    assert c0.company_name == "ramp"
    assert c0.work_mode == WorkMode.HYBRID
    assert c0.employment_type == EmploymentType.FULL_TIME
    assert c0.posted_date == date(2026, 12, 1)
    assert c0.salary_min == Decimal("210000.00")
    assert c0.salary_max == Decimal("275000.00")
    assert c0.salary_currency == "USD"
    assert c0.salary_period == SalaryPeriod.ANNUAL
    assert set(c0.skills) >= {"Python", "FastAPI", "PostgreSQL", "Docker"}

    # shouldDisplayCompensationOnJobPostings=False never fabricates or leaks hidden comp
    c1 = JobNormalizer().normalize(records[1])
    assert c1.salary_min is None
    assert parse_ashby_compensation(None).salary_min is None


def test_remotive_multi_category_35s_interval_and_arbeitnow_loop_guard() -> None:
    sleeps: list[float] = []

    def rem_handler(request: httpx.Request) -> httpx.Response:
        cat = request.url.params.get("category")
        if cat == "software-dev":
            return httpx.Response(200, json={"jobs": [{"id": 1, "title": "Eng"}, {"id": 2, "title": "Shared"}]})
        return httpx.Response(200, json={"jobs": [{"id": 2, "title": "Shared"}, {"id": 3, "title": "Data Eng"}]})

    rem = RemotiveConnector(
        config=RemotiveConfig(categories=["software-dev", "data"], limit=None),
        http_client=_mock_client(rem_handler, min_interval=35.0, sleep_calls=sleeps),
    )
    rem_records = list(rem.fetch_raw_jobs())
    assert [r.source_job_id for r in rem_records] == ["1", "2", "3"]
    assert 35.0 in sleeps

    # Arbeitnow stops if page returns duplicate slugs despite links.next
    arb = ArbeitnowConnector(
        config=ArbeitnowConfig(max_pages=5),
        http_client=_mock_client(
            lambda _r: httpx.Response(200, json={"data": [{"slug": "same-slug"}], "links": {"next": "p2"}})
        ),
    )
    arb_records = list(arb.fetch_raw_jobs())
    assert len(arb_records) == 1
    assert arb.last_pages_fetched == 2


def test_cross_source_ats_precedence_and_city_title_dedup() -> None:
    now = datetime(2026, 12, 7, tzinfo=timezone.utc)
    r_ats = RawJobRecord(
        source_name="greenhouse",
        source_job_id="acme:100",
        fetched_at=now,
        raw_payload={
            "_board_token": "acme",
            "title": "Senior Backend Engineer (m/w/d)",
            "location": {"name": "Bengaluru, India"},
            "absolute_url": "https://boards.greenhouse.io/acme/jobs/100",
        },
    )
    r_agg = RawJobRecord(
        source_name="arbeitnow",
        source_job_id="senior-backend-engineer-100",
        fetched_at=now,
        raw_payload={
            "company_name": "acme",
            "title": "Senior Backend Engineer (Remote)",
            "location": "Bangalore, India",
            "url": "https://www.arbeitnow.com/jobs/100",
        },
    )
    norm = JobNormalizer()
    c_ats = norm.normalize(r_ats)
    c_agg = norm.normalize(r_agg)
    assert normalize_dedup_title(c_ats.title) == normalize_dedup_title(c_agg.title)
    assert compute_dedup_hash(c_ats) == compute_dedup_hash(c_agg)

    repo = InMemoryCoreRepository(
        staging_rows=[
            # Aggregator listed BEFORE ATS in staging, yet ATS wins precedence!
            StagingRowInput(1, "arbeitnow", r_agg.source_job_id, r_agg.raw_payload, now, StagingStatus.VALIDATED.value),
            StagingRowInput(2, "greenhouse", r_ats.source_job_id, r_ats.raw_payload, now, StagingStatus.VALIDATED.value),
        ]
    )
    report = CoreLoader(repo).run(
        dry_run=False,
        lifecycle_config=LifecycleConfig(enable_expiry=False),
        skip_same_source_duplicate_hashes=True,
        skip_cross_source_duplicates=True,
        prefer_ats_precedence=True,
    )
    assert len(report.job_postings_inserted) == 1
    assert report.job_postings_inserted[0].source_name == "greenhouse"
    assert report.cross_source_duplicates_excluded == 1


def test_legacy_pilot_remediation_identifies_skills_and_nontech() -> None:
    now = datetime(2026, 11, 29, tzinfo=timezone.utc)
    tech_row = LegacyCoreJobRow(
        job_id=27,
        source_name="arbeitnow",
        source_job_id="senior-software-engineer-python-mongodb-berlin-362804",
        title="Senior Software Engineer - Python/MongoDB",
        company_name="Canonical_Managed_Posts",
        country_code="DE",
        city="Berlin",
        technology_role="Software Engineer",
        work_mode="on_site",
        employment_type="Unknown",
        job_url="https://www.arbeitnow.com/jobs/1",
        dedup_hash="abc",
        is_active=True,
        last_seen_at=now,
        current_skills=[],
        raw_payload={
            "title": "Senior Software Engineer - Python/MongoDB",
            "company_name": "Canonical_Managed_Posts",
            "location": "Berlin",
            "description": "&lt;p&gt;Build MongoDB operators in Python and Kubernetes.&lt;/p&gt;",
            "url": "https://www.arbeitnow.com/jobs/1",
        },
        fetched_at=now,
    )
    diff = evaluate_legacy_job(
        tech_row,
        availability=LiveAvailabilityResult(status="live_active", http_status=200, notes="Online"),
    )
    assert diff.recommended_action == "ENRICH_IN_PLACE"
    assert diff.after_role == "Software Engineering"
    assert set(diff.after_skills) == {"Python", "MongoDB", "Kubernetes"}

    sales_row = LegacyCoreJobRow(
        job_id=21,
        source_name="arbeitnow",
        source_job_id="telecom-account-executive-berlin-114854",
        title="Telecom Account Executive",
        company_name="Canonical_Managed_Posts",
        country_code="DE",
        city="Berlin",
        technology_role="Software Engineer",
        work_mode="on_site",
        employment_type="Unknown",
        job_url="https://www.arbeitnow.com/jobs/2",
        dedup_hash="def",
        is_active=True,
        last_seen_at=now,
        current_skills=[],
        raw_payload={
            "title": "Telecom Account Executive",
            "company_name": "Canonical_Managed_Posts",
            "location": "Berlin",
            "url": "https://www.arbeitnow.com/jobs/2",
        },
        fetched_at=now,
    )
    diff_sales = evaluate_legacy_job(sales_row)
    assert diff_sales.recommended_action == "RECLASSIFY_NON_TECH_REVIEW"

"""Offline tests for Phase 19.5: skill fallback, role classification, location normalization, Remotive caps, and integration."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

import pytest

from app.analytics_loader.repository import InMemoryAnalyticsRepository
from app.connectors.arbeitnow import ArbeitnowConnector
from app.connectors.config import (
    ArbeitnowConfig,
    GreenhouseConfig,
    LeverConfig,
    RemotiveConfig,
)
from app.connectors.greenhouse import GreenhouseConnector
from app.connectors.http_client import ConnectorHttpError
from app.connectors.lever import LeverConnector
from app.connectors.remotive import RemotiveConnector
from app.core_loader.loader import CoreLoader
from app.core_loader.models import LifecycleConfig, StagingRowInput
from app.core_loader.repository import InMemoryCoreRepository
from app.models.enums import ETLRunStatus, RunCompleteness
from app.pipeline.orchestrator import ETLOrchestrator
from app.pipeline.runner import IntegratedPipelineRunner
from app.staging.writer import InMemoryStagingWriter
from app.transformers.location import normalize_location
from app.transformers.roles import RoleCategory, classify_role
from app.transformers.skills import extract_skills


# ---------------------------------------------------------------------------
# 19.5.1 — Skill extraction fallback & HTML cleaning
# ---------------------------------------------------------------------------


def test_skill_fallback_with_generic_and_non_tech_tags_and_html_content() -> None:
    # Generic/non-tech tags yield 0 canonical skills -> triggers HTML-cleaned description fallback
    res = extract_skills(
        explicit_skills=["Backend", "cloud", "fintech", "Engineering"],
        description="&lt;p&gt;Build APIs with &lt;strong&gt;Python&lt;/strong&gt;,&amp;nbsp;PostgreSQL, Docker, and AWS.&lt;/p&gt;",
        supplement_from_description=False,
    )
    assert res.used_description_fallback is True
    assert res.used_supplementation is False
    assert set(res.skills) == {"Python", "PostgreSQL", "Docker", "AWS"}

    # Empty tags + technical description
    res_empty = extract_skills(
        explicit_skills=[],
        description="Experience with React, TypeScript, and Spring 2026 internship.",
        supplement_from_description=False,
    )
    assert res_empty.used_description_fallback is True
    assert set(res_empty.skills) == {"React", "TypeScript"}

    # Valid canonical tag + supplement=False preserves explicit-only behavior
    res_canon = extract_skills(
        explicit_skills=["python3"],
        description="Uses Kubernetes and Terraform.",
        supplement_from_description=False,
    )
    assert res_canon.skills == ["Python"]
    assert res_canon.used_description_fallback is False
    assert res_canon.used_supplementation is False

    # Valid canonical tag + supplement=True merges & deduplicates
    res_supp = extract_skills(
        explicit_skills=["python3", "Docker"],
        description="Uses Python, Docker, Kubernetes, and Terraform.",
        supplement_from_description=True,
    )
    assert res_supp.used_supplementation is True
    assert res_supp.skills == ["Python", "Docker", "Kubernetes", "Terraform"]

    # Description with zero technical skills
    res_none = extract_skills(
        explicit_skills=["Consulting"],
        description="Lead client workshops and excel in stakeholder communication.",
        supplement_from_description=False,
    )
    assert res_none.skills == []
    assert res_none.used_description_fallback is False


def test_core_loader_remotive_arbeitnow_skill_fallback_creates_real_skill_ids() -> None:
    repo = InMemoryCoreRepository(
        [
            StagingRowInput(
                stg_id=1,
                source_name="remotive",
                source_job_id="rem-generic",
                raw_payload={
                    "title": "Backend Engineer",
                    "company_name": "Acme",
                    "tags": ["Backend", "cloud", "Management"],
                    "description": "We use Python, FastAPI, PostgreSQL, and Kubernetes.",
                },
                fetched_at=datetime.now(timezone.utc),
                status="validated",
            ),
            StagingRowInput(
                stg_id=2,
                source_name="arbeitnow",
                source_job_id="arb-nontech-tags",
                raw_payload={
                    "title": "Data Engineer",
                    "company_name": "DataCo",
                    "tags": ["UnknownBuzzword"],
                    "description": "Data pipelines in SQL, Snowflake, and Apache Airflow.",
                },
                fetched_at=datetime.now(timezone.utc),
                status="validated",
            ),
        ]
    )
    report = CoreLoader(repo).run(dry_run=False, include_non_technical=True)
    assert report.jobs_with_description_fallback_skills == 2
    assert report.jobs_with_zero_skills == 0
    assert {"python", "fastapi", "postgresql", "kubernetes", "sql", "snowflake", "apache airflow"}.issubset(
        set(repo.skills.keys())
    )
    assert len(repo.job_skills) == 7


# ---------------------------------------------------------------------------
# 19.5.2 — Role classification & configurable non-technical filtering
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("title", "dept", "expected_cat", "expected_is_tech"),
    [
        ("Software Engineer", "Finance", RoleCategory.SOFTWARE_ENGINEERING, True),
        ("Backend Developer", "Engineering", RoleCategory.SOFTWARE_ENGINEERING, True),
        ("Data Analyst", None, RoleCategory.DATA_ANALYTICS, True),
        ("Data Engineer", "Analytics", RoleCategory.DATA_ANALYTICS, True),
        ("DevOps Engineer", "Infrastructure", RoleCategory.DEVOPS_CLOUD, True),
        ("Cloud Engineer", None, RoleCategory.DEVOPS_CLOUD, True),
        ("Cybersecurity Analyst", "Cloud & Product Security", RoleCategory.CYBERSECURITY, True),
        ("QA Engineer", None, RoleCategory.QA_TESTING, True),
        ("Technical Support Engineer", None, RoleCategory.TECHNICAL_SUPPORT, True),
        ("Product Manager", None, RoleCategory.PRODUCT_TECH_MGMT, True),
        ("Technical Program Manager", None, RoleCategory.PRODUCT_TECH_MGMT, True),
        ("Sales Executive", "Enterprise Sales", RoleCategory.NON_TECHNICAL, False),
        ("Finance Analyst", "Business Finance", RoleCategory.NON_TECHNICAL, False),
        ("HR Manager", "People Success", RoleCategory.NON_TECHNICAL, False),
        ("Legal Counsel", "Legal", RoleCategory.NON_TECHNICAL, False),
        ("Operations Manager", "Operations Excellence", RoleCategory.NON_TECHNICAL, False),
        ("Lead Associate", "REW", RoleCategory.UNKNOWN, True),
        ("", None, RoleCategory.UNKNOWN, True),
    ],
)
def test_role_classification_matrix(
    title: str,
    dept: str | None,
    expected_cat: RoleCategory,
    expected_is_tech: bool,
) -> None:
    res = classify_role(title, dept)
    assert res.category == expected_cat
    assert res.is_technical is expected_is_tech


def test_core_loader_non_technical_filtering_preserves_unknown_and_audits() -> None:
    rows = [
        StagingRowInput(
            stg_id=1,
            source_name="greenhouse",
            source_job_id="gh-eng",
            raw_payload={"title": "Software Engineer", "company": "Acme", "departments": [{"name": "Finance"}]},
            fetched_at=datetime.now(timezone.utc),
            status="validated",
        ),
        StagingRowInput(
            stg_id=2,
            source_name="greenhouse",
            source_job_id="gh-sales",
            raw_payload={"title": "Enterprise Sales Executive", "company": "Acme", "departments": [{"name": "Sales"}]},
            fetched_at=datetime.now(timezone.utc),
            status="validated",
        ),
        StagingRowInput(
            stg_id=3,
            source_name="lever",
            source_job_id="lv-ambig",
            raw_payload={"title": "Associate", "company": "Beta", "categories": {"team": "REW"}},
            fetched_at=datetime.now(timezone.utc),
            status="validated",
        ),
    ]

    # include_non_technical=False excludes only Sales, preserves Software Engineer & Unknown Associate
    repo_filtered = InMemoryCoreRepository(rows)
    rep_filtered = CoreLoader(repo_filtered).run(dry_run=False, include_non_technical=False)
    assert rep_filtered.excluded_non_technical_count == 1
    assert rep_filtered.technical_role_count == 1
    assert rep_filtered.unknown_role_count == 1
    assert rep_filtered.non_technical_role_count == 1
    assert len(rep_filtered.job_postings_inserted) == 2
    assert {j.source_job_id for j in rep_filtered.job_postings_inserted} == {"gh-eng", "lv-ambig"}
    assert any("Excluded non-technical role" in ex.reason for ex in rep_filtered.excluded_records)

    # include_non_technical=True preserves all 3
    repo_all = InMemoryCoreRepository(rows)
    rep_all = CoreLoader(repo_all).run(dry_run=False, include_non_technical=True)
    assert rep_all.excluded_non_technical_count == 0
    assert len(rep_all.job_postings_inserted) == 3


# ---------------------------------------------------------------------------
# 19.5.3 — Location normalization refinement
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw_loc", "exp_cc", "exp_city", "exp_region"),
    [
        ("New York, USA", "US", "New York", None),
        ("San Francisco, California, USA", "US", "San Francisco", None),
        ("San Francisco, CA", "US", "San Francisco", None),
        ("London, United Kingdom", "GB", "London", None),
        ("Berlin, Germany", "DE", "Berlin", None),
        ("Toronto, Canada", "CA", "Toronto", None),
        ("Hyderabad, India", "IN", "Hyderabad", None),
        ("Bengaluru, India", "IN", "Bengaluru", None),
        ("Singapore", "SG", "Singapore", None),
        ("Remote", "XX", None, None),
        ("Remote — United States", "US", None, None),
        ("Remote — Europe", "XX", None, "Europe"),
        ("Worldwide", "XX", None, "Worldwide"),
        ("Bengaluru, India | Hyderabad, India", "IN", "Bengaluru", None),
        ("New York, USA | London, UK", "XX", None, None),
        ("India - Bengaluru (Hybrid)", "IN", "Bengaluru", None),
        ("Austin, TX", "US", "Austin", None),
        ("Unknown Moon Colony", "XX", None, None),
        (None, "XX", None, None),
    ],
)
def test_location_normalization_matrix(
    raw_loc: str | None,
    exp_cc: str,
    exp_city: str | None,
    exp_region: str | None,
) -> None:
    loc = normalize_location(raw_loc)
    assert loc["country_code"] == exp_cc
    assert loc["city"] == exp_city
    assert loc["region"] == exp_region
    assert loc["raw_location"] == (raw_loc.strip() if raw_loc else None)


# ---------------------------------------------------------------------------
# 19.5.4 — Remotive limit over-return safety
# ---------------------------------------------------------------------------


def test_remotive_limit_slices_over_returned_records_and_marks_capped() -> None:
    class _OverReturningClient:
        def get_json(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
            assert params is not None and params.get("limit") == 10
            return {
                "jobs": [
                    {"id": i, "title": f"Engineer {i}", "company_name": "Acme"}
                    for i in range(1, 17)
                ]
            }

        def close(self) -> None:
            pass

    conn = RemotiveConnector(RemotiveConfig(limit=10), http_client=_OverReturningClient())
    records = list(conn.fetch_raw_jobs())
    assert conn.last_raw_returned_count == 16
    assert conn.last_retained_count == 10
    assert len(records) == 10
    assert conn.last_fetch_completeness == RunCompleteness.CAPPED


# ---------------------------------------------------------------------------
# 19.5.6 — Offline end-to-end integration with Phase 19.5 refinements
# ---------------------------------------------------------------------------


def test_phase19_5_offline_integration_all_four_sources() -> None:
    class _FakeClient:
        def get_json(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
            if "remotive" in url:
                return {
                    "jobs": [
                        {
                            "id": i,
                            "title": "Senior Python Engineer",
                            "company_name": "RemoteCo",
                            "candidate_required_location": "Remote — United States",
                            "salary": "$140k - $170k / year",
                            "tags": ["Backend", "cloud"],
                            "description": "<p>Requires Python, PostgreSQL, and AWS.</p>",
                        }
                        for i in range(1, 13)  # Over-returns 12 vs limit=10
                    ]
                }
            if "arbeitnow" in url:
                return {
                    "data": [
                        {
                            "slug": "arb-1",
                            "title": "DevOps Engineer",
                            "company_name": "BerlinCo",
                            "location": "Berlin, Germany",
                            "remote": False,
                            "tags": ["Consulting"],  # Non-tech tag -> fallback!
                            "description": "Manage Kubernetes, Terraform, and Docker.",
                        },
                        {
                            "slug": "arb-bad",
                            "title": "",
                            "company_name": "BadCo",
                        },
                    ],
                    "links": {"next": None},
                }
            if "greenhouse" in url:
                if "badboard" in url:
                    raise ConnectorHttpError("404 missing", status_code=404)
                return {
                    "jobs": [
                        {
                            "id": 10,
                            "title": "Sales Executive",
                            "departments": [{"name": "Enterprise Sales"}],
                            "location": {"name": "Bengaluru, India"},
                            "content": "Drive enterprise revenue.",
                        },
                        {
                            "id": 11,
                            "title": "Data Engineer",
                            "departments": [{"name": "Data"}],
                            "location": {"name": "Bengaluru, India | Hyderabad, India"},
                            "content": "Build pipelines in Python, SQL, and Snowflake.",
                        },
                        {
                            "id": 12,
                            "title": "Associate",
                            "departments": [{"name": "REW"}],
                            "location": {"name": "Moon Base"},
                            "content": "Special cross-functional projects.",
                        },
                    ]
                }
            raise AssertionError(f"Unexpected URL: {url}")

        def get_json_any(self, url: str, params: dict[str, Any] | None = None) -> Any:
            raise ConnectorHttpError("429 rate limited", status_code=429)

        def close(self) -> None:
            pass

    client = _FakeClient()
    connectors = [
        RemotiveConnector(RemotiveConfig(limit=10), http_client=client),
        ArbeitnowConnector(ArbeitnowConfig(max_pages=1), http_client=client),
        GreenhouseConnector(GreenhouseConfig(board_tokens=["goodboard", "badboard"]), http_client=client),
        LeverConnector(LeverConfig(company_slugs=["leverco"]), http_client=client),
    ]

    staging = InMemoryStagingWriter()
    core_repo = InMemoryCoreRepository()
    ana_repo = InMemoryAnalyticsRepository()
    runner = IntegratedPipelineRunner(
        staging_writer=staging,
        core_repo=core_repo,
        analytics_repo=ana_repo,
        orchestrator=ETLOrchestrator(staging_writer=staging),
    )

    res = runner.run(
        connectors,
        dry_run=True,
        include_non_technical=False,
        lifecycle_config=LifecycleConfig(enable_expiry=True),
        run_snapshot=True,
        snapshot_date=date(2026, 12, 1),
    )

    # Remotive over-returned 12 but retained 10 and marked CAPPED; Lever hit 429; GH partial
    assert res.ingestion.run.status == ETLRunStatus.PARTIAL_SUCCESS
    assert res.ingestion.raw_returned_by_source["remotive"] == 12
    assert res.ingestion.retained_by_source["remotive"] == 10
    assert res.source_observations["remotive"].completeness == RunCompleteness.CAPPED
    assert res.source_observations["greenhouse"].completeness == RunCompleteness.PARTIAL
    assert res.source_observations["lever"].completeness == RunCompleteness.RATE_LIMITED

    # Dry-run safety + expiry protection
    assert len(core_repo.job_postings) == 0
    assert res.core.job_postings_expired == []
    assert "dry_run=True" in (res.expiry_protected_reason or "")

    # Non-tech Sales Executive excluded; Unknown Associate + tech roles preserved
    assert res.core.excluded_non_technical_count == 1
    assert res.core.unknown_role_count == 1
    assert res.core.jobs_with_description_fallback_skills >= 3
    assert res.core.salary_parsed_count == 10  # Remotive jobs
    assert res.core.xx_country_mappings == 1  # Moon Base only

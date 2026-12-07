"""Regression tests for Phase 24 role classification, location normalization, and batch selection."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.core_loader.batch_selector import select_controlled_batch
from app.models.canonical import CanonicalJobRecord
from app.models.enums import WorkMode
from app.transformers.location import normalize_location
from app.transformers.roles import RoleCategory, classify_role


@pytest.mark.parametrize(
    ("title", "raw_role", "expected"),
    [
        ("Tech Lead", None, RoleCategory.SOFTWARE_ENGINEERING),
        ("Senior Tech Lead - Core Platform", None, RoleCategory.SOFTWARE_ENGINEERING),
        ("Engineering Lead", None, RoleCategory.SOFTWARE_ENGINEERING),
        ("Rails Engineer", None, RoleCategory.SOFTWARE_ENGINEERING),
        ("Senior Ruby on Rails Developer", None, RoleCategory.SOFTWARE_ENGINEERING),
        ("WordPress Developer", None, RoleCategory.SOFTWARE_ENGINEERING),
        ("WordPress Full Stack Developer", None, RoleCategory.SOFTWARE_ENGINEERING),
        ("Product Engineer", None, RoleCategory.SOFTWARE_ENGINEERING),
        ("(Founding) Integration Architect", None, RoleCategory.SOFTWARE_ENGINEERING),
        ("Fullstack-Entwickler (m/w/d)", None, RoleCategory.SOFTWARE_ENGINEERING),
        ("Software Entwickler:in", None, RoleCategory.SOFTWARE_ENGINEERING),
        ("Wirtschaftsinformatiker (m/w/d)", None, RoleCategory.SOFTWARE_ENGINEERING),
        ("Fachinformatiker Fachrichtung Systemintegration", None, RoleCategory.SOFTWARE_ENGINEERING),
        ("Computer Vision Engineer", None, RoleCategory.DATA_ANALYTICS),
        ("AI Applied Engineer", None, RoleCategory.DATA_ANALYTICS),
        ("Research Engineer, Sandboxes", None, RoleCategory.DATA_ANALYTICS),
        ("Forward Deployed Software Engineer", None, RoleCategory.SOFTWARE_ENGINEERING),
        ("Forward Deployed Engineer", None, RoleCategory.TECHNICAL_SUPPORT),
        ("Sales Engineer", None, RoleCategory.TECHNICAL_SUPPORT),
        ("IT-Administrator (m/w/d)", None, RoleCategory.IT_INFRASTRUCTURE),
        ("Cloud Native Senior Architect", None, RoleCategory.DEVOPS_CLOUD),
        ("Director, Engineering", None, RoleCategory.PRODUCT_TECH_MGMT),
        ("Product Lead - Checkout", None, RoleCategory.PRODUCT_TECH_MGMT),
        ("Projekt-Manager – Softwareentwicklung & Digitalisierung", None, RoleCategory.PRODUCT_TECH_MGMT),
        ("Associate, Platform", "AI Research & Engineering", RoleCategory.DATA_ANALYTICS),
    ],
)
def test_phase24_confirmed_tech_roles(title: str, raw_role: str | None, expected: RoleCategory) -> None:
    res = classify_role(title, raw_role=raw_role)
    assert res.category == expected
    assert res.is_technical is True


@pytest.mark.parametrize(
    ("title", "raw_role"),
    [
        ("Werkstudent Kundenberatung (m/w/d)", None),
        ("Außendienst Mitarbeiter (m/w/d) Vertrieb", None),
        ("Stellvertretende Filialleitung (m/w/d)", None),
        ("Personalreferent (m/w/d)", None),
        ("Buchhaltung & Finanzen (m/w/d)", None),
        ("Customer Success Manager", None),
        ("Renewals Specialist", None),
        ("Artist Manager", None),
        ("Recruitment Analyst", None),
        ("Complaints Analyst", None),
        ("Compliance, International Investigations", None),
        ("Partner Manager", None),
        ("Performance Manager SEA (m/w/d)", None),
        ("Operations Specialist", "People"),
        ("Operations Associate", "Customer Experience"),
    ],
)
def test_phase24_non_technical_exclusions(title: str, raw_role: str | None) -> None:
    res = classify_role(title, raw_role=raw_role)
    assert res.category == RoleCategory.NON_TECHNICAL
    assert res.is_technical is False


@pytest.mark.parametrize(
    ("title", "raw_role"),
    [
        ("Deployment Strategist", None),
        ("Mechanical Engineer", None),
        ("Electrical Power Engineer (w/m/d)", None),
        ("Associate, Special Projects", "General"),
        ("Immobilienentwickler (m/w/d)", None),
    ],
)
def test_phase24_ambiguous_or_non_software_remain_unknown(title: str, raw_role: str | None) -> None:
    res = classify_role(title, raw_role=raw_role)
    assert res.category == RoleCategory.UNKNOWN


@pytest.mark.parametrize(
    ("raw_loc", "expected_cc", "expected_city", "expected_region"),
    [
        ("US Remote", "US", None, None),
        ("US-Remote", "US", None, None),
        ("Remote (U.S.)", "US", None, None),
        ("Remote - Washington D.C.", "US", "Washington, D.C.", None),
        ("San Francisco Bay Area", "US", "San Francisco", None),
        ("San Francisco Bay Area or Remote (U.S.)", "US", "San Francisco", None),
        ("Portland, OR", "US", "Portland", None),
        ("München", "DE", "Munich", None),
        ("Köln", "DE", "Cologne", None),
        ("Düsseldorf", "DE", "Düsseldorf", None),
        ("Stuttgart", "DE", "Stuttgart", None),
        ("Zürich", "CH", "Zürich", None),
        ("Lausanne, Vaud", "CH", "Lausanne", None),
        ("Utrecht, Utrecht, Nederland", "NL", "Utrecht", None),
        ("Lyon", "FR", "Lyon", None),
        ("Madrid", "ES", "Madrid", None),
        ("Bucharest", "RO", "Bucharest", None),
        ("Belgrade", "RS", "Belgrade", None),
        ("Mexico City", "MX", "Mexico City", None),
        ("Tokyo Japan", "JP", "Tokyo", None),
        ("Home based - Worldwide", "XX", None, "Worldwide"),
        ("Home based - EMEA", "XX", None, "EMEA"),
        ("Remote, Global", "XX", None, "Global"),
        ("London or New York", "XX", None, None),
        ("Munich, Germany; Zürich, Switzerland", "XX", None, None),
        ("N/A", "XX", None, None),
        ("LOCATION", "XX", None, None),
    ],
)
def test_phase24_location_normalization(
    raw_loc: str,
    expected_cc: str,
    expected_city: str | None,
    expected_region: str | None,
) -> None:
    res = normalize_location(raw_loc)
    assert res["country_code"] == expected_cc
    assert res["city"] == expected_city
    assert res["region"] == expected_region
    assert res["raw_location"] == raw_loc


def _make_record(
    source_name: str,
    source_job_id: str,
    *,
    role: str = RoleCategory.SOFTWARE_ENGINEERING.value,
    country_code: str = "US",
    city: str | None = "San Francisco",
    region: str | None = None,
    skills: list[str] | None = None,
    posted_date: date | None = date(2026, 12, 5),
    dedup_hash: str | None = None,
    job_url: str | None = "https://example.com/jobs/1",
    salary_min: Decimal | None = None,
) -> CanonicalJobRecord:
    return CanonicalJobRecord(
        source_name=source_name,
        source_job_id=source_job_id,
        title="Software Engineer",
        company_name="Acme Corp",
        company_normalized_name="acme",
        raw_location=f"{city or ''}, {country_code}".strip(", "),
        country_code=country_code,
        country_name="United States" if country_code == "US" else "Unknown / Global",
        city=city,
        region=region,
        technology_role=role,
        work_mode=WorkMode.REMOTE if region else WorkMode.ON_SITE,
        skills=skills if skills is not None else ["Python"],
        job_url=job_url,
        posted_date=posted_date,
        dedup_hash=dedup_hash or f"hash-{source_name}-{source_job_id}",
        salary_min=salary_min,
    )


def test_phase24_batch_selector_filters_dedups_and_orders() -> None:
    candidates = [
        _make_record("arbeitnow", "1", role=RoleCategory.UNKNOWN.value),
        _make_record("arbeitnow", "2", role=RoleCategory.NON_TECHNICAL.value),
        _make_record("greenhouse", "3", job_url=None),
        _make_record("greenhouse", "4", dedup_hash="existing-core-hash"),
        # Cross-source duplicate: greenhouse should win over arbeitnow
        _make_record(
            "arbeitnow",
            "5",
            dedup_hash="shared-role",
            skills=["Python"],
            posted_date=date(2026, 12, 1),
        ),
        _make_record(
            "greenhouse",
            "6",
            dedup_hash="shared-role",
            skills=["Python", "FastAPI"],
            posted_date=date(2026, 12, 6),
        ),
        # Lower quality (no skills, XX) should sort after skilled US job
        _make_record(
            "lever",
            "7",
            country_code="XX",
            city=None,
            skills=[],
            posted_date=date(2026, 12, 7),
        ),
    ]

    result = select_controlled_batch(
        candidates,
        target_limit=1000,
        existing_dedup_hashes={"existing-core-hash"},
        existing_source_keys=set(),
    )

    assert result.rejected_counts["unvetted_unknown_role"] == 1
    assert result.rejected_counts["non_technical_role"] == 1
    assert result.rejected_counts["missing_or_invalid_url"] == 1
    assert result.rejected_counts["already_in_core_dedup"] == 1
    assert result.rejected_counts["candidate_duplicate_dedup_hash"] == 1
    assert result.eligible_pool_count == 2
    assert len(result.selected) == 2
    # Never padded to 1000; greenhouse shared-role won and ranks above no-skill XX lever
    assert [r.source_job_id for r in result.selected] == ["6", "7"]
    assert result.selected_by_source == {"greenhouse": 1, "lever": 1}

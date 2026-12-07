"""Regression tests for Phase 21.6 synthetic role fallback removal and duplicate handling."""

from __future__ import annotations

from datetime import datetime, timezone

from app.core_loader.loader import CoreLoader
from app.core_loader.models import StagingRowInput
from app.core_loader.repository import InMemoryCoreRepository
from app.models.raw import RawJobRecord
from app.transformers.normalizer import JobNormalizer
from app.transformers.roles import RoleCategory, classify_role


def test_missing_metadata_does_not_leak_software_engineer_fallback() -> None:
    raw = RawJobRecord(
        source_name="arbeitnow",
        source_job_id="arb-1",
        raw_payload={
            "title": "Finanzberater (m/w/d) Remote",
            "company_name": "StigRock",
            "location": "Konz",
            "remote": True,
        },
        fetched_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
    )
    canon = JobNormalizer().normalize(raw)
    assert canon.source_role is None
    assert canon.technology_role == "Unknown"

    cls = classify_role(canon.title, canon.source_role, canon.description)
    assert cls.category == RoleCategory.NON_TECHNICAL


def test_german_nontech_and_it_sap_roles_classify_accurately() -> None:
    assert (
        classify_role("Praktikum im Online-Marketing & Sales: SEO / SEM", None).category
        == RoleCategory.NON_TECHNICAL
    )
    assert (
        classify_role("Kaufmännischer Betriebsmanager (m/w/d)", None).category
        == RoleCategory.NON_TECHNICAL
    )
    assert (
        classify_role("Filialleiter - gerne Quereinsteiger", None).category
        == RoleCategory.NON_TECHNICAL
    )
    assert (
        classify_role("Junior IT Systemadministrator (w/m/d)", None).category
        == RoleCategory.IT_INFRASTRUCTURE
    )
    assert (
        classify_role("Projektleiter und Administrator SAP ECTR im Anlagenbau", None).category
        == RoleCategory.IT_INFRASTRUCTURE
    )
    assert (
        classify_role("House Manager", None).category
        == RoleCategory.NON_TECHNICAL
    )
    assert (
        classify_role("Special Projects Fellow", None).category
        == RoleCategory.UNKNOWN
    )


def test_core_loader_skips_same_source_duplicate_hashes_when_enabled() -> None:
    t0 = datetime(2026, 12, 1, tzinfo=timezone.utc)
    repo = InMemoryCoreRepository(
        [
            StagingRowInput(
                stg_id=52,
                source_name="greenhouse",
                source_job_id="toast:8333416",
                raw_payload={
                    "title": "Android Software Engineer",
                    "company": "Toast",
                    "location": {"name": "Dublin, Ireland"},
                    "departments": [{"id": 1, "name": "R & D : Engineering"}],
                    "absolute_url": "https://boards.greenhouse.io/toast/jobs/8333416",
                },
                fetched_at=t0,
                status="validated",
            ),
            StagingRowInput(
                stg_id=53,
                source_name="greenhouse",
                source_job_id="toast:8038744",
                raw_payload={
                    "title": "Android Software Engineer",
                    "company": "Toast",
                    "location": {"name": "Dublin, Ireland"},
                    "departments": [{"id": 1, "name": "R & D : Engineering"}],
                    "absolute_url": "https://boards.greenhouse.io/toast/jobs/8038744",
                },
                fetched_at=t0,
                status="validated",
            ),
        ]
    )

    report = CoreLoader(repo).run(
        dry_run=False,
        normalize_roles=True,
        include_non_technical=False,
        skip_same_source_duplicate_hashes=True,
    )

    assert [(p.source_name, p.source_job_id) for p in report.job_postings_inserted] == [
        ("greenhouse", "toast:8333416")
    ]
    assert len(report.cross_source_duplicate_candidates) == 1
    assert any(e.source_job_id == "toast:8038744" for e in report.excluded_records)
    assert len(repo.job_postings) == 1

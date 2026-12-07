"""Offline tests for Phase 13.1 location parsing, skill classification, URL preservation, and dry-run safety."""

from datetime import datetime, timezone

from app.core_loader.loader import CoreLoader
from app.core_loader.models import StagingRowInput
from app.core_loader.repository import InMemoryCoreRepository
from app.models.enums import WorkMode
from app.models.raw import RawJobRecord
from app.transformers.location import normalize_location
from app.transformers.normalizer import JobNormalizer
from app.transformers.skills import classify_skill_tags


# ---------------------------------------------------------------------------
# Location tests
# ---------------------------------------------------------------------------


def test_location_resolves_berlin_to_germany_and_preserves_raw() -> None:
    loc = normalize_location("Berlin")
    assert loc["city"] == "Berlin"
    assert loc["country_code"] == "DE"
    assert loc["country_name"] == "Germany"
    assert loc["raw_location"] == "Berlin"


def test_location_does_not_treat_regions_as_cities() -> None:
    eu = normalize_location("Europe, EMEA, Germany, European timezones")
    assert eu["country_code"] == "DE"
    assert eu["region"] == "Europe"
    assert eu["city"] is None

    am = normalize_location("Americas, LATAM, Canada, USA timezones")
    assert am["country_code"] == "CA"
    assert am["region"] == "Americas"
    assert am["city"] is None


def test_location_handles_remote_region_worldwide_unknown_and_missing() -> None:
    rem_eu = normalize_location("Remote - Europe")
    assert rem_eu["region"] == "Europe"
    assert rem_eu["city"] is None
    assert rem_eu["country_code"] == "XX"

    worldwide = normalize_location("Worldwide")
    assert worldwide["country_code"] == "XX"
    assert worldwide["region"] == "Worldwide"
    assert worldwide["city"] is None

    unknown = normalize_location("Moon Base")
    assert unknown["country_code"] == "XX"
    assert unknown["city"] is None

    missing = normalize_location(None)
    assert missing["raw_location"] is None
    assert missing["country_code"] == "XX"
    assert missing["city"] is None
    assert missing["region"] is None


# ---------------------------------------------------------------------------
# Skill classification tests
# ---------------------------------------------------------------------------


def test_skill_classification_excludes_industry_tags_and_retains_tech_skills() -> None:
    res = classify_skill_tags(
        [
            "python3",
            "Python",
            "financial services",
            "insurance",
            "PostgreSQL",
            "Alliances",
            "Docker",
            "C#",
            "12345",
        ]
    )
    assert res.technical_skills == ["Python", "PostgreSQL", "Docker", "C#"]
    assert ("financial services", "industry_category") in res.excluded_tags
    assert ("insurance", "industry_category") in res.excluded_tags
    assert ("Alliances", "business_function") in res.excluded_tags
    assert ("12345", "numeric_only") in res.excluded_tags
    assert res.duplicate_tags == ["Python"]


# ---------------------------------------------------------------------------
# Job mapping & Dry-run safety tests
# ---------------------------------------------------------------------------


def test_core_loader_dry_run_tracks_excluded_skills_urls_and_performs_zero_writes() -> None:
    repo = InMemoryCoreRepository(
        [
            StagingRowInput(
                stg_id=1,
                source_name="remotive",
                source_job_id="rem-1",
                raw_payload={
                    "title": "Senior Python Engineer",
                    "company_name": "Acme",
                    "url": "https://remotive.com/remote-jobs/1",
                    "candidate_required_location": "Europe, EMEA, Germany",
                    "work_mode": "remote",
                    "tags": ["Python", "financial services", "insurance", "python3"],
                },
                fetched_at=datetime.now(timezone.utc),
                status="validated",
            ),
            StagingRowInput(
                stg_id=2,
                source_name="arbeitnow",
                source_job_id="arb-1",
                raw_payload={
                    "title": "Backend Engineer",
                    "company_name": "EuroCo",
                    "location": "Berlin",
                    "remote": False,
                },
                fetched_at=datetime.now(timezone.utc),
                status="validated",
            ),
        ]
    )

    report = CoreLoader(repo).run(dry_run=True)
    assert report.dry_run is True
    assert report.urls_preserved_in_staging == 1
    assert report.core_url_column_available is False
    assert ("financial services", "industry_category") in report.excluded_skill_tags
    assert ("insurance", "industry_category") in report.excluded_skill_tags
    assert report.duplicate_skill_tags == ["python3"]
    assert report.locations_inserted == [
        ("DE", None, "Europe", "remote"),
        ("DE", "Berlin", None, "on_site"),
    ]
    assert len(repo.companies) == 0
    assert len(repo.locations) == 0
    assert len(repo.skills) == 0
    assert len(repo.job_postings) == 0
    assert len(repo.job_skills) == 0

    # Verify JobNormalizer preserves original URL
    norm = JobNormalizer().normalize(
        RawJobRecord(
            source_name="remotive",
            source_job_id="rem-1",
            raw_payload={"title": "Eng", "company": "Acme", "url": "https://remotive.com/1"},
        )
    )
    assert norm.job_url == "https://remotive.com/1"
    assert norm.work_mode == WorkMode.REMOTE

"""Tests for canonical data model and normalization transformers."""

from datetime import date
from decimal import Decimal

from app.models.enums import EmploymentType, SalaryPeriod, WorkMode
from app.models.raw import RawJobRecord
from app.transformers.dates import normalize_date
from app.transformers.employment import normalize_employment_type, normalize_work_mode
from app.transformers.location import normalize_location
from app.transformers.normalizer import JobNormalizer
from app.transformers.salary import (
    normalize_currency,
    normalize_salary_period,
    parse_decimal_amount,
)


def test_salary_distinguishes_zero_from_missing() -> None:
    assert parse_decimal_amount(0) == Decimal("0.00")
    assert parse_decimal_amount("0") == Decimal("0.00")
    assert parse_decimal_amount(None) is None
    assert parse_decimal_amount("") is None
    assert parse_decimal_amount("$120,500") == Decimal("120500.00")


def test_currency_and_period_normalization() -> None:
    assert normalize_currency("usd") == "USD"
    assert normalize_currency("€") == "EUR"
    assert normalize_currency(None) is None
    assert normalize_salary_period("annually") == SalaryPeriod.ANNUAL
    assert normalize_salary_period("Hourly") == SalaryPeriod.HOURLY
    assert normalize_salary_period("month") == SalaryPeriod.MONTHLY
    assert normalize_salary_period("other") == SalaryPeriod.UNKNOWN


def test_date_normalization_variants() -> None:
    assert normalize_date("2026-11-29T12:30:00Z") == date(2026, 11, 29)
    assert normalize_date("2026-11-29") == date(2026, 11, 29)
    assert normalize_date(1700000000) == date(2023, 11, 14)
    assert normalize_date("") is None
    assert normalize_date("invalid-date") is None


def test_employment_and_work_mode_normalization() -> None:
    assert normalize_employment_type("full_time") == EmploymentType.FULL_TIME
    assert normalize_employment_type("Contractor") == EmploymentType.CONTRACT
    assert normalize_employment_type(None) == EmploymentType.UNKNOWN

    assert normalize_work_mode("WFH") == WorkMode.REMOTE
    assert normalize_work_mode("on-site") == WorkMode.ON_SITE
    assert normalize_work_mode(None, remote_flag=True) == WorkMode.REMOTE
    assert normalize_work_mode(None, location_hint="Remote - US") == WorkMode.REMOTE


def test_location_normalization_with_fallback() -> None:
    de = normalize_location("Berlin, Germany")
    assert de["country_code"] == "DE"
    assert de["city"] == "Berlin"

    unknown = normalize_location("Anywhere")
    assert unknown["country_code"] == "XX"
    assert unknown["country_name"] == "Unknown / Global"


def test_job_normalizer_builds_canonical_record_with_derived_is_remote() -> None:
    raw = RawJobRecord(
        source_name="remotive",
        source_job_id="rem-101",
        raw_payload={
            "title": "  Senior Python Engineer  ",
            "company": "Acme Corp Inc.",
            "location": "Berlin, Germany",
            "employment_type": "full-time",
            "work_mode": "remote",
            "description": "Build FastAPI services with PostgreSQL and Docker.",
            "salary_min": 90000,
            "salary_max": 120000,
            "salary_currency": "eur",
            "salary_period": "annual",
            "skills": ["python3"],
            "url": "https://example.com/jobs/101",
            "posted_date": "2026-11-20T08:00:00Z",
        },
    )

    canonical = JobNormalizer().normalize(raw)
    assert canonical.title == "Senior Python Engineer"
    assert canonical.company_normalized_name == "acme"
    assert canonical.country_code == "DE"
    assert canonical.work_mode == WorkMode.REMOTE
    assert canonical.is_remote is True
    assert canonical.salary_currency == "EUR"
    assert "Python" in canonical.skills
    assert "FastAPI" in canonical.skills
    assert "PostgreSQL" in canonical.skills
    assert canonical.posted_date == date(2026, 11, 20)

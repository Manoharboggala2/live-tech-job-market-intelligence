"""Offline tests for Phase 17.5A structured and text-based salary parsing & normalization."""

from __future__ import annotations

from decimal import Decimal

from app.models.enums import SalaryPeriod
from app.models.raw import RawJobRecord
from app.transformers.normalizer import JobNormalizer
from app.transformers.salary import parse_salary_text
from app.validators.job_validator import JobValidator


def test_parse_salary_text_yearly_monthly_hourly_ranges() -> None:
    usd_year = parse_salary_text("$120k - $150k / year")
    assert usd_year.salary_min == Decimal("120000.00")
    assert usd_year.salary_max == Decimal("150000.00")
    assert usd_year.salary_currency == "USD"
    assert usd_year.salary_period == SalaryPeriod.ANNUAL

    eur_year = parse_salary_text("€50,000 - €70,000 per year")
    assert eur_year.salary_min == Decimal("50000.00")
    assert eur_year.salary_max == Decimal("70000.00")
    assert eur_year.salary_currency == "EUR"
    assert eur_year.salary_period == SalaryPeriod.ANNUAL

    gbp_shorthand = parse_salary_text("£40-60k annually")
    assert gbp_shorthand.salary_min == Decimal("40000.00")
    assert gbp_shorthand.salary_max == Decimal("60000.00")
    assert gbp_shorthand.salary_currency == "GBP"
    assert gbp_shorthand.salary_period == SalaryPeriod.ANNUAL

    hourly = parse_salary_text("$55 - $75 / hr")
    assert hourly.salary_min == Decimal("55.00")
    assert hourly.salary_max == Decimal("75.00")
    assert hourly.salary_currency == "USD"
    assert hourly.salary_period == SalaryPeriod.HOURLY

    monthly = parse_salary_text("EUR 4,000 - 5,500 monthly")
    assert monthly.salary_min == Decimal("4000.00")
    assert monthly.salary_max == Decimal("5500.00")
    assert monthly.salary_currency == "EUR"
    assert monthly.salary_period == SalaryPeriod.MONTHLY


def test_parse_salary_text_single_values_and_missing_currency() -> None:
    exact = parse_salary_text("$140,000 / year")
    assert exact.salary_min == Decimal("140000.00")
    assert exact.salary_max == Decimal("140000.00")
    assert exact.salary_currency == "USD"
    assert exact.salary_period == SalaryPeriod.ANNUAL

    upto = parse_salary_text("Up to €95k annually")
    assert upto.salary_min is None
    assert upto.salary_max == Decimal("95000.00")
    assert upto.salary_currency == "EUR"
    assert upto.salary_period == SalaryPeriod.ANNUAL

    no_curr = parse_salary_text("100k - 130k / year")
    assert no_curr.salary_min == Decimal("100000.00")
    assert no_curr.salary_max == Decimal("130000.00")
    assert no_curr.salary_currency is None  # Never fabricates USD
    assert no_curr.salary_period == SalaryPeriod.ANNUAL


def test_parse_salary_text_rejects_invalid_ambiguous_and_non_salary_numbers() -> None:
    for text in (
        None,
        "",
        "Competitive salary",
        "5+ years of experience",
        "2025 - 2026",
        "100% remote",
        "24/7 support",
        "Series B $50M funding",
        "$150k - $120k / year",  # inverted min > max
    ):
        res = parse_salary_text(text)
        assert res.salary_min is None
        assert res.salary_max is None


def test_job_normalizer_and_validator_with_text_and_structured_salaries() -> None:
    norm = JobNormalizer()
    val = JobValidator()

    # Remotive-style free-text salary
    rem_raw = RawJobRecord(
        source_name="remotive",
        source_job_id="rem-sal-1",
        raw_payload={
            "title": "Staff Engineer",
            "company_name": "RemoteCo",
            "salary": "$140k - $175k / year",
        },
    )
    rem_canon = norm.normalize(rem_raw)
    assert rem_canon.salary_min == Decimal("140000.00")
    assert rem_canon.salary_max == Decimal("175000.00")
    assert rem_canon.salary_currency == "USD"
    assert rem_canon.salary_period == SalaryPeriod.ANNUAL
    assert val.validate(rem_canon).is_valid is True

    # Structured salary takes precedence over text
    struct_raw = RawJobRecord(
        source_name="greenhouse",
        source_job_id="gh-sal-1",
        raw_payload={
            "title": "Data Engineer",
            "company_name": "DataCo",
            "salary_min": 90000,
            "salary_max": 110000,
            "salary_currency": "EUR",
            "salary_period": "annual",
            "salary": "$50 - $60 / hr",
        },
    )
    struct_canon = norm.normalize(struct_raw)
    assert struct_canon.salary_min == Decimal("90000.00")
    assert struct_canon.salary_max == Decimal("110000.00")
    assert struct_canon.salary_currency == "EUR"
    assert struct_canon.salary_period == SalaryPeriod.ANNUAL
    assert val.validate(struct_canon).is_valid is True

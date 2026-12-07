"""Tests for JobValidator and DeduplicationDetector."""

from datetime import date
from decimal import Decimal

from app.deduplication.detector import DeduplicationDetector
from app.models.canonical import CanonicalJobRecord
from app.validators.job_validator import JobValidator


def _sample_record(**overrides) -> CanonicalJobRecord:
    base = {
        "source_name": "remotive",
        "source_job_id": "job-1",
        "title": "Backend Engineer",
        "company_name": "Acme",
        "company_normalized_name": "acme",
        "country_code": "US",
        "city": "Austin",
        "salary_min": Decimal("100000.00"),
        "salary_max": Decimal("130000.00"),
        "salary_currency": "USD",
    }
    base.update(overrides)
    return CanonicalJobRecord(**base)


def test_validator_accepts_valid_record_including_zero_salary() -> None:
    validator = JobValidator()
    rec = _sample_record(salary_min=Decimal("0.00"), salary_max=Decimal("0.00"))
    result = validator.validate(rec)
    assert result.is_valid is True
    assert result.reasons == []


def test_validator_rejects_missing_required_and_bad_ranges() -> None:
    validator = JobValidator()
    rec = _sample_record(
        title=" ",
        company_name="",
        salary_min=Decimal("150000.00"),
        salary_max=Decimal("100000.00"),
        posted_date=date(2026, 11, 20),
        expiry_date=date(2026, 11, 10),
    )
    result = validator.validate(rec)
    assert result.is_valid is False
    assert any("title" in r for r in result.reasons)
    assert any("company_name" in r for r in result.reasons)
    assert any("salary_max" in r for r in result.reasons)
    assert any("expiry_date" in r for r in result.reasons)


def test_dedup_distinguishes_source_duplicate_from_cross_source_candidate() -> None:
    detector = DeduplicationDetector()

    r1 = _sample_record(source_name="remotive", source_job_id="1")
    r2 = _sample_record(source_name="remotive", source_job_id="1")
    r3 = _sample_record(source_name="arbeitnow", source_job_id="99")

    o1 = detector.evaluate(r1)
    assert o1.is_source_duplicate is False
    assert o1.is_cross_source_candidate is False
    assert r1.dedup_hash is not None

    o2 = detector.evaluate(r2)
    assert o2.is_source_duplicate is True

    o3 = detector.evaluate(r3)
    assert o3.is_source_duplicate is False
    assert o3.is_cross_source_candidate is True
    assert o3.dedup_hash == o1.dedup_hash

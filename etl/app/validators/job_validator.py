"""Validation rules separating valid CanonicalJobRecord items from rejected ones."""

from __future__ import annotations

from dataclasses import dataclass

from app.models.canonical import CanonicalJobRecord


@dataclass(frozen=True)
class ValidationResult:
    is_valid: bool
    reasons: list[str]


class JobValidator:
    """Validates normalized job records against schema and business rules."""

    def validate(self, record: CanonicalJobRecord) -> ValidationResult:
        reasons: list[str] = []

        if not record.source_name.strip():
            reasons.append("Missing required field: source_name")
        if not record.source_job_id.strip():
            reasons.append("Missing required field: source_job_id")
        if not record.title.strip():
            reasons.append("Missing required field: title")
        if not record.company_name.strip():
            reasons.append("Missing required field: company_name")
        if not record.technology_role.strip():
            reasons.append("Missing required field: technology_role")

        if record.salary_min is not None and record.salary_min < 0:
            reasons.append("salary_min must be non-negative")
        if record.salary_max is not None and record.salary_max < 0:
            reasons.append("salary_max must be non-negative")
        if (
            record.salary_min is not None
            and record.salary_max is not None
            and record.salary_max < record.salary_min
        ):
            reasons.append("salary_max cannot be less than salary_min")

        if record.salary_currency is not None and (
            len(record.salary_currency) != 3 or not record.salary_currency.isalpha()
        ):
            reasons.append("salary_currency must be a 3-letter ISO code")

        if (
            record.posted_date is not None
            and record.expiry_date is not None
            and record.expiry_date < record.posted_date
        ):
            reasons.append("expiry_date cannot precede posted_date")

        return ValidationResult(is_valid=len(reasons) == 0, reasons=reasons)

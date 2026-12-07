"""Main job normalizer converting RawJobRecord into CanonicalJobRecord."""

from __future__ import annotations

from typing import Any

from app.models.canonical import CanonicalJobRecord
from app.models.raw import RawJobRecord
from app.transformers.dates import normalize_date
from app.transformers.employment import normalize_employment_type, normalize_work_mode
from app.transformers.location import normalize_location
from app.transformers.salary import (
    normalize_currency,
    normalize_salary_period,
    parse_decimal_amount,
    parse_salary_text,
)
from app.transformers.skills import normalize_skills
from app.transformers.text import clean_text, normalize_company_name, normalize_url


def _extract_location_string(p: dict[str, Any], categories: dict[str, Any]) -> str | None:
    loc_val = p.get("location")
    if isinstance(loc_val, dict):
        loc_val = loc_val.get("name")
    return loc_val or categories.get("location") or p.get("candidate_required_location")


def extract_raw_role(p: dict[str, Any], categories: dict[str, Any]) -> str | None:
    """Return genuine role/department string from source payload, or None when absent."""
    role = p.get("technology_role") or p.get("role") or p.get("category")
    if not role and isinstance(p.get("departments"), list) and p["departments"]:
        first_dept = p["departments"][0]
        if isinstance(first_dept, dict):
            role = first_dept.get("name")
    if not role:
        role = categories.get("team") or categories.get("department")
    return clean_text(role)


def _extract_role(p: dict[str, Any], categories: dict[str, Any]) -> str:
    """Return genuine source role if present, else non-synthetic 'Unknown' placeholder."""
    return extract_raw_role(p, categories) or "Unknown"


def _extract_description(p: dict[str, Any]) -> str | None:
    """Extract normalized description text, including Lever's structured `lists` sections."""
    base = clean_text(p.get("descriptionPlain") or p.get("description") or p.get("content"))
    parts: list[str] = [base] if base else []
    lists_val = p.get("lists")
    if isinstance(lists_val, list):
        for item in lists_val:
            if not isinstance(item, dict):
                continue
            header = clean_text(str(item.get("text") or ""))
            content = clean_text(str(item.get("content") or ""))
            section = "\n".join(part for part in (header, content) if part)
            if section and section != base:
                parts.append(section)
    joined = "\n\n".join(parts).strip()
    return joined or None


class JobNormalizer:
    """Converts heterogeneous RawJobRecord payloads into CanonicalJobRecord."""

    def normalize(self, raw: RawJobRecord) -> CanonicalJobRecord:
        p = raw.raw_payload
        categories = p.get("categories") if isinstance(p.get("categories"), dict) else {}

        title = clean_text(p.get("title") or p.get("text")) or ""
        company_name = (
            clean_text(
                p.get("company")
                or p.get("company_name")
                or p.get("_board_token")
                or p.get("_company_slug")
            )
            or ""
        )

        raw_location = _extract_location_string(p, categories)
        loc = normalize_location(
            raw_location=raw_location,
            country_hint=p.get("country"),
            city_hint=p.get("city"),
        )
        description = _extract_description(p)

        raw_skills = p.get("skills") if isinstance(p.get("skills"), list) else p.get("tags")
        explicit_skills = raw_skills if isinstance(raw_skills, list) else []

        raw_emp = p.get("employment_type") or p.get("job_type") or categories.get("commitment")
        if not raw_emp and isinstance(p.get("job_types"), list) and p["job_types"]:
            raw_emp = p["job_types"][0]

        remote_flag: bool | None = None
        if isinstance(p.get("is_remote"), bool):
            remote_flag = p["is_remote"]
        elif isinstance(p.get("remote"), bool):
            remote_flag = p["remote"]
        elif raw.source_name == "remotive":
            remote_flag = True

        salary_range = p.get("salaryRange") if isinstance(p.get("salaryRange"), dict) else {}
        sal_min = p.get("salary_min") if p.get("salary_min") is not None else salary_range.get("min")
        sal_max = p.get("salary_max") if p.get("salary_max") is not None else salary_range.get("max")
        sal_curr = p.get("salary_currency") or salary_range.get("currency")
        sal_period = p.get("salary_period") or salary_range.get("interval")

        parsed_min = parse_decimal_amount(sal_min)
        parsed_max = parse_decimal_amount(sal_max)
        parsed_curr = normalize_currency(sal_curr)
        parsed_period = normalize_salary_period(sal_period)

        if parsed_min is None and parsed_max is None and isinstance(p.get("salary"), str):
            text_salary = parse_salary_text(p.get("salary"))
            parsed_min = text_salary.salary_min
            parsed_max = text_salary.salary_max
            if parsed_curr is None:
                parsed_curr = text_salary.salary_currency
            if parsed_period.value == "unknown":
                parsed_period = text_salary.salary_period

        posted_raw = (
            p.get("posted_date")
            or p.get("publication_date")
            or p.get("created_at")
            or p.get("createdAt")
            or p.get("updated_at")
        )

        raw_role = extract_raw_role(p, categories)

        return CanonicalJobRecord(
            source_name=raw.source_name.strip(),
            source_job_id=raw.source_job_id.strip(),
            title=title,
            company_name=company_name,
            company_normalized_name=normalize_company_name(company_name),
            raw_location=loc["raw_location"],
            country_code=loc["country_code"] or "XX",
            country_name=loc["country_name"] or "Unknown / Global",
            city=loc["city"],
            region=loc["region"],
            technology_role=raw_role or "Unknown",
            source_role=raw_role,
            employment_type=normalize_employment_type(raw_emp),
            work_mode=normalize_work_mode(
                p.get("work_mode") or p.get("workplaceType"),
                remote_flag=remote_flag,
                location_hint=loc["raw_location"],
            ),
            description=description,
            salary_min=parsed_min,
            salary_max=parsed_max,
            salary_currency=parsed_curr,
            salary_period=parsed_period,
            skills=normalize_skills([str(s) for s in explicit_skills], description),
            job_url=normalize_url(
                p.get("url") or p.get("job_url") or p.get("absolute_url") or p.get("hostedUrl")
            ),
            posted_date=normalize_date(posted_raw),
            expiry_date=normalize_date(p.get("expiry_date")),
            raw_payload=p,
            extracted_at=raw.fetched_at,
        )

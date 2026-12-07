"""Main job normalizer converting RawJobRecord into CanonicalJobRecord."""

from __future__ import annotations

import html
from typing import Any

from app.models.canonical import CanonicalJobRecord
from app.models.raw import RawJobRecord
from app.transformers.dates import normalize_date
from app.transformers.employment import normalize_employment_type, normalize_work_mode
from app.transformers.location import normalize_location
from app.transformers.salary import (
    normalize_currency,
    normalize_salary_period,
    parse_ashby_compensation,
    parse_decimal_amount,
    parse_salary_text,
)
from app.transformers.skills import normalize_skills
from app.transformers.text import clean_text, normalize_company_name, normalize_url


def _extract_location_string(p: dict[str, Any], categories: dict[str, Any]) -> str | None:
    loc_val = p.get("location")
    if isinstance(loc_val, dict):
        loc_val = loc_val.get("name")
    if not loc_val and isinstance(p.get("secondaryLocations"), list) and p["secondaryLocations"]:
        first_sec = p["secondaryLocations"][0]
        if isinstance(first_sec, dict):
            loc_val = first_sec.get("location")
    return loc_val or categories.get("location") or p.get("candidate_required_location")


def _extract_country_hint(p: dict[str, Any]) -> str | None:
    country = p.get("country")
    if country:
        return str(country)
    addr = p.get("address")
    if isinstance(addr, dict):
        postal = addr.get("postalAddress")
        if isinstance(postal, dict) and postal.get("addressCountry"):
            return str(postal["addressCountry"])
    return None


def _extract_city_hint(p: dict[str, Any]) -> str | None:
    city = p.get("city")
    if city:
        return str(city)
    addr = p.get("address")
    if isinstance(addr, dict):
        postal = addr.get("postalAddress")
        if isinstance(postal, dict) and postal.get("addressLocality"):
            return str(postal["addressLocality"])
    return None


def extract_raw_role(p: dict[str, Any], categories: dict[str, Any]) -> str | None:
    """Return genuine role/department string from source payload, or None when absent."""
    role = p.get("technology_role") or p.get("role") or p.get("category")
    if not role and isinstance(p.get("departments"), list) and p["departments"]:
        first_dept = p["departments"][0]
        if isinstance(first_dept, dict):
            role = first_dept.get("name")
    if not role:
        role = categories.get("team") or categories.get("department") or p.get("department") or p.get("team")
    return clean_text(role)


def _extract_role(p: dict[str, Any], categories: dict[str, Any]) -> str:
    """Return genuine source role if present, else non-synthetic 'Unknown' placeholder."""
    return extract_raw_role(p, categories) or "Unknown"


def _clean_unescaped_text(value: Any) -> str | None:
    if value is None:
        return None
    unescaped = html.unescape(str(value))
    return clean_text(unescaped)


def _extract_description(p: dict[str, Any]) -> str | None:
    """Extract normalized description text, decoding HTML entities and Lever `lists` sections."""
    base = _clean_unescaped_text(
        p.get("descriptionPlain")
        or p.get("description")
        or p.get("descriptionHtml")
        or p.get("content")
    )
    parts: list[str] = [base] if base else []
    lists_val = p.get("lists")
    if isinstance(lists_val, list):
        for item in lists_val:
            if not isinstance(item, dict):
                continue
            header = _clean_unescaped_text(item.get("text"))
            content = _clean_unescaped_text(item.get("content"))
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
                or p.get("_board_name")
                or p.get("_company_slug")
            )
            or ""
        )

        raw_location = _extract_location_string(p, categories)
        loc = normalize_location(
            raw_location=raw_location,
            country_hint=_extract_country_hint(p),
            city_hint=_extract_city_hint(p),
        )
        description = _extract_description(p)

        raw_skills = p.get("skills") if isinstance(p.get("skills"), list) else p.get("tags")
        explicit_skills = raw_skills if isinstance(raw_skills, list) else []

        raw_emp = (
            p.get("employment_type")
            or p.get("employmentType")
            or p.get("job_type")
            or categories.get("commitment")
        )
        if not raw_emp and isinstance(p.get("job_types"), list) and p["job_types"]:
            raw_emp = p["job_types"][0]

        remote_flag: bool | None = None
        if isinstance(p.get("is_remote"), bool):
            remote_flag = p["is_remote"]
        elif isinstance(p.get("isRemote"), bool):
            remote_flag = p["isRemote"]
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

        if parsed_min is None and parsed_max is None and isinstance(p.get("compensation"), dict):
            should_display = p.get("shouldDisplayCompensationOnJobPostings")
            ashby_sal = parse_ashby_compensation(
                p.get("compensation"),
                should_display=True if should_display is None else bool(should_display),
            )
            parsed_min = ashby_sal.salary_min
            parsed_max = ashby_sal.salary_max
            if parsed_curr is None:
                parsed_curr = ashby_sal.salary_currency
            if parsed_period.value == "unknown":
                parsed_period = ashby_sal.salary_period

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
            or p.get("publishedAt")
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
                location_hint=loc["raw_location"] or title,
            ),
            description=description,
            salary_min=parsed_min,
            salary_max=parsed_max,
            salary_currency=parsed_curr,
            salary_period=parsed_period,
            skills=normalize_skills([str(s) for s in explicit_skills], description),
            job_url=normalize_url(
                p.get("url")
                or p.get("job_url")
                or p.get("jobUrl")
                or p.get("absolute_url")
                or p.get("hostedUrl")
            ),
            posted_date=normalize_date(posted_raw),
            expiry_date=normalize_date(p.get("expiry_date")),
            raw_payload=p,
            extracted_at=raw.fetched_at,
        )

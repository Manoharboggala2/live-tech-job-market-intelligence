"""Employment type and work mode normalization."""

from __future__ import annotations

from app.models.enums import EmploymentType, WorkMode
from app.transformers.text import clean_text

_EMPLOYMENT_MAP = {
    "full-time": EmploymentType.FULL_TIME,
    "full time": EmploymentType.FULL_TIME,
    "full_time": EmploymentType.FULL_TIME,
    "fulltime": EmploymentType.FULL_TIME,
    "permanent": EmploymentType.FULL_TIME,
    "contract": EmploymentType.CONTRACT,
    "contractor": EmploymentType.CONTRACT,
    "temporary": EmploymentType.CONTRACT,
    "part-time": EmploymentType.PART_TIME,
    "part time": EmploymentType.PART_TIME,
    "part_time": EmploymentType.PART_TIME,
    "parttime": EmploymentType.PART_TIME,
    "internship": EmploymentType.INTERNSHIP,
    "intern": EmploymentType.INTERNSHIP,
    "freelance": EmploymentType.FREELANCE,
}

_WORK_MODE_MAP = {
    "remote": WorkMode.REMOTE,
    "wfh": WorkMode.REMOTE,
    "work from home": WorkMode.REMOTE,
    "anywhere": WorkMode.REMOTE,
    "hybrid": WorkMode.HYBRID,
    "on-site": WorkMode.ON_SITE,
    "onsite": WorkMode.ON_SITE,
    "on_site": WorkMode.ON_SITE,
    "in-office": WorkMode.ON_SITE,
    "office": WorkMode.ON_SITE,
}


def normalize_employment_type(value: str | None) -> EmploymentType:
    cleaned = clean_text(value)
    if not cleaned:
        return EmploymentType.UNKNOWN
    return _EMPLOYMENT_MAP.get(cleaned.lower(), EmploymentType.UNKNOWN)


def normalize_work_mode(
    value: str | None,
    remote_flag: bool | None = None,
    location_hint: str | None = None,
) -> WorkMode:
    """Normalize work_mode authoritatively (remote_flag used only as fallback if work_mode absent)."""
    cleaned = clean_text(value)
    if cleaned:
        mapped = _WORK_MODE_MAP.get(cleaned.lower())
        if mapped is not None:
            return mapped

    if remote_flag is True:
        return WorkMode.REMOTE
    if remote_flag is False:
        return WorkMode.ON_SITE

    loc = clean_text(location_hint)
    if loc:
        lowered_loc = loc.lower()
        if "remote" in lowered_loc:
            return WorkMode.REMOTE
        if "hybrid" in lowered_loc:
            return WorkMode.HYBRID

    return WorkMode.UNKNOWN

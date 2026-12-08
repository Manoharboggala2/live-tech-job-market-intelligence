"""Deterministic, evidence-backed experience-level classifier for job postings.

Classification rules (Phase 30.1.5):
- ``fresher``: Description explicitly accepts candidates with 0 years of experience
  (e.g. "0 years", "0-1 years", "no experience required", "fresh graduates welcome").
  Title keywords alone ("Junior", "Associate", "Graduate", "Entry Level", "Trainee")
  NEVER qualify a job as fresher.
- ``internship``: Explicitly advertised as an internship (takes precedence over fresher).
- ``junior``: Explicitly requires 1-2 years of experience.
- ``mid``: Explicitly requires a bounded range within 3-5 years (e.g. "3-5 years").
- ``senior``: Explicitly requires >5 years (or 5+ years) of experience.
- ``not_specified``: Cannot be reliably determined, or open-ended (`3+`, `4+`),
  cross-boundary, or conflicting requirements exist (``classification_status='ambiguous'``).
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from typing import Literal

ExperienceLevel = Literal["fresher", "internship", "junior", "mid", "senior", "not_specified"]
ClassificationStatus = Literal["confirmed", "ambiguous", "not_specified"]

CLASSIFIER_VERSION = "v1.0.0"

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")

# Internship detection: title or explicit role-level internship phrasing in description.
# Avoids false positives on "excluding internships" or "prior internship experience".
_INTERN_TITLE_RE = re.compile(
    r"\b(?:intern|internship|internships|co-op|coop|werkstudent|working\s+student)\b",
    re.IGNORECASE,
)
_INTERN_DESC_RE = re.compile(
    r"\b(?:this\s+internship|internship\s+program|summer\s+intern(?:ship)?|winter\s+intern(?:ship)?|"
    r"as\s+an\s+intern\b|join\s+(?:us|our\s+team)\s+as\s+an?\s+intern\b|"
    r"software\s+engineering\s+intern\b|data\s+science\s+intern\b|"
    r"currently\s+enrolled\s+in\s+(?:a|an)\s+(?:bachelor|master|phd|degree)\s+program\s+(?:for|as)\s+an?\s+intern)\b",
    re.IGNORECASE,
)

# Explicit zero-experience / fresher patterns in description ONLY.
_FRESHER_PHRASE_RES: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:no\s+(?:prior\s+|previous\s+|work\s+|industry\s+)?experience\s+(?:is\s+)?(?:required|needed|necessary))\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:0\s+years?\s+(?:of\s+)?(?:prior\s+|previous\s+|work\s+|industry\s+|professional\s+)?experience)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:fresh\s+graduates?\s+(?:are\s+)?(?:welcome|encouraged\s+to\s+apply|accepted|invited|eligible)|"
        r"freshers?\s+(?:are\s+)?(?:welcome|can\s+apply|accepted|eligible))\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:open\s+to\s+(?:fresh\s+graduates?|recent\s+graduates?\s+with\s+no\s+experience)|"
        r"zero\s+(?:years?\s+of\s+)?experience\s+(?:required|accepted|needed))\b",
        re.IGNORECASE,
    ),
)

# Years-of-experience numeric patterns in description.
# Captures min_years and optional max_years + optional '+' indicator.
_YEARS_RANGE_RE = re.compile(
    r"(?<!\d)(\d{1,2})\s*(?:-|–|—|\bto\b)\s*(\d{1,2})\s*\+?\s*years?\s+"
    r"(?:of\s+)?(?:[a-z0-9+/#-]+\s+){0,4}experience\b",
    re.IGNORECASE,
)
_YEARS_SINGLE_RE = re.compile(
    r"(?:(?:at\s+least|minimum(?:\s+of)?|min\.?|requires?|with|have|having|over|more\s+than)\s+)?"
    r"(?<!\d)(\d{1,2})\s*(\+)?\s*years?\s+"
    r"(?:of\s+)?(?:[a-z0-9+/#-]+\s+){0,4}experience\b",
    re.IGNORECASE,
)
_MORE_THAN_YEARS_RE = re.compile(
    r"\b(?:more\s+than|over|greater\s+than|exceeding)\s+(\d{1,2})\s+years?\s+"
    r"(?:of\s+)?(?:[a-z0-9+/#-]+\s+){0,4}experience\b",
    re.IGNORECASE,
)

# Negative context to ignore non-requirement mentions like "20 years of company history" or "5 years ago".
_NON_REQ_CONTEXT_RE = re.compile(
    r"\b(?:company\s+history|in\s+business|founded|ago|warranty|prison|sentence)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ExperienceClassification:
    experience_level: ExperienceLevel
    classification_status: ClassificationStatus
    required_years_min: int | None
    required_years_max: int | None
    classification_reason: str
    evidence: str | None
    classifier_version: str = CLASSIFIER_VERSION


def _strip_html(text: str | None) -> str:
    if not text:
        return ""
    cleaned = _TAG_RE.sub(" ", text)
    cleaned = html.unescape(cleaned)
    return _WS_RE.sub(" ", cleaned).strip()


def _extract_snippet(text: str, start: int, end: int, pad: int = 45) -> str:
    lo = max(0, start - pad)
    hi = min(len(text), end + pad)
    snippet = text[lo:hi].strip()
    if lo > 0:
        snippet = "..." + snippet
    if hi < len(text):
        snippet = snippet + "..."
    return snippet[:280]


def _bucket_for_years(min_y: int, max_y: int | None, has_plus: bool, more_than: bool) -> ExperienceLevel | None:
    if min_y == 0:
        if max_y is None or max_y <= 2:
            return "fresher"
        # e.g. 0-5 years crosses fresher/junior/mid boundaries
        return None

    if more_than:
        return "senior" if min_y >= 5 else None

    if max_y is not None:
        if 1 <= min_y <= 2 and max_y <= 2:
            return "junior"
        if 3 <= min_y <= 5 and max_y <= 5:
            return "mid"
        if min_y >= 5 and max_y > 5:
            return "senior"
        if min_y > 5:
            return "senior"
        # Range crosses category boundaries (e.g., 2-4 years or 2-5 years or 3-7 years)
        return None

    # Single number with or without '+'
    if min_y in (1, 2):
        return "junior"
    if min_y in (3, 4):
        # Open-ended 3+ or 4+ may include senior-level experience -> ambiguous
        return None if has_plus else "mid"
    if min_y == 5:
        return "senior" if has_plus else "mid"
    if min_y > 5:
        return "senior"
    return None


def classify_experience(title: str | None, description: str | None) -> ExperienceClassification:
    """Classify a job posting's experience level strictly from verified evidence."""
    clean_title = _WS_RE.sub(" ", (title or "").strip())
    clean_desc = _strip_html(description)

    # 1. Internship takes precedence over all other categories (Rule 8).
    intern_title_m = _INTERN_TITLE_RE.search(clean_title)
    if intern_title_m:
        return ExperienceClassification(
            experience_level="internship",
            classification_status="confirmed",
            required_years_min=None,
            required_years_max=None,
            classification_reason="Role title explicitly advertises an internship or co-op position.",
            evidence=clean_title[:280],
        )

    intern_desc_m = _INTERN_DESC_RE.search(clean_desc) if clean_desc else None
    if intern_desc_m:
        return ExperienceClassification(
            experience_level="internship",
            classification_status="confirmed",
            required_years_min=None,
            required_years_max=None,
            classification_reason="Job description explicitly advertises an internship role.",
            evidence=_extract_snippet(clean_desc, intern_desc_m.start(), intern_desc_m.end()),
        )

    if not clean_desc:
        return ExperienceClassification(
            experience_level="not_specified",
            classification_status="not_specified",
            required_years_min=None,
            required_years_max=None,
            classification_reason="No job description is available to verify experience requirements.",
            evidence=None,
        )

    # 2. Collect all explicit zero-experience phrases and numeric years mentions.
    detected_buckets: set[ExperienceLevel] = set()
    cross_boundary_matches: list[tuple[int, int | None, str]] = []
    evidences: list[tuple[ExperienceLevel, int, int | None, str]] = []

    for pat in _FRESHER_PHRASE_RES:
        m = pat.search(clean_desc)
        if m:
            snippet = _extract_snippet(clean_desc, m.start(), m.end())
            detected_buckets.add("fresher")
            evidences.append(("fresher", 0, None, snippet))

    consumed_spans: list[tuple[int, int]] = []

    for m in _MORE_THAN_YEARS_RE.finditer(clean_desc):
        yrs = int(m.group(1))
        if yrs > 20 or _NON_REQ_CONTEXT_RE.search(clean_desc[max(0, m.start() - 30) : m.end() + 30]):
            continue
        consumed_spans.append((m.start(), m.end()))
        bucket = _bucket_for_years(yrs, None, True, True)
        snippet = _extract_snippet(clean_desc, m.start(), m.end())
        if bucket is None:
            cross_boundary_matches.append((yrs, None, snippet))
        else:
            detected_buckets.add(bucket)
            evidences.append((bucket, yrs, None, snippet))

    for m in _YEARS_RANGE_RE.finditer(clean_desc):
        if any(s <= m.start() < e for s, e in consumed_spans):
            continue
        y_min = int(m.group(1))
        y_max = int(m.group(2))
        if y_min > y_max or y_max > 25:
            continue
        if _NON_REQ_CONTEXT_RE.search(clean_desc[max(0, m.start() - 30) : m.end() + 30]):
            continue
        consumed_spans.append((m.start(), m.end()))
        bucket = _bucket_for_years(y_min, y_max, "+" in m.group(0), False)
        snippet = _extract_snippet(clean_desc, m.start(), m.end())
        if bucket is None:
            cross_boundary_matches.append((y_min, y_max, snippet))
        else:
            detected_buckets.add(bucket)
            evidences.append((bucket, y_min, y_max, snippet))

    for m in _YEARS_SINGLE_RE.finditer(clean_desc):
        if any(s <= m.start() < e for s, e in consumed_spans):
            continue
        yrs = int(m.group(1))
        has_plus = bool(m.group(2))
        if yrs > 25:
            continue
        if _NON_REQ_CONTEXT_RE.search(clean_desc[max(0, m.start() - 30) : m.end() + 30]):
            continue
        bucket = _bucket_for_years(yrs, None, has_plus, False)
        snippet = _extract_snippet(clean_desc, m.start(), m.end())
        if bucket is None:
            cross_boundary_matches.append((yrs, None, snippet))
        else:
            detected_buckets.add(bucket)
            evidences.append((bucket, yrs, None, snippet))

    # 3. Conflict / ambiguity handling (Rule 9 & cross-boundary conservative rule).
    if len(detected_buckets) > 1:
        # Conflicting experience requirements (e.g. "0 years" AND "3+ years", or "1-2 years" AND "5+ years")
        return ExperienceClassification(
            experience_level="not_specified",
            classification_status="ambiguous",
            required_years_min=None,
            required_years_max=None,
            classification_reason=(
                "Description contains multiple conflicting experience requirements across categories "
                f"({', '.join(sorted(detected_buckets))}); classified conservatively as not specified."
            ),
            evidence=evidences[0][3] if evidences else None,
        )

    if cross_boundary_matches:
        y_min, y_max, snippet = cross_boundary_matches[0]
        return ExperienceClassification(
            experience_level="not_specified",
            classification_status="ambiguous",
            required_years_min=y_min,
            required_years_max=y_max,
            classification_reason=(
                "Stated experience range is open-ended or spans multiple experience categories and "
                "cannot be assigned to a single level without ambiguity."
            ),
            evidence=snippet,
        )

    if len(detected_buckets) == 1:
        chosen_bucket = next(iter(detected_buckets))
        matching = [e for e in evidences if e[0] == chosen_bucket]
        _, y_min, y_max, snippet = matching[0]
        reasons = {
            "fresher": "Job description explicitly confirms zero-experience or fresh-graduate eligibility.",
            "junior": "Job description explicitly states 1–2 years of required experience.",
            "mid": "Job description explicitly states 3–5 years of required experience.",
            "senior": "Job description explicitly states more than 5 years (or 5+ years) of required experience.",
        }
        return ExperienceClassification(
            experience_level=chosen_bucket,
            classification_status="confirmed",
            required_years_min=y_min,
            required_years_max=y_max,
            classification_reason=reasons[chosen_bucket],
            evidence=snippet,
        )

    # 4. No explicit experience requirement found (Rules 6, 7, 10, 11).
    return ExperienceClassification(
        experience_level="not_specified",
        classification_status="not_specified",
        required_years_min=None,
        required_years_max=None,
        classification_reason=(
            "No explicit years of experience or zero-experience eligibility statement was found in the description."
        ),
        evidence=None,
    )

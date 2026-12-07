"""Salary, currency, and period normalization (distinguishes None vs 0)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re
from typing import Any

from app.models.enums import SalaryPeriod
from app.transformers.text import clean_text

_CURRENCY_ALIASES = {
    "USD": "USD",
    "US$": "USD",
    "$": "USD",
    "EUR": "EUR",
    "€": "EUR",
    "GBP": "GBP",
    "£": "GBP",
    "INR": "INR",
    "₹": "INR",
    "CAD": "CAD",
    "CA$": "CAD",
    "C$": "CAD",
    "AUD": "AUD",
    "AU$": "AUD",
    "A$": "AUD",
    "CHF": "CHF",
    "SEK": "SEK",
    "PLN": "PLN",
}

_PERIOD_MAP = {
    "hour": SalaryPeriod.HOURLY,
    "hourly": SalaryPeriod.HOURLY,
    "hr": SalaryPeriod.HOURLY,
    "per hour": SalaryPeriod.HOURLY,
    "1 hour": SalaryPeriod.HOURLY,
    "month": SalaryPeriod.MONTHLY,
    "monthly": SalaryPeriod.MONTHLY,
    "mo": SalaryPeriod.MONTHLY,
    "per month": SalaryPeriod.MONTHLY,
    "1 month": SalaryPeriod.MONTHLY,
    "year": SalaryPeriod.ANNUAL,
    "yearly": SalaryPeriod.ANNUAL,
    "annual": SalaryPeriod.ANNUAL,
    "annually": SalaryPeriod.ANNUAL,
    "yr": SalaryPeriod.ANNUAL,
    "per year": SalaryPeriod.ANNUAL,
    "1 year": SalaryPeriod.ANNUAL,
    "per annum": SalaryPeriod.ANNUAL,
    "annum": SalaryPeriod.ANNUAL,
    "p.a.": SalaryPeriod.ANNUAL,
    "pa": SalaryPeriod.ANNUAL,
}


def parse_decimal_amount(value: int | float | str | Decimal | None) -> Decimal | None:
    """Parse numeric salary amount while preserving valid 0 and returning None for missing."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value.quantize(Decimal("0.01"))
    if isinstance(value, (int, float)):
        return Decimal(str(value)).quantize(Decimal("0.01"))

    cleaned = re.sub(r"[,$\s€£₹]", "", str(value)).strip()
    if not cleaned:
        return None
    try:
        return Decimal(cleaned).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def normalize_currency(value: str | None) -> str | None:
    """Normalize currency to uppercase 3-letter ISO code or None if unknown."""
    cleaned = clean_text(value)
    if not cleaned:
        return None
    upper = cleaned.upper()
    if upper in _CURRENCY_ALIASES:
        return _CURRENCY_ALIASES[upper]
    if len(upper) == 3 and upper.isalpha():
        return upper
    return None


def normalize_salary_period(value: str | None) -> SalaryPeriod:
    """Normalize salary period string to SalaryPeriod enum."""
    cleaned = clean_text(value)
    if not cleaned:
        return SalaryPeriod.UNKNOWN
    return _PERIOD_MAP.get(cleaned.lower(), SalaryPeriod.UNKNOWN)


def parse_ashby_compensation(comp: Any, *, should_display: bool = True) -> ParsedSalary:
    """Extract structured salary range from Ashby `compensation` without fabricating missing values."""
    if should_display is False or not isinstance(comp, dict):
        return ParsedSalary()

    candidates: list[dict[str, Any]] = []
    if isinstance(comp.get("summaryComponents"), list):
        candidates.extend(c for c in comp["summaryComponents"] if isinstance(c, dict))
    if not candidates and isinstance(comp.get("compensationTiers"), list):
        for tier in comp["compensationTiers"]:
            if isinstance(tier, dict) and isinstance(tier.get("components"), list):
                candidates.extend(c for c in tier["components"] if isinstance(c, dict))
                if candidates:
                    break

    for comp_item in candidates:
        ctype = str(comp_item.get("compensationType") or "").strip().lower()
        if ctype != "salary":
            continue
        p_min = parse_decimal_amount(comp_item.get("minValue"))
        p_max = parse_decimal_amount(comp_item.get("maxValue"))
        if p_min is None and p_max is None:
            continue
        return ParsedSalary(
            salary_min=p_min,
            salary_max=p_max,
            salary_currency=normalize_currency(comp_item.get("currencyCode")),
            salary_period=normalize_salary_period(comp_item.get("interval")),
            raw_text=clean_text(comp.get("scrapeableCompensationSalarySummary") or comp.get("compensationTierSummary")),
        )

    summary_text = comp.get("scrapeableCompensationSalarySummary")
    if isinstance(summary_text, str) and summary_text.strip():
        parsed = parse_salary_text(summary_text)
        if parsed.salary_min is not None or parsed.salary_max is not None:
            return parsed

    return ParsedSalary()


@dataclass(frozen=True)
class ParsedSalary:
    """Result of parsing a free-text or structured salary string."""

    salary_min: Decimal | None = None
    salary_max: Decimal | None = None
    salary_currency: str | None = None
    salary_period: SalaryPeriod = SalaryPeriod.UNKNOWN
    raw_text: str | None = None


_CURR_TOKEN = r"(?:US\$|CA\$|AU\$|C\$|A\$|[$€£₹]|USD|EUR|GBP|INR|CAD|AUD|CHF|SEK|PLN)"
_NUM_TOKEN = r"\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?"
_MULT_TOKEN = r"[kK]"

_RANGE_RE = re.compile(
    rf"(?P<curr1>{_CURR_TOKEN})?\s*"
    rf"(?P<n1>{_NUM_TOKEN})\s*(?P<k1>{_MULT_TOKEN})?\s*"
    rf"(?:-|–|—|\bto\b)\s*"
    rf"(?P<curr2>{_CURR_TOKEN})?\s*"
    rf"(?P<n2>{_NUM_TOKEN})\s*(?P<k2>{_MULT_TOKEN})?"
    rf"(?:\s*(?P<curr3>{_CURR_TOKEN}))?",
    re.IGNORECASE,
)

_SINGLE_RE = re.compile(
    rf"(?P<prefix>\bup\s+to\b|\bfrom\b)?\s*"
    rf"(?P<curr1>{_CURR_TOKEN})?\s*"
    rf"(?P<n1>{_NUM_TOKEN})\s*(?P<k1>{_MULT_TOKEN})?\s*(?P<plus>\+)?"
    rf"(?:\s*(?P<curr2>{_CURR_TOKEN}))?",
    re.IGNORECASE,
)

_PERIOD_TEXT_RE = re.compile(
    r"(?:/|\bper\s+|\b)(year|yr|annually|annual|yearly|annum|p\.a\.|pa|month|mo|monthly|hour|hr|hourly)\b",
    re.IGNORECASE,
)

_FUNDING_OR_NON_SALARY_RE = re.compile(
    r"(?:\bseries\s+[a-z]\b|\bfunding\b|\bvaluation\b|\braised\b|\brevenue\b|\b\d+\s*[mb]\b|\b\d+\s*%|\b24/7\b|\byears?\s+of\s+experience\b)",
    re.IGNORECASE,
)


def _scale_amount(num_str: str, has_k: bool) -> Decimal | None:
    try:
        val = Decimal(num_str.replace(",", ""))
    except InvalidOperation:
        return None
    if has_k:
        val *= Decimal("1000")
    return val.quantize(Decimal("0.01"))


def _detect_period_in_text(text: str) -> SalaryPeriod:
    m = _PERIOD_TEXT_RE.search(text)
    if not m:
        return SalaryPeriod.UNKNOWN
    return normalize_salary_period(m.group(1))


def parse_salary_text(raw_text: str | None) -> ParsedSalary:
    """Conservatively parse free-text salary ranges/values without fabricating currency or period."""
    cleaned = clean_text(raw_text)
    if not cleaned:
        return ParsedSalary(raw_text=None)

    if _FUNDING_OR_NON_SALARY_RE.search(cleaned):
        return ParsedSalary(raw_text=cleaned)

    period = _detect_period_in_text(cleaned)

    # 1. Try explicit range match
    rm = _RANGE_RE.search(cleaned)
    if rm:
        curr_raw = rm.group("curr1") or rm.group("curr2") or rm.group("curr3")
        currency = normalize_currency(curr_raw)
        has_k1 = bool(rm.group("k1"))
        has_k2 = bool(rm.group("k2"))

        # Must have either a currency or (k-suffix + period) to avoid matching "3-5 years"
        if currency is None and not ((has_k1 or has_k2) and period != SalaryPeriod.UNKNOWN):
            return ParsedSalary(raw_text=cleaned)

        # Propagate 'k' in shorthand ranges like "£40-60k" or "$120-150k"
        n1_raw = Decimal(rm.group("n1").replace(",", ""))
        if not has_k1 and has_k2 and n1_raw < 1000:
            has_k1 = True

        smin = _scale_amount(rm.group("n1"), has_k1)
        smax = _scale_amount(rm.group("n2"), has_k2)
        if smin is None or smax is None or smin < 0 or smax < 0 or smin > smax:
            return ParsedSalary(raw_text=cleaned)

        # Avoid treating tiny bare numbers like "$1 - $2" as annual unless hourly
        if smax > Decimal("10000000"):
            return ParsedSalary(raw_text=cleaned)

        return ParsedSalary(
            salary_min=smin,
            salary_max=smax,
            salary_currency=currency,
            salary_period=period,
            raw_text=cleaned,
        )

    # 2. Try single salary value (requires BOTH currency and either period or >= 1000 / 'k')
    sm = _SINGLE_RE.search(cleaned)
    if sm:
        curr_raw = sm.group("curr1") or sm.group("curr2")
        currency = normalize_currency(curr_raw)
        has_k = bool(sm.group("k1"))
        val = _scale_amount(sm.group("n1"), has_k)
        if val is None or val < 0 or val > Decimal("10000000"):
            return ParsedSalary(raw_text=cleaned)
        if currency is None:
            return ParsedSalary(raw_text=cleaned)
        if period == SalaryPeriod.UNKNOWN and val < Decimal("1000"):
            return ParsedSalary(raw_text=cleaned)

        prefix = (sm.group("prefix") or "").lower()
        is_plus = bool(sm.group("plus"))
        if "up to" in prefix:
            smin, smax = None, val
        elif "from" in prefix or is_plus:
            smin, smax = val, None
        else:
            smin, smax = val, val

        return ParsedSalary(
            salary_min=smin,
            salary_max=smax,
            salary_currency=currency,
            salary_period=period,
            raw_text=cleaned,
        )

    return ParsedSalary(raw_text=cleaned)

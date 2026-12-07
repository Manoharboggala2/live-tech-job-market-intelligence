"""Date and timestamp normalization to UTC dates."""

from __future__ import annotations

from datetime import date, datetime, timezone


def normalize_date(value: str | date | datetime | int | float | None) -> date | None:
    """Parse ISO-8601 strings, dates, datetimes, or UNIX timestamps into a UTC date."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)):
        ts = value / 1000.0 if abs(value) > 1e11 else float(value)
        return datetime.fromtimestamp(ts, tz=timezone.utc).date()

    raw = str(value).strip()
    if not raw:
        return None

    iso_candidate = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    try:
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).date()
    except ValueError:
        pass

    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue

    return None

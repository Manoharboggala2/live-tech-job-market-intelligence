"""Canonical skill detection against `public.skills` and aliases (Phase 30.2.3)."""

from __future__ import annotations

import re
from typing import Any


def _compile_term_pattern(term: str) -> re.Pattern[str]:
    escaped = re.escape(term.strip())
    return re.compile(
        rf"(?<![A-Za-z0-9_+#.]){escaped}(?![A-Za-z0-9_+#]|\.[A-Za-z0-9])",
        re.IGNORECASE,
    )


def detect_canonical_skills(
    *,
    text: str,
    canonical_skills: list[dict[str, Any]],
) -> list[tuple[int, float]]:
    """Return deduplicated `(skill_id, confidence)` pairs matched in `text`."""
    if not text or not canonical_skills:
        return []

    detected: dict[int, float] = {}
    for row in canonical_skills:
        skill_id = int(row["skill_id"])
        name = str(row.get("name") or "").strip()
        if not name:
            continue

        if _compile_term_pattern(name).search(text):
            detected[skill_id] = 0.95
            continue

        raw_aliases = row.get("aliases") or []
        if isinstance(raw_aliases, list):
            for alias in raw_aliases:
                alias_str = str(alias or "").strip()
                if alias_str and _compile_term_pattern(alias_str).search(text):
                    detected[skill_id] = 0.85
                    break

    return sorted(detected.items(), key=lambda item: item[0])

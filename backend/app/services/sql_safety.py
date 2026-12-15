"""Static SQL safety validation for learner SQL practice missions."""

from __future__ import annotations

import re

MAX_SQL_LENGTH = 20_000

_FORBIDDEN_SQL_PATTERNS = [
    re.compile(r"\b(DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|COPY|VACUUM|ANALYZE)\b", re.IGNORECASE),
    re.compile(r"\b(INSERT|UPDATE|DELETE|MERGE|REPLACE|CALL|DO|EXECUTE)\b", re.IGNORECASE),
    re.compile(
        r"\b(pg_sleep|pg_read_file|pg_ls_dir|pg_stat_file|pg_shadow|pg_authid|"
        r"pg_roles|pg_user|information_schema\.user_privileges|load_file|"
        r"into\s+outfile|into\s+dumpfile|waitfor|sleep)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(pg_catalog|information_schema|performance_schema|mysql|sys)\s*\.",
        re.IGNORECASE,
    ),
]


class UnsafeSqlQueryError(ValueError):
    """Raised when a learner SQL query violates sandbox safety rules."""


def validate_learner_sql(sql: str, *, dialect: str) -> str:
    """Validate and normalize a read-only learner SQL query before sandbox dispatch."""
    if dialect not in {"postgresql", "mysql"}:
        raise UnsafeSqlQueryError(f"Unsupported SQL dialect: {dialect}")
    if not isinstance(sql, str) or not sql.strip():
        raise UnsafeSqlQueryError("SQL query cannot be empty.")
    if len(sql) > MAX_SQL_LENGTH:
        raise UnsafeSqlQueryError(f"SQL query exceeds maximum length of {MAX_SQL_LENGTH} characters.")

    cleaned = sql.strip()
    # Strip trailing single semicolon while blocking multi-statement chaining
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].rstrip()

    # Strip single-quoted string literals before checking for semicolons or keywords
    without_strings = re.sub(r"'(?:''|[^'])*'", "''", cleaned)
    without_comments = re.sub(r"--[^\n]*", " ", without_strings)
    without_comments = re.sub(r"/\*[\s\S]*?\*/", " ", without_comments)

    if ";" in without_comments:
        raise UnsafeSqlQueryError("Multiple SQL statements are not allowed in a single submission.")

    for pattern in _FORBIDDEN_SQL_PATTERNS:
        match = pattern.search(without_comments)
        if match:
            raise UnsafeSqlQueryError(
                f"Disallowed SQL operation or system identifier detected: '{match.group(0)}'."
            )

    upper_head = without_comments.lstrip().upper()
    if not (upper_head.startswith("SELECT") or upper_head.startswith("WITH")):
        raise UnsafeSqlQueryError("Only read-only SELECT or WITH (CTE) queries are permitted.")

    return cleaned

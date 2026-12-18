"""Worker-side static SQL safety validation before disposable SQL execution."""

from __future__ import annotations

import re

_FORBIDDEN_SQL = [
    re.compile(r"\b(DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|COPY|VACUUM|ANALYZE)\b", re.IGNORECASE),
    re.compile(r"\b(INSERT|UPDATE|DELETE|MERGE|REPLACE|CALL|DO|EXECUTE)\b", re.IGNORECASE),
    re.compile(
        r"\b(pg_sleep|pg_read_file|pg_ls_dir|pg_stat_file|pg_shadow|pg_authid|"
        r"pg_roles|pg_user|load_file|into\s+outfile|into\s+dumpfile|waitfor|sleep)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(pg_catalog|information_schema|performance_schema|mysql|sys)\s*\.",
        re.IGNORECASE,
    ),
]


class UnsafeSqlError(ValueError):
    """Raised when learner SQL violates worker safety rules."""


def validate_sql_query(query: str, *, max_bytes: int = 20_000) -> str:
    if not isinstance(query, str) or not query.strip():
        raise UnsafeSqlError("SQL query cannot be empty.")
    if len(query.encode("utf-8")) > max_bytes:
        raise UnsafeSqlError(f"SQL query exceeds {max_bytes} bytes.")

    cleaned = query.strip()
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].rstrip()

    without_strings = re.sub(r"'(?:''|[^'])*'", "''", cleaned)
    without_comments = re.sub(r"--[^\n]*", " ", without_strings)
    without_comments = re.sub(r"/\*[\s\S]*?\*/", " ", without_comments)

    if ";" in without_comments:
        raise UnsafeSqlError("Multiple SQL statements are not permitted.")

    if re.search(r"(\\[!.go]|^\s*system\b)", without_comments, re.IGNORECASE | re.MULTILINE):
        raise UnsafeSqlError("Client meta-commands are not permitted.")

    for pattern in _FORBIDDEN_SQL:
        match = pattern.search(without_comments)
        if match:
            raise UnsafeSqlError(f"Disallowed SQL keyword or schema: '{match.group(0)}'.")

    head = without_comments.lstrip().upper()
    if not (head.startswith("SELECT") or head.startswith("WITH")):
        raise UnsafeSqlError("Only read-only SELECT or WITH queries are permitted.")

    return cleaned

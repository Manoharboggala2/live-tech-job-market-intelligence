"""Offline validation tests for Migration 010 (Weekly Learning Missions)."""

from pathlib import Path
import re


MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "sql"
    / "postgresql"
    / "09_migrations"
    / "010_create_weekly_learning_missions.sql"
)


def _read_migration() -> str:
    assert MIGRATION_PATH.exists(), f"Missing migration file: {MIGRATION_PATH}"
    sql = MIGRATION_PATH.read_text(encoding="utf-8")
    assert sql.strip(), "Migration 010 SQL file is empty"
    return sql


def test_migration_010_contains_all_nine_tables() -> None:
    sql = _read_migration()
    expected_tables = [
        "public.learning_categories",
        "public.learning_technologies",
        "public.user_learning_preferences",
        "public.user_learning_technologies",
        "public.mission_templates",
        "public.weekly_learning_plans",
        "public.mission_assignments",
        "public.mission_submissions",
        "public.user_skill_evidence",
    ]
    for table in expected_tables:
        assert re.search(
            rf"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+{re.escape(table)}\b",
            sql,
            flags=re.IGNORECASE,
        ), f"Missing table definition: {table}"


def test_migration_010_enforces_ownership_constraints_and_iso_week() -> None:
    sql = _read_migration()
    required_constraints = [
        "uq_weekly_learning_plans_plan_user",
        "fk_mission_assignments_plan_user",
        "uq_mission_assignments_plan_template",
        "uq_mission_assignments_assign_user",
        "fk_mission_submissions_assign_user",
        "uq_mission_submissions_assign_attempt",
        "uq_mission_submissions_sub_user",
        "fk_user_skill_evidence_assign_user",
        "fk_user_skill_evidence_sub_user",
        "fk_user_skill_evidence_sub_assign_user",
        "uq_user_skill_evidence_sub_skill",
        "uq_mission_submissions_user_idempotency",
        "ck_mission_submissions_exec_status",
        "idx_mission_submissions_exec_job",
    ]
    for constraint in required_constraints:
        assert constraint in sql, f"Missing constraint: {constraint}"

    assert "EXTRACT(ISODOW FROM week_start) = 1" in sql
    assert "week_end = week_start + 6" in sql
    assert "ON CONFLICT" in sql.upper()


def test_migration_010_seeds_14_categories_and_13_technologies() -> None:
    sql = _read_migration()

    expected_categories = [
        "programming-dsa",
        "frontend",
        "backend",
        "databases",
        "cloud",
        "devops",
        "ai-ml",
        "deep-learning",
        "generative-ai",
        "rag",
        "ai-agents",
        "system-design",
        "software-engineering",
        "data-engineering",
    ]
    for slug in expected_categories:
        assert f"'{slug}'" in sql, f"Missing seeded category slug: {slug}"

    expected_technologies = [
        "java",
        "python",
        "javascript",
        "fastapi",
        "spring-boot",
        "nodejs",
        "postgresql",
        "mysql",
        "llms",
        "prompt-engineering",
        "embeddings",
        "vector-databases",
        "rag-pipelines",
    ]
    for slug in expected_technologies:
        assert f"'{slug}'" in sql, f"Missing seeded technology slug: {slug}"

    assert "LEFT JOIN public.skills" in sql
    assert "LOWER(name)" in sql or "LOWER(s.name)" in sql


def test_migration_010_seeds_24_curated_mission_templates() -> None:
    sql = _read_migration()

    for difficulty in ("'beginner'", "'intermediate'", "'advanced'"):
        count = sql.count(difficulty)
        assert count >= 8, f"Expected at least 8 {difficulty} templates, found {count}"

    for mode in (
        "'deterministic_quiz'",
        "'structured_rubric'",
        "'self_report_evidence'",
        "'deferred_sandbox'",
    ):
        assert mode in sql, f"Missing evaluation mode: {mode}"

    # Verify mission template slugs in the mission_seed CTE
    template_section = sql.split("WITH mission_seed(", maxsplit=1)[1].split(
        "INSERT INTO public.mission_templates", maxsplit=1
    )[0]
    slug_matches = re.findall(r"^\s*\(\s*'([a-z0-9-]+)'\s*,", template_section, flags=re.MULTILINE)
    assert len(set(slug_matches)) == 24, (
        f"Expected 24 mission template slugs, found {len(set(slug_matches))}"
    )


def test_migration_010_sql_syntax_sanity_and_safety() -> None:
    sql = _read_migration()

    # Strip SQL single-line comments before checking quotes/parens and destructive ops
    no_comments = re.sub(r"--[^\n]*", "", sql)
    assert not re.search(r"\b(DROP\s+TABLE|TRUNCATE)\b", no_comments, flags=re.IGNORECASE)

    # Check balanced single quotes (counting '' as escaped quotes)
    stripped_escaped_quotes = no_comments.replace("''", "")
    assert stripped_escaped_quotes.count("'") % 2 == 0, "Unbalanced single quotes in SQL"

    # Check balanced parentheses outside single-quoted string literals
    outside_strings = re.sub(r"'[^']*'", "''", stripped_escaped_quotes)
    depth = 0
    for ch in outside_strings:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            assert depth >= 0, "Unexpected closing parenthesis in SQL"
    assert depth == 0, f"Unclosed parentheses in SQL: depth={depth}"

"""Automated evaluation and sanitized feedback builder for code and SQL executions."""

from __future__ import annotations

from typing import Any

from app.services.execution_provider import ExecutionResult
from app.services.mission_evaluators import EvaluationOutcome, has_valid_code_test_cases


def evaluate_code_execution(
    *,
    result: ExecutionResult,
    config: dict[str, Any],
    is_weekly_project: bool = False,
) -> EvaluationOutcome:
    """Convert raw code execution result into sanitized EvaluationOutcome without leaking hidden tests."""
    if result.status in {"queued", "running"}:
        return EvaluationOutcome(
            evaluation_status="pending",
            assignment_status="submitted",
            score=None,
            feedback={
                "mode": "deferred_sandbox",
                "execution_status": result.status,
                "summary": f"Execution is currently {result.status}.",
            },
            evidence_level=None,
            is_evaluated_now=False,
        )

    if result.status == "infrastructure_error":
        return EvaluationOutcome(
            evaluation_status="error",
            assignment_status="in_progress",
            score=None,
            feedback={
                "mode": "deferred_sandbox",
                "execution_status": "infrastructure_error",
                "summary": "Sandbox infrastructure error occurred. Please retry without penalty.",
            },
            evidence_level=None,
            is_evaluated_now=True,
        )

    if result.status == "timed_out":
        return EvaluationOutcome(
            evaluation_status="failed",
            assignment_status="in_progress",
            score=0.0,
            feedback={
                "mode": "deferred_sandbox",
                "execution_status": "timed_out",
                "summary": "Execution timed out. Check loop bounds and algorithmic complexity.",
            },
            evidence_level=None,
            is_evaluated_now=True,
        )

    if result.status == "rejected":
        return EvaluationOutcome(
            evaluation_status="failed",
            assignment_status="in_progress",
            score=0.0,
            feedback={
                "mode": "deferred_sandbox",
                "execution_status": "rejected",
                "summary": result.error_detail or "Submission rejected by sandbox policy.",
            },
            evidence_level=None,
            is_evaluated_now=True,
        )

    if result.compile_error:
        return EvaluationOutcome(
            evaluation_status="failed",
            assignment_status="in_progress",
            score=0.0,
            feedback={
                "mode": "deferred_sandbox",
                "execution_status": "failed",
                "error_category": "compilation_error",
                "error_message": result.compile_error[:1000],
                "summary": "Compilation failed. Fix the syntax or type error and retry.",
            },
            evidence_level=None,
            is_evaluated_now=True,
        )

    if result.runtime_error:
        return EvaluationOutcome(
            evaluation_status="failed",
            assignment_status="in_progress",
            score=0.0,
            feedback={
                "mode": "deferred_sandbox",
                "execution_status": "failed",
                "error_category": "runtime_error",
                "error_message": result.runtime_error[:1000],
                "summary": "Runtime error encountered during execution.",
            },
            evidence_level=None,
            is_evaluated_now=True,
        )

    if not has_valid_code_test_cases(config):
        return EvaluationOutcome(
            evaluation_status="failed",
            assignment_status="in_progress",
            score=0.0,
            feedback={
                "mode": "deferred_sandbox",
                "execution_status": "failed",
                "passed_cases": 0,
                "total_cases": 0,
                "case_results": [],
                "summary": "No valid test cases are configured; this submission cannot pass.",
            },
            evidence_level=None,
            is_evaluated_now=True,
        )

    expected_total = len(config["hidden_tests"])
    outcomes = result.case_outcomes
    unique_outcomes = {
        case.case_index: case
        for case in outcomes
        if 1 <= case.case_index <= expected_total
    }
    complete_outcomes = set(unique_outcomes) == set(range(1, expected_total + 1))
    passed_count = sum(1 for case in unique_outcomes.values() if case.passed)
    pass_score = float(config.get("pass_score", 100))
    score = round((passed_count / expected_total) * 100.0, 2)
    passed = (
        result.status == "passed"
        and complete_outcomes
        and score >= pass_score
    )

    # Strictly omit hidden inputs or expected outputs
    sanitized_cases = [
        {
            "case_index": c.case_index,
            "passed": c.passed,
            "category": c.category,
        }
        for c in outcomes
    ]

    return EvaluationOutcome(
        evaluation_status="passed" if passed else "failed",
        assignment_status="verified" if passed else "in_progress",
        score=score,
        feedback={
            "mode": "deferred_sandbox",
            "execution_status": "passed" if passed else "failed",
            "passed_cases": passed_count,
            "total_cases": expected_total,
            "stdout_truncated": result.stdout_truncated,
            "case_results": sanitized_cases,
            "summary": (
                f"Passed all {expected_total} test cases."
                if passed
                else f"Passed {passed_count} of {expected_total} test cases (requires {pass_score:.0f}%)."
            ),
        },
        evidence_level=("project_verified" if is_weekly_project else "automated_verified") if passed else None,
        is_evaluated_now=True,
    )


def evaluate_sql_execution(
    *,
    result: ExecutionResult,
    config: dict[str, Any],
    is_weekly_project: bool = False,
) -> EvaluationOutcome:
    """Compare SQL query results against private expected schema/rows without leaking expected data."""
    if result.status in {"queued", "running"}:
        return EvaluationOutcome(
            evaluation_status="pending",
            assignment_status="submitted",
            score=None,
            feedback={
                "mode": "deferred_sandbox",
                "execution_status": result.status,
                "summary": f"SQL query execution is currently {result.status}.",
            },
            evidence_level=None,
            is_evaluated_now=False,
        )

    if result.status == "infrastructure_error":
        return EvaluationOutcome(
            evaluation_status="error",
            assignment_status="in_progress",
            score=None,
            feedback={
                "mode": "deferred_sandbox",
                "execution_status": "infrastructure_error",
                "summary": "Isolated SQL sandbox unavailable. Please retry without penalty.",
            },
            evidence_level=None,
            is_evaluated_now=True,
        )

    if result.status == "timed_out":
        return EvaluationOutcome(
            evaluation_status="failed",
            assignment_status="in_progress",
            score=0.0,
            feedback={
                "mode": "deferred_sandbox",
                "execution_status": "timed_out",
                "summary": "SQL query exceeded execution timeout. Check joins and filters.",
            },
            evidence_level=None,
            is_evaluated_now=True,
        )

    if result.runtime_error:
        return EvaluationOutcome(
            evaluation_status="failed",
            assignment_status="in_progress",
            score=0.0,
            feedback={
                "mode": "deferred_sandbox",
                "execution_status": "failed",
                "error_category": "sql_error",
                "error_message": result.runtime_error[:1000],
                "summary": "SQL execution error. Review syntax and column names.",
            },
            evidence_level=None,
            is_evaluated_now=True,
        )

    expected_cols = [str(c).lower() for c in config.get("expected_columns", [])]
    actual_cols = [str(c).lower() for c in result.sql_columns]
    if expected_cols and actual_cols != expected_cols:
        return EvaluationOutcome(
            evaluation_status="failed",
            assignment_status="in_progress",
            score=0.0,
            feedback={
                "mode": "deferred_sandbox",
                "execution_status": "failed",
                "error_category": "column_mismatch",
                "summary": f"Output columns differed (expected {len(expected_cols)} columns, got {len(actual_cols)}).",
            },
            evidence_level=None,
            is_evaluated_now=True,
        )

    expected_rows: list[dict[str, Any]] = list(config.get("expected_rows", []))
    actual_rows = list(result.sql_rows)
    ordered = bool(config.get("ordered", False))

    if expected_rows:
        if len(actual_rows) != len(expected_rows):
            return EvaluationOutcome(
                evaluation_status="failed",
                assignment_status="in_progress",
                score=0.0,
                feedback={
                    "mode": "deferred_sandbox",
                    "execution_status": "failed",
                    "error_category": "row_count_mismatch",
                    "summary": f"Row count differed (expected {len(expected_rows)} rows, got {len(actual_rows)}).",
                },
                evidence_level=None,
                is_evaluated_now=True,
            )

        norm_actual = [tuple(sorted((str(k).lower(), v) for k, v in r.items())) for r in actual_rows]
        norm_expected = [tuple(sorted((str(k).lower(), v) for k, v in r.items())) for r in expected_rows]
        if ordered:
            matches = norm_actual == norm_expected
            mismatch_msg = "Row values or ordering differed from expected output."
        else:
            matches = sorted(norm_actual, key=str) == sorted(norm_expected, key=str)
            mismatch_msg = "Row values differed from expected output."

        if not matches:
            return EvaluationOutcome(
                evaluation_status="failed",
                assignment_status="in_progress",
                score=0.0,
                feedback={
                    "mode": "deferred_sandbox",
                    "execution_status": "failed",
                    "error_category": "value_mismatch",
                    "summary": mismatch_msg,
                },
                evidence_level=None,
                is_evaluated_now=True,
            )

    passed = result.status == "passed"
    return EvaluationOutcome(
        evaluation_status="passed" if passed else "failed",
        assignment_status="verified" if passed else "in_progress",
        score=100.0 if passed else 0.0,
        feedback={
            "mode": "deferred_sandbox",
            "execution_status": "passed" if passed else "failed",
            "row_count": len(actual_rows),
            "summary": (
                "SQL query matched expected schema and results."
                if passed
                else "SQL query did not pass validation."
            ),
        },
        evidence_level=("project_verified" if is_weekly_project else "automated_verified") if passed else None,
        is_evaluated_now=True,
    )

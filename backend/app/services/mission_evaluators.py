"""Strategy-pattern mission evaluators with strict config and payload validation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlparse

from app.models.weekly_missions import (
    AssignmentStatus,
    EvaluationStatus,
    EvidenceLevel,
    PublicQuizChoice,
    PublicQuizQuestion,
)


class InvalidEvaluationConfigError(ValueError):
    """Raised when a mission template's evaluation_config is malformed."""


class InvalidSubmissionPayloadError(ValueError):
    """Raised when a user submission payload fails validation."""


def has_valid_code_test_cases(config: dict[str, Any]) -> bool:
    test_cases = config.get("hidden_tests")
    return bool(
        isinstance(test_cases, list)
        and test_cases
        and all(
            isinstance(test_case, dict)
            and "input" in test_case
            and "expected" in test_case
            for test_case in test_cases
        )
    )


@dataclass(frozen=True, slots=True)
class EvaluationOutcome:
    evaluation_status: EvaluationStatus
    assignment_status: AssignmentStatus
    score: float | None
    feedback: dict[str, Any]
    evidence_level: EvidenceLevel | None
    is_evaluated_now: bool


class MissionEvaluator(Protocol):
    mode: str

    def validate_config(self, config: dict[str, Any]) -> None: ...

    def evaluate(
        self,
        *,
        payload: dict[str, Any],
        config: dict[str, Any],
        is_weekly_project: bool = False,
    ) -> EvaluationOutcome: ...


class DeterministicQuizEvaluator:
    """Server-side multiple-choice grader that never exposes answer keys."""

    mode = "deterministic_quiz"

    def validate_config(self, config: dict[str, Any]) -> None:
        questions = config.get("questions")
        pass_score = config.get("pass_score", 75)
        if not isinstance(questions, list) or not questions:
            raise InvalidEvaluationConfigError("Quiz evaluation_config requires non-empty 'questions'.")
        if not isinstance(pass_score, (int, float)) or not (0 <= float(pass_score) <= 100):
            raise InvalidEvaluationConfigError("Quiz 'pass_score' must be between 0 and 100.")
        for q in questions:
            if not isinstance(q, dict) or not q.get("id") or not q.get("correct"):
                raise InvalidEvaluationConfigError(
                    "Each quiz question requires non-empty 'id' and 'correct'."
                )

    def evaluate(
        self,
        *,
        payload: dict[str, Any],
        config: dict[str, Any],
        is_weekly_project: bool = False,
    ) -> EvaluationOutcome:
        self.validate_config(config)
        answers = payload.get("answers")
        if not isinstance(answers, dict) or not answers:
            raise InvalidSubmissionPayloadError("Quiz submission requires an 'answers' object.")

        questions: list[dict[str, Any]] = config["questions"]
        pass_score = float(config.get("pass_score", 75))

        results: list[dict[str, Any]] = []
        correct_count = 0
        for q in questions:
            qid = str(q["id"])
            expected = str(q["correct"]).strip().lower()
            raw_answer = answers.get(qid)
            if raw_answer is None or not isinstance(raw_answer, str) or not raw_answer.strip():
                raise InvalidSubmissionPayloadError(f"Missing or invalid answer for question '{qid}'.")
            submitted = raw_answer.strip().lower()
            is_correct = submitted == expected
            if is_correct:
                correct_count += 1
            results.append({"question_id": qid, "is_correct": is_correct})

        score = round((correct_count / len(questions)) * 100.0, 2)
        passed = score >= pass_score
        evidence_level: EvidenceLevel | None = None
        if passed:
            evidence_level = "project_verified" if is_weekly_project else "automated_verified"

        return EvaluationOutcome(
            evaluation_status="passed" if passed else "failed",
            assignment_status="verified" if passed else "in_progress",
            score=score,
            feedback={
                "mode": self.mode,
                "correct_count": correct_count,
                "total_questions": len(questions),
                "pass_score": pass_score,
                "question_results": results,
                "summary": (
                    "Quiz passed all threshold requirements."
                    if passed
                    else f"Score {score:.0f}% is below required {pass_score:.0f}%."
                ),
            },
            evidence_level=evidence_level,
            is_evaluated_now=True,
        )


class StructuredRubricEvaluator:
    """Deterministic checklist/rubric evaluator with explicit criteria feedback."""

    mode = "structured_rubric"

    def validate_config(self, config: dict[str, Any]) -> None:
        checklist = config.get("checklist")
        if not isinstance(checklist, list) or not checklist:
            raise InvalidEvaluationConfigError(
                "Structured rubric requires non-empty 'checklist' in evaluation_config."
            )
        pass_score = config.get("pass_score", 70)
        if not isinstance(pass_score, (int, float)) or not (0 <= float(pass_score) <= 100):
            raise InvalidEvaluationConfigError("Rubric 'pass_score' must be between 0 and 100.")

    def evaluate(
        self,
        *,
        payload: dict[str, Any],
        config: dict[str, Any],
        is_weekly_project: bool = False,
    ) -> EvaluationOutcome:
        self.validate_config(config)
        responses = payload.get("checklist_responses")
        notes = payload.get("notes") or payload.get("response") or ""
        if not isinstance(responses, dict) or not responses:
            raise InvalidSubmissionPayloadError(
                "Structured rubric submission requires a non-empty 'checklist_responses' object."
            )
        if notes is not None and not isinstance(notes, str):
            raise InvalidSubmissionPayloadError("'notes' must be a string.")
        if len(notes or "") > 15_000:
            raise InvalidSubmissionPayloadError("'notes' exceeds 15,000 characters.")

        checklist: list[str] = [str(item) for item in config["checklist"]]
        pass_score = float(config.get("pass_score", 70))

        criteria_feedback: list[dict[str, Any]] = []
        met_count = 0
        for criterion in checklist:
            val = responses.get(criterion)
            met = False
            reason = "Criterion not addressed."
            if isinstance(val, bool):
                met = val
                reason = "Confirmed by submission." if met else "Marked incomplete."
            elif isinstance(val, str):
                cleaned = val.strip()
                met = len(cleaned) >= 12
                reason = (
                    "Substantive explanation provided."
                    if met
                    else "Explanation is too brief (minimum 12 characters)."
                )
            elif val is not None:
                raise InvalidSubmissionPayloadError(
                    f"Invalid response type for rubric criterion '{criterion}'."
                )

            if met:
                met_count += 1
            criteria_feedback.append({"criterion": criterion, "met": met, "reason": reason})

        score = round((met_count / len(checklist)) * 100.0, 2)
        passed = score >= pass_score
        evidence_level: EvidenceLevel | None = None
        if passed:
            evidence_level = "project_verified" if is_weekly_project else "automated_verified"

        return EvaluationOutcome(
            evaluation_status="passed" if passed else "failed",
            assignment_status="verified" if passed else "in_progress",
            score=score,
            feedback={
                "mode": self.mode,
                "met_count": met_count,
                "total_criteria": len(checklist),
                "pass_score": pass_score,
                "criteria": criteria_feedback,
                "summary": (
                    "All required rubric criteria satisfied."
                    if passed
                    else f"Rubric score {score:.0f}% is below required {pass_score:.0f}%."
                ),
            },
            evidence_level=evidence_level,
            is_evaluated_now=True,
        )


class SelfReportEvidenceEvaluator:
    """Validates self-reported completion evidence without inflating verified status."""

    mode = "self_report_evidence"

    def validate_config(self, config: dict[str, Any]) -> None:
        required = config.get("required_fields", ["summary"])
        if not isinstance(required, list) or not required:
            raise InvalidEvaluationConfigError(
                "Self-report evaluator requires non-empty 'required_fields'."
            )

    def evaluate(
        self,
        *,
        payload: dict[str, Any],
        config: dict[str, Any],
        is_weekly_project: bool = False,
    ) -> EvaluationOutcome:
        self.validate_config(config)
        required_fields: list[str] = [str(f) for f in config.get("required_fields", ["summary"])]

        validated_fields: dict[str, str] = {}
        for field_name in required_fields:
            raw_val = payload.get(field_name)
            if not isinstance(raw_val, str) or not raw_val.strip():
                raise InvalidSubmissionPayloadError(
                    f"Self-reported submission requires non-empty '{field_name}'."
                )
            cleaned = raw_val.strip()
            if "url" in field_name.lower():
                parsed = urlparse(cleaned)
                if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                    raise InvalidSubmissionPayloadError(
                        f"Field '{field_name}' must be a valid http(s) URL."
                    )
            elif len(cleaned) < 15:
                raise InvalidSubmissionPayloadError(
                    f"Field '{field_name}' must be at least 15 characters."
                )
            validated_fields[field_name] = cleaned

        return EvaluationOutcome(
            evaluation_status="needs_review",
            assignment_status="self_completed",
            score=None,
            feedback={
                "mode": self.mode,
                "required_fields": required_fields,
                "verified": False,
                "summary": "Self-reported evidence recorded. Marked as self-completed (not automated-verified).",
            },
            evidence_level="self_reported",
            is_evaluated_now=True,
        )


class DeferredSandboxEvaluator:
    """Records code/SQL submissions as pending without executing arbitrary code."""

    mode = "deferred_sandbox"

    def validate_config(self, config: dict[str, Any]) -> None:
        if not config.get("language") and not config.get("dialect"):
            raise InvalidEvaluationConfigError(
                "Deferred sandbox config requires 'language' or 'dialect'."
            )
        if config.get("language") and not has_valid_code_test_cases(config):
            raise InvalidEvaluationConfigError(
                "Code mission evaluation_config requires non-empty 'hidden_tests' "
                "with 'input' and 'expected' values."
            )
        function_name = config.get("function_name")
        if function_name is not None and (
            not isinstance(function_name, str)
            or not function_name.isidentifier()
            or function_name.startswith("_")
        ):
            raise InvalidEvaluationConfigError(
                "Deferred sandbox 'function_name' must be a public identifier."
            )

    def evaluate(
        self,
        *,
        payload: dict[str, Any],
        config: dict[str, Any],
        is_weekly_project: bool = False,
    ) -> EvaluationOutcome:
        self.validate_config(config)
        content = payload.get("code") or payload.get("sql")
        if not isinstance(content, str) or not content.strip():
            raise InvalidSubmissionPayloadError(
                "Deferred sandbox submission requires non-empty 'code' or 'sql'."
            )
        if len(content) > 50_000:
            raise InvalidSubmissionPayloadError("Submitted code/SQL exceeds 50,000 characters.")

        target = str(config.get("language") or config.get("dialect"))
        return EvaluationOutcome(
            evaluation_status="pending",
            assignment_status="submitted",
            score=None,
            feedback={
                "mode": self.mode,
                "target": target,
                "queued": True,
                "summary": "Submission queued for asynchronous sandbox evaluation.",
            },
            evidence_level=None,
            is_evaluated_now=False,
        )


_EVALUATORS: dict[str, MissionEvaluator] = {
    "deterministic_quiz": DeterministicQuizEvaluator(),
    "structured_rubric": StructuredRubricEvaluator(),
    "self_report_evidence": SelfReportEvidenceEvaluator(),
    "deferred_sandbox": DeferredSandboxEvaluator(),
}


def get_evaluator(evaluation_mode: str) -> MissionEvaluator:
    evaluator = _EVALUATORS.get(evaluation_mode)
    if evaluator is None:
        raise InvalidEvaluationConfigError(f"Unsupported evaluation_mode: {evaluation_mode}")
    return evaluator


def extract_public_quiz_questions(
    evaluation_mode: str, config: dict[str, Any] | None
) -> list[PublicQuizQuestion]:
    """Return strictly sanitized quiz questions/choices, never exposing answer keys."""
    if evaluation_mode != "deterministic_quiz" or not isinstance(config, dict):
        return []
    raw_questions = config.get("questions")
    if not isinstance(raw_questions, list):
        return []

    public_questions: list[PublicQuizQuestion] = []
    for idx, q in enumerate(raw_questions, start=1):
        if not isinstance(q, dict) or not q.get("id"):
            continue
        raw_choices = q.get("choices")
        choices: list[PublicQuizChoice] = []
        if isinstance(raw_choices, list):
            for c in raw_choices:
                if isinstance(c, dict) and c.get("id") and c.get("text"):
                    choices.append(
                        PublicQuizChoice(id=str(c["id"]), text=str(c["text"]))
                    )
        public_questions.append(
            PublicQuizQuestion(
                id=str(q["id"]),
                order=int(q.get("order") or idx),
                prompt=str(q.get("prompt") or f"Question {idx}"),
                choices=choices,
                context=str(q["context"]) if q.get("context") else None,
            )
        )
    public_questions.sort(key=lambda item: item.order)
    return public_questions


def validate_evaluation_config(evaluation_mode: str, config: dict[str, Any]) -> None:
    get_evaluator(evaluation_mode).validate_config(config)

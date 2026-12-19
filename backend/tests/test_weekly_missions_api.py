"""Comprehensive offline unit, planner, evaluator, repository, and API tests for Weekly Missions."""

from __future__ import annotations

import asyncio
from dataclasses import replace
import uuid
from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.auth import get_auth_service
from app.api.weekly_missions import get_weekly_missions_service
from app.core.cache import analytics_cache
from app.core.config import Settings
from app.core.security import auth_rate_limiter
from app.main import create_app
from app.repositories.base import BaseRepository
from app.repositories.weekly_missions import WeeklyMissionsRepository
from app.services.auth import AuthService
from app.services.career_pathway_engine import (
    MarketIntelligenceSnapshot,
    SkillMarketSignal,
)
from app.services.mission_evaluators import (
    DeferredSandboxEvaluator,
    DeterministicQuizEvaluator,
    InvalidSubmissionPayloadError,
    SelfReportEvidenceEvaluator,
    StructuredRubricEvaluator,
    extract_public_quiz_questions,
)
from app.services.weekly_mission_planner import (
    CandidateTemplate,
    PlannerInputs,
    build_weekly_plan,
    compute_iso_week_bounds,
    determine_target_difficulty,
)
from app.services.weekly_missions import WeeklyMissionsService
from tests.test_auth_api import _InMemoryAuthRepo


class _InMemoryWeeklyMissionsRepo:
    def __init__(self) -> None:
        self.categories = [
            {
                "category_id": uuid.UUID("10000000-0000-0000-0000-000000000001"),
                "slug": "programming-dsa",
                "name": "Programming & DSA",
                "description": "Core algorithms",
                "sort_order": 1,
            },
            {
                "category_id": uuid.UUID("10000000-0000-0000-0000-000000000002"),
                "slug": "backend",
                "name": "Backend Development",
                "description": "APIs and services",
                "sort_order": 2,
            },
            {
                "category_id": uuid.UUID("10000000-0000-0000-0000-000000000003"),
                "slug": "databases",
                "name": "Databases",
                "description": "SQL and indexing",
                "sort_order": 3,
            },
        ]
        self.tech_py = uuid.UUID("20000000-0000-0000-0000-000000000001")
        self.tech_fastapi = uuid.UUID("20000000-0000-0000-0000-000000000002")
        self.tech_pg = uuid.UUID("20000000-0000-0000-0000-000000000003")
        self.technologies = [
            {
                "technology_id": self.tech_py,
                "category_id": self.categories[0]["category_id"],
                "category_slug": "programming-dsa",
                "category_name": "Programming & DSA",
                "canonical_skill_id": 1,
                "slug": "python",
                "name": "Python",
                "description": "Python fundamentals",
            },
            {
                "technology_id": self.tech_fastapi,
                "category_id": self.categories[1]["category_id"],
                "category_slug": "backend",
                "category_name": "Backend Development",
                "canonical_skill_id": 11,
                "slug": "fastapi",
                "name": "FastAPI",
                "description": "Async APIs",
            },
            {
                "technology_id": self.tech_pg,
                "category_id": self.categories[2]["category_id"],
                "category_slug": "databases",
                "category_name": "Databases",
                "canonical_skill_id": 7,
                "slug": "postgresql",
                "name": "PostgreSQL",
                "description": "SQL and indexing",
            },
        ]
        self.templates = [
            {
                "template_id": uuid.UUID("30000000-0000-0000-0000-000000000001"),
                "slug": "dsa-complexity-quiz",
                "category_slug": "programming-dsa",
                "category_name": "Programming & DSA",
                "technology_id": self.tech_py,
                "technology_slug": "python",
                "technology_name": "Python",
                "canonical_skill_id": 1,
                "title": "Algorithmic Complexity Quiz",
                "description": "Quiz on Big-O complexity.",
                "mission_type": "quiz",
                "difficulty": "beginner",
                "estimated_minutes": 15,
                "learning_objectives": ["Analyze Big-O"],
                "prerequisites": ["Big-O basics"],
                "instructions_md": "Answer 2 questions.",
                "hints": ["Think about hash collisions"],
                "resources": ["https://wiki.python.org/moin/TimeComplexity"],
                "acceptance_criteria": ["Score >= 50%"],
                "evaluation_mode": "deterministic_quiz",
                "evaluation_config": {
                    "pass_score": 50,
                    "questions": [
                        {
                            "id": "q1",
                            "order": 1,
                            "prompt": "Average HashMap lookup complexity?",
                            "context": "Assume uniform hashing.",
                            "choices": [
                                {"id": "a", "text": "O(n)"},
                                {"id": "b", "text": "O(1) amortized"},
                                {"id": "c", "text": "O(log n)"},
                            ],
                            "correct": "b",
                        },
                        {
                            "id": "q2",
                            "order": 2,
                            "prompt": "Worst-case collision lookup?",
                            "choices": [
                                {"id": "a", "text": "O(1)"},
                                {"id": "c", "text": "O(n)"},
                            ],
                            "correct": "c",
                        },
                    ],
                },
                "is_weekly_project": False,
            },
            {
                "template_id": uuid.UUID("30000000-0000-0000-0000-000000000002"),
                "slug": "be-fastapi-pydantic",
                "category_slug": "backend",
                "category_name": "Backend Development",
                "technology_id": self.tech_fastapi,
                "technology_slug": "fastapi",
                "technology_name": "FastAPI",
                "canonical_skill_id": 11,
                "title": "FastAPI Validation Rubric",
                "description": "Strict Pydantic v2 request validation.",
                "mission_type": "backend",
                "difficulty": "intermediate",
                "estimated_minutes": 25,
                "learning_objectives": ["Use Pydantic Field"],
                "prerequisites": ["Python"],
                "instructions_md": "Explain field bounds and custom validators.",
                "hints": ["Use field_validator"],
                "resources": ["https://fastapi.tiangolo.com/"],
                "acceptance_criteria": ["Checklist satisfied"],
                "evaluation_mode": "structured_rubric",
                "evaluation_config": {
                    "pass_score": 70,
                    "checklist": ["field_bounds", "custom_validator"],
                },
                "is_weekly_project": False,
            },
            {
                "template_id": uuid.UUID("30000000-0000-0000-0000-000000000003"),
                "slug": "dsa-py-two-sum",
                "category_slug": "programming-dsa",
                "category_name": "Programming & DSA",
                "technology_id": self.tech_py,
                "technology_slug": "python",
                "technology_name": "Python",
                "canonical_skill_id": 1,
                "title": "Two Sum in Python",
                "description": "O(n) HashMap solution.",
                "mission_type": "dsa",
                "difficulty": "beginner",
                "estimated_minutes": 25,
                "learning_objectives": ["Use dict lookup"],
                "prerequisites": ["Python dicts"],
                "instructions_md": "Implement two_sum.",
                "hints": ["Store complement"],
                "resources": ["https://docs.python.org/3/"],
                "acceptance_criteria": ["O(n) solution"],
                "evaluation_mode": "deferred_sandbox",
                "evaluation_config": {
                    "language": "python",
                    "test_suite": "two_sum_v1",
                    "hidden_tests": [
                        {"id": "t1", "input": {"nums": [2, 7], "target": 9}, "expected": [0, 1]},
                    ],
                },
                "is_weekly_project": False,
            },
            {
                "template_id": uuid.UUID("30000000-0000-0000-0000-000000000004"),
                "slug": "be-fastapi-mini-project",
                "category_slug": "backend",
                "category_name": "Backend Development",
                "technology_id": self.tech_fastapi,
                "technology_slug": "fastapi",
                "technology_name": "FastAPI",
                "canonical_skill_id": 11,
                "title": "Weekly Mini-Project: Webhook API",
                "description": "Idempotent webhook ingestion API.",
                "mission_type": "github_project",
                "difficulty": "advanced",
                "estimated_minutes": 60,
                "learning_objectives": ["Idempotency keys"],
                "prerequisites": ["FastAPI", "PostgreSQL"],
                "instructions_md": "Build and submit repo URL.",
                "hints": ["Use ON CONFLICT"],
                "resources": ["https://fastapi.tiangolo.com/"],
                "acceptance_criteria": ["Repo URL submitted"],
                "evaluation_mode": "self_report_evidence",
                "evaluation_config": {"required_fields": ["repo_url", "summary"]},
                "is_weekly_project": True,
            },
            {
                "template_id": uuid.UUID("30000000-0000-0000-0000-000000000005"),
                "slug": "db-pg-indexing",
                "category_slug": "databases",
                "category_name": "Databases",
                "technology_id": self.tech_pg,
                "technology_slug": "postgresql",
                "technology_name": "PostgreSQL",
                "canonical_skill_id": 7,
                "title": "PostgreSQL Partial & GIN Indexing",
                "description": "Choose the right index.",
                "mission_type": "sql",
                "difficulty": "intermediate",
                "estimated_minutes": 30,
                "learning_objectives": ["Partial indexes"],
                "prerequisites": ["SQL"],
                "instructions_md": "Explain index selection.",
                "hints": ["Equality before range"],
                "resources": ["https://www.postgresql.org/docs/"],
                "acceptance_criteria": ["Score >= 50%"],
                "evaluation_mode": "deterministic_quiz",
                "evaluation_config": {
                    "pass_score": 50,
                    "questions": [{"id": "q1", "correct": "a"}],
                },
                "is_weekly_project": False,
            },
        ]
        self.preferences: dict[str, dict] = {}
        self.user_techs: dict[str, list[tuple[uuid.UUID, int]]] = {}
        self.plans: dict[tuple[str, date], dict] = {}
        self.assignments: dict[uuid.UUID, dict] = {}
        self.submissions: dict[uuid.UUID, dict] = {}
        self.evidence: list[dict] = []
        self.profiles: dict[str, dict] = {}

    async def list_categories(self) -> list[dict]:
        return list(self.categories)

    async def list_technologies(self, category_slug: str | None = None) -> list[dict]:
        if category_slug:
            return [t for t in self.technologies if t["category_slug"] == category_slug]
        return list(self.technologies)

    async def get_user_preferences_and_technologies(self, user_id: str | uuid.UUID):
        uid = str(user_id)
        pref = self.preferences.get(uid)
        tech_map = {t["technology_id"]: t for t in self.technologies}
        selected = [
            {
                "technology_id": tid,
                "slug": tech_map[tid]["slug"],
                "name": tech_map[tid]["name"],
                "category_slug": tech_map[tid]["category_slug"],
                "priority": prio,
            }
            for tid, prio in self.user_techs.get(uid, [])
            if tid in tech_map
        ]
        return pref, selected

    async def validate_technology_ids(self, technology_ids: list[uuid.UUID]) -> set[uuid.UUID]:
        valid = {t["technology_id"] for t in self.technologies}
        return {tid for tid in technology_ids if tid in valid}

    async def upsert_user_preferences_and_technologies(
        self,
        *,
        user_id: str | uuid.UUID,
        learning_mode: str,
        daily_minutes: int,
        difficulty_preference: str,
        selected_technologies: list[tuple[uuid.UUID, int]],
    ):
        uid = str(user_id)
        now = datetime.now(timezone.utc)
        self.preferences[uid] = {
            "user_id": uid,
            "learning_mode": learning_mode,
            "daily_minutes": daily_minutes,
            "difficulty_preference": difficulty_preference,
            "updated_at": now,
        }
        self.user_techs[uid] = list(selected_technologies)
        return await self.get_user_preferences_and_technologies(uid)

    async def list_catalogue(
        self,
        *,
        category_slug: str | None = None,
        technology_slug: str | None = None,
        difficulty: str | None = None,
        mission_type: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ):
        rows = list(self.templates)
        if category_slug:
            rows = [r for r in rows if r["category_slug"] == category_slug]
        if technology_slug:
            rows = [r for r in rows if r["technology_slug"] == technology_slug]
        if difficulty:
            rows = [r for r in rows if r["difficulty"] == difficulty]
        if mission_type:
            rows = [r for r in rows if r["mission_type"] == mission_type]
        if search:
            q = search.lower()
            rows = [r for r in rows if q in r["title"].lower() or q in r["description"].lower()]
        total = len(rows)
        start = (page - 1) * page_size
        return rows[start : start + page_size], total

    async def get_template_by_slug(self, slug: str):
        for r in self.templates:
            if r["slug"] == slug.strip().lower():
                return dict(r)
        return None

    async def get_planner_context(self, user_id: str | uuid.UUID):
        uid = str(user_id)
        prof = self.profiles.get(
            uid,
            {
                "preferred_role": "Backend Engineer",
                "experience_level": "not_specified",
                "confirmed_skill_ids": [1],
                "confirmed_skill_names": ["Python"],
            },
        )
        user_subs = [s for s in self.submissions.values() if s["user_id"] == uid]
        passed = [s["score"] for s in user_subs if s["evaluation_status"] == "passed" and s["score"] is not None]
        failed = [s for s in user_subs if s["evaluation_status"] == "failed"]
        return {
            "profile": prof,
            "market_demand_skill_ids": [11, 7, 1],
            "recent_completed_template_ids": {
                a["template_id"]
                for a in self.assignments.values()
                if a["user_id"] == uid and a["status"] in {"verified", "self_completed"}
            },
            "performance": {
                "verified_count": len(passed),
                "avg_verified_score": (sum(passed) / len(passed)) if passed else None,
                "failed_attempts_count": len(failed),
            },
        }

    async def list_active_candidate_templates(self) -> list[CandidateTemplate]:
        return [
            CandidateTemplate(
                template_id=r["template_id"],
                slug=r["slug"],
                category_slug=r["category_slug"],
                category_name=r["category_name"],
                technology_id=r["technology_id"],
                technology_slug=r["technology_slug"],
                technology_name=r["technology_name"],
                canonical_skill_id=r["canonical_skill_id"],
                title=r["title"],
                description=r["description"],
                mission_type=r["mission_type"],
                difficulty=r["difficulty"],
                estimated_minutes=r["estimated_minutes"],
                learning_objectives=r["learning_objectives"],
                prerequisites=r["prerequisites"],
                is_weekly_project=r["is_weekly_project"],
            )
            for r in self.templates
        ]

    async def get_plan_with_assignments(self, user_id: str | uuid.UUID, week_start: date):
        uid = str(user_id)
        plan = self.plans.get((uid, week_start))
        if plan is None:
            return None, []
        items = [
            a
            for a in self.assignments.values()
            if a["plan_id"] == plan["plan_id"] and a["user_id"] == uid
        ]
        items.sort(key=lambda a: (a["day_index"], a["is_weekly_project"]))
        return plan, items

    async def create_or_get_weekly_plan_atomic(
        self,
        *,
        user_id: str | uuid.UUID,
        planned,
        daily_minutes: int,
        learning_mode: str,
    ):
        uid = str(user_id)
        for a in self.assignments.values():
            if (
                a["user_id"] == uid
                and a["scheduled_date"] < planned.week_start
                and a["status"] in {"assigned", "in_progress"}
            ):
                a["status"] = "expired"

        key = (uid, planned.week_start)
        if key not in self.plans:
            plan_id = uuid.uuid4()
            self.plans[key] = {
                "plan_id": plan_id,
                "user_id": uid,
                "week_start": planned.week_start,
                "week_end": planned.week_end,
                "daily_minutes": daily_minutes,
                "learning_mode": learning_mode,
                "weekly_objectives": planned.weekly_objectives,
                "joined_midweek": planned.joined_midweek,
            }
            tmpl_by_id = {t["template_id"]: t for t in self.templates}
            for item in planned.assignments:
                aid = uuid.uuid4()
                t = tmpl_by_id[item.template.template_id]
                self.assignments[aid] = {
                    "assignment_id": aid,
                    "plan_id": plan_id,
                    "user_id": uid,
                    "template_id": t["template_id"],
                    "slug": t["slug"],
                    "title": t["title"],
                    "description": t["description"],
                    "category_slug": t["category_slug"],
                    "technology_slug": t["technology_slug"],
                    "technology_name": t["technology_name"],
                    "canonical_skill_id": t["canonical_skill_id"],
                    "mission_type": t["mission_type"],
                    "difficulty": t["difficulty"],
                    "estimated_minutes": t["estimated_minutes"],
                    "evaluation_mode": t["evaluation_mode"],
                    "evaluation_config": t["evaluation_config"],
                    "scheduled_date": item.scheduled_date,
                    "day_index": item.day_index,
                    "is_weekly_project": item.is_weekly_project,
                    "source_reason": item.source_reason,
                    "status": "assigned",
                    "attempts_count": 0,
                    "completed_at": None,
                    "learning_objectives": t["learning_objectives"],
                    "prerequisites": t["prerequisites"],
                    "instructions_md": t["instructions_md"],
                    "hints": t["hints"],
                    "resources": t["resources"],
                    "acceptance_criteria": t["acceptance_criteria"],
                }
        return await self.get_plan_with_assignments(uid, planned.week_start)

    async def get_assignment_detail_for_user(self, user_id: str | uuid.UUID, assignment_id: str | uuid.UUID):
        row = self.assignments.get(uuid.UUID(str(assignment_id)))
        if row is None or row["user_id"] != str(user_id):
            return None
        return dict(row)

    async def skip_assignment(self, user_id: str | uuid.UUID, assignment_id: str | uuid.UUID):
        row = self.assignments.get(uuid.UUID(str(assignment_id)))
        if row is None or row["user_id"] != str(user_id):
            return None
        if row["status"] not in {"assigned", "in_progress", "expired"}:
            return None
        row["status"] = "skipped"
        return {"assignment_id": row["assignment_id"], "status": "skipped"}

    async def create_submission_and_apply_outcome(
        self,
        *,
        user_id: str | uuid.UUID,
        assignment_id: str | uuid.UUID,
        submission_type: str,
        payload: dict,
        evaluation_status: str,
        assignment_status: str,
        score: float | None,
        feedback: dict,
        is_evaluated_now: bool,
        evidence_level: str | None,
        canonical_skill_id: int | None,
        difficulty: str,
        execution_status: str | None = None,
        execution_job_id: str | None = None,
        execution_provider: str | None = None,
        idempotency_key: str | None = None,
    ):
        uid = str(user_id)
        aid = uuid.UUID(str(assignment_id))
        assign = self.assignments.get(aid)
        if assign is None or assign["user_id"] != uid:
            raise LookupError("Assignment not found.")

        if idempotency_key:
            for s in self.submissions.values():
                if (
                    s["user_id"] == uid
                    and s["assignment_id"] == aid
                    and s.get("idempotency_key") == idempotency_key
                ):
                    return dict(s), assign["attempts_count"], False

        if assign["status"] == "skipped":
            raise ValueError("Skipped assignments cannot accept submissions.")

        if execution_status in {"queued", "running"} and any(
            s["assignment_id"] == aid
            and s["user_id"] == uid
            and s.get("execution_status") in {"queued", "running"}
            for s in self.submissions.values()
        ):
            raise ValueError("An execution is already in progress for this assignment.")

        existing_attempts = [
            s["attempt_number"] for s in self.submissions.values() if s["assignment_id"] == aid
        ]
        next_attempt = max(existing_attempts, default=0) + 1
        sid = uuid.uuid4()
        now = datetime.now(timezone.utc)
        sub_row = {
            "submission_id": sid,
            "assignment_id": aid,
            "user_id": uid,
            "attempt_number": next_attempt,
            "submission_type": submission_type,
            "payload": payload,
            "evaluation_status": evaluation_status,
            "execution_status": execution_status,
            "execution_job_id": execution_job_id,
            "execution_provider": execution_provider,
            "idempotency_key": idempotency_key,
            "score": score,
            "feedback": feedback,
            "evaluated_at": now if is_evaluated_now else None,
            "created_at": now,
        }
        self.submissions[sid] = sub_row
        assign["attempts_count"] += 1
        assign["status"] = assignment_status
        if assignment_status in {"verified", "self_completed"} and assign["completed_at"] is None:
            assign["completed_at"] = now

        evidence_recorded = False
        if evidence_level is not None and canonical_skill_id is not None:
            skill_names = {1: "Python", 7: "PostgreSQL", 11: "FastAPI"}
            self.evidence.append(
                {
                    "evidence_id": uuid.uuid4(),
                    "user_id": uid,
                    "skill_id": canonical_skill_id,
                    "skill_name": skill_names.get(canonical_skill_id, "Skill"),
                    "assignment_id": aid,
                    "submission_id": sid,
                    "mission_slug": assign["slug"],
                    "mission_title": assign["title"],
                    "evidence_level": evidence_level,
                    "difficulty": difficulty,
                    "verified_at": now,
                }
            )
            evidence_recorded = True

        return dict(sub_row), assign["attempts_count"], evidence_recorded

    def _get_lock(self) -> asyncio.Lock:
        lock = getattr(self, "_repo_lock", None)
        if lock is None:
            lock = asyncio.Lock()
            self._repo_lock = lock
        return lock

    async def reserve_deferred_submission(
        self,
        *,
        user_id: str | uuid.UUID,
        assignment_id: str | uuid.UUID,
        submission_type: str,
        payload: dict,
        feedback: dict,
        execution_provider: str,
        idempotency_key: str | None = None,
    ):
        async with self._get_lock():
            uid = str(user_id)
            aid = uuid.UUID(str(assignment_id))
            assign = self.assignments.get(aid)
            if assign is None or assign["user_id"] != uid:
                raise LookupError("Assignment not found.")

            if idempotency_key:
                for s in self.submissions.values():
                    if (
                        s["user_id"] == uid
                        and s["assignment_id"] == aid
                        and s.get("idempotency_key") == idempotency_key
                    ):
                        return dict(s), assign["attempts_count"], True

            if assign["status"] == "skipped":
                raise ValueError("Skipped assignments cannot accept submissions.")
            if assign["status"] in {"verified", "self_completed"}:
                raise ValueError(
                    f"Assignment is already '{assign['status']}' and does not accept further attempts."
                )

            if any(
                s["assignment_id"] == aid
                and s["user_id"] == uid
                and s.get("execution_status") in {"queued", "running"}
                for s in self.submissions.values()
            ):
                raise ValueError("An execution is already in progress for this assignment.")

            existing_attempts = [
                s["attempt_number"] for s in self.submissions.values() if s["assignment_id"] == aid
            ]
            next_attempt = max(existing_attempts, default=0) + 1
            sid = uuid.uuid4()
            now = datetime.now(timezone.utc)
            sub_row = {
                "submission_id": sid,
                "assignment_id": aid,
                "user_id": uid,
                "attempt_number": next_attempt,
                "submission_type": submission_type,
                "payload": payload,
                "evaluation_status": "pending",
                "execution_status": "queued",
                "execution_job_id": None,
                "execution_provider": execution_provider,
                "idempotency_key": idempotency_key,
                "score": None,
                "feedback": feedback,
                "evaluated_at": None,
                "created_at": now,
            }
            self.submissions[sid] = sub_row
            assign["attempts_count"] += 1
            assign["status"] = "submitted"
            return dict(sub_row), assign["attempts_count"], False

    async def attach_deferred_submission_job(
        self,
        *,
        user_id: str | uuid.UUID,
        submission_id: str | uuid.UUID,
        execution_job_id: str,
        execution_status: str,
        execution_provider: str,
    ):
        async with self._get_lock():
            sid = uuid.UUID(str(submission_id))
            sub = self.submissions[sid]
            sub["execution_job_id"] = execution_job_id
            sub["execution_status"] = execution_status
            sub["execution_provider"] = execution_provider
            return dict(sub)

    async def mark_deferred_submission_dispatch_failed(
        self,
        *,
        user_id: str | uuid.UUID,
        assignment_id: str | uuid.UUID,
        submission_id: str | uuid.UUID,
        error_summary: str,
    ) -> None:
        async with self._get_lock():
            sid = uuid.UUID(str(submission_id))
            aid = uuid.UUID(str(assignment_id))
            sub = self.submissions[sid]
            sub["evaluation_status"] = "error"
            sub["execution_status"] = "infrastructure_error"
            sub["feedback"] = {
                "mode": "deferred_sandbox",
                "execution_status": "infrastructure_error",
                "summary": error_summary,
            }
            sub["evaluated_at"] = datetime.now(timezone.utc)
            assign = self.assignments[aid]
            if assign["status"] == "submitted":
                assign["status"] = "in_progress"
            assign["attempts_count"] = max(int(assign.get("attempts_count", 0)) - 1, 0)

    async def list_submissions_for_assignment(self, user_id: str | uuid.UUID, assignment_id: str | uuid.UUID):
        uid = str(user_id)
        aid = uuid.UUID(str(assignment_id))
        rows = [
            dict(s)
            for s in self.submissions.values()
            if s["assignment_id"] == aid and s["user_id"] == uid
        ]
        rows.sort(key=lambda s: s["attempt_number"], reverse=True)
        return rows

    async def get_submission_for_user(self, user_id: str | uuid.UUID, submission_id: str | uuid.UUID):
        row = self.submissions.get(uuid.UUID(str(submission_id)))
        if row is None or row["user_id"] != str(user_id):
            return None
        return dict(row)

    async def get_submission_with_context(self, user_id: str | uuid.UUID, submission_id: str | uuid.UUID):
        row = self.submissions.get(uuid.UUID(str(submission_id)))
        if row is None or row["user_id"] != str(user_id):
            return None
        assign = self.assignments[row["assignment_id"]]
        return {
            **row,
            "assignment_status": assign["status"],
            "is_weekly_project": assign["is_weekly_project"],
            "evaluation_mode": assign["evaluation_mode"],
            "evaluation_config": assign["evaluation_config"],
            "difficulty": assign["difficulty"],
            "canonical_skill_id": assign["canonical_skill_id"],
        }

    async def update_submission_execution_outcome(
        self,
        *,
        user_id: str | uuid.UUID,
        submission_id: str | uuid.UUID,
        assignment_id: str | uuid.UUID,
        evaluation_status: str,
        execution_status: str,
        assignment_status: str,
        score: float | None,
        feedback: dict,
        is_evaluated_now: bool,
        evidence_level: str | None,
        canonical_skill_id: int | None,
        difficulty: str,
    ):
        uid = str(user_id)
        sid = uuid.UUID(str(submission_id))
        aid = uuid.UUID(str(assignment_id))
        sub = self.submissions[sid]
        assign = self.assignments[aid]
        now = datetime.now(timezone.utc)
        sub["evaluation_status"] = evaluation_status
        sub["execution_status"] = execution_status
        sub["score"] = score
        sub["feedback"] = feedback
        if is_evaluated_now:
            sub["evaluated_at"] = now
        assign["status"] = assignment_status
        if assignment_status in {"verified", "self_completed"} and assign["completed_at"] is None:
            assign["completed_at"] = now

        evidence_recorded = False
        if evidence_level is not None and canonical_skill_id is not None:
            skill_names = {1: "Python", 7: "PostgreSQL", 11: "FastAPI"}
            self.evidence.append(
                {
                    "evidence_id": uuid.uuid4(),
                    "user_id": uid,
                    "skill_id": canonical_skill_id,
                    "skill_name": skill_names.get(canonical_skill_id, "Skill"),
                    "assignment_id": aid,
                    "submission_id": sid,
                    "mission_slug": assign["slug"],
                    "mission_title": assign["title"],
                    "evidence_level": evidence_level,
                    "difficulty": difficulty,
                    "verified_at": now,
                }
            )
            evidence_recorded = True
        return dict(sub), evidence_recorded

    async def get_skill_evidence(self, user_id: str | uuid.UUID, skill_id: int | None = None):
        uid = str(user_id)
        rows = [
            e
            for e in self.evidence
            if e["user_id"] == uid and (skill_id is None or e["skill_id"] == skill_id)
        ]
        diff_rank = {"beginner": 1, "intermediate": 2, "advanced": 3}
        grouped: dict[int, dict] = {}
        for r in rows:
            sid = r["skill_id"]
            if sid not in grouped:
                grouped[sid] = {
                    "skill_id": sid,
                    "skill_name": r["skill_name"],
                    "verified_count": 0,
                    "self_reported_count": 0,
                    "templates": set(),
                    "max_diff_rank": 1,
                    "latest_verified_at": r["verified_at"],
                }
            g = grouped[sid]
            if r["evidence_level"] in {"automated_verified", "project_verified"}:
                g["verified_count"] += 1
            else:
                g["self_reported_count"] += 1
            g["templates"].add(self.assignments[r["assignment_id"]]["template_id"])
            g["max_diff_rank"] = max(g["max_diff_rank"], diff_rank[r["difficulty"]])
            g["latest_verified_at"] = max(g["latest_verified_at"], r["verified_at"])

        summary_rows = [
            {
                "skill_id": g["skill_id"],
                "skill_name": g["skill_name"],
                "verified_count": g["verified_count"],
                "self_reported_count": g["self_reported_count"],
                "distinct_missions_count": len(g["templates"]),
                "max_diff_rank": g["max_diff_rank"],
                "latest_verified_at": g["latest_verified_at"],
            }
            for g in grouped.values()
        ]
        recent_rows = sorted(rows, key=lambda x: x["verified_at"], reverse=True)
        return summary_rows, recent_rows

    async def get_market_intelligence_snapshot(
        self,
        *,
        preferred_role: str | None = None,
        confirmed_skill_ids: set[int] | None = None,
    ) -> MarketIntelligenceSnapshot:
        return MarketIntelligenceSnapshot(
            market_data_available=True,
            latest_snapshot_date=date(2026, 12, 8),
            comparison_snapshot_date=date(2026, 12, 7),
            market_data_stale=False,
            active_jobs_population=1000,
            skill_signals={
                11: SkillMarketSignal(11, "FastAPI", 420, 180, 420, 350, 20.0),
                7: SkillMarketSignal(7, "PostgreSQL", 380, 160, 380, 380, 0.0),
                1: SkillMarketSignal(1, "Python", 600, 240, 600, 550, 9.1),
            },
            ordered_demand_skill_ids=[11, 7, 1],
            cooccurring_skill_ids={11, 7},
        )

    async def get_user_assignment_template_statuses(self, user_id: str | uuid.UUID):
        uid = str(user_id)
        by_template = {}
        verified_skills: set[int] = set()
        tmpl_skill = {t["template_id"]: t["canonical_skill_id"] for t in self.templates}
        for a in self.assignments.values():
            if a["user_id"] == uid:
                by_template[a["template_id"]] = a["status"]
                if a["status"] == "verified" and tmpl_skill.get(a["template_id"]) is not None:
                    verified_skills.add(int(tmpl_skill[a["template_id"]]))
        return by_template, verified_skills

    async def get_summary_counts(self, user_id: str | uuid.UUID, week_start: date):
        uid = str(user_id)
        plan, assignments = await self.get_plan_with_assignments(uid, week_start)
        subs = [s for s in self.submissions.values() if s["user_id"] == uid]
        passed = sum(1 for s in subs if s["evaluation_status"] == "passed")
        graded = sum(1 for s in subs if s["evaluation_status"] in {"passed", "failed"})
        ev_count = sum(1 for e in self.evidence if e["user_id"] == uid)
        return {
            "plan": plan,
            "assignments": assignments,
            "total_passed_submissions": passed,
            "total_graded_submissions": graded,
            "total_skill_evidence_count": ev_count,
        }


def _build_test_client():
    analytics_cache.clear()
    settings = Settings(
        jwt_secret_key="test-secret-key-for-weekly-missions-suite-1234",
        weekly_missions_hybrid_personalized_ratio=0.60,
        sandbox_provider="mock",
    )
    auth_repo = _InMemoryAuthRepo()
    missions_repo = _InMemoryWeeklyMissionsRepo()

    app = create_app()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(auth_repo, settings)
    app.dependency_overrides[get_weekly_missions_service] = lambda: WeeklyMissionsService(
        missions_repo, settings
    )
    return TestClient(app), missions_repo


def _register_and_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": "StrongPassword!123"},
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_evaluators_quiz_rubric_self_report_and_deferred_sandbox() -> None:
    quiz = DeterministicQuizEvaluator()
    q_cfg = {"pass_score": 50, "questions": [{"id": "q1", "correct": "a"}, {"id": "q2", "correct": "b"}]}
    fail_out = quiz.evaluate(payload={"answers": {"q1": "c", "q2": "d"}}, config=q_cfg)
    assert fail_out.evaluation_status == "failed"
    assert fail_out.score == 0.0
    assert all("correct" not in item for item in fail_out.feedback["question_results"])

    pass_out = quiz.evaluate(payload={"answers": {"q1": "a", "q2": "b"}}, config=q_cfg)
    assert pass_out.evaluation_status == "passed"
    assert pass_out.assignment_status == "verified"
    assert pass_out.evidence_level == "automated_verified"

    rubric = StructuredRubricEvaluator()
    r_cfg = {"pass_score": 70, "checklist": ["field_bounds", "custom_validator"]}
    r_out = rubric.evaluate(
        payload={
            "checklist_responses": {
                "field_bounds": "Annotated Field enforces ge=0 and le=100 bounds.",
                "custom_validator": "field_validator rejects invalid ISO country codes.",
            }
        },
        config=r_cfg,
    )
    assert r_out.evaluation_status == "passed"
    assert r_out.score == 100.0

    self_eval = SelfReportEvidenceEvaluator()
    with pytest.raises(InvalidSubmissionPayloadError):
        self_eval.evaluate(
            payload={"repo_url": "javascript:alert(1)", "summary": "Short"},
            config={"required_fields": ["repo_url", "summary"]},
        )
    s_out = self_eval.evaluate(
        payload={
            "repo_url": "https://github.com/example/webhook-api",
            "summary": "Implemented idempotent webhook API with pytest coverage.",
        },
        config={"required_fields": ["repo_url", "summary"]},
    )
    assert s_out.assignment_status == "self_completed"
    assert s_out.evaluation_status == "needs_review"
    assert s_out.evidence_level == "self_reported"

    sandbox = DeferredSandboxEvaluator()
    sb_out = sandbox.evaluate(
        payload={"code": "def two_sum(nums, target): return (0, 1)"},
        config={
            "language": "python",
            "hidden_tests": [{"input": {"nums": [2, 7], "target": 9}, "expected": [0, 1]}],
        },
    )
    assert sb_out.evaluation_status == "pending"
    assert sb_out.assignment_status == "submitted"
    assert sb_out.score is None
    assert sb_out.evidence_level is None


def test_planner_hybrid_allocation_midweek_and_difficulty_adaptation() -> None:
    repo = _InMemoryWeeklyMissionsRepo()
    templates = asyncio.run(repo.list_active_candidate_templates())
    wednesday = date(2026, 12, 16)  # ISO weekday 3
    monday, sunday = compute_iso_week_bounds(wednesday)
    assert monday == date(2026, 12, 14)
    assert sunday == date(2026, 12, 20)

    inputs = PlannerInputs(
        user_id=uuid.uuid4(),
        week_start=monday,
        today=wednesday,
        learning_mode="blended",
        daily_minutes=45,
        difficulty_preference="adaptive",
        preferred_role="Backend Engineer",
        experience_level="not_specified",
        confirmed_skill_ids={1},
        confirmed_skill_names={"Python"},
        market_demand_skill_ids=[11, 7, 1],
        selected_technology_ids=[repo.tech_pg],
        selected_technology_priorities={repo.tech_pg: 5},
        recent_completed_template_ids=set(),
        verified_count=0,
        avg_verified_score=None,
        failed_attempts_count=0,
        hybrid_personalized_ratio=0.60,
    )
    plan = build_weekly_plan(inputs=inputs, candidates=templates)
    assert plan.joined_midweek is True
    assert all(a.day_index >= 3 for a in plan.assignments)
    assert len({a.template.template_id for a in plan.assignments}) == len(plan.assignments)
    assert any(a.source_reason == "user_selected" for a in plan.assignments)

    # Difficulty upgrades only on genuine verified performance
    upgraded_inputs = replace(inputs, verified_count=3, avg_verified_score=90.0)
    assert determine_target_difficulty(upgraded_inputs) == "intermediate"


def test_preferences_taxonomy_and_catalogue_security() -> None:
    client, repo = _build_test_client()

    # Auth required
    assert client.get("/api/users/me/weekly-missions/taxonomy").status_code == 401

    headers = _register_and_headers(client, "learner1@example.com")

    tax_resp = client.get("/api/users/me/weekly-missions/taxonomy", headers=headers)
    assert tax_resp.status_code == 200
    assert len(tax_resp.json()["categories"]) == 3
    assert len(tax_resp.json()["technologies"]) == 3

    # Default preferences
    pref_resp = client.get("/api/users/me/weekly-missions/preferences", headers=headers)
    assert pref_resp.status_code == 200
    assert pref_resp.json()["learning_mode"] == "blended"
    assert pref_resp.json()["daily_minutes"] == 30

    # Reject unknown technology_id
    bad_pref = client.put(
        "/api/users/me/weekly-missions/preferences",
        headers=headers,
        json={
            "learning_mode": "custom",
            "daily_minutes": 45,
            "difficulty_preference": "adaptive",
            "selected_technologies": [{"technology_id": str(uuid.uuid4()), "priority": 3}],
        },
    )
    assert bad_pref.status_code == 400

    # Valid update
    ok_pref = client.put(
        "/api/users/me/weekly-missions/preferences",
        headers=headers,
        json={
            "learning_mode": "blended",
            "daily_minutes": 45,
            "difficulty_preference": "adaptive",
            "selected_technologies": [{"technology_id": str(repo.tech_pg), "priority": 5}],
        },
    )
    assert ok_pref.status_code == 200
    assert ok_pref.json()["selected_technologies"][0]["slug"] == "postgresql"

    # Catalogue & detail never leak evaluation_config or answer keys
    cat_resp = client.get(
        "/api/users/me/weekly-missions/catalogue?difficulty=beginner&page=1&page_size=10",
        headers=headers,
    )
    assert cat_resp.status_code == 200
    assert cat_resp.json()["total"] == 2
    assert "evaluation_config" not in cat_resp.text

    detail_resp = client.get(
        "/api/users/me/weekly-missions/catalogue/dsa-complexity-quiz",
        headers=headers,
    )
    assert detail_resp.status_code == 200
    detail_json = detail_resp.json()
    assert "evaluation_config" not in detail_json
    assert "questions" not in detail_json
    assert '"correct"' not in detail_resp.text
    assert "pass_score" not in detail_resp.text
    assert len(detail_json["quiz_questions"]) == 2
    assert detail_json["quiz_questions"][0]["prompt"] == "Average HashMap lookup complexity?"
    assert len(detail_json["quiz_questions"][0]["choices"]) == 3
    assert len(detail_json["quiz_questions"][1]["choices"]) == 2

    # Sanitizer handles variable question/choice counts without leaking keys
    extracted = extract_public_quiz_questions(
        "deterministic_quiz",
        {
            "pass_score": 80,
            "questions": [
                {
                    "id": "q2",
                    "order": 2,
                    "prompt": "Second",
                    "choices": [{"id": "x", "text": "X"}, {"id": "y", "text": "Y"}],
                    "correct": "x",
                },
                {
                    "id": "q1",
                    "order": 1,
                    "prompt": "First",
                    "choices": [{"id": "a", "text": "A"}],
                    "correct": "a",
                },
            ],
        },
    )
    assert [q.id for q in extracted] == ["q1", "q2"]
    assert "correct" not in extracted[0].model_dump()


def test_plan_submissions_retry_deferred_202_evidence_and_isolation(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.services.weekly_missions as wm_svc

    monkeypatch.setattr(wm_svc, "_today_utc", lambda: date(2026, 12, 14))
    client, _repo = _build_test_client()
    user_a_headers = _register_and_headers(client, "usera@example.com")
    user_b_headers = _register_and_headers(client, "userb@example.com")

    # Idempotent plan generation
    p1 = client.post("/api/users/me/weekly-missions/plan/generate", headers=user_a_headers)
    p2 = client.get("/api/users/me/weekly-missions/plan", headers=user_a_headers)
    assert p1.status_code == 200
    assert p2.status_code == 200
    assert p1.json()["plan_id"] == p2.json()["plan_id"]

    assignments = p1.json()["assignments"]
    quiz_assign = next(a for a in assignments if a["slug"] == "dsa-complexity-quiz")
    sandbox_assign = next(a for a in assignments if a["evaluation_mode"] == "deferred_sandbox")
    rubric_assign = next(a for a in assignments if a["evaluation_mode"] == "structured_rubric")

    # Cross-user isolation: User B cannot view, skip, or submit User A's assignment
    assert (
        client.get(
            f"/api/users/me/weekly-missions/assignments/{quiz_assign['assignment_id']}",
            headers=user_b_headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/users/me/weekly-missions/assignments/{quiz_assign['assignment_id']}/skip",
            headers=user_b_headers,
        ).status_code
        == 404
    )

    # Assignment detail exposes quiz_questions without answer keys
    assign_detail = client.get(
        f"/api/users/me/weekly-missions/assignments/{quiz_assign['assignment_id']}",
        headers=user_a_headers,
    )
    assert assign_detail.status_code == 200
    assert len(assign_detail.json()["quiz_questions"]) == 2
    assert '"correct"' not in assign_detail.text

    # Incomplete quiz submission rejected with 422
    incomplete_sub = client.post(
        f"/api/users/me/weekly-missions/assignments/{quiz_assign['assignment_id']}/submissions",
        headers=user_a_headers,
        json={"submission_type": "quiz", "payload": {"answers": {"q1": "b"}}},
    )
    assert incomplete_sub.status_code == 422

    # Attempt 1: failed quiz -> retry allowed
    fail_sub = client.post(
        f"/api/users/me/weekly-missions/assignments/{quiz_assign['assignment_id']}/submissions",
        headers=user_a_headers,
        json={"submission_type": "quiz", "payload": {"answers": {"q1": "z", "q2": "z"}}},
    )
    assert fail_sub.status_code == 201
    assert fail_sub.json()["submission"]["attempt_number"] == 1
    assert fail_sub.json()["submission"]["evaluation_status"] == "failed"
    assert fail_sub.json()["assignment_status"] == "in_progress"
    assert fail_sub.json()["evidence_recorded"] is False

    # Attempt 2: passed quiz -> verified + automated_verified evidence
    pass_sub = client.post(
        f"/api/users/me/weekly-missions/assignments/{quiz_assign['assignment_id']}/submissions",
        headers=user_a_headers,
        json={"submission_type": "quiz", "payload": {"answers": {"q1": "b", "q2": "c"}}},
    )
    assert pass_sub.status_code == 201
    assert pass_sub.json()["submission"]["attempt_number"] == 2
    assert pass_sub.json()["submission"]["evaluation_status"] == "passed"
    assert pass_sub.json()["assignment_status"] == "verified"
    assert pass_sub.json()["evidence_recorded"] is True
    assert pass_sub.json()["evidence_level"] == "automated_verified"

    # Cannot submit again once verified
    re_sub = client.post(
        f"/api/users/me/weekly-missions/assignments/{quiz_assign['assignment_id']}/submissions",
        headers=user_a_headers,
        json={"submission_type": "quiz", "payload": {"answers": {"q1": "b", "q2": "c"}}},
    )
    assert re_sub.status_code == 409

    # Deferred sandbox returns 202 Accepted and pending status
    sb_sub = client.post(
        f"/api/users/me/weekly-missions/assignments/{sandbox_assign['assignment_id']}/submissions",
        headers=user_a_headers,
        json={"submission_type": "code", "payload": {"code": "def two_sum(a, b): return (0, 1)"}},
    )
    assert sb_sub.status_code == 202
    assert sb_sub.json()["submission"]["evaluation_status"] == "pending"
    assert sb_sub.json()["assignment_status"] == "submitted"
    assert sb_sub.json()["evidence_recorded"] is False

    # Skip rubric assignment -> cannot submit afterwards
    skip_resp = client.post(
        f"/api/users/me/weekly-missions/assignments/{rubric_assign['assignment_id']}/skip",
        headers=user_a_headers,
    )
    assert skip_resp.status_code == 200
    assert skip_resp.json()["status"] == "skipped"

    skipped_sub = client.post(
        f"/api/users/me/weekly-missions/assignments/{rubric_assign['assignment_id']}/submissions",
        headers=user_a_headers,
        json={
            "submission_type": "design_doc",
            "payload": {"checklist_responses": {"field_bounds": "Enforces numeric bounds"}},
        },
    )
    assert skipped_sub.status_code == 409

    # Skill evidence & summary
    ev_resp = client.get("/api/users/me/weekly-missions/skill-evidence", headers=user_a_headers)
    assert ev_resp.status_code == 200
    assert ev_resp.json()["total_verified_evidence"] == 1
    assert ev_resp.json()["demonstrated_skills"][0]["proficiency_signal"] == "practiced"

    # User B has zero evidence
    ev_b = client.get("/api/users/me/weekly-missions/skill-evidence", headers=user_b_headers)
    assert ev_b.status_code == 200
    assert ev_b.json()["total_verified_evidence"] == 0

    summary = client.get("/api/users/me/weekly-missions/summary", headers=user_a_headers)
    assert summary.status_code == 200
    assert summary.json()["verified_count"] == 1
    assert summary.json()["skipped_count"] == 1
    assert summary.json()["submitted_pending_count"] == 1


def test_weekly_missions_repository_di_and_transaction_rollback() -> None:
    assert issubclass(WeeklyMissionsRepository, BaseRepository)
    with pytest.raises(TypeError):
        WeeklyMissionsRepository()  # type: ignore[call-arg]

    # Verify transaction rollback propagates cleanly on DB failure
    mock_conn = MagicMock()
    mock_tx = MagicMock()
    mock_tx.__aenter__ = AsyncMock(return_value=None)
    mock_tx.__aexit__ = AsyncMock(return_value=False)
    mock_conn.transaction.return_value = mock_tx

    mock_cur = MagicMock()
    mock_cur.__aenter__ = AsyncMock(return_value=mock_cur)
    mock_cur.__aexit__ = AsyncMock(return_value=False)
    mock_cur.execute = AsyncMock(side_effect=RuntimeError("simulated constraint failure"))
    mock_conn.cursor.return_value = mock_cur

    repo = WeeklyMissionsRepository(mock_conn)
    with pytest.raises(RuntimeError, match="simulated constraint failure"):
        asyncio.run(
            repo.upsert_user_preferences_and_technologies(
                user_id=uuid.uuid4(),
                learning_mode="blended",
                daily_minutes=30,
                difficulty_preference="adaptive",
                selected_technologies=[],
            )
        )
    mock_tx.__aexit__.assert_awaited_once()

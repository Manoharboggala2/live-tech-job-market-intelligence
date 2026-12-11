"""Deterministic skill-matching & skill-gap intelligence service (Phase 30.4)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from app.models.skill_match import (
    JobSkillMatchCard,
    JobSkillMatchDetailResponse,
    JobSkillMatchListResponse,
    MissingSkillGapItem,
    SkillMatchSummaryResponse,
    SkillRefItem,
)
from app.repositories.skill_match import SkillMatchRepository


class SkillMatchJobNotFoundError(Exception):
    """Raised when the requested active job posting does not exist."""


@dataclass(frozen=True)
class SkillMatchComputation:
    match_percentage: float
    matched_count: int
    total_required_skills: int
    has_skill_requirements: bool
    matching_skills: list[SkillRefItem]
    missing_required_skills: list[SkillRefItem]
    additional_matching_skills: list[SkillRefItem]


def compute_skill_match(
    *,
    confirmed_user_skills: list[dict[str, Any]],
    job_required_skills: list[dict[str, Any]],
) -> SkillMatchComputation:
    """Compute deterministic, deduplicated skill-match breakdown.

    Formula:
        match_percentage = round((matched_required_skills / total_required_skills) * 100, 1)
        Returns 0.0 when total_required_skills == 0.
    """
    user_by_id: dict[int, SkillRefItem] = {}
    for row in confirmed_user_skills:
        sid = int(row["skill_id"])
        if sid not in user_by_id:
            user_by_id[sid] = SkillRefItem(
                skill_id=sid,
                name=row["name"],
                category=row.get("category"),
            )

    req_by_id: dict[int, SkillRefItem] = {}
    for row in job_required_skills:
        sid = int(row["skill_id"])
        if sid not in req_by_id:
            req_by_id[sid] = SkillRefItem(
                skill_id=sid,
                name=row["name"],
                category=row.get("category"),
            )

    matching = sorted(
        (item for sid, item in req_by_id.items() if sid in user_by_id),
        key=lambda x: x.name.lower(),
    )
    missing = sorted(
        (item for sid, item in req_by_id.items() if sid not in user_by_id),
        key=lambda x: x.name.lower(),
    )
    additional = sorted(
        (item for sid, item in user_by_id.items() if sid not in req_by_id),
        key=lambda x: x.name.lower(),
    )

    total_req = len(req_by_id)
    matched_count = len(matching)
    pct = round((matched_count / total_req) * 100.0, 1) if total_req > 0 else 0.0

    return SkillMatchComputation(
        match_percentage=pct,
        matched_count=matched_count,
        total_required_skills=total_req,
        has_skill_requirements=total_req > 0,
        matching_skills=matching,
        missing_required_skills=missing,
        additional_matching_skills=additional,
    )


class SkillMatchService:
    """Coordinates user-confirmed skill matching against active job postings."""

    def __init__(self, repo: SkillMatchRepository) -> None:
        self._repo = repo

    async def get_summary(self, user_id: str) -> SkillMatchSummaryResponse:
        confirmed = await self._repo.get_confirmed_user_skills(user_id)
        pending_count = await self._repo.get_pending_review_count(user_id)
        confirmed_ids = sorted({int(r["skill_id"]) for r in confirmed})

        metrics = await self._repo.get_summary_metrics(
            user_id=user_id, confirmed_skill_ids=confirmed_ids
        )
        return SkillMatchSummaryResponse(
            confirmed_skills_count=len(confirmed_ids),
            pending_review_skills_count=pending_count,
            confirmed_skills=[
                SkillRefItem(
                    skill_id=int(r["skill_id"]),
                    name=r["name"],
                    category=r.get("category"),
                )
                for r in confirmed
            ],
            total_active_jobs=metrics["total_active_jobs"],
            jobs_with_skills_count=metrics["jobs_with_skills_count"],
            matching_jobs_count=metrics["matching_jobs_count"],
            strong_matches_count=metrics["strong_matches_count"],
            average_match_percentage=metrics["average_match_percentage"],
            top_missing_skills=[
                MissingSkillGapItem(
                    skill_id=int(m["skill_id"]),
                    name=m["name"],
                    category=m.get("category"),
                    missing_in_jobs_count=int(m["missing_in_jobs_count"]),
                )
                for m in metrics["top_missing_skills"]
            ],
        )

    async def list_matched_jobs(
        self,
        *,
        user_id: str,
        country: str | None = None,
        experience_level: str | None = None,
        min_match: float = 0.0,
        sort: str = "match_desc",
        page: int = 1,
        page_size: int = 20,
    ) -> JobSkillMatchListResponse:
        confirmed = await self._repo.get_confirmed_user_skills(user_id)
        confirmed_ids = sorted({int(r["skill_id"]) for r in confirmed})

        rows, total, skills_by_job = await self._repo.list_matched_jobs(
            confirmed_skill_ids=confirmed_ids,
            country=country,
            experience_level=experience_level,
            min_match=min_match,
            sort=sort,
            page=page,
            page_size=page_size,
        )

        cards: list[JobSkillMatchCard] = []
        for row in rows:
            jid = int(row["job_id"])
            comp = compute_skill_match(
                confirmed_user_skills=confirmed,
                job_required_skills=skills_by_job.get(jid, []),
            )
            cards.append(
                JobSkillMatchCard(
                    job_id=jid,
                    title=row["title"],
                    company_name=row["company_name"],
                    location_label=row["location_label"],
                    country_code=row["country_code"],
                    work_mode=row["work_mode"],
                    employment_type=row["employment_type"],
                    experience_level=row["experience_level"],
                    posted_date=row.get("posted_date"),
                    job_url=row.get("job_url"),
                    match_percentage=comp.match_percentage,
                    matched_count=comp.matched_count,
                    total_required_skills=comp.total_required_skills,
                    has_skill_requirements=comp.has_skill_requirements,
                    matching_skills=comp.matching_skills,
                    missing_required_skills=comp.missing_required_skills,
                )
            )

        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return JobSkillMatchListResponse(
            items=cards,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            confirmed_skills_count=len(confirmed_ids),
        )

    async def get_job_skill_match(
        self, *, user_id: str, job_id: int
    ) -> JobSkillMatchDetailResponse:
        job = await self._repo.get_active_job_detail(job_id)
        if job is None:
            raise SkillMatchJobNotFoundError("Active job posting not found.")

        confirmed = await self._repo.get_confirmed_user_skills(user_id)
        skills_map = await self._repo.get_skills_for_jobs([job_id])
        comp = compute_skill_match(
            confirmed_user_skills=confirmed,
            job_required_skills=skills_map.get(job_id, []),
        )

        return JobSkillMatchDetailResponse(
            job_id=int(job["job_id"]),
            title=job["title"],
            company_name=job["company_name"],
            location_label=job["location_label"],
            country_code=job["country_code"],
            work_mode=job["work_mode"],
            employment_type=job["employment_type"],
            experience_level=job["experience_level"],
            posted_date=job.get("posted_date"),
            job_url=job.get("job_url"),
            description=job.get("description"),
            match_percentage=comp.match_percentage,
            matched_count=comp.matched_count,
            total_required_skills=comp.total_required_skills,
            has_skill_requirements=comp.has_skill_requirements,
            matching_skills=comp.matching_skills,
            missing_required_skills=comp.missing_required_skills,
            additional_matching_skills=comp.additional_matching_skills,
            suggested_skills_to_learn=list(comp.missing_required_skills),
        )

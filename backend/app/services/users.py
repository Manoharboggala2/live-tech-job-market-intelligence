"""Business logic for Phase 30.2.2 user profile & skills management."""

from __future__ import annotations

from typing import Any

from app.models.users import (
    CanonicalSkillItem,
    UpdateUserSkillsRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
    UserSkillItem,
    UserSkillsResponse,
)
from app.repositories.users import UsersRepository


class ProfileNotFoundError(Exception):
    """Raised when the authenticated user's profile record cannot be found."""


class SkillValidationError(Exception):
    """Raised when skill selection contains duplicates or unknown skill IDs."""


class AccountDeletionConfirmationError(Exception):
    """Raised when account deletion confirmation does not match the user."""


def derive_experience_level(years: float | None) -> str:
    if years is None:
        return "not_specified"
    if years <= 0:
        return "fresher"
    if years < 3:
        return "junior"
    if years <= 5:
        return "mid"
    return "senior"


def compute_profile_completion(row: dict[str, Any]) -> int:
    checks = [
        bool(row.get("full_name")),
        bool(row.get("phone_number")),
        bool(row.get("location")),
        bool(row.get("country")),
        bool(row.get("headline")),
        row.get("years_of_experience") is not None,
        bool(row.get("current_job_title")),
        bool(row.get("preferred_job_title")),
        bool(row.get("summary")),
        bool(row.get("linkedin_url") or row.get("github_url") or row.get("portfolio_url")),
    ]
    return int(round((sum(1 for ok in checks if ok) / len(checks)) * 100))


def _to_profile_response(row: dict[str, Any]) -> UserProfileResponse:
    years = row.get("years_of_experience")
    return UserProfileResponse(
        user_id=str(row["user_id"]),
        email=row["email"],
        full_name=row.get("full_name"),
        phone_number=row.get("phone_number"),
        location=row.get("location"),
        country=row.get("country"),
        headline=row.get("headline"),
        years_of_experience=float(years) if years is not None else None,
        experience_level=row.get("experience_level") or "not_specified",
        current_job_title=row.get("current_job_title"),
        preferred_job_title=row.get("preferred_job_title"),
        preferred_work_mode=row.get("preferred_work_mode") or "unknown",
        linkedin_url=row.get("linkedin_url"),
        github_url=row.get("github_url"),
        portfolio_url=row.get("portfolio_url"),
        summary=row.get("summary"),
        completion_percentage=compute_profile_completion(row),
        updated_at=row.get("updated_at"),
    )


def _to_user_skill_item(row: dict[str, Any]) -> UserSkillItem:
    conf = row.get("confidence")
    return UserSkillItem(
        user_skill_id=str(row["user_skill_id"]),
        skill_id=int(row["skill_id"]),
        name=row["name"],
        category=row.get("category"),
        source=row["source"],
        status=row["status"],
        confidence=float(conf) if conf is not None else None,
        updated_at=row.get("updated_at"),
    )


class UsersService:
    """Orchestrates user profile, skills, and account deletion operations."""

    def __init__(self, repo: UsersRepository) -> None:
        self._repo = repo

    async def get_profile(self, user_id: str) -> UserProfileResponse:
        row = await self._repo.get_user_profile(user_id)
        if row is None:
            raise ProfileNotFoundError("User profile not found.")
        return _to_profile_response(row)

    async def update_profile(
        self,
        *,
        user_id: str,
        payload: UserProfileUpdateRequest,
    ) -> UserProfileResponse:
        existing = await self._repo.get_user_profile(user_id)
        if existing is None:
            raise ProfileNotFoundError("User profile not found.")

        exp_level = payload.experience_level
        if exp_level is None:
            if payload.years_of_experience is not None:
                exp_level = derive_experience_level(payload.years_of_experience)
            else:
                exp_level = existing.get("experience_level") or "not_specified"

        work_mode = payload.preferred_work_mode or existing.get("preferred_work_mode") or "unknown"

        updated = await self._repo.upsert_user_profile(
            user_id=user_id,
            full_name=payload.full_name,
            phone_number=payload.phone_number,
            location=payload.location,
            country=payload.country,
            headline=payload.headline,
            years_of_experience=payload.years_of_experience,
            experience_level=exp_level,
            current_job_title=payload.current_job_title,
            preferred_job_title=payload.preferred_job_title,
            preferred_work_mode=work_mode,
            linkedin_url=payload.linkedin_url,
            github_url=payload.github_url,
            portfolio_url=payload.portfolio_url,
            summary=payload.summary,
        )
        if updated is None:
            raise ProfileNotFoundError("User profile not found.")
        return _to_profile_response(updated)

    async def get_skills(self, user_id: str) -> UserSkillsResponse:
        user_rows = await self._repo.list_user_skills(user_id)
        canonical_rows = await self._repo.list_canonical_skills()
        return UserSkillsResponse(
            skills=[_to_user_skill_item(r) for r in user_rows],
            canonical_skills=[
                CanonicalSkillItem(
                    skill_id=int(c["skill_id"]),
                    name=c["name"],
                    category=c.get("category"),
                )
                for c in canonical_rows
            ],
        )

    async def update_skills(
        self,
        *,
        user_id: str,
        payload: UpdateUserSkillsRequest,
    ) -> UserSkillsResponse:
        seen_ids: set[int] = set()
        selections: list[tuple[int, str]] = []
        for item in payload.skills:
            if item.skill_id in seen_ids:
                raise SkillValidationError("Duplicate skill_id values are not allowed.")
            seen_ids.add(item.skill_id)
            selections.append((item.skill_id, item.status))

        if seen_ids:
            existing_ids = await self._repo.find_existing_skill_ids(list(seen_ids))
            missing = seen_ids - existing_ids
            if missing:
                raise SkillValidationError("One or more selected skills do not exist.")

        user_rows = await self._repo.replace_user_added_skills(
            user_id=user_id,
            selections=selections,
        )
        canonical_rows = await self._repo.list_canonical_skills()
        return UserSkillsResponse(
            skills=[_to_user_skill_item(r) for r in user_rows],
            canonical_skills=[
                CanonicalSkillItem(
                    skill_id=int(c["skill_id"]),
                    name=c["name"],
                    category=c.get("category"),
                )
                for c in canonical_rows
            ],
        )

    async def delete_account(
        self,
        *,
        user_id: str,
        user_email: str,
        confirm_email: str,
    ) -> None:
        if confirm_email.strip().lower() != user_email.strip().lower():
            raise AccountDeletionConfirmationError(
                "Confirmation email does not match your account email."
            )
        deleted = await self._repo.delete_user_account(user_id)
        if not deleted:
            raise ProfileNotFoundError("User account not found.")

"""Authentication service implementing registration, login, rotation, replay detection, and logout."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from psycopg.errors import UniqueViolation

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models.auth import AuthTokenResponse, UserResponse
from app.repositories.auth import AuthRepository

logger = logging.getLogger(__name__)


class DuplicateEmailError(Exception):
    """Raised when attempting to register an email that already exists."""


class InvalidCredentialsError(Exception):
    """Raised on invalid login email/password or inactive account."""


class InvalidTokenError(Exception):
    """Raised on invalid, expired, or revoked access/refresh tokens."""


class SessionReplayDetectedError(InvalidTokenError):
    """Raised when an already-revoked refresh token is reused (replay attack)."""


def _to_user_response(row: dict[str, Any]) -> UserResponse:
    return UserResponse(
        user_id=str(row["user_id"]),
        email=row["email"],
        full_name=row.get("full_name"),
        is_active=bool(row["is_active"]),
        email_verified=bool(row["email_verified"]),
        created_at=row["created_at"],
        last_login_at=row.get("last_login_at"),
    )


class AuthService:
    """Coordinates Argon2id hashing, JWT issuance, and refresh-token rotation."""

    def __init__(self, repo: AuthRepository, settings: Settings) -> None:
        self._repo = repo
        self._settings = settings

    async def register(
        self,
        *,
        email: str,
        password: str,
        full_name: str | None = None,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[AuthTokenResponse, str]:
        existing = await self._repo.get_user_by_email(email)
        if existing is not None:
            raise DuplicateEmailError("An account with this email already exists.")

        pw_hash = hash_password(password)
        try:
            user_row = await self._repo.create_user_with_profile(
                email=email,
                password_hash=pw_hash,
                full_name=full_name,
            )
        except UniqueViolation as exc:
            raise DuplicateEmailError("An account with this email already exists.") from exc

        raw_refresh = generate_refresh_token()
        refresh_exp = datetime.now(timezone.utc) + timedelta(
            days=self._settings.jwt_refresh_ttl_days
        )
        await self._repo.create_session(
            user_id=str(user_row["user_id"]),
            refresh_token_hash=hash_refresh_token(raw_refresh),
            expires_at=refresh_exp,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        access_token, expires_in = create_access_token(
            user_id=str(user_row["user_id"]),
            email=user_row["email"],
            settings=self._settings,
        )
        return (
            AuthTokenResponse(
                access_token=access_token,
                expires_in=expires_in,
                user=_to_user_response(user_row),
            ),
            raw_refresh,
        )

    async def login(
        self,
        *,
        email: str,
        password: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[AuthTokenResponse, str]:
        user_row = await self._repo.get_user_by_email(email)
        if user_row is None or not verify_password(password, user_row.get("password_hash", "")):
            raise InvalidCredentialsError("Invalid email or password.")
        if not user_row.get("is_active", False):
            raise InvalidCredentialsError("Invalid email or password.")

        await self._repo.update_last_login(str(user_row["user_id"]))
        raw_refresh = generate_refresh_token()
        refresh_exp = datetime.now(timezone.utc) + timedelta(
            days=self._settings.jwt_refresh_ttl_days
        )
        await self._repo.create_session(
            user_id=str(user_row["user_id"]),
            refresh_token_hash=hash_refresh_token(raw_refresh),
            expires_at=refresh_exp,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        access_token, expires_in = create_access_token(
            user_id=str(user_row["user_id"]),
            email=user_row["email"],
            settings=self._settings,
        )
        return (
            AuthTokenResponse(
                access_token=access_token,
                expires_in=expires_in,
                user=_to_user_response(user_row),
            ),
            raw_refresh,
        )

    async def refresh(
        self,
        *,
        raw_refresh_token: str | None,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[AuthTokenResponse, str]:
        if not raw_refresh_token or not raw_refresh_token.strip():
            raise InvalidTokenError("Refresh token is missing.")

        token_hash = hash_refresh_token(raw_refresh_token.strip())
        session = await self._repo.get_session_by_token_hash(token_hash)
        if session is None:
            raise InvalidTokenError("Invalid or expired session.")

        if session.get("revoked_at") is not None:
            # Replay detection: revoke all active sessions for this user immediately
            await self._repo.revoke_all_user_sessions(str(session["user_id"]))
            logger.warning(
                "Refresh token replay detected; revoked all sessions for user_id=%s",
                session["user_id"],
            )
            raise SessionReplayDetectedError("Invalid or expired session.")

        now = datetime.now(timezone.utc)
        if session["expires_at"] <= now:
            await self._repo.revoke_session_by_token_hash(token_hash)
            raise InvalidTokenError("Invalid or expired session.")

        user_row = await self._repo.get_user_by_id(str(session["user_id"]))
        if user_row is None or not user_row.get("is_active", False):
            raise InvalidTokenError("Invalid or expired session.")

        new_raw_refresh = generate_refresh_token()
        new_exp = now + timedelta(days=self._settings.jwt_refresh_ttl_days)
        await self._repo.rotate_session(
            old_session_id=str(session["session_id"]),
            user_id=str(session["user_id"]),
            new_token_hash=hash_refresh_token(new_raw_refresh),
            new_expires_at=new_exp,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        access_token, expires_in = create_access_token(
            user_id=str(user_row["user_id"]),
            email=user_row["email"],
            settings=self._settings,
        )
        return (
            AuthTokenResponse(
                access_token=access_token,
                expires_in=expires_in,
                user=_to_user_response(user_row),
            ),
            new_raw_refresh,
        )

    async def logout(self, *, raw_refresh_token: str | None) -> None:
        if not raw_refresh_token or not raw_refresh_token.strip():
            return
        await self._repo.revoke_session_by_token_hash(
            hash_refresh_token(raw_refresh_token.strip())
        )

    async def get_current_user(self, access_token: str) -> UserResponse:
        try:
            payload = decode_access_token(access_token, self._settings)
        except jwt.PyJWTError as exc:
            raise InvalidTokenError("Invalid or expired access token.") from exc

        user_id = str(payload.get("sub") or "")
        if not user_id:
            raise InvalidTokenError("Invalid or expired access token.")

        user_row = await self._repo.get_user_by_id(user_id)
        if user_row is None or not user_row.get("is_active", False):
            raise InvalidTokenError("Invalid or expired access token.")
        return _to_user_response(user_row)

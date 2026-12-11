"""Argon2id password hashing, PyJWT access tokens, refresh token hashing, and rate limiting."""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import Settings

_PASSWORD_HASHER = PasswordHasher()
_DEV_FALLBACK_SECRET = secrets.token_urlsafe(48)


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    if not password or not password_hash:
        return False
    try:
        return bool(_PASSWORD_HASHER.verify(password_hash, password))
    except (VerifyMismatchError, InvalidHashError):
        return False


def generate_refresh_token() -> str:
    """Generate a high-entropy opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Return deterministic SHA-256 hex digest for storing refresh tokens safely."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _resolve_jwt_secret(settings: Settings) -> str:
    if settings.jwt_secret_key is not None:
        secret = settings.jwt_secret_key.get_secret_value().strip()
        if secret:
            return secret
    if settings.app_env.lower() == "production":
        raise RuntimeError("JWT_SECRET_KEY must be configured in production.")
    return _DEV_FALLBACK_SECRET


def create_access_token(
    *,
    user_id: str,
    email: str,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    """Create a short-lived HS256 JWT access token and return (token, ttl_seconds)."""
    now = datetime.now(timezone.utc)
    delta = expires_delta or timedelta(minutes=settings.jwt_access_ttl_minutes)
    exp = now + delta
    payload = {
        "sub": user_id,
        "email": email,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": uuid.uuid4().hex,
    }
    token = jwt.encode(payload, _resolve_jwt_secret(settings), algorithm="HS256")
    return token, max(1, int(delta.total_seconds()))


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Decode and validate an access JWT, raising jwt.PyJWTError on invalid/expired tokens."""
    payload = jwt.decode(
        token,
        _resolve_jwt_secret(settings),
        algorithms=["HS256"],
        options={"require": ["sub", "exp", "iat", "type"]},
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type.")
    return payload


class SlidingWindowRateLimiter:
    """Thread-safe in-memory rate limiter for auth endpoints."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(self, key: str, *, max_attempts: int, window_seconds: int) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_attempts:
                return False
            q.append(now)
            return True

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()


auth_rate_limiter = SlidingWindowRateLimiter()

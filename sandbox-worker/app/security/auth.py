"""Service-to-service Bearer and optional HMAC authentication for sandbox worker."""

from __future__ import annotations

import hashlib
import hmac
import time

from fastapi import Header, HTTPException, Request, status

from app.config import get_worker_settings


async def require_worker_auth(
    request: Request,
    authorization: str | None = Header(default=None),
    x_sandbox_timestamp: str | None = Header(default=None),
    x_sandbox_signature: str | None = Header(default=None),
) -> None:
    """Authenticate backend-to-worker requests using constant-time comparisons."""
    settings = get_worker_settings()
    expected_key = settings.sandbox_api_key.get_secret_value().strip()
    if not expected_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Sandbox worker authentication key is not configured.",
        )

    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header.",
        )

    presented = authorization[7:].strip()
    if not hmac.compare_digest(presented.encode("utf-8"), expected_key.encode("utf-8")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid sandbox credentials.",
        )

    # Optional HMAC-SHA256 replay-protected request signature
    hmac_secret = (
        settings.sandbox_hmac_secret.get_secret_value().strip()
        if settings.sandbox_hmac_secret is not None
        else ""
    )
    if hmac_secret:
        if not x_sandbox_timestamp or not x_sandbox_signature:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing request signature headers.",
            )
        try:
            ts = int(x_sandbox_timestamp)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid signature timestamp.",
            ) from exc
        if abs(int(time.time()) - ts) > 300:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Expired request signature.",
            )
        body = await request.body()
        msg = f"{x_sandbox_timestamp}.".encode("utf-8") + body
        expected_sig = hmac.new(hmac_secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(x_sandbox_signature.lower(), expected_sig.lower()):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid request signature.",
            )

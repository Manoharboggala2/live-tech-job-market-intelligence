"""FastAPI authentication router for Phase 30.2.1."""

from __future__ import annotations

import logging
from typing import AsyncIterator

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status

from app.core.config import Settings, get_settings
from app.core.database import DatabaseUnavailableError, db_manager
from app.core.security import auth_rate_limiter
from app.models.auth import (
    AuthTokenResponse,
    LoginRequest,
    LogoutResponse,
    RefreshRequest,
    RegisterRequest,
    UserResponse,
)
from app.repositories.auth import AuthRepository
from app.services.auth import (
    AuthService,
    DuplicateEmailError,
    InvalidCredentialsError,
    InvalidTokenError,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])


async def get_auth_service() -> AsyncIterator[AuthService]:
    settings = get_settings()
    async with db_manager.connection() as conn:
        yield AuthService(AuthRepository(conn), settings)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _enforce_rate_limit(request: Request, action: str, settings: Settings) -> None:
    key = f"{action}:{_client_ip(request)}"
    allowed = auth_rate_limiter.check_and_record(
        key,
        max_attempts=settings.auth_rate_limit_max_attempts,
        window_seconds=settings.auth_rate_limit_window_seconds,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please try again shortly.",
        )


def _set_refresh_cookie(response: Response, raw_token: str, settings: Settings) -> None:
    is_secure = (
        settings.auth_cookie_secure
        if settings.auth_cookie_secure is not None
        else settings.app_env.lower() == "production"
    )
    # Browsers reject SameSite=None without Secure=True
    samesite = settings.auth_cookie_samesite if is_secure else "lax"
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=raw_token,
        max_age=settings.jwt_refresh_ttl_days * 86400,
        httponly=True,
        secure=is_secure,
        samesite=samesite,
        path="/api/auth",
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    is_secure = (
        settings.auth_cookie_secure
        if settings.auth_cookie_secure is not None
        else settings.app_env.lower() == "production"
    )
    samesite = settings.auth_cookie_samesite if is_secure else "lax"
    response.delete_cookie(
        key=settings.auth_cookie_name,
        path="/api/auth",
        httponly=True,
        secure=is_secure,
        samesite=samesite,
    )


def _extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return parts[1].strip()


async def _authenticate_with_service(service: AuthService, token: str) -> UserResponse:
    try:
        return await service.get_current_user(token)
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


async def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None),
) -> UserResponse:
    """Authenticate bearer token and release the pooled DB connection before the route runs."""
    token = _extract_bearer_token(authorization)
    override = request.app.dependency_overrides.get(get_auth_service)
    if override is not None:
        service = override()
        if hasattr(service, "__await__"):
            service = await service
        return await _authenticate_with_service(service, token)

    settings = get_settings()
    async with db_manager.connection() as conn:
        service = AuthService(AuthRepository(conn), settings)
        return await _authenticate_with_service(service, token)


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> AuthTokenResponse:
    settings = get_settings()
    _enforce_rate_limit(request, "register", settings)
    try:
        token_resp, raw_refresh = await service.register(
            email=body.email,
            password=body.password,
            full_name=body.full_name,
            user_agent=request.headers.get("User-Agent"),
            ip_address=_client_ip(request),
        )
    except DuplicateEmailError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc
    except DatabaseUnavailableError:
        raise
    _set_refresh_cookie(response, raw_refresh, settings)
    return token_resp


@router.post("/login", response_model=AuthTokenResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> AuthTokenResponse:
    settings = get_settings()
    _enforce_rate_limit(request, "login", settings)
    try:
        token_resp, raw_refresh = await service.login(
            email=body.email,
            password=body.password,
            user_agent=request.headers.get("User-Agent"),
            ip_address=_client_ip(request),
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        ) from exc
    _set_refresh_cookie(response, raw_refresh, settings)
    return token_resp


@router.post("/refresh", response_model=AuthTokenResponse)
async def refresh(
    request: Request,
    response: Response,
    body: RefreshRequest | None = None,
    service: AuthService = Depends(get_auth_service),
) -> AuthTokenResponse:
    settings = get_settings()
    raw_token = request.cookies.get(settings.auth_cookie_name) or (
        body.refresh_token if body else None
    )
    try:
        token_resp, new_raw_refresh = await service.refresh(
            raw_refresh_token=raw_token,
            user_agent=request.headers.get("User-Agent"),
            ip_address=_client_ip(request),
        )
    except InvalidTokenError as exc:
        _clear_refresh_cookie(response, settings)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        ) from exc
    _set_refresh_cookie(response, new_raw_refresh, settings)
    return token_resp


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    request: Request,
    response: Response,
    body: RefreshRequest | None = None,
    service: AuthService = Depends(get_auth_service),
) -> LogoutResponse:
    settings = get_settings()
    raw_token = request.cookies.get(settings.auth_cookie_name) or (
        body.refresh_token if body else None
    )
    await service.logout(raw_refresh_token=raw_token)
    _clear_refresh_cookie(response, settings)
    return LogoutResponse()


@router.get("/me", response_model=UserResponse)
async def me(current_user: UserResponse = Depends(get_current_user)) -> UserResponse:
    return current_user

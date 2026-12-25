"""Authentication endpoints (JWT access token + rotating refresh token in cookies)."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.deps import ACCESS_COOKIE, REFRESH_COOKIE, get_current_user
from app.models import User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    UpdateMeRequest,
    UserOut,
)
from app.security import create_access_token
from app.services import auth_service
from app.services.rate_limit import clear_window, reserve

router = APIRouter(prefix="/auth", tags=["auth"])

ACCESS_PATH = "/api"
REFRESH_PATH = "/api/auth"


def _client(request: Request) -> tuple[str | None, str | None]:
    user_agent = request.headers.get("user-agent")
    ip = request.client.host if request.client else None
    return user_agent, ip


def _rate_key(email: str, ip: str | None) -> str:
    return f"{auth_service.normalise_email(email)}|{ip or 'unknown'}"


def set_auth_cookies(response: Response, access: str, refresh: str, settings: Settings) -> None:
    common = {
        "httponly": True,
        "samesite": settings.cookie_samesite,
        "secure": settings.cookie_secure,
    }
    response.set_cookie(
        ACCESS_COOKIE,
        access,
        max_age=settings.access_token_ttl_minutes * 60,
        path=ACCESS_PATH,
        **common,
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh,
        max_age=settings.refresh_token_ttl_days * 24 * 3600,
        path=REFRESH_PATH,
        **common,
    )


def clear_auth_cookies(response: Response, settings: Settings) -> None:
    common = {
        "httponly": True,
        "samesite": settings.cookie_samesite,
        "secure": settings.cookie_secure,
    }
    response.delete_cookie(ACCESS_COOKIE, path=ACCESS_PATH, **common)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH, **common)


def _start_session(db: Session, user: User, request: Request, response: Response, settings) -> None:
    user_agent, ip = _client(request)
    refresh = auth_service.issue_refresh_token(db, user, user_agent=user_agent, ip=ip)
    set_auth_cookies(response, create_access_token(user.id), refresh, settings)


@router.post(
    "/register",
    status_code=201,
    response_model=UserOut,
    summary="Create an account and start a session",
)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    _, ip = _client(request)
    reserve(db, f"signup:{ip}", settings.registrations_per_hour, 3600, "Too many registrations.")
    db.commit()
    user = auth_service.register(db, payload)
    _start_session(db, user, request, response, settings)
    return user


@router.post("/login", response_model=UserOut, summary="Exchange credentials for a session")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    _, ip = _client(request)
    reserve(
        db,
        f"login-ip:{ip}",
        settings.login_requests_per_minute,
        60,
        "Too many login requests.",
        code="too_many_attempts",
    )
    key = reserve(
        db,
        f"login:{_rate_key(payload.email, ip)}",
        settings.login_rate_limit_attempts,
        settings.login_rate_limit_window_minutes * 60,
        "Too many login attempts.",
        code="too_many_attempts",
    )
    # Record the attempt before password verification so parallel requests cannot bypass it.
    db.commit()
    user = auth_service.authenticate(db, payload)
    clear_window(db, key)
    _start_session(db, user, request, response, settings)
    return user


@router.post("/refresh", status_code=204, summary="Rotate the refresh token")
def refresh(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    user_agent, ip = _client(request)
    user, new_refresh = auth_service.rotate_refresh_token(
        db,
        request.cookies.get(REFRESH_COOKIE),
        user_agent=user_agent,
        ip=ip,
    )
    out = Response(status_code=204)
    set_auth_cookies(out, create_access_token(user.id), new_refresh, settings)
    return out


@router.post("/logout", status_code=204, summary="Revoke the current refresh token")
def logout(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    auth_service.revoke_refresh_token(db, request.cookies.get(REFRESH_COOKIE))
    out = Response(status_code=204)
    clear_auth_cookies(out, settings)
    return out


@router.get("/me", response_model=UserOut, summary="Current user")
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.patch("/me", response_model=UserOut, summary="Update profile preferences")
def update_me(
    payload: UpdateMeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    changes = payload.model_dump(exclude_none=True)
    for field, value in changes.items():
        setattr(user, field, value)
    user.updated_at = datetime.now(UTC).replace(tzinfo=None)
    db.commit()
    db.refresh(user)
    return user


@router.post("/password/change", status_code=204, summary="Change password and end all sessions")
def change_password(
    payload: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    reserve(
        db,
        f"password:{user.id}",
        settings.login_rate_limit_attempts,
        settings.login_rate_limit_window_minutes * 60,
        "Too many password change attempts.",
    )
    db.commit()
    auth_service.change_password(
        db,
        user,
        current_password=payload.current_password,
        new_password=payload.new_password,
    )
    out = Response(status_code=204)
    clear_auth_cookies(out, settings)
    return out

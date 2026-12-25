from typing import Optional, Set, Tuple
from urllib.parse import urlparse
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from backend.app.core.config import settings, validate_frontend_base_url
from backend.app.db import models
from backend.app.db.session import get_db
from backend.app.services.auth_service import auth_service


def _parse_origin_tuple(header_val: Optional[str], *, allow_path: bool) -> Optional[Tuple[str, str, int]]:
    """
    Strictly parses Origin or Referer into exact (scheme, hostname, port).
    Rejects Origin: null, embedded credentials, malformed schemes, or non-http(s).
    """
    if not header_val:
        return None
    raw = header_val.strip()
    if not raw or raw.lower() == "null":
        return None
    if not allow_path and ("?" in raw or "#" in raw):
        return None
    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        return None
    if parsed.username or parsed.password or not parsed.hostname:
        return None
    if not allow_path and parsed.path not in ("", "/"):
        return None
    try:
        port = parsed.port
    except ValueError:
        return None
    if port is None:
        port = 443 if scheme == "https" else 80
    return (scheme, parsed.hostname.lower(), port)


def _allowed_origin_tuples() -> Set[Tuple[str, str, int]]:
    allowed: Set[Tuple[str, str, int]] = set()
    for raw_origin in settings.CORS_ORIGINS:
        tup = _parse_origin_tuple(raw_origin, allow_path=False)
        if tup is not None:
            allowed.add(tup)
    try:
        fe_origin = validate_frontend_base_url(settings.FRONTEND_BASE_URL)
        tup = _parse_origin_tuple(fe_origin, allow_path=False)
        if tup is not None:
            allowed.add(tup)
    except ValueError:
        pass
    if settings.TESTING:
        allowed.add(("http", "testserver", 80))
        allowed.add(("https", "testserver", 443))
    return allowed


def verify_origin(request: Request) -> None:
    """Enforces exact trusted browser Origin/Referer matching on state-changing requests."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return

    allowed = _allowed_origin_tuples()
    raw_origin = request.headers.get("origin")
    raw_referer = request.headers.get("referer")

    if raw_origin is not None:
        origin_tup = _parse_origin_tuple(raw_origin, allow_path=False)
        if origin_tup is None or origin_tup not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Request origin validation failed.",
            )
        return

    if raw_referer is not None:
        referer_tup = _parse_origin_tuple(raw_referer, allow_path=True)
        if referer_tup is None or referer_tup not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Request referer validation failed.",
            )
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Trusted Origin or Referer header is required for state-changing requests.",
    )


def get_client_host(request: Request) -> str:
    """Extracts direct socket client host without trusting arbitrary forwarded IP headers."""
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def get_current_user_and_session(
    request: Request,
    db: Session = Depends(get_db)
) -> Tuple[models.User, models.UserSession]:
    """Validates server-side HttpOnly session cookie and enforces Origin + CSRF on mutations."""
    raw_token = request.cookies.get(settings.AUTH_SESSION_COOKIE_NAME)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required."
        )

    resolved = auth_service.get_session_by_raw_token(db, raw_token)
    if not resolved:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid. Please sign in again."
        )

    user, session_obj = resolved

    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        verify_origin(request)
        header_csrf = request.headers.get("x-csrf-token")
        if not auth_service.verify_csrf(session_obj.csrf_token, header_csrf):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF validation failed."
            )

    return user, session_obj


def get_current_user(
    user_and_session: Tuple[models.User, models.UserSession] = Depends(get_current_user_and_session)
) -> models.User:
    return user_and_session[0]


def require_admin(
    current_user: models.User = Depends(get_current_user)
) -> models.User:
    if (current_user.role or "").upper() != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required."
        )
    return current_user

"""Shared dependencies: authentication and ownership checks."""

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models import ResearchTask, User
from app.security import TokenError, decode_access_token

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"


def not_authenticated() -> AppError:
    return AppError(401, "not_authenticated", "Authentication required.")


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token: str | None = None
    header = request.headers.get("Authorization")
    if header and header.lower().startswith("bearer "):
        token = header[7:].strip()
    elif ACCESS_COOKIE in request.cookies:
        token = request.cookies[ACCESS_COOKIE]
    if not token:
        raise not_authenticated()

    try:
        payload = decode_access_token(token)
    except TokenError as exc:
        raise not_authenticated() from exc

    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise not_authenticated() from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise not_authenticated()
    return user


def require_owned_task_or_404(db: Session, task_id: int, user: User, *filters) -> ResearchTask:
    """Return the task only if ``user`` owns it; otherwise 404 (never 403).

    404 keeps other users' task ids unenumerable.
    """
    task = db.scalar(
        select(ResearchTask).where(
            ResearchTask.id == task_id, ResearchTask.user_id == user.id, *filters
        )
    )
    if task is None:
        raise AppError(404, "task_not_found", "Research task not found.")
    return task

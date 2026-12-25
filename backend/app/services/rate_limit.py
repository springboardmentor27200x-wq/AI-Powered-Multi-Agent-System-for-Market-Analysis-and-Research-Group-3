"""Fixed request windows shared across processes through the application database."""

from datetime import timedelta
from hashlib import sha256
from math import ceil

from sqlalchemy import case, delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import AppError
from app.models import RateLimitWindow as Window
from app.models import utcnow


def too_many(code: str, message: str, seconds: int) -> AppError:
    return AppError(
        429,
        code,
        f"{message} Try again in {seconds} seconds.",
        headers={"Retry-After": str(seconds)},
    )


def reserve(
    db: Session,
    key: str,
    limit: int,
    seconds: int,
    message: str,
    *,
    code: str = "rate_limited",
) -> str:
    """Charge atomically in the caller's transaction. Commit before doing external work."""
    now = utcnow()
    deadline = now + timedelta(seconds=seconds)
    digest = sha256(key.encode()).hexdigest()
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    expired = Window.expires_at <= now
    stmt = (
        insert(Window)
        .values(key=digest, requests=1, expires_at=deadline)
        .on_conflict_do_update(
            index_elements=[Window.key],
            set_={
                "requests": case((expired, 1), else_=Window.requests + 1),
                "expires_at": case((expired, deadline), else_=Window.expires_at),
            },
        )
        .returning(Window.requests, Window.expires_at)
    )
    count, expires_at = db.execute(stmt).one()
    if count > limit:
        db.rollback()
        remaining = ceil((expires_at - utcnow()).total_seconds())
        raise too_many(code, message, min(seconds, max(1, remaining)))
    return digest


def clear_window(db: Session, digest: str) -> None:
    db.execute(delete(Window).where(Window.key == digest))


def purge_expired(db: Session) -> None:
    db.execute(delete(Window).where(Window.expires_at <= utcnow()))
    db.commit()


def limit_market_request(
    db: Session, user_id: int, settings: Settings, *, brief: bool = False
) -> None:
    if brief:
        reserve(db, f"brief:{user_id}", settings.briefs_per_minute, 60, "Too many analyses.")
    else:
        reserve(
            db,
            f"market:{user_id}",
            settings.market_requests_per_minute,
            60,
            "Too many market data requests.",
        )
    db.commit()

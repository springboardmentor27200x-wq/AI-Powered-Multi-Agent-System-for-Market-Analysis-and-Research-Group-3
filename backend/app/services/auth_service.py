"""Authentication business logic."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import AppError
from app.models import RefreshToken, User
from app.schemas.auth import LoginRequest, RegisterRequest
from app.security import (
    dummy_verify,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)

INVALID_CREDENTIALS = "Invalid email or password."
INVALID_REFRESH = "Invalid or expired refresh token."


def normalise_email(email: str) -> str:
    return email.strip().lower()


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def register(db: Session, payload: RegisterRequest) -> User:
    email = normalise_email(payload.email)
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise AppError(409, "email_taken", "An account with this email already exists.")
    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        # Another process may have registered the same address while we hashed.
        db.rollback()
        if db.scalar(select(User.id).where(User.email == email)) is not None:
            raise AppError(
                409, "email_taken", "An account with this email already exists."
            ) from exc
        raise
    db.refresh(user)
    return user


def authenticate(db: Session, payload: LoginRequest) -> User:
    user = db.scalar(select(User).where(User.email == normalise_email(payload.email)))
    if user is None:
        dummy_verify()
        raise AppError(401, "invalid_credentials", INVALID_CREDENTIALS)
    if not verify_password(payload.password, user.password_hash):
        raise AppError(401, "invalid_credentials", INVALID_CREDENTIALS)
    if not user.is_active:
        raise AppError(403, "account_disabled", "This account is disabled.")
    return user


def issue_refresh_token(
    db: Session, user: User, *, user_agent: str | None, ip: str | None
) -> str:
    settings = get_settings()
    raw, token_hash = new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=_now() + timedelta(days=settings.refresh_token_ttl_days),
            user_agent=(user_agent or "")[:255] or None,
            ip=ip,
        )
    )
    db.commit()
    return raw


def _find_token(db: Session, raw: str) -> RefreshToken | None:
    token_hash = hash_refresh_token(raw)
    return db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))


def revoke_refresh_token(db: Session, raw: str | None) -> None:
    if not raw:
        return
    token = _find_token(db, raw)
    if token is not None and token.revoked_at is None:
        token.revoked_at = _now()
        db.commit()


def revoke_all_refresh_tokens(db: Session, user_id: int) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    db.commit()


def rotate_refresh_token(
    db: Session, raw: str | None, *, user_agent: str | None, ip: str | None
) -> tuple[User, str]:
    if not raw:
        raise AppError(401, "invalid_refresh_token", INVALID_REFRESH)
    token = _find_token(db, raw)
    if token is None:
        raise AppError(401, "invalid_refresh_token", INVALID_REFRESH)
    if token.revoked_at is not None:
        # Reuse of a rotated token: assume theft and kill the whole family.
        revoke_all_refresh_tokens(db, token.user_id)
        raise AppError(401, "invalid_refresh_token", INVALID_REFRESH)
    if token.expires_at <= _now():
        raise AppError(401, "invalid_refresh_token", INVALID_REFRESH)

    user = db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise AppError(401, "invalid_refresh_token", INVALID_REFRESH)

    token.revoked_at = _now()
    db.commit()
    new_raw = issue_refresh_token(db, user, user_agent=user_agent, ip=ip)
    return user, new_raw


def change_password(
    db: Session, user: User, *, current_password: str, new_password: str
) -> None:
    if not verify_password(current_password, user.password_hash):
        raise AppError(400, "invalid_current_password", "Current password is incorrect.")
    user.password_hash = hash_password(new_password)
    db.commit()
    revoke_all_refresh_tokens(db, user.id)


def purge_expired_refresh_tokens(db: Session, *, retention_days: int = 7) -> int:
    """Delete sessions that expired or were revoked before the retention cutoff."""
    cutoff = _now() - timedelta(days=retention_days)
    result = db.execute(
        delete(RefreshToken).where(
            or_(
                RefreshToken.expires_at < cutoff,
                and_(RefreshToken.revoked_at.is_not(None), RefreshToken.revoked_at < cutoff),
            )
        )
    )
    db.commit()
    return max(result.rowcount or 0, 0)

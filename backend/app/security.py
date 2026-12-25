"""Password hashing and token helpers.

* passwords: Argon2id via pwdlib
* access tokens: short-lived JWTs (``type=access``, ``sub`` is a string)
* refresh tokens: opaque random strings, stored only as SHA-256 hashes
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.config import get_settings

password_hasher = PasswordHash.recommended()

# Verified against a constant so unknown emails cost the same as wrong passwords.
_DUMMY_HASH = password_hasher.hash("dummy-password-for-timing-equalisation")


class TokenError(Exception):
    """Raised when an access token is missing, malformed, expired or of the wrong type."""


def hash_password(raw: str) -> str:
    return password_hasher.hash(raw)


def verify_password(raw: str, hashed: str) -> bool:
    try:
        return password_hasher.verify(raw, hashed)
    except Exception:  # noqa: BLE001 - malformed hash must never authenticate
        return False


def dummy_verify() -> None:
    """Burn equivalent CPU time when the account does not exist."""
    verify_password("not-the-password", _DUMMY_HASH)


def _now() -> datetime:
    return datetime.now(UTC)


def create_access_token(
    user_id: int,
    *,
    now: datetime | None = None,
    ttl: timedelta | None = None,
    secret: str | None = None,
    algorithm: str | None = None,
) -> str:
    settings = get_settings()
    issued = now or _now()
    expires = issued + (ttl or timedelta(minutes=settings.access_token_ttl_minutes))
    payload = {
        "sub": str(user_id),
        "type": "access",
        "iat": int(issued.timestamp()),
        "exp": int(expires.timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(
        payload, secret or settings.jwt_secret, algorithm=algorithm or settings.jwt_algorithm
    )


def decode_access_token(
    token: str, *, secret: str | None = None, algorithm: str | None = None
) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            secret or settings.jwt_secret,
            algorithms=[algorithm or settings.jwt_algorithm],
        )
    except jwt.PyJWTError as exc:
        raise TokenError(str(exc)) from exc
    if payload.get("type") != "access" or not payload.get("sub"):
        raise TokenError("unexpected token type")
    return payload


def new_refresh_token() -> tuple[str, str]:
    """Return ``(raw_token, sha256_hex)``; only the hash is persisted."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_refresh_token(raw)


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

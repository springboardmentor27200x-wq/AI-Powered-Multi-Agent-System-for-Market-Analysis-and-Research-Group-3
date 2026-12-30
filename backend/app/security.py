"""Password hashing (scrypt, stdlib) and JWT access tokens (PyJWT, HS256).

Settings are read lazily so these helpers can be unit-tested on their own.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt

_N, _R, _P, _DKLEN = 2**14, 8, 1, 32


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=_DKLEN)
    return f"scrypt${_N}${_R}${_P}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, dk_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        salt, expected = base64.b64decode(salt_b64), base64.b64decode(dk_b64)
        dk = hashlib.scrypt(password.encode(), salt=salt, n=int(n), r=int(r), p=int(p),
                            dklen=len(expected))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(dk, expected)


def _cfg():
    from app.config import get_settings
    return get_settings()


def create_access_token(user_id: str, email: str, *, secret: str | None = None,
                        minutes: int | None = None, algorithm: str | None = None) -> str:
    cfg = None if (secret and minutes and algorithm) else _cfg()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "iat": now,
        "exp": now + timedelta(minutes=minutes if minutes is not None else cfg.access_token_minutes),
    }
    return jwt.encode(payload, secret or cfg.jwt_secret, algorithm=algorithm or cfg.jwt_algorithm)


def decode_token(token: str, *, secret: str | None = None, algorithm: str | None = None) -> dict:
    """Raises jwt.PyJWTError on a bad signature, expired token, or malformed input."""
    cfg = None if (secret and algorithm) else _cfg()
    return jwt.decode(token, secret or cfg.jwt_secret,
                      algorithms=[algorithm or cfg.jwt_algorithm],
                      options={"require": ["exp", "sub"]})

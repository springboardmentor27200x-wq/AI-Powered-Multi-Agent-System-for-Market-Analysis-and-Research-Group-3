import logging
import time
from typing import Any, Dict, Optional
import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from app.core.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])
security = HTTPBearer()
optional_security = HTTPBearer(auto_error=False)

_JWKS_CACHE: Dict[str, Any] = {"data": None, "fetched_at": 0.0}
_JWKS_TTL_SECONDS = 3600


def _get_jwks(force_refresh: bool = False) -> Optional[Dict[str, Any]]:
    if not settings.supabase_url:
        return None
    now = time.time()
    if (
        not force_refresh
        and _JWKS_CACHE["data"] is not None
        and (now - _JWKS_CACHE["fetched_at"]) < _JWKS_TTL_SECONDS
    ):
        return _JWKS_CACHE["data"]

    jwks_url = f"{settings.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
    try:
        resp = httpx.get(jwks_url, timeout=5.0)
        if resp.status_code == 200:
            data = resp.json()
            _JWKS_CACHE["data"] = data
            _JWKS_CACHE["fetched_at"] = now
            return data
    except Exception as exc:
        logger.warning("Failed to fetch Supabase JWKS: %s", exc)
    return _JWKS_CACHE["data"]


def _decode_supabase_jwt(token: str) -> Dict[str, Any]:
    """
    Verifies Supabase JWTs signed with either modern ES256/RS256 (JWKS)
    or legacy HS256 (SUPABASE_JWT_SECRET).
    """
    header = jwt.get_unverified_header(token)
    alg = header.get("alg", "HS256")

    if alg == "HS256":
        if not settings.supabase_jwt_secret:
            raise JWTError("SUPABASE_JWT_SECRET is not configured for HS256 token.")
        return jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            options={"verify_aud": False},
        )

    if alg in ("ES256", "RS256"):
        jwks = _get_jwks()
        if not jwks:
            raise JWTError("Supabase JWKS is unavailable to verify asymmetric token.")
        try:
            return jwt.decode(
                token,
                jwks,
                algorithms=[alg],
                options={"verify_aud": False},
            )
        except JWTError:
            refreshed = _get_jwks(force_refresh=True)
            if refreshed and refreshed is not jwks:
                return jwt.decode(
                    token,
                    refreshed,
                    algorithms=[alg],
                    options={"verify_aud": False},
                )
            raise

    raise JWTError(f"Unsupported JWT signing algorithm: {alg}")


def verify_jwt(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """
    Verifies the Supabase JWT token (ES256 JWKS or HS256 secret).
    The payload contains: sub (user_id), email, exp, etc.
    """
    token = credentials.credentials
    try:
        payload = _decode_supabase_jwt(token)
        payload["_raw_token"] = token
        return payload
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )


def optional_jwt(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_security),
) -> Optional[Dict[str, Any]]:
    """Returns decoded JWT payload + raw token if a valid Bearer token is present, else None."""
    if not credentials or not credentials.credentials:
        return None
    try:
        payload = _decode_supabase_jwt(credentials.credentials)
        payload["_raw_token"] = credentials.credentials
        return payload
    except JWTError:
        return None


@router.get("/me")
def get_current_user(user=Depends(verify_jwt)):
    """Returns the current user's info from JWT payload."""
    return {
        "user_id": user.get("sub"),
        "email": user.get("email"),
    }

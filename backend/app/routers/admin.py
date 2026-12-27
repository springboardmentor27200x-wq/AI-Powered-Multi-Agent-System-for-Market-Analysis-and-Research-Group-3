"""Admin API router backed by Supabase admin session and dashboard RPCs."""

import logging
from typing import Any, Dict, Optional, Tuple
from uuid import UUID
import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings
from app.services.telemetry import get_telemetry_summary
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin", tags=["admin"])
admin_security = HTTPBearer()
optional_admin_security = HTTPBearer(auto_error=False)

_ADMIN_TTL_SECONDS = 28800


class AdminLoginRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=200)


def _rpc_post(fn_name: str, payload: Dict[str, Any]) -> Tuple[int, Any]:
    if not settings.supabase_url or not settings.get_service_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase is not configured.",
        )
    url = f"{settings.supabase_url.rstrip('/')}/rest/v1/rpc/{fn_name}"
    try:
        resp = httpx.post(
            url,
            headers={
                "apikey": settings.get_service_key,
                "Authorization": f"Bearer {settings.get_service_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=10.0,
        )
    except Exception as exc:
        logger.warning("Admin RPC %s network error: %s", fn_name, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to reach database.",
        )
    try:
        data = resp.json() if resp.text else None
    except ValueError:
        data = None
    return resp.status_code, data


def _raise_if_rpc_error(status_code: int, data: Any, fn_name: str) -> None:
    if status_code == 200:
        return
    err_code = data.get("code") if isinstance(data, dict) else None
    if status_code in (401, 403) or err_code == "42501":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired admin session.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    logger.warning("Admin RPC %s failed (%s): %s", fn_name, status_code, str(data)[:200])
    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="Admin query failed.",
    )


@router.post("/login")
def admin_login(req: AdminLoginRequest):
    """Validates the admin password and creates an 8-hour DB-backed session token."""
    status_code, data = _rpc_post("admin_create_session", {"candidate": req.password})
    _raise_if_rpc_error(status_code, data, "admin_create_session")
    if not data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect admin password.",
        )
    return {"admin_token": data, "expires_in": _ADMIN_TTL_SECONDS}


@router.post("/logout")
def admin_logout(credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_admin_security)):
    """Revokes the active admin session token in PostgreSQL."""
    if credentials and credentials.credentials:
        try:
            _rpc_post("admin_delete_session", {"p_token": credentials.credentials})
        except HTTPException:
            pass
    return {"ok": True}


@router.get("/overview")
def get_admin_overview(credentials: HTTPAuthorizationCredentials = Depends(admin_security)):
    """Returns global user list, aggregate DB metrics, and current-worker telemetry."""
    token = credentials.credentials
    status_code, data = _rpc_post("admin_get_overview", {"p_token": token})
    _raise_if_rpc_error(status_code, data, "admin_get_overview")
    overview = data if isinstance(data, dict) else {}
    return {
        **overview,
        "model": settings.gemini_model,
        "telemetry": get_telemetry_summary(),
    }


@router.get("/users/{user_id}")
def get_admin_user_detail(
    user_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(admin_security),
):
    """Returns a single user's profile, watchlist, and full research task history."""
    try:
        parsed_id = str(UUID(user_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid user ID.")

    token = credentials.credentials
    status_code, data = _rpc_post("admin_get_user_detail", {"p_token": token, "p_user_id": parsed_id})
    _raise_if_rpc_error(status_code, data, "admin_get_user_detail")
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return data

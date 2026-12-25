"""Health and readiness endpoints."""

import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import __version__
from app.config import Settings, get_settings
from app.db import get_db

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


def _payload(db: Session, settings: Settings) -> tuple[dict, int]:
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
        status_code = 200
        status = "ok"
    except Exception:  # noqa: BLE001 - health must never raise
        logger.warning("database health check failed", exc_info=True)
        database = "error"
        status_code = 503
        status = "degraded"
    return (
        {
            "status": status,
            "version": __version__,
            "database": database,
            "provider_mode": settings.provider_mode,
            "report_ai_configured": bool(settings.gemini_api_key),
        },
        status_code,
    )


@router.get("/health", summary="Service health")
def health(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    payload, status_code = _payload(db, settings)
    return JSONResponse(status_code=status_code, content=payload)

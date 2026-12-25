from contextlib import asynccontextmanager
import uuid
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from backend.app.core.config import settings, validate_production_security
from backend.app.core.logging import logger
from backend.app.db.session import verify_database_schema, SessionLocal
from backend.app.api.router import api_router
from backend.app.services.email_service import password_recovery_dispatcher
from backend.app.services.scheduler import scheduler
from backend.app.services.provider_governance import gemini_quota_manager
from backend.app.services.orchestration.workflow_persistence import reconcile_interrupted_workflows

_SENSITIVE_VALIDATION_KEYS = {
    "password",
    "confirm_password",
    "new_password",
    "current_password",
    "token",
    "reset_token",
    "smtp_password",
}


def _redact_validation_errors(raw_errors):
    cleaned = []
    for err in raw_errors:
        item = dict(err)
        loc = [str(part).lower() for part in (item.get("loc") or ())]
        if any(k in _SENSITIVE_VALIDATION_KEYS for k in loc) and "input" in item:
            item["input"] = "[REDACTED]"
        if isinstance(item.get("ctx"), dict):
            ctx = dict(item["ctx"])
            ctx.pop("input", None)
            item["ctx"] = ctx
        cleaned.append(item)
    return cleaned


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Multi-Agent Stock Research Analyst (EquityLens) API...")
    sec_report = validate_production_security(settings)
    for warn_msg in sec_report["warnings"]:
        logger.warning(f"Security configuration notice: {warn_msg}")
    if sec_report["critical_errors"]:
        for err_msg in sec_report["critical_errors"]:
            logger.error(f"Production security validation error: {err_msg}")
        raise RuntimeError(
            "Startup aborted due to unsafe production configuration: "
            + "; ".join(sec_report["critical_errors"])
        )

    schema_status = verify_database_schema()
    app.state.db_schema_status = schema_status

    if schema_status.get("connected") and schema_status.get("compatible"):
        logger.info(
            f"PostgreSQL schema verified at revision '{schema_status.get('actual_revision')}' with all required tables."
        )
        if not settings.TESTING:
            gemini_quota_manager.hydrate_from_db()
            if SessionLocal is not None:
                _boot_db = SessionLocal()
                try:
                    reconcile_interrupted_workflows(_boot_db)
                finally:
                    _boot_db.close()
            password_recovery_dispatcher.start()
            await scheduler.start()
    else:
        logger.error(
            f"Database startup check failed [{schema_status.get('status_code')}]: {schema_status.get('reason')} "
            "Scheduler and recovery dispatcher disabled; no implicit DDL executed."
        )

    yield

    logger.info("Shutting down API service.")
    password_recovery_dispatcher.stop(wait=True, timeout=3.0)
    await scheduler.stop()


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Backend API for EquityLens — Multi-Agent Stock Research Analyst for Indian NSE/BSE Equities.",
    version="1.1.0",
    lifespan=lifespan
)


@app.exception_handler(RequestValidationError)
async def sanitized_validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": _redact_validation_errors(exc.errors())},
    )


@app.exception_handler(Exception)
async def generic_internal_exception_handler(request: Request, exc: Exception):
    corr_id = f"err-{uuid.uuid4().hex[:10]}"
    logger.error(f"[{corr_id}] Unhandled error on {request.method} {request.url.path}: {type(exc).__name__}")
    return JSONResponse(
        status_code=500,
        content={
            "detail": "An unexpected server error occurred. Please try again later.",
            "error_code": "INTERNAL_SERVER_ERROR",
            "correlation_id": corr_id,
        },
    )


@app.middleware("http")
async def security_response_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")

    path = request.url.path or ""
    if path.startswith(f"{settings.API_V1_STR}/auth") or path.startswith("/reset-password") or path.startswith("/forgot-password"):
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers.setdefault("Cache-Control", "no-store, no-cache, must-revalidate")
        response.headers.setdefault("Pragma", "no-cache")
    else:
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


# Restricted CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
    expose_headers=["Content-Disposition"],
)

# Include API Router
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get("/", tags=["Root"])
def root():
    return {
        "message": "Multi-Agent Stock Research Analyst API",
        "brand": settings.BRAND_NAME,
        "docs_url": "/docs",
        "health_url": f"{settings.API_V1_STR}/health"
    }

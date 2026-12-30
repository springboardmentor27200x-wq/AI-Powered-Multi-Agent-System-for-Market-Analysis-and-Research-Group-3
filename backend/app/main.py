import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from pymongo.database import Database

from app.config import DEFAULT_JWT_SECRET, get_settings
from app.database import get_db
from app.models import ensure_indexes
from app.routers import analysis, auth, evaluation, research, saved, stocks, assistant, comparison, alerts

settings = get_settings()
logging.basicConfig(level=settings.log_level,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.jwt_secret == DEFAULT_JWT_SECRET:
        log.warning("JWT_SECRET is the built-in development value. Set a random one in .env.")
    try:
        ensure_indexes(get_db())
    except Exception:
        log.exception("Cannot reach MongoDB at startup. Check MONGODB_URI.")
        raise
    yield


app = FastAPI(title=settings.app_name, version="0.4.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(saved.router)
app.include_router(stocks.router)
app.include_router(analysis.router)
app.include_router(research.router)
app.include_router(research.capabilities_router)
app.include_router(evaluation.router)
app.include_router(assistant.router)
app.include_router(comparison.router)
app.include_router(alerts.router)


access_log = logging.getLogger("app.access")


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """One structured line per request, for container logs. Not a substitute for a dedicated APM tool in a
    real deployment, but enough to see error rates and slow endpoints in `docker compose logs`."""
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        access_log.exception("%s %s failed after %dms", request.method, request.url.path,
                             int((time.perf_counter() - started) * 1000))
        raise
    duration_ms = int((time.perf_counter() - started) * 1000)
    level = logging.WARNING if response.status_code >= 500 else logging.INFO
    access_log.log(level, "%s %s -> %d (%dms)", request.method, request.url.path, response.status_code, duration_ms)
    response.headers["X-Response-Time-ms"] = str(duration_ms)
    return response


@app.get("/api/health", tags=["health"])
def health(db: Database = Depends(get_db)):
    try:
        db.command("ping")
        database = "up"
    except Exception:
        database = "down"
    return {"status": "ok" if database == "up" else "degraded", "database": database,
            "time": datetime.now(timezone.utc).isoformat()}

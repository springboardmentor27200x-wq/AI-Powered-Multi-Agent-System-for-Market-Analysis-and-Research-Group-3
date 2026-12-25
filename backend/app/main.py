"""FastAPI application factory."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app import __version__
from app.config import Settings, get_settings
from app.db import get_engine, get_sessionmaker
from app.errors import register_exception_handlers
from app.logging import RequestLoggingMiddleware, configure_logging
from app.routers import api_router
from app.routers import health as health_router
from app.services import auth_service
from app.services.research_worker import ResearchWorker

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        try:
            with get_engine().connect() as connection:
                connection.execute(text("SELECT 1"))
            logger.info("database connection verified")
        except Exception:  # noqa: BLE001 - startup must not crash on a cold DB
            logger.warning("database not reachable at startup", exc_info=True)
        try:
            with get_sessionmaker()() as db:
                purged = auth_service.purge_expired_refresh_tokens(
                    db, retention_days=settings.refresh_token_retention_days
                )
                if purged:
                    logger.info("purged %s expired refresh tokens", purged)
        except Exception:  # noqa: BLE001 - cleanup must not block startup
            logger.warning("refresh token cleanup failed", exc_info=True)
        worker = ResearchWorker(settings)
        app.state.research_worker = worker
        worker.start()
        try:
            yield
        finally:
            worker.stop()

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "Dual-market stock research, validated market data and saved multi-agent reports."
        ),
        lifespan=lifespan,
    )
    app.state.settings = settings

    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )

    register_exception_handlers(app)
    app.include_router(api_router)
    # Also expose health at the root for container/platform probes.
    app.include_router(health_router.router)
    return app


app = create_app()

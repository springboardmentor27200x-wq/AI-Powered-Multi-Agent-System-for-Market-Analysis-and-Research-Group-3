"""API routers."""

from fastapi import APIRouter

from app.routers import auth, health, instruments, research, watchlist

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(instruments.router)
api_router.include_router(research.router)
api_router.include_router(watchlist.router)

__all__ = ["api_router"]

from contextlib import asynccontextmanager
from pathlib import Path
import os
from time import perf_counter

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db.database import create_db_and_tables, engine
from app.routes.auth import router as auth_router
from app.routes.analysis import router as analysis_router
from app.routes.news import router as news_router
from app.routes.market import router as market_router
from app.routes.portfolio import router as portfolio_router
from app.routes.research import router as research_router
from app.routes.stock import router as stock_router
from app.routes.assistant import router as assistant_router

load_dotenv()

@asynccontextmanager
async def lifespan(_: FastAPI):
    create_db_and_tables()
    yield

app = FastAPI(title="EquiSense AI — Financial Research Platform", version="0.1.0", lifespan=lifespan)

origins = [origin.strip() for origin in os.getenv("FRONTEND_ORIGINS", ",".join([
    "http://localhost:5173",
    "http://127.0.0.1:5173",
])).split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Server-Timing", "X-Response-Time-Ms"],
)


@app.middleware("http")
async def add_response_timing(request, call_next):
    started_at = perf_counter()
    response = await call_next(request)
    elapsed_ms = (perf_counter() - started_at) * 1000
    response.headers["X-Response-Time-Ms"] = f"{elapsed_ms:.2f}"
    response.headers["Server-Timing"] = f"app;dur={elapsed_ms:.2f}"
    return response

app.include_router(auth_router, prefix="/auth", tags=["auth"])
app.include_router(stock_router, prefix="/stock", tags=["stock"])
app.include_router(analysis_router, prefix="/stock", tags=["analysis"])
app.include_router(news_router, prefix="/news/company", tags=["news"])
app.include_router(market_router, prefix="/market", tags=["market"])
app.include_router(portfolio_router, prefix="/portfolio", tags=["portfolio"])
app.include_router(research_router, prefix="/research", tags=["research"])
app.include_router(assistant_router, prefix="/assistant", tags=["assistant"])

@app.get("/health")
def health_check():
    """Report readiness only when the database accepts a lightweight query."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok", "dependencies": {"database": "ok"}}


static_dir = Path(__file__).resolve().parents[1] / "static"
if static_dir.is_dir():
    app.mount("/assets", StaticFiles(directory=static_dir / "assets"), name="frontend-assets")

    @app.get("/{frontend_path:path}", include_in_schema=False)
    def serve_frontend(frontend_path: str):
        frontend_root = static_dir.resolve()
        requested_file = (frontend_root / frontend_path).resolve()
        if requested_file.is_relative_to(frontend_root) and requested_file.is_file():
            return FileResponse(requested_file)
        return FileResponse(static_dir / "index.html")

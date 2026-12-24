
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from pathlib import Path
import os

from app.api.routes.market import router as market_router
from app.api.routes.analysis import router as analysis_router
from app.api.routes.research import router as research_router
from app.api.routes.pdf import router as pdf_router


# Load the root project's .env file.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

APP_NAME = os.getenv(
    "APP_NAME",
    "Multi-Agent Stock Analyst",
)

app = FastAPI(
    title=APP_NAME,
    description=(
        "AI-powered multi-agent stock research "
        "and financial analysis platform."
    ),
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Register market data endpoints.
app.include_router(market_router)
app.include_router(analysis_router)
app.include_router(research_router)
app.include_router(pdf_router)

@app.get("/api")
def home():
    return {
        "message": "Welcome to Multi-Agent Stock Analyst!",
        "status": "Backend is running",
        "application": APP_NAME,
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "stock-analyst-backend",
    }


# Serve only the built client, after API routes.
from fastapi.staticfiles import StaticFiles

client_dir = PROJECT_ROOT / "frontend" / "dist"
if (client_dir / "index.html").is_file():
    app.mount("/", StaticFiles(directory=client_dir, html=True), name="dashboard")
else:
    app.get("/")(home)

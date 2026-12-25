"""Start a real worker and API on isolated recorded data for Playwright."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

with TemporaryDirectory() as tmp:
    # Exercise discovery beyond the original test set without contacting a data provider.
    universe = Path(tmp) / "listings.csv"
    fixture = Path("app/data/universe.csv").read_text(encoding="utf-8").rstrip()
    universe.write_text(f"{fixture}\nSHOP,NASDAQ,Shopify Inc.,Information Technology\n", encoding="utf-8")
    os.environ.update(
        DATABASE_URL=os.getenv("E2E_DATABASE_URL") or f"sqlite:///{tmp}/research.db",
        ENVIRONMENT="test",
        COOKIE_SECURE="false",
        COOKIE_SAMESITE="lax",
        PROVIDER_MODE="recorded",
        UNIVERSE_PATH=str(universe),
        MARKET_DATA_URL="",
        MARKET_DATA_TOKEN="",
        LANGSMITH_TRACING="false",
        LANGCHAIN_TRACING_V2="false",
        GEMINI_API_KEY="",
        LOG_LEVEL="WARNING",
    )
    sys.path.insert(0, str(Path.cwd()))
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    subprocess.run([sys.executable, "-m", "app.cli", "seed"], check=True)
    uvicorn.run("app.main:app", host="127.0.0.1", port=18080, log_level="warning")

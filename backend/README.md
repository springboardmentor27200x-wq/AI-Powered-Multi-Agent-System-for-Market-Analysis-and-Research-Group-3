# StockSage Backend

FastAPI + LangGraph backend for the StockSage NSE equity research platform.

## Key Modules

- `app/routers/search.py` — NSE/BSE ticker autocomplete backed by `ticker_map` and historical OHLCV retrieval with validation.
- `app/routers/analysis.py` — Deterministic quantitative indicators (`SMA`, `EMA`, `RSI`, `MACD`), financial ratios, risk metrics, and news snapshot APIs.
- `app/routers/agents.py` — LangGraph Supervisor orchestration (`execute_research_workflow`) and domain-scoped follow-up chat.
- `app/routers/history.py` — Authenticated research history retrieval and Markdown report export.
- `app/routers/watchlist.py` — User-scoped saved stocks (`saved_stocks`) CRUD endpoints.
- `app/routers/admin.py` — Password-protected operational telemetry and evaluation console (`/api/admin/login`, `/api/admin/overview`).

## Run Locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

## Run Tests & Benchmarks

```bash
pytest -v tests/
python scripts/evaluate_system.py
```

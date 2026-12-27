# Multi-Agent Stock Research Analyst

Local full-stack app (FastAPI + LangGraph + Gemini + React/Vite/Recharts + SQLite/SQLAlchemy).

## Run
1. Backend: `PYTHONPATH=backend uvicorn app.main:app --reload --port 8000`
2. Frontend (`frontend/`): `npm run dev`
3. Tests: `PYTHONPATH=backend pytest -q`

## Note
Research analysis only; not guaranteed investment advice. Keep `backend/.env` private.

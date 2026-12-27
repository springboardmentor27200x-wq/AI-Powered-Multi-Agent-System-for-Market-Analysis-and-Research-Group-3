@echo off
start "Backend" cmd /k "cd /d D:\stock-research-analyst && .venv\Scripts\activate && set PYTHONPATH=backend && uvicorn app.main:app --reload --port 8000"
start "Frontend" cmd /k "cd /d D:\stock-research-analyst\frontend && npm run dev"
timeout /t 3 >nul
start http://localhost:5173

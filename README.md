# Multi-Agent Stock Analyst

A React dashboard and FastAPI service for exploring a company's historical prices, technical indicators, financial snapshot, news coverage and daily risk. LangGraph runs a supervisor, four specialist agents and a report writer. Each specialist records its result or failure so the report can identify missing sections.

## Run locally on Windows

Tested with Python 3.13 and Node.js 26. Start both PowerShell terminals in the extracted project folder. Installing dependencies requires internet access.

Terminal 1

```powershell
py -3.13 -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt
Set-Location backend
../.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Terminal 2

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev -- --port 5173 --strictPort
```

Open [the dashboard](http://localhost:5173) and [interactive API documentation](http://127.0.0.1:8000/docs).

## Mentor walkthrough

1. Choose **Explore synthetic demo**. DEMO is reserved for a fictional company. It bypasses Yahoo Finance and Gemini even when a key is configured.
2. Set January 1, 2024 through January 1, 2025 and select daily prices to reproduce the included Demo-Report.pdf. The end date is excluded.
3. Run research under the chart. Inspect agent completion, moving averages, RSI, MACD, drawdown and volatility. The demo contains no news. Its longer intervals sample every 5, 21 or 63 business days.
4. Download the PDF. Refresh, select DEMO again and reopen the saved report. The browser stores up to 20 reports locally when storage is available.
5. For live data search for Apple and choose AAPL. Yahoo Finance availability and rate limits can affect results.

## Configuration and limitations

For optional Gemini analysis copy .env.example to .env in the project root, supply your own key and a model available to your account, then restart the backend. Keep credentials out of Git. Gemini receives research data and news content when enabled. Without Gemini the report uses a calculated summary and news classification may be unavailable.

Fundamentals reflect the provider's current snapshot. Recent articles are filtered by publication date and historical coverage is incomplete. Missing news does not imply neutral sentiment. Prices are unadjusted and quoted in the instrument's currency. Corporate actions may distort returns. Risk always uses daily prices with 252 trading days per year. Technical indicators use the chart interval. This educational tool is unsuitable for backtesting or personalized investment advice.

## Checks

From the project root after installing dependencies

```powershell
Set-Location backend
../.venv/Scripts/python -m unittest discover -s tests -v
Set-Location ../frontend
npm.cmd run lint
npm.cmd run build
```

The offline tests cover news date boundaries, invalid research requests, demo search and history, agent execution, daily risk with a weekly chart and PDF export. They do not require external services.

### Optional live integration test

From backend in PowerShell, with a valid Gemini key and internet access, run the following. This consumes Gemini quota and sends public Apple research data to Gemini.

```powershell
$env:RUN_LIVE_TESTS = "1"
../.venv/Scripts/python -m unittest discover -s tests -v
Remove-Item Env:RUN_LIVE_TESTS
```

The live test checks Yahoo search, daily price history, agent completion, Gemini summary generation and PDF export. It checks Gemini sentiment when relevant articles are available. The default exclusive end date is tomorrow to include today's news.

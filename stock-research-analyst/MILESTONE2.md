# Milestone 2: Financial Analysis Tools and Individual Agents

## Try it
```bash
# backend (see README for MongoDB and .env). NEWS_API_KEY is optional; get a free key at newsapi.org.
cd backend && pip install -r requirements.txt && pytest -v
python -m scripts.live_check RELIANCE NSE        # one-command check of live data, no server needed
uvicorn app.main:app --reload --port 8000

# frontend
cd frontend && npm install && npm run dev        # http://localhost:5173
```
In the app: sign in, search a company in the header (pick NSE, BSE or NYSE/Nasdaq first), then press **Run research**.
The fixed left sidebar has seven sections:

| Section | What it shows |
|---|---|
| Overview | Company summary, live agent progress, headline metrics (trend, P/E, news sentiment, max drawdown), disagreements between agents, key findings, limitations |
| Stock research | Large candlestick/line chart with OHLC readout, crosshair, SMA and volume toggles, price statistics, company profile, data-quality report, data source |
| Technical analysis | Trend, RSI/MACD/moving-average chart, indicator readings with plain-language interpretation |
| Fundamental analysis | Profitability, growth, leverage and valuation cards, revenue and net income chart, history table, peer comparison |
| News & sentiment | Sentiment summary and article cards with source, date, event tags and link; filters by sentiment and event |
| Risk analysis | Warnings, volatility, drawdown and VaR cards, drawdown chart, scenarios, missing or outdated data |
| Research history | Searchable list of past research; Open reloads the stored results |

The stock bar at the top of each analysis page has the analysis period, optional peer tickers, **Markdown** export and **PDF**
(opens the browser's print dialog; the sidebar and controls are hidden when printing). Each run creates a research task and
runs the four agents one at a time, so the progress cards are real; a failed agent shows its error and a Retry button.
The watchlist and defaults screens are not part of this UI (their backend endpoints still exist).

## What was added
| Area | Files |
|---|---|
| Indicators and risk metrics (SMA, EMA, RSI, MACD, volatility, max drawdown, VaR) | `backend/app/analysis/indicators.py` |
| Financial ratios (growth, CAGR, margins, P/E, P/B, ROE, D/E, current ratio, interest coverage) | `backend/app/analysis/ratios.py` |
| Agent input/output schemas (`AgentOutput`, `Metric`, `Finding`, `SourceRef`) | `backend/app/agents/schemas.py` |
| Technical, Fundamental, News & Sentiment, Risk agents | `backend/app/agents/*.py` |
| Financial statements from the data provider | `backend/app/services/market_data.py` (`financials`) |
| News provider (NewsAPI, swappable) and sentiment | `backend/app/services/news_provider.py`, `sentiment.py` |
| Run agents for a task and store results (`agent_results`, `source_documents`) | `backend/app/services/analysis.py` |
| Endpoints | `backend/app/routers/analysis.py` |
| Dashboard: sidebar layout, header search, seven pages | `frontend/src/components/Shell.jsx`, `Sidebar.jsx`, `Header.jsx`, `frontend/src/pages/*`, `state/ResearchContext.jsx`, `components/charts.jsx` |

## Design rules the agents follow
- **Deterministic numbers.** Every metric comes from a tested pandas/numpy function. No LLM touches a calculation.
- **No invention.** Missing data gives `None` and a note, never an estimate. Negative EPS gives no P/E. If news cannot be
  retrieved after bounded retries the news agent returns `unavailable` with zero articles.
- **No mixed currencies.** If the price currency differs from the statement currency, P/E and P/B are skipped and the
  limitation is stated.
- **Sector-aware.** Banks, insurers and other financial companies do not report operating income or a current balance sheet.
  For them current ratio, interest coverage, debt to equity and operating margin are shown as N/A (not missing), the
  analysis is not downgraded to partial, and no industrial leverage warnings are raised.
- **Disagreement is surfaced.** The risk agent lists conflicts (for example an upward technical trend with falling profits)
  and missing or outdated inputs.
- **Findings are labelled** Fact, Calculated or Interpretation so the Milestone 3 report can keep them apart.
- Technical indicators and risk metrics use at least one year of history (so the 200-day average exists) even if you
  asked for a shorter period; the limitation says so.
- Agents never raise: an unexpected error becomes a `failed` output the Milestone 3 supervisor can retry.

## Conventions pinned by the tests
EMA is seeded with the first price; RSI uses Wilder smoothing seeded by a simple mean; volatility is the sample standard
deviation of daily log returns times sqrt(252); ROE uses average equity when a consecutive prior year exists.
Small differences against TradingView or Excel usually come from EMA/RSI seeding.

## Evaluation checklist (Milestone 2 criteria)
| Criterion | Evidence |
|---|---|
| Fundamental calculations verified | `tests/test_ratios.py`, `tests/test_agents.py` (hand-computed values) |
| Technical indicators validated | `tests/test_indicators.py` (independent loop-based references, hand cases) |
| Agents return structured outputs | `app/agents/schemas.py`; JSON round-trip tests |
| News summaries include source links and dates | `tests/test_agents.py`, `tests/test_analysis_service.py` |
| Risk metrics calculated reproducibly | deterministic functions; brute-force drawdown test |
| Agent failures handled | unavailable/failed paths covered in `tests/test_analysis_service.py` |

## Known limitations
- Sentiment is a word-list classifier on headlines and descriptions (transparent, approximate). Swap in an LLM or FinBERT
  by implementing `classify(text)`. The optional `summarizer` hook on the news agent is where an LLM would go.
- Yahoo statement row labels change occasionally; `financials()` tries aliases and leaves fields empty rather than guessing.
- NewsAPI's free tier is for development (delayed articles, no production use).
- Sector and macro risk are not assessed (no such data source yet); the risk agent says so.
- Re-running an analysis replaces the stored result for that task; history of earlier runs is not kept.

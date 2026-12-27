# StockSage — Evaluation Results, Limitations & Future Enhancements

Measured via [evaluate_system.py](backend/scripts/evaluate_system.py) and the automated `pytest` suite.

---

## 1. Overall Evaluation Metrics Summary

| Evaluation Metric | Measured Result | How Verified |
| :--- | :--- | :--- |
| **Calculation Accuracy** | **100.0% (8 / 8 checks)** | Python `SMA-20`, `EMA-20`, `RSI-14`, `Max Drawdown`, `P/E`, `P/B`, `ROE`, and `Current Ratio` verified against independent NumPy/reference formulas (`<= 1e-6` error) + `pytest` suite |
| **Citation Coverage** | **6–10 verified sources / run** | Every live run (`INFY.NS`, `RELIANCE.NS`, `HDFCBANK.NS`) recorded `yfinance_ohlcv`, `yfinance_financials`, and Google News RSS / Yahoo News sources; up to 6 clickable source URLs embedded directly into the report |
| **Citation Correctness** | **100% URL-grounded** | All cited links come strictly from retrieved `source_documents` with publisher & normalized ISO-8601 timestamps; prompt rules forbid fabricated URLs |
| **Agent Completion Rate** | **100.0%** | All 4 specialized agents + Supervisor finished cleanly across tested NSE stocks (using deterministic fallback cleanly whenever LLM API is offline) |
| **Error Recovery** | **Pass (`retries_used = 1`)** | Injected `failed` Fundamental Agent output triggered LangGraph bounded retry (`MAX_AGENT_RETRIES = 1`) and recovered without crashing or looping |
| **Response Time** | **5.3s – 51.9s (fallback) / ~13s–18s (live LLM)** | Local fallback benchmark: `INFY.NS` `5,258 ms`, `RELIANCE.NS` `14,341 ms`, `HDFCBANK.NS` `51,935 ms`; Render live LLM `INFY.NS` measured `13s–18s`. Progressive UI renders charts at `0ms–2s` before agent completion |
| **Operational Cost** | **\$0.00 (fallback) / Tracked via `usageMetadata`** | Live runs compute estimated USD cost per report from Gemini `promptTokenCount`, `candidatesTokenCount`, and `thoughtsTokenCount` on `/api/admin/overview` (`$0.075/1M` input, `$0.30/1M` output Flash-Lite pricing) |
| **Report Completeness** | **100.0% (5 / 5 sections)** | Checked across Advisory Verdict, Factual vs. AI Baseline, Conflicts & Watchpoints, Catalysts & Sources, and Data Limitations |

---

## 2. Project Limitations
- **External Provider Throttling:** Shared cloud IPs (such as Render) can encounter Yahoo Finance `HTTP 429 / 401 Invalid Crumb` on `quoteSummary`; StockSage mitigates this with `fast_info` and Screener.in NSE ratio fallbacks, though multi-year statement depth still depends on `yfinance` timeseries feeds.
- **Short Default Window:** Default `3mo` (`65` trading bars) captures short-to-medium momentum well (`SMA-20/50`) but cannot capture full multi-year business cycles or 200-day trends unless the user switches to `1y`.
- **Single-Region Equities:** Currently seeded and tuned for Indian **NSE** equities (`ticker_map` + `.NS` resolution) and English Google News RSS (`en-IN`).
- **In-Memory Telemetry:** Runtime latency/token metrics reset across worker restarts unless persisted separately; per-run execution logs and task timings remain stored in PostgreSQL (`agent_results`, `research_tasks`).
- **Informational Advisory Only:** Outputs synthesize public market data and AI reasoning; StockSage does not execute trades or verify live order-book liquidity.

---

## 3. Future Enhancements
- **Scheduled Background Refresh:** Periodic watchlist monitoring and alert notifications on price/RSI thresholds or breaking corporate filings.
- **NSE/BSE Official Filing Integration:** Direct ingestion of quarterly exchange filings (BSE/NSE XBRL/PDF announcements) to reduce reliance on RSS news summaries.
- **Persistent Evaluation Log Table:** Storing token usage and estimated cost per task in PostgreSQL for long-term cost analytics across deployments.
- **Multi-Stock Side-by-Side Comparison:** Comparative peer valuation and relative strength charts across sector competitors (e.g., `INFY` vs `TCS`).

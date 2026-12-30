"""Live smoke check of the Milestone 2 agents against real data (no server, no MongoDB needed).

    cd backend
    python -m scripts.live_check RELIANCE NSE            # prices + statements (+ news if NEWS_API_KEY is set)
    python -m scripts.live_check AAPL US MSFT,GOOGL      # with peer comparison

Prints each agent's status, key numbers and warnings so you can see immediately whether the
data provider, the statement mapping and the news key are working on your machine.
"""
import sys

import mongomock

from app.config import get_settings
from app.models import RESEARCH_TASKS, utcnow
from app.services.analysis import AnalysisService
from app.services.market_data import MarketDataService, YFinanceProvider, normalize_ticker
from app.services.news_provider import NewsAPIProvider

KEY_METRICS = {
    "technical": ["last_close", "rsi_14", "sma_50", "sma_200", "macd"],
    "fundamental": ["revenue", "net_margin", "roe", "debt_to_equity", "pe", "pb", "revenue_growth_yoy"],
    "news": ["article_count", "net_sentiment"],
    "risk": ["hist_vol_annualized", "max_drawdown", "var_95_1d"],
}


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    market = argv[2] if len(argv) > 2 else "NSE"
    peers = tuple(p.strip() for p in argv[3].split(",")) if len(argv) > 3 else ()
    ticker = normalize_ticker(argv[1], market)
    s = get_settings()

    db = mongomock.MongoClient(tz_aware=True)["live_check"]      # throwaway in-memory store
    news = NewsAPIProvider(api_key=s.news_api_key) if s.news_api_key else None
    svc = AnalysisService(db, MarketDataService(YFinanceProvider()), news,
                          news_days=s.news_lookback_days, max_retries=s.agent_max_retries)
    task = {"_id": "live", "user_id": "live", "ticker": ticker, "market": market,
            "requested_period": "1y", "status": "data_collected", "created_at": utcnow(),
            "completed_at": None}
    db[RESEARCH_TASKS].insert_one(task)

    print(f"Running agents for {ticker} ({market})" + (f" with peers {', '.join(peers)}" if peers else "") + " ...\n")
    results = svc.run_all(task, peers)
    for name, out in results.items():
        print(f"== {name}: {out.status.value}" + (f"  ({out.error})" if out.error else ""))
        for key in KEY_METRICS[name]:
            m = out.metrics.get(key)
            if m is not None:
                print(f"   {key:<22} {m.value if m.value is not None else '-'}" + (f"   [{m.note}]" if m.note else ""))
        if name == "news":
            for item in out.artifacts.get("items", [])[:3]:
                print(f"   - {item['published_at'][:10]} [{item['sentiment']}] {item['title']}\n     {item['url']}")
        for lim in out.limitations[:4]:
            print(f"   ! {lim}")
        print()
    if news is None:
        print("NEWS_API_KEY is not set, so the news agent was skipped (set it in backend/.env).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

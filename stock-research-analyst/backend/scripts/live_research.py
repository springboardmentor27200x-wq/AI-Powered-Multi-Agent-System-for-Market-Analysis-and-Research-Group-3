"""Run the full supervised workflow against real data (no server, no MongoDB needed) and print what happened.

    cd backend
    python -m scripts.live_research RELIANCE NSE
    python -m scripts.live_research AAPL US "is it risky?"      # optional focus question

Needs `pip install -r requirements.txt` (LangGraph). Uses NEWS_API_KEY and ANTHROPIC_API_KEY from .env if set.
"""
import sys

import mongomock

from app.config import get_settings
from app.deps import get_llm
from app.models import RESEARCH_TASKS, utcnow
from app.services.analysis import AnalysisService
from app.services.market_data import MarketDataService, YFinanceProvider, normalize_ticker
from app.services.news_provider import NewsAPIProvider
from app.services.store import ResearchStore
from app.supervisor.report import render_markdown
from app.supervisor.supervisor import Supervisor


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    market = argv[2] if len(argv) > 2 else "NSE"
    question = argv[3] if len(argv) > 3 else ""
    ticker = normalize_ticker(argv[1], market)
    s = get_settings()

    db = mongomock.MongoClient(tz_aware=True)["live_research"]          # throwaway in-memory store
    news = NewsAPIProvider(api_key=s.news_api_key) if s.news_api_key else None
    svc = AnalysisService(db, MarketDataService(YFinanceProvider()), news, news_days=s.news_lookback_days, max_retries=0)
    llm = get_llm()
    task = {"_id": "live", "user_id": "live", "ticker": ticker, "market": market, "requested_period": "1y",
            "status": "data_collected", "created_at": utcnow(), "completed_at": None}
    db[RESEARCH_TASKS].insert_one(task)

    print(f"Researching {ticker} ({market})" + (f", focus: {question!r}" if question else "")
          + f". News: {'on' if news else 'off (no NEWS_API_KEY)'}. LLM: {llm.model if llm else 'off (template summary)'}.\n")
    sup = Supervisor(svc, ResearchStore(db), llm, max_retries=s.supervisor_max_retries, backoff_seconds=s.supervisor_backoff_seconds)
    final = sup.run(task, question)

    for e in final["events"]:
        print(f"  {e['ts'][11:19]}  {e['message']}")
    print(f"\nResult: {final['status']}   duration: {sup.workflow_doc(final)['duration_ms'] / 1000:.1f}s   LLM calls: {final['llm_usage']['calls']}\n")
    if final.get("report"):
        print(render_markdown(final["report"]))
    return 0 if final["status"] != "failed" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

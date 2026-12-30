"""Print this user's (or a throwaway in-memory user's) evaluation summary and the calculation self-test,
against live data, with no server needed.

    cd backend
    python -m scripts.live_evaluate RELIANCE NSE
"""
import sys

import mongomock

from app.config import get_settings
from app.deps import get_llm
from app.evaluation.calculations import run_self_test
from app.evaluation.system import evaluate_system
from app.models import RESEARCH_TASKS, utcnow
from app.services.analysis import AnalysisService
from app.services.market_data import MarketDataService, YFinanceProvider, normalize_ticker
from app.services.news_provider import NewsAPIProvider
from app.services.store import ResearchStore
from app.supervisor.supervisor import Supervisor


def main(argv: list[str]) -> int:
    market = argv[2] if len(argv) > 2 else "NSE"
    ticker = normalize_ticker(argv[1], market) if len(argv) > 1 else None
    s = get_settings()
    db = mongomock.MongoClient(tz_aware=True)["live_evaluate"]

    if ticker:
        news = NewsAPIProvider(api_key=s.news_api_key) if s.news_api_key else None
        svc = AnalysisService(db, MarketDataService(YFinanceProvider()), news, news_days=s.news_lookback_days, max_retries=0)
        task = {"_id": "live", "user_id": "live", "ticker": ticker, "market": market, "requested_period": "1y",
               "status": "data_collected", "created_at": utcnow(), "completed_at": None}
        db[RESEARCH_TASKS].insert_one(task)
        print(f"Running research on {ticker} first, so the evaluation has something to summarise...\n")
        Supervisor(svc, ResearchStore(db), get_llm(), max_retries=s.supervisor_max_retries,
                  backoff_seconds=s.supervisor_backoff_seconds).run(task)

    print("=== Calculation accuracy self-test ===")
    calc = run_self_test()
    for c in calc["checks"]:
        print(f"  [{'PASS' if c['passed'] else 'FAIL'}] {c['name']:35s} deviation={c['deviation']:.2e}")
    print(f"  {calc['summary']['passed']}/{calc['summary']['total']} passed\n")

    print("=== Evaluation summary ===")
    summary = evaluate_system(db, "live", limit=s.evaluation_max_tasks,
                              input_price_per_mtok=s.anthropic_input_cost_per_mtok,
                              output_price_per_mtok=s.anthropic_output_cost_per_mtok)
    import json
    print(json.dumps(summary, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

"""Offline acceptance benchmark. Run from backend with uv run python -m app.evaluate."""

import json
import os
import secrets
import socket
from email.utils import parsedate_to_datetime
from math import isclose, sqrt
from statistics import mean, median
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch
from xml.etree import ElementTree

import pandas as pd
from alembic.config import Config
from fastapi.testclient import TestClient

from alembic import command
from app.cli import seed_instruments
from app.config import BACKEND_ROOT, get_settings
from app.db import get_sessionmaker, reset_engine
from app.schemas.reports import ReportContent

FIXTURES = BACKEND_ROOT / "app/data/fixtures"
SYMBOLS = ("AAPL", "RELIANCE.NS", "MSFT", "TCS.NS")
SECTIONS = {"fundamental", "technical", "news", "risk"}


def weighted_average(series: pd.Series, n: int, alpha: float) -> pd.Series:
    """Use the average of the first n observations as the seed for pandas EWM."""
    values = series.dropna()
    seeded = values.iloc[n - 1 :].copy()
    seeded.iloc[0] = values.iloc[:n].mean()
    return seeded.ewm(alpha=alpha, adjust=False).mean()


def references(symbol: str):
    """Independent of the application providers, validator and specialist formulas."""
    frame = pd.read_csv(FIXTURES / f"{symbol}.csv", parse_dates=["date"], index_col="date")
    prices = frame.sort_index()["adj_close"]
    prices = prices.loc[prices.index.max() - pd.Timedelta(days=365) :]
    macd = weighted_average(prices, 12, 2 / 13) - weighted_average(prices, 26, 2 / 27)
    signal = weighted_average(macd, 9, 2 / 10)
    gains = weighted_average(prices.diff().clip(lower=0), 14, 1 / 14)
    losses = weighted_average(-prices.diff().clip(upper=0), 14, 1 / 14)
    expected = {
        "sma": prices.rolling(20).mean().iloc[-1],
        "ema": weighted_average(prices, 20, 2 / 21).iloc[-1],
        "rsi": 100 - 100 / (1 + gains.iloc[-1] / losses.iloc[-1]),
        "macd": macd.iloc[-1],
        "macd_signal": signal.iloc[-1],
        "macd_histogram": (macd - signal).iloc[-1],
        "annualized_volatility": prices.pct_change().std(ddof=1) * sqrt(252),
        "maximum_drawdown": (prices / prices.cummax() - 1).min(),
    }
    facts = {}
    statement = json.loads((FIXTURES / "fundamentals.json").read_text()).get(symbol)
    if statement:
        years = statement["years"]
        current, prior = sorted(years, reverse=True)[:2]
        a, b = years[current], years[prior]
        expected.update(
            revenue_growth=a["revenue"] / b["revenue"] - 1,
            roe=2 * a["income"] / (a["equity"] + b["equity"]),
            net_margin=a["income"] / a["revenue"],
            debt_to_equity=a["debt"] / a["equity"],
            price_to_annual_earnings=statement["market_cap"] / a["income"],
            price_to_book=statement["market_cap"] / a["equity"],
        )
        currency = json.loads((FIXTURES / "_meta.json").read_text())[symbol]["currency"]
        claim = (
            f"Annual net income moved from {b['income']:,} {currency} "
            f"({prior}) to {a['income']:,} ({current})."
        )
        facts["fundamental"] = (claim, f"https://example.org/synthetic-fundamentals/{symbol}", None)
    for item in ElementTree.parse(FIXTURES / "news.xml").findall("channel/item"):
        if item.findtext("title").upper().startswith(symbol.split(".")[0] + " "):
            facts["news"] = (
                item.findtext("description"),
                item.findtext("link"),
                parsedate_to_datetime(item.findtext("pubDate")),
            )
    return expected, facts


def audit(symbol: str, report: ReportContent) -> dict:
    expected, facts = references(symbol)
    evidence = report.evidence
    sources = report.sources
    covered = {
        key
        for key, row in evidence.items()
        if row.source_ids and all(i in sources for i in row.source_ids)
    }
    claims = [row for row in evidence.values() if row.kind == "fact"]
    correct = set()
    for row in claims:
        if row.section not in facts or len(row.source_ids) != 1:
            continue
        text, url, published = facts[row.section]
        src = sources.get(row.source_ids[0])
        if src and (row.text, str(src.url), src.published_at) == (text, url, published):
            correct.add(row.section)

    metrics = report.metrics
    observed = {}
    if metrics:
        if metrics.fundamentals:
            observed.update(metrics.fundamentals.ratios)
        if metrics.technical:
            observed.update(
                metrics.technical.model_dump(
                    include={"sma", "ema", "rsi", "macd", "macd_signal", "macd_histogram"}
                )
            )
        if metrics.risk:
            observed.update(
                maximum_drawdown=metrics.risk.maximum_drawdown,
                annualized_volatility=metrics.risk.annualized_volatility,
            )
    wrong = [
        key
        for key, value in expected.items()
        if observed.get(key) is None or not isclose(observed[key], value, abs_tol=1e-8)
    ]
    # Missing data must be explicitly disclosed for the two price-only listings.
    available = {"technical", "risk", *facts}
    present = {row.section for row in evidence.values()}
    complete = (
        report.ticker == symbol.split(".")[0] == report.overview.symbol
        and symbol == report.overview.provider_symbol
        and report.period.value == "1Y"
        and not report.skipped_sections
        and set(report.quality) == SECTIONS
        and available <= present
        and all(report.quality[k] in {"success", "partial"} for k in available)
        and all(
            report.quality[k] == "unavailable" and report.limitations.get(k) and k not in present
            for k in SECTIONS - available
        )
        and (symbol != "RELIANCE.NS" or "conflicts" in present)
    )
    return {
        "complete": complete,
        "usable_sections": len(present & SECTIONS),
        "evidence_covered": len(covered),
        "evidence_total": len(evidence),
        "interpretations_covered": sum(
            set(item.evidence_ids) <= covered for item in report.interpretations
        ),
        "interpretations_total": len(report.interpretations),
        "facts_correct": len(correct),
        "facts_reported": len(claims),
        "facts_expected": len(facts),
        "calculations_total": len(expected),
        "calculation_errors": wrong,
    }


def run_task(client: TestClient, symbol: str) -> dict:
    ticker = symbol.split(".")[0]
    search = client.get("/api/instruments/search", params={"q": ticker})
    search.raise_for_status()
    iid = next(i["id"] for i in search.json()["items"] if i["symbol"] == ticker)
    start = monotonic()
    response = client.post("/api/research", json={"instrument_id": iid, "period": "1Y"})
    response.raise_for_status()
    task_id = response.json()["task_id"]
    while monotonic() - start < 30:
        response = client.get(f"/api/research/{task_id}")
        response.raise_for_status()
        task = response.json()
        if task["status"] in {"completed", "failed"}:
            break
        sleep(0.01)
    else:
        return {"symbol": symbol, "status": "timeout"}
    row = {
        "symbol": symbol,
        "status": task["status"],
        "worker_elapsed_ms": task["elapsed_ms"],
        "model_usage": task["model_usage"],
    }
    agents = {a["agent"]: a for a in task["agents"]}
    row["specialists_completed"] = sum(
        agents.get(k, {}).get("status") == "completed" for k in SECTIONS
    )
    row["news_attempts"] = agents["news"]["attempts"]
    if task["status"] == "completed":
        response = client.get(f"/api/reports/{task['report_id']}")
        response.raise_for_status()
        row["elapsed_ms"] = round((monotonic() - start) * 1000, 1)
        report = ReportContent.model_validate(response.json()["content"])
        if report.provider_mode != "recorded" or report.synthesis_mode != "deterministic":
            raise RuntimeError("Unexpected live provider or report model in offline benchmark")
        row.update(audit(symbol, report))
    else:
        row["error"] = task["error"]
    return row


def benchmark(client: TestClient) -> dict:
    from app.services import news

    analyze = news.analyze
    injected = False

    def fail_once(*args, **kwargs):
        nonlocal injected
        if not injected:
            injected = True
            raise TimeoutError("Simulated news timeout")
        return analyze(*args, **kwargs)

    with patch.object(news, "analyze", fail_once):
        rows = [run_task(client, symbol) for symbol in SYMBOLS]
    times = [row["elapsed_ms"] for row in rows if "elapsed_ms" in row]
    recovered = rows[0].get("news_attempts") == 2 and rows[0].get("complete", False)
    passed = recovered and all(
        r["status"] == "completed"
        and r["complete"]
        and r["model_usage"] == {"input_tokens": 0, "output_tokens": 0, "estimated_cost_usd": 0}
        and r["specialists_completed"] == 4
        and r["facts_correct"] == r["facts_reported"] == r["facts_expected"]
        and r["evidence_covered"] == r["evidence_total"]
        and r["interpretations_covered"] == r["interpretations_total"]
        and not r["calculation_errors"]
        for r in rows
    )
    return {
        "passed": passed,
        "tasks_completed": len(times),
        "tasks_total": len(rows),
        "mean_ms": round(mean(times), 1) if times else None,
        "median_ms": round(median(times), 1) if times else None,
        "news_retry_recovered": recovered,
        "runs": rows,
    }


def main():
    with TemporaryDirectory(prefix="stock-evaluation-") as directory:
        os.environ.update(
            DATABASE_URL=f"sqlite:///{directory}/evaluation.db",
            PROVIDER_MODE="recorded",
            ENVIRONMENT="test",
            LOG_LEVEL="WARNING",
            GEMINI_API_KEY="",
            MARKET_DATA_TOKEN="",
            MARKET_DATA_URL="",
            RESEARCH_MAX_ATTEMPTS="3",
            JWT_SECRET=secrets.token_hex(32),
            FIXTURES_DIR=str(FIXTURES),
            UNIVERSE_PATH=str(FIXTURES.parent / "universe.csv"),
            LANGSMITH_TRACING="false",
            LANGCHAIN_TRACING_V2="false",
        )
        get_settings.cache_clear()
        reset_engine()
        from app.main import create_app

        with (
            patch.object(socket.socket, "connect", side_effect=RuntimeError("Offline")) as calls,
            patch.object(socket.socket, "connect_ex", side_effect=RuntimeError("Offline")) as ex,
        ):
            command.upgrade(Config("alembic.ini"), "head")
            with get_sessionmaker()() as db:
                seed_instruments(db, get_settings().universe_path)
            with TestClient(create_app(), base_url="https://testserver") as client:
                user = {"email": "eval@example.com", "password": secrets.token_hex(20)}
                client.post("/api/auth/register", json=user).raise_for_status()
                result = benchmark(client)
            reset_engine()
            calls.assert_not_called()
            ex.assert_not_called()
        if result["passed"]:
            result["external_api_cost_usd_per_task"] = mean(
                row["model_usage"]["estimated_cost_usd"] for row in result["runs"]
            )
        print(json.dumps(result, indent=2))
        if not result["passed"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()

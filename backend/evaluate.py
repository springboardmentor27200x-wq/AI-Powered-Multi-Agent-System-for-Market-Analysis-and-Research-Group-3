"""Milestone 4 evaluation. Run from the backend folder: python evaluate.py
Writes evaluation_results.md. Does not touch the database."""
import math
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
import yfinance as yf
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))

from multi_agent_graph import research_graph  # noqa: E402

STOCKS = ["HCLTECH", "TCS", "INFY", "RELIANCE", "WIPRO"]
AGENTS = ("fundamental", "technical", "news", "risk")
TOLERANCE = 0.02


# ---------- independent reference calculations (plain Python, no pandas) ----------
def ema_series(values, span):
    a, out = 2 / (span + 1), [values[0]]
    for v in values[1:]:
        out.append(a * v + (1 - a) * out[-1])
    return out


def rsi(values, n=14):
    moves = [b - a for a, b in zip(values, values[1:])]
    gain = sum(max(m, 0) for m in moves[:n]) / n
    loss = sum(max(-m, 0) for m in moves[:n]) / n
    for m in moves[n:]:
        gain = (gain * (n - 1) + max(m, 0)) / n
        loss = (loss * (n - 1) + max(-m, 0)) / n
    if loss == 0:
        return 100.0 if gain > 0 else 50.0
    return 100 - 100 / (1 + gain / loss)


def reference_values(close):
    returns = [b / a - 1 for a, b in zip(close, close[1:])]
    peak, worst = close[0], 0.0
    for price in close:
        peak = max(peak, price)
        worst = min(worst, price / peak - 1)
    macd = [a - b for a, b in zip(ema_series(close, 12), ema_series(close, 26))]
    ref = {
        "ema 12": ema_series(close, 12)[-1],
        "ema 26": ema_series(close, 26)[-1],
        "rsi 14": rsi(close),
        "macd": macd[-1],
        "macd signal": ema_series(macd, 9)[-1],
        "volatility annual pct": statistics.stdev(returns) * math.sqrt(252) * 100,
        "max drawdown pct": worst * 100,
    }
    for n in (20, 50, 200):
        if len(close) >= n:
            ref[f"sma {n}"] = sum(close[-n:]) / n
    return ref


# ---------- one research run ----------
def fetch_rows(symbol):
    hist = yf.Ticker(symbol).history(period="1y").dropna(subset=["Open", "High", "Low", "Close"])
    if hist.empty:
        raise RuntimeError("no price history")
    return [{"date": d.strftime("%Y-%m-%d"), "open": float(r["Open"]), "high": float(r["High"]),
             "low": float(r["Low"]), "close": float(r["Close"]), "volume": int(r["Volume"])}
            for d, r in hist.iterrows()]


def link_ok(url):
    try:
        res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15, stream=True)
        return res.status_code < 400
    except requests.RequestException:
        return False


def evaluate(ticker):
    symbol = f"{ticker}.NS"
    start = time.perf_counter()
    rows = fetch_rows(symbol)
    state = research_graph.invoke({
        "ticker": ticker, "symbol": symbol, "market": "NSE", "period": "1y",
        "source_meta": {"name": "Yahoo Finance (yfinance)", "url": f"https://finance.yahoo.com/quote/{symbol}",
                        "retrieved_at": datetime.now(timezone.utc).isoformat()},
        "clean_rows": rows, "retry_counts": {}, "errors": {}, "conflicts": [],
        "source_documents": [], "execution_trace": [],
    })
    seconds = time.perf_counter() - start
    report = state["final_report"]
    details = report["agent_details"]

    metrics = details["technical"].get("metrics") or {}
    checks = []
    for name, expected in reference_values([r["close"] for r in rows]).items():
        got = metrics.get(name)
        ok = isinstance(got, (int, float)) and abs(got - expected) <= TOLERANCE
        checks.append((name, got, round(expected, 2), ok))

    sections = {
        "company overview": report.get("company_overview"),
        **{a: details[a].get("summary") for a in AGENTS},
        "conflicting findings": report["ai_interpretation"].get("conflicting_findings") is not None,
        "sources": report["factual_data"].get("sources"),
        "limitations": report.get("limitations"),
    }
    summary = report["ai_interpretation"]["executive_summary"]
    return {
        "ticker": ticker,
        "seconds": seconds,
        "agents_ok": sum(details[a].get("status") == "success" for a in AGENTS),
        "complete": sum(bool(v) for v in sections.values()) / len(sections) * 100,
        "checks": checks,
        "llm": not summary.startswith("Multi-agent synthesis for"),
        "sources": [(s["title"], s["source_url"], link_ok(s["source_url"])) for s in report["factual_data"]["sources"]],
    }


def main():
    results, failures = [], []
    for ticker in STOCKS:
        print(f"Running {ticker} ...", flush=True)
        try:
            results.append(evaluate(ticker))
        except Exception as exc:
            failures.append(f"{ticker}: {exc}")
            print(f"  failed: {exc}")
    if not results:
        print("No run succeeded.")
        return

    checks = [c for r in results for c in r["checks"]]
    sources = [s for r in results for s in r["sources"]]
    times = [r["seconds"] for r in results]
    lines = [
        "# Evaluation Results", "", f"Run on {datetime.now():%Y-%m-%d %H:%M}, NSE, 1 year data.", "",
        "| Metric | Result |", "|---|---|",
        f"| Task completion rate | {len(results)}/{len(STOCKS)} |",
        f"| Agent completion rate | {sum(r['agents_ok'] for r in results)}/{4 * len(results)} |",
        f"| Report completeness | {statistics.mean(r['complete'] for r in results):.0f}% |",
        f"| Technical calculation accuracy | {sum(c[3] for c in checks)}/{len(checks)} within {TOLERANCE} |",
        f"| Response time (average / max) | {statistics.mean(times):.1f}s / {max(times):.1f}s |",
        f"| Reports with LLM summary | {sum(r['llm'] for r in results)}/{len(results)} |",
        f"| Source links reachable | {sum(s[2] for s in sources)}/{len(sources)} |", "",
        "## Per stock", "", "| Stock | Time (s) | Agents OK | Calculations OK |", "|---|---|---|---|",
    ]
    lines += [f"| {r['ticker']} | {r['seconds']:.1f} | {r['agents_ok']}/4 | {sum(c[3] for c in r['checks'])}/{len(r['checks'])} |"
              for r in results]
    lines += ["", "## Calculation mismatches", ""]
    bad = [f"- {r['ticker']} {n}: app={g}, reference={e}" for r in results for n, g, e, ok in r["checks"] if not ok]
    lines += bad or ["None."]
    lines += ["", "## Citation correctness (check by hand)", "",
              "| Source | Link opens | Supports the claim? |", "|---|---|---|"]
    lines += [f"| [{t.replace('|', '-')}]({u}) | {'yes' if ok else 'no'} | |" for t, u, ok in sources]
    if failures:
        lines += ["", "## Failed runs", ""] + [f"- {f}" for f in failures]
    Path(__file__).with_name("evaluation_results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[4:13]))
    print("\nSaved evaluation_results.md")


if __name__ == "__main__":
    main()
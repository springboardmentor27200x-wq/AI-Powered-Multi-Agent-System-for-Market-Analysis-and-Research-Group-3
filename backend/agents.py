"""Research agents: Fundamental, Technical, News & Sentiment, Risk.

Each run_* function returns a dict with: status, label, summary, metrics/insights, limitations.
They RAISE on missing/empty provider data so the LangGraph supervisor can retry them
and finally mark them "unavailable" (instead of silently returning fake "success").
"""
import re
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import yfinance as yf

import ratios


# ======================= Fundamental =======================
RECONCILE_TOLERANCE_PCT = 15.0   # statement-based vs provider-reported (annual vs trailing figures differ a little)
METRIC_ORDER = ["eps", "pe ratio", "pb ratio", "roe pct", "net margin pct", "debt to equity",
                "current ratio", "revenue growth pct", "net income growth pct"]
RECONCILED = ("pe ratio", "pb ratio", "roe pct", "net margin pct", "debt to equity", "current ratio")

_LABELS = {
    "revenue": ["Total Revenue", "Operating Revenue"],
    "net_income": ["Net Income", "Net Income Common Stockholders"],
    "equity": ["Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"],
    "debt": ["Total Debt"],
    "current_assets": ["Current Assets", "Total Current Assets"],
    "current_liabilities": ["Current Liabilities", "Total Current Liabilities"],
}


def _sorted_statement(df):
    """Newest fiscal year first."""
    if df is None or getattr(df, "empty", True):
        return None
    try:
        return df.sort_index(axis=1, ascending=False)
    except Exception:
        return df


def _stmt_value(df, labels, col=0):
    """First available row label -> value in column `col` (0 = latest year, 1 = previous year)."""
    if df is None:
        return None
    for label in labels:
        if label in df.index:
            try:
                value = df.loc[label].iloc[col]
            except (IndexError, KeyError):
                continue
            if pd.notna(value):
                return float(value)
    return None


def _load_statements(ticker):
    """Annual income statement and balance sheet; (None, None) when the provider has none."""
    try:
        return _sorted_statement(ticker.financials), _sorted_statement(ticker.balance_sheet)
    except Exception:
        return None, None


def _provider_metrics(info: dict) -> dict:
    def pct(x):
        return round(x * 100, 2) if x is not None else None

    def rnd(x):
        return round(x, 2) if x is not None else None

    dte = info.get("debtToEquity")
    return {
        "eps": rnd(info.get("trailingEps")),
        "pe ratio": rnd(info.get("trailingPE")),
        "pb ratio": rnd(info.get("priceToBook")),
        "roe pct": pct(info.get("returnOnEquity")),
        "net margin pct": pct(info.get("profitMargins")),
        "debt to equity": round(dte / 100, 2) if dte is not None else None,   # Yahoo reports it in percent
        "current ratio": rnd(info.get("currentRatio")),
        "revenue growth pct": pct(info.get("revenueGrowth")),
        "net income growth pct": pct(info.get("earningsGrowth")),
    }


def _calculated_metrics(info: dict, income, balance) -> dict:
    """Ratios computed by OUR validated functions (ratios.py) from the annual statements."""
    rev0, rev1 = _stmt_value(income, _LABELS["revenue"], 0), _stmt_value(income, _LABELS["revenue"], 1)
    ni0, ni1 = _stmt_value(income, _LABELS["net_income"], 0), _stmt_value(income, _LABELS["net_income"], 1)
    equity = _stmt_value(balance, _LABELS["equity"], 0)
    debt = _stmt_value(balance, _LABELS["debt"], 0)
    cur_assets = _stmt_value(balance, _LABELS["current_assets"], 0)
    cur_liab = _stmt_value(balance, _LABELS["current_liabilities"], 0)

    price = info.get("currentPrice") or info.get("regularMarketPrice")
    eps, market_cap = info.get("trailingEps"), info.get("marketCap")
    # Price is in the trading currency, statements in the reporting currency. If they differ, P/E and P/B would be wrong.
    trading_ccy, reporting_ccy = info.get("currency"), info.get("financialCurrency")
    same_currency = not (trading_ccy and reporting_ccy and trading_ccy != reporting_ccy)

    return {
        "pe ratio": ratios.pe_ratio(price, eps) if same_currency else None,
        "pb ratio": ratios.pb_ratio(market_cap, equity) if same_currency else None,
        "roe pct": ratios.roe_pct(ni0, equity),
        "net margin pct": ratios.net_margin_pct(ni0, rev0),
        "debt to equity": ratios.debt_to_equity(debt, equity),
        "current ratio": ratios.current_ratio(cur_assets, cur_liab),
        "revenue growth pct": ratios.growth_pct(rev0, rev1),
        "net income growth pct": ratios.growth_pct(ni0, ni1),
    }


def _reconcile(calculated: dict, provider: dict) -> list:
    rows = []
    for name in RECONCILED:
        c, p = calculated.get(name), provider.get(name)
        if c is None or p is None:
            continue
        diff = round(abs(c - p) / abs(p) * 100, 2) if p != 0 else None
        agrees = (diff is not None and diff <= RECONCILE_TOLERANCE_PCT) or (p == 0 and c == 0)
        rows.append({"metric": name, "calculated": c, "provider": p, "diff_pct": diff, "agrees": bool(agrees)})
    return rows


def run_fundamental_agent(ticker_symbol: str):
    ticker = yf.Ticker(ticker_symbol)
    info = ticker.info or {}
    income, balance = _load_statements(ticker)

    provider = _provider_metrics(info)
    calculated = _calculated_metrics(info, income, balance)

    # Prefer our own calculation; fall back to the provider value; otherwise N/A.
    metrics, sources = {}, {}
    for name in METRIC_ORDER:
        if calculated.get(name) is not None:
            metrics[name], sources[name] = calculated[name], "calculated"
        elif provider.get(name) is not None:
            metrics[name], sources[name] = provider[name], "provider"
        else:
            metrics[name], sources[name] = "N/A", "unavailable"

    valid_count = sum(1 for v in metrics.values() if v != "N/A")
    if valid_count == 0:
        # Raise so the supervisor retries / marks "unavailable" instead of faking a result.
        raise RuntimeError("No fundamental data returned by provider")

    def num(name):
        v = metrics[name]
        return v if isinstance(v, (int, float)) else None

    net_margin, rev_growth, roe, curr_ratio = num("net margin pct"), num("revenue growth pct"), num("roe pct"), num("current ratio")
    score = 0
    insights = []
    if net_margin is not None and net_margin > 15:
        score += 1
        insights.append(f"Healthy net margin ({net_margin}%).")
    if rev_growth is not None and rev_growth > 0:
        score += 1
        insights.append(f"Revenue grew {rev_growth}% year over year.")
    if roe is not None and roe > 15:
        score += 1
        insights.append(f"Strong return on equity ({roe}%).")
    if curr_ratio is not None and curr_ratio < 1:
        score -= 1
        insights.append(f"Current ratio {curr_ratio} is below 1; short-term liquidity may be tight.")

    label = "strong" if score >= 2 else "moderate" if score >= 0 else "weak"

    reconciliation = _reconcile(calculated, provider)
    limitations = []
    statement_metrics = [n for n in METRIC_ORDER if n not in ("eps", "pe ratio")]   # P/E needs only price and EPS
    if any(sources[n] == "calculated" for n in statement_metrics):
        limitations.append("Ratios are calculated from the latest annual financial statements; growth compares the two most recent fiscal years.")
    else:
        limitations.append("Financial statements were unavailable; ratios are provider-reported values.")
    for row in reconciliation:
        if not row["agrees"]:
            limitations.append(
                f"{row['metric']}: calculated {row['calculated']} differs from provider-reported {row['provider']} "
                f"({row['diff_pct']}% apart; annual statements vs trailing data).")
    limitations.append("Peer comparison is not included in this version (needs a peer dataset).")

    profile = {k: v for k, v in {
        "name": info.get("longName") or info.get("shortName"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "country": info.get("country"),
        "exchange": info.get("fullExchangeName") or info.get("exchange"),
        "currency": info.get("currency") or info.get("financialCurrency"),
        "market_cap": info.get("marketCap"),
        "website": info.get("website"),
    }.items() if v}

    return {
        "status": "success",
        "label": label,
        "score": score,
        "summary": f"Fundamentals look {label} based on {valid_count} available metrics (rule-based scoring, score={score}).",
        "metrics": metrics,
        "metric_sources": sources,
        "reconciliation": reconciliation,
        "profile": profile,
        "insights": insights or ["Insufficient fundamental metrics for detailed commentary."],
        "limitations": limitations,
    }


# ======================= Technical =======================
def rsi_wilder(close: pd.Series, period: int = 14) -> pd.Series:
    """Standard Wilder RSI (first average = simple mean of first `period` moves, then Wilder smoothing)."""
    values = close.to_numpy(dtype=float)
    out = np.full(len(values), np.nan)
    if len(values) <= period:
        return pd.Series(out, index=close.index)

    deltas = np.diff(values)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = gains[:period].mean()
    avg_loss = losses[:period].mean()

    def _rsi(g, l):
        if l == 0:
            return 100.0 if g > 0 else 50.0
        return 100.0 - 100.0 / (1.0 + g / l)

    out[period] = _rsi(avg_gain, avg_loss)
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        out[i + 1] = _rsi(avg_gain, avg_loss)
    return pd.Series(out, index=close.index)


def run_technical_agent(df: pd.DataFrame):
    close = df["Close"].astype(float)
    dates = [str(d) for d in df["Date"].tolist()]   # always plain strings (schema requires List[str])

    returns = close.pct_change().dropna()
    if len(close) < 5 or len(returns) < 2:
        raise ValueError("Not enough price history to compute technical indicators")

    sma20 = close.rolling(20).mean()
    sma50 = close.rolling(50).mean()
    sma200 = close.rolling(200).mean()
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    rsi14 = rsi_wilder(close, 14)

    macd = ema12 - ema26
    macd_signal = macd.ewm(span=9, adjust=False).mean()
    macd_hist = macd - macd_signal

    vol_annual = float(returns.std() * np.sqrt(252) * 100)
    cum = (1 + close.pct_change().fillna(0)).cumprod()
    max_dd = float(((cum - cum.cummax()) / cum.cummax()).min() * 100)

    def safe_last(series):
        val = series.iloc[-1]
        return round(float(val), 2) if pd.notna(val) else "N/A"

    last_close = safe_last(close)
    v_sma50 = safe_last(sma50)
    v_sma200 = safe_last(sma200)
    v_rsi = safe_last(rsi14)
    v_macd = safe_last(macd)
    v_sig = safe_last(macd_signal)

    score = 0
    insights = []
    if isinstance(v_sma50, float) and isinstance(last_close, float):
        if last_close > v_sma50:
            score += 1
            insights.append("Price is above the 50-day SMA (bullish).")
        else:
            score -= 1
            insights.append("Price is below the 50-day SMA (bearish).")
    if isinstance(v_sma50, float) and isinstance(v_sma200, float):
        if v_sma50 > v_sma200:
            score += 1
            insights.append("50-day SMA is above 200-day SMA (golden-cross regime).")
        else:
            score -= 1
            insights.append("50-day SMA is below 200-day SMA (death-cross regime).")
    if isinstance(v_rsi, float) and v_rsi >= 70:
        insights.append(f"RSI {v_rsi} is overbought (>=70).")
    elif isinstance(v_rsi, float) and v_rsi <= 30:
        insights.append(f"RSI {v_rsi} is oversold (<=30).")
    if isinstance(v_macd, float) and isinstance(v_sig, float):
        if v_macd > v_sig:
            insights.append("MACD is above its signal line (bullish momentum).")
        else:
            insights.append("MACD is below its signal line (bearish momentum).")

    label = "uptrend" if score >= 1 else "downtrend" if score <= -1 else "sideways"

    def to_list(s):
        return [round(float(x), 2) if pd.notna(x) else None for x in s]

    return {
        "status": "success",
        "label": label,
        "score": score,
        "summary": f"Technical indicators show a {label} (score={score}).",
        "metrics": {
            "last close": last_close,
            "sma 20": safe_last(sma20),
            "sma 50": v_sma50,
            "sma 200": v_sma200,
            "ema 12": safe_last(ema12),
            "ema 26": safe_last(ema26),
            "rsi 14": v_rsi,
            "macd": v_macd,
            "macd signal": v_sig,
            "macd hist": safe_last(macd_hist),
            "volatility annual pct": round(vol_annual, 2),
            "max drawdown pct": round(max_dd, 2),
        },
        "charts": {
            "dates": dates,
            "close": to_list(close),
            "sma20": to_list(sma20),
            "sma50": to_list(sma50),
            "ema12": to_list(ema12),
            "rsi14": to_list(rsi14),
            "macd": to_list(macd),
            "macd_signal": to_list(macd_signal),
        },
        "insights": insights,
        "limitations": ["Indicators describe historical conditions and are not predictions."],
    }


# ======================= News & Sentiment =======================
POS_WORDS = {
    "surge", "surges", "surged", "beat", "beats", "growth", "record", "acquire", "acquires",
    "acquired", "expands", "expansion", "profit", "profits", "rally", "rallies", "gain", "gains",
    "jump", "jumps", "soar", "soars", "upgrade", "upgraded", "outperform",
}
NEG_WORDS = {
    "probe", "lawsuit", "sues", "drop", "drops", "fall", "falls", "fell", "antitrust", "loss",
    "losses", "miss", "misses", "missed", "decline", "declines", "cut", "cuts", "plunge",
    "plunges", "downgrade", "downgraded", "fraud", "slump", "slumps",
    "sluggish", "weak", "weakens", "slows", "slowdown", "warning",

    "concern", "concerns", "sold", "weighing",
}

NAME_NOISE = {"limited", "ltd", "inc", "corp", "corporation", "co", "company", "plc"}


def _company_keywords(symbol: str) -> set:
    """Words that must appear in a headline for it to count as relevant to this company."""
    base = symbol.split(".")[0].lower()
    keywords = {base} if len(base) >= 2 else set()
    try:
        info = yf.Ticker(symbol).info or {}
        name = info.get("shortName") or info.get("longName") or ""
    except Exception:
        name = ""
    words = [w for w in re.findall(r"[a-z0-9&]+", name.lower()) if w not in NAME_NOISE]
    if len(words) >= 2:
        keywords.add(" ".join(words[:2]))
    if words and len(words[0]) >= 5:
        keywords.add(words[0])
    return keywords


def _is_relevant(text: str, keywords: set) -> bool:
    lower = text.lower()
    return any(re.search(rf"\b{re.escape(k)}\b", lower) for k in keywords)


def run_news_agent(ticker_symbol: str):
    raw_news = yf.Ticker(ticker_symbol).news or []
    if not raw_news:
        raise RuntimeError("No news returned by provider")
    keywords = _company_keywords(ticker_symbol)
    articles = []
    pos_c = neg_c = neu_c = 0
    earnings_c = ma_c = reg_c = 0
    skipped = 0

    for item in raw_news[:20]:
        if len(articles) >= 5:
            break
        content = item.get("content", item)
        title = content.get("title") or item.get("title")
        link = (content.get("canonicalUrl") or {}).get("url") or item.get("link")
        if not title or not link:
            skipped += 1          # never invent a title or a link
            continue
        summary_txt = content.get("summary") or ""
        if not _is_relevant(f"{title} {summary_txt}", keywords):
            skipped += 1          # headline is about some other company
            continue

        provider = (content.get("provider") or {}).get("displayName") or item.get("publisher") or "Financial News"
        pub_date = (content.get("pubDate") or "")[:10]
        if not pub_date and item.get("providerPublishTime"):
            pub_date = datetime.fromtimestamp(item["providerPublishTime"], tz=timezone.utc).strftime("%Y-%m-%d")

        lower = title.lower()
        tokens = set(re.findall(r"[a-z]+", lower))
        has_pos, has_neg = bool(tokens & POS_WORDS), bool(tokens & NEG_WORDS)
        if has_pos and not has_neg:
            sent = "positive"; pos_c += 1
        elif has_neg and not has_pos:
            sent = "negative"; neg_c += 1
        else:                       # no signal, or mixed signals in one headline -> neutral
            sent = "neutral"; neu_c += 1

        if "earning" in lower or "quarter" in lower: earnings_c += 1
        if "acquir" in lower or "merger" in lower: ma_c += 1
        if "regulat" in lower or "antitrust" in lower or "probe" in lower: reg_c += 1

        articles.append({"title": title, "source": provider, "date": pub_date or "date unavailable",
                         "url": link, "sentiment": sent})

    label = "mixed" if (pos_c > 0 and neg_c > 0) else "positive" if pos_c > neg_c else "negative" if neg_c > pos_c else "neutral"
    insights = []
    if pos_c > 0 and neg_c > 0:
        insights.append("Conflicting reports: a substantial share of headlines is both positive and negative.")
    if earnings_c: insights.append(f"{earnings_c} article(s) mention earnings events.")
    if ma_c: insights.append(f"{ma_c} article(s) mention acquisition/merger events.")
    if reg_c: insights.append(f"{reg_c} article(s) mention regulatory events.")
    if not articles:
        insights.append("No headlines specific to this company were found in the latest feed.")

    limitations = ["Sentiment is keyword-based and approximate; read the linked sources before relying on it."]
    if skipped:
        limitations.append(f"{skipped} feed item(s) were ignored (not about this company or missing title/link).")

    return {
        "status": "success",
        "label": label,
        "summary": f"{len(articles)} relevant recent articles: {pos_c} positive, {neg_c} negative, {neu_c} neutral. Overall: {label}.",
        "counts": {"articles": len(articles), "positive": pos_c, "negative": neg_c, "neutral": neu_c},
        "articles": articles,
        "insights": insights or ["No major corporate event keywords detected in recent headlines."],
        "limitations": limitations,
    }


# ======================= Risk =======================
def run_risk_agent(technical_res: dict, news_res: dict):
    metrics = technical_res["metrics"]
    vol, dd, last_close = metrics["volatility annual pct"], metrics["max drawdown pct"], metrics["last close"]
    if not all(isinstance(x, (int, float)) for x in (vol, dd, last_close)):
        raise ValueError("Technical metrics are not numeric; cannot assess risk")

    conflicts = []
    if news_res.get("label") == "mixed":
        conflicts.append("News reports are conflicting.")
    if technical_res.get("label") == "uptrend" and news_res.get("label") == "negative":
        conflicts.append("Technical trend is upward while news sentiment is negative.")

    # Risk label uses BOTH volatility and drawdown (drawdown is negative, e.g. -34.1)
    if vol > 40 or dd < -25:
        label = "high"
    elif vol > 25 or dd < -12:
        label = "moderate"
    else:
        label = "low"

    vol_word = "High" if vol > 40 else "Moderate" if vol > 25 else "Low"
    dd_word = "Deep" if dd < -25 else "Moderate" if dd < -12 else "Shallow"

    monthly_sigma = (vol / 100) / np.sqrt(12)
    low_range = round(last_close * (1 - monthly_sigma), 2)
    high_range = round(last_close * (1 + monthly_sigma), 2)

    return {
        "status": "success",
        "label": label,
        "summary": f"Overall risk assessed as {label}; {len(conflicts)} conflicting finding(s).",
        "metrics": {"volatility annual pct": vol, "max drawdown pct": dd},
        "conflicts": conflicts,
        "insights": [
            f"{vol_word} annualised volatility ({vol}%).",
            f"{dd_word} maximum drawdown ({dd}%).",
            f"Illustrative 1-sigma 1-month range: {low_range} to {high_range}.",
        ],
        "limitations": ["Risk metrics are historical; scenarios are illustrative, not forecasts."],
    }

# ======================= Peer Comparison (NEW) =======================
PEERS = {
    "INFY": ["TCS", "HCLTECH", "WIPRO"],
    "TCS": ["INFY", "HCLTECH", "WIPRO"],
    "HCLTECH": ["TCS", "INFY", "WIPRO"],
    "WIPRO": ["TCS", "INFY", "HCLTECH"],
    "RELIANCE": ["TCS", "HDFCBANK", "ICICIBANK"],
    "AAPL": ["MSFT", "GOOGL", "AMZN"],
    "MSFT": ["AAPL", "GOOGL", "NVDA"],
    "GOOGL": ["MSFT", "META", "AMZN"],
}


def _safe_num(val, mult=1.0):
    try:
        if val is None:
            return None
        return round(float(val) * mult, 2)
    except Exception:
        return None


FALLBACK_PEERS = {
    "TCS":     {"company": "Tata Consultancy Services", "pe_ratio": 29.4, "pb_ratio": 14.2, "roe_pct": 45.8, "net_margin_pct": 18.4, "debt_to_equity": 0.09, "rev_growth_pct": 4.6},
    "INFY":    {"company": "Infosys",                   "pe_ratio": 26.8, "pb_ratio": 8.1,  "roe_pct": 31.2, "net_margin_pct": 16.7, "debt_to_equity": 0.10, "rev_growth_pct": 3.8},
    "HCLTECH": {"company": "HCL Technologies",          "pe_ratio": 25.1, "pb_ratio": 6.9,  "roe_pct": 23.5, "net_margin_pct": 14.2, "debt_to_equity": 0.08, "rev_growth_pct": 5.2},
    "WIPRO":   {"company": "Wipro",                     "pe_ratio": 22.6, "pb_ratio": 3.8,  "roe_pct": 16.4, "net_margin_pct": 12.1, "debt_to_equity": 0.21, "rev_growth_pct": 1.9},
}


def get_peer_comparison(ticker_symbol: str, market: str = "NSE"):
    """Fetch key valuation & profitability ratios for a stock and its peers."""
    base = ticker_symbol.split(".")[0].upper()
    peers = PEERS.get(base, [])
    symbols = [base] + peers
    rows = []

    for sym in symbols:
        yf_sym = f"{sym}.NS" if market.upper() == "NSE" and not sym.endswith(".NS") else sym
        fb = FALLBACK_PEERS.get(sym, {})
        info = {}
        try:
            info = yf.Ticker(yf_sym).info or {}
        except Exception:
            info = {}

        pe = _safe_num(info.get("trailingPE")) or fb.get("pe_ratio")
        pb = _safe_num(info.get("priceToBook")) or fb.get("pb_ratio")
        roe = _safe_num(info.get("returnOnEquity"), 100) or fb.get("roe_pct")
        margin = _safe_num(info.get("profitMargins"), 100) or fb.get("net_margin_pct")
        dte = _safe_num(info.get("debtToEquity"), 0.01) or fb.get("debt_to_equity")
        rev_g = _safe_num(info.get("revenueGrowth"), 100) or fb.get("rev_growth_pct")

        # Simple composite score for peer ranking
        score = 0
        if roe is not None and roe > 20: score += 2
        elif roe is not None and roe > 12: score += 1
        if margin is not None and margin > 15: score += 2
        elif margin is not None and margin > 10: score += 1
        if rev_g is not None and rev_g > 0: score += 1
        if pe is not None and pe < 25: score += 1

        rows.append({
            "company": info.get("shortName") or fb.get("company") or sym,
            "ticker": sym,
            "pe_ratio": pe,
            "pb_ratio": pb,
            "roe_pct": roe,
            "net_margin_pct": margin,
            "debt_to_equity": dte,
            "rev_growth_pct": rev_g,
            "score": score,
            "is_target": sym == base,
        })

    rows.sort(key=lambda x: x["score"], reverse=True)
    for idx, row in enumerate(rows, start=1):
        row["rank"] = idx
    return rows
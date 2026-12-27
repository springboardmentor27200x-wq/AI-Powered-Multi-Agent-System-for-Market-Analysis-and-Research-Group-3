from datetime import datetime, timezone
import hashlib
import numpy as np
import pandas as pd
import yfinance as yf

def normalize_ticker(ticker: str, market: str = "US") -> str:
    symbol = ticker.strip().upper()
    if market.upper() == "NSE" and not symbol.endswith(".NS"):
        return f"{symbol}.NS"
    if market.upper() == "BSE" and not symbol.endswith(".BO"):
        return f"{symbol}.BO"
    return symbol

def fetch_stock_bundle(ticker: str, market: str = "US", period: str = "6mo") -> dict:
    symbol = normalize_ticker(ticker, market)
    retrieved_at = datetime.now(timezone.utc).isoformat()
    tk = yf.Ticker(symbol)
    hist = tk.history(period=period)
    if hist is None or hist.empty:
        raise ValueError(f"No historical price data found for {symbol}.")
    hist = hist[~hist.index.duplicated(keep="last")].dropna(subset=["Close"])
    close = hist["Close"].astype(float)
    sma_20 = close.rolling(20).mean()
    sma_50 = close.rolling(50).mean()
    ema_20 = close.ewm(span=20, adjust=False).mean()
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean().replace(0, np.nan)
    rsi_14 = 100 - (100 / (1 + (gain / loss)))
    ema_12 = close.ewm(span=12, adjust=False).mean()
    ema_26 = close.ewm(span=26, adjust=False).mean()
    macd = ema_12 - ema_26
    macd_signal = macd.ewm(span=9, adjust=False).mean()
    returns = close.pct_change().dropna()
    vol = float(returns.std() * np.sqrt(252) * 100) if not returns.empty else 0.0
    rolling_max = close.cummax()
    mdd = float(((close - rolling_max) / rolling_max).min() * 100) if not close.empty else 0.0
    var_95 = float(np.percentile(returns, 5) * 100) if len(returns) >= 5 else 0.0
    info = tk.info or {} if hasattr(tk, "info") else {}
    news_items = []
    try:
        for item in (tk.news or [])[:8]:
            c = item.get("content", item) if isinstance(item, dict) else {}
            title = c.get("title") or item.get("title") or "Market update"
            url = (c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url") or item.get("link") or ""
            pub = c.get("pubDate") or str(item.get("providerPublishTime") or "")
            news_items.append({"title": title, "url": url, "published_at": pub, "content_hash": hashlib.sha256(f"{title}|{url}".encode()).hexdigest()[:16]})
    except Exception:
        news_items = []
    chart_rows = [{"date": idx.strftime("%Y-%m-%d"), "close": round(float(r["Close"]), 2), "volume": int(r.get("Volume", 0) or 0), "sma20": round(float(sma_20.loc[idx]), 2) if pd.notna(sma_20.loc[idx]) else None, "ema20": round(float(ema_20.loc[idx]), 2) if pd.notna(ema_20.loc[idx]) else None} for idx, r in hist.tail(90).iterrows()]
    latest_close = round(float(close.iloc[-1]), 2)
    first_close = round(float(close.iloc[0]), 2)
    return {"symbol": symbol, "company_name": info.get("longName") or info.get("shortName") or symbol, "sector": info.get("sector") or "Unknown", "industry": info.get("industry") or "Unknown", "currency": info.get("currency") or ("INR" if symbol.endswith((".NS", ".BO")) else "USD"), "retrieved_at": retrieved_at, "technical": {"latest_close": latest_close, "period_return_pct": round(((latest_close - first_close) / first_close) * 100, 2) if first_close else 0.0, "sma_20": round(float(sma_20.iloc[-1]), 2) if pd.notna(sma_20.iloc[-1]) else None, "sma_50": round(float(sma_50.iloc[-1]), 2) if pd.notna(sma_50.iloc[-1]) else None, "ema_20": round(float(ema_20.iloc[-1]), 2) if pd.notna(ema_20.iloc[-1]) else None, "rsi_14": round(float(rsi_14.iloc[-1]), 2) if pd.notna(rsi_14.iloc[-1]) else None, "macd": round(float(macd.iloc[-1]), 4) if pd.notna(macd.iloc[-1]) else None, "macd_signal": round(float(macd_signal.iloc[-1]), 4) if pd.notna(macd_signal.iloc[-1]) else None}, "fundamental": {"market_cap": info.get("marketCap"), "revenue": info.get("totalRevenue"), "net_income": info.get("netIncomeToCommon"), "profit_margin_pct": round(float(info["profitMargins"]) * 100, 2) if info.get("profitMargins") is not None else None, "pe_ratio": round(float(info["trailingPE"]), 2) if info.get("trailingPE") is not None else None, "pb_ratio": round(float(info["priceToBook"]), 2) if info.get("priceToBook") is not None else None, "roe_pct": round(float(info["returnOnEquity"]) * 100, 2) if info.get("returnOnEquity") is not None else None, "debt_to_equity": info.get("debtToEquity")}, "risk": {"annualized_volatility_pct": round(vol, 2), "max_drawdown_pct": round(mdd, 2), "var_95_daily_pct": round(var_95, 2)}, "news": news_items, "chart": chart_rows, "source_meta": {"provider": "Yahoo Finance (yfinance)", "retrieved_at": retrieved_at, "rows_analyzed": int(len(hist))}}

"""Offline fakes for the Milestone 2 tests (no network, no FastAPI imports)."""
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from app.agents.schemas import NewsItem
from app.services.market_data import ProviderError, RawHistory, SymbolNotFoundError
from app.services.news_provider import ProviderError as NewsProviderError


def _statements(scale=1.0, currency="INR", name="Big Company Ltd", bank=False):
    def year(fy, rev, ni, eq):
        return dict(fiscal_year=fy, revenue=rev * scale, operating_income=None if bank else rev * 0.15 * scale,
                    net_income=ni * scale, interest_expense=20.0 * scale, eps=ni / 100.0,
                    total_assets=2000.0 * scale, total_debt=500.0 * scale, total_equity=eq * scale,
                    current_assets=None if bank else 600.0 * scale, current_liabilities=None if bank else 400.0 * scale,
                    shares_outstanding=100.0)
    return {"periods": [year(2023, 1000, 90, 850), year(2024, 1100, 100, 900), year(2025, 1210, 121, 1000)],
            "currency": currency, "company_name": name,
            "sector": "Financial Services" if bank else "Energy", "industry": "Banks - Regional" if bank else "Oil & Gas",
            "source_url": "https://example.test/financials"}


class AnalysisFakeProvider:
    """Symbols: NOPE* -> not found, DOWN* -> provider error, TINY* -> only 20 bars,
    NOFIN* -> no statements, USD* -> statements in a different currency than the price."""
    name = "Fake provider"

    def __init__(self, history_failures=0):
        self.history_calls = 0
        self.history_failures = history_failures   # the first N history() calls raise ProviderError

    def search(self, query, market):
        return []

    def history(self, symbol, period, interval):
        self.history_calls += 1
        if self.history_failures > 0:
            self.history_failures -= 1
            raise ProviderError("upstream timeout")
        if symbol.startswith("NOPE"):
            raise SymbolNotFoundError(f"No price data found for '{symbol}'.")
        if symbol.startswith("DOWN"):
            raise ProviderError("upstream timeout")
        n = 20 if symbol.startswith("TINY") else 300
        rng = np.random.default_rng(5)
        close = 100 * np.exp(np.cumsum(rng.normal(0.0008, 0.012, n)))
        idx = pd.bdate_range(end=pd.Timestamp.now(tz="Asia/Kolkata").normalize(), periods=n,
                             tz="Asia/Kolkata")   # tz-aware like real yfinance data
        df = pd.DataFrame({"Open": close * 0.998, "High": close * 1.01, "Low": close * 0.99,
                           "Close": close, "Volume": np.full(n, 10_000.0)}, index=idx)
        return RawHistory(df, "INR", f"https://example.test/{symbol}")

    def profile(self, symbol):
        return {"symbol": symbol, "name": "Big Company Ltd"}

    def financials(self, symbol):
        if symbol.startswith("NOFIN") or symbol.startswith("NOPE"):
            raise SymbolNotFoundError(f"No financial statements found for '{symbol}'.")
        if symbol.startswith("DOWN"):
            raise ProviderError("upstream timeout")
        return _statements(currency="USD" if symbol.startswith("USD") else "INR", bank=symbol.startswith("BANK"))


class FakeNewsProvider:
    def __init__(self, items=None, fail=False, fail_times=0):
        now = datetime.now(timezone.utc)
        self.items = items if items is not None else [
            NewsItem(title="Big Company beats profit estimates", url="https://news.test/1",
                     published_at=now - timedelta(days=1), source_name="Wire"),
            NewsItem(title="Big Company faces regulatory probe and lawsuit", url="https://news.test/2",
                     published_at=now - timedelta(days=2), source_name="Wire"),
            NewsItem(title="Big Company announces acquisition", url="https://news.test/3",
                     published_at=now - timedelta(days=3), source_name="Wire"),
        ]
        self.fail, self.fail_times, self.calls = fail, fail_times, 0

    def fetch(self, query, since, limit):
        self.calls += 1
        if self.fail or self.calls <= self.fail_times:
            raise NewsProviderError("boom")
        return self.items


class FakeLLM:
    """Scripted replies in order; an Exception in the list is raised instead of returned."""
    model = "fake-model"

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def complete(self, system, user, max_tokens=800):
        from app.llm import LLMError, LLMResult
        self.calls.append((system, user))
        if not self.replies:
            raise LLMError("no reply scripted")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return LLMResult(text=reply, model=self.model, input_tokens=100, output_tokens=40)

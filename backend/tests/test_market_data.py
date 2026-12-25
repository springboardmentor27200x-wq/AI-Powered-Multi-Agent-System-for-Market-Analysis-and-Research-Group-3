import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import pandas as pd

from app import market_data


class MarketDataAdapterTests(unittest.TestCase):
    def test_price_history_removes_duplicate_dates_and_excludes_invalid_ohlc(self):
        dates = pd.to_datetime(
            ["2026-10-01", "2026-10-02", "2026-10-02", "2026-10-03"],
            utc=True,
        )
        history = pd.DataFrame(
            {
                "Open": [99, 100, 105, 110],
                "High": [101, 102, 103, 111],
                "Low": [98, 99, 104, 109],
                "Close": [100, 101, 105, 0],
                "Volume": [1000, 1000, -5, 1000],
            },
            index=dates,
        )

        class FakeTicker:
            info = {"longName": "Test Company", "currency": "USD"}
            financials = pd.DataFrame()
            news = []

            def __init__(self, symbol):
                self.symbol = symbol

            def history(self, **kwargs):
                return history.iloc[:3] if self.symbol == "SPY" else history

        with patch("app.market_data.yf.Ticker", FakeTicker):
            result = market_data.fetch_market_data("TEST")

        self.assertEqual(result["dates"], ["2026-10-01", "2026-10-02"])
        self.assertEqual(result["closes"], [100.0, 105.0])
        self.assertEqual(result["volumes"], [1000.0, None])
        self.assertEqual(
            result["ohlc"][1], {"open": None, "high": None, "low": None}
        )
        self.assertTrue(any("Duplicate price dates" in item for item in result["data_warnings"]))
        self.assertTrue(any("non-positive closing prices" in item for item in result["data_warnings"]))
        self.assertTrue(any("Negative trading-volume" in item for item in result["data_warnings"]))
        self.assertTrue(any("Inconsistent OHLC" in item for item in result["data_warnings"]))

    def test_news_deduplication_uses_canonical_urls_and_titles(self):
        articles = [
            {"title": "Company grows", "url": "https://example.com/story"},
            {"title": "COMPANY   GROWS", "url": "https://example.com/duplicate"},
            {"title": "Another story", "url": "https://example.com/story/"},
        ]
        self.assertEqual(
            market_data._deduplicate_news(articles),
            [articles[0]],
        )

    def test_news_is_limited_to_the_five_most_recent_stories(self):
        articles = [
            {
                "title": f"Story {index}",
                "url": f"https://example.com/{index}",
                "published_at": f"2026-12-{index:02d}T12:00:00+00:00",
            }
            for index in range(1, 9)
        ]

        recent = market_data._latest_news(articles)

        self.assertEqual(len(recent), 5)
        self.assertEqual(
            [article["title"] for article in recent],
            ["Story 8", "Story 7", "Story 6", "Story 5", "Story 4"],
        )

    def test_invalid_news_provider_items_are_skipped_not_emitted(self):
        self.assertIsNone(market_data._normalize_news(None))
        self.assertIsNone(
            market_data._normalize_news(
                {
                    "title": "Invalid link",
                    "link": "javascript:alert(1)",
                    "providerPublishTime": 1794614400,
                }
            )
        )

    def test_company_search_returns_equities_and_skips_non_company_instruments(self):
        search_result = type(
            "SearchResult",
            (),
            {
                "quotes": [
                    {
                        "symbol": "AAPL",
                        "longname": "Apple Inc.",
                        "exchange": "NMS",
                        "quoteType": "EQUITY",
                    },
                    {
                        "symbol": "AAPL=F",
                        "longname": "Apple Single Stock Futures",
                        "exchange": "CME",
                        "quoteType": "FUTURE",
                    },
                    {
                        "symbol": "AAPL",
                        "shortname": "Duplicate Apple",
                        "exchange": "NMS",
                        "quoteType": "EQUITY",
                    },
                ]
            },
        )()
        with patch("app.market_data.yf.Search", return_value=search_result):
            results = market_data.search_stocks("Apple")

        self.assertEqual(
            results,
            [
                {
                    "symbol": "AAPL",
                    "name": "Apple Inc.",
                    "exchange": "NMS",
                    "quote_type": "EQUITY",
                }
            ],
        )

    def test_financial_statement_history_extracts_only_available_values(self):
        period = datetime(2025, 12, 31, tzinfo=timezone.utc)
        frame = pd.DataFrame(
            [[120.0], [None], [30.0]],
            index=["Total Revenue", "Net Income", "Operating Income"],
            columns=[period],
        )

        history = market_data._extract_financial_history(frame)
        self.assertEqual(history, [{
            "period_ended": "2025-12-31",
            "revenue": 120.0,
            "net_income": None,
            "operating_income": 30.0,
        }])

    def test_news_provider_failures_degrade_to_warnings_not_fake_articles(self):
        dates = pd.date_range("2026-10-01", periods=30, tz="UTC")
        history = pd.DataFrame(
            {
                "Open": [99.5 + index for index in range(30)],
                "High": [101 + index for index in range(30)],
                "Low": [99 + index for index in range(30)],
                "Close": [100 + index for index in range(30)],
            },
            index=dates,
        )
        statements = pd.DataFrame(
            {"2025-12-31": [1000, 100]},
            index=["Total Revenue", "Net Income"],
        )

        class FakeTicker:
            info = {"longName": "Test Company", "currency": "USD"}
            financials = statements

            def __init__(self, symbol):
                self.symbol = symbol

            def history(self, **kwargs):
                return history

            @property
            def news(self):
                raise OSError("news provider unavailable")

        original_ticker = market_data.yf.Ticker
        original_google_news = market_data._fetch_google_news
        market_data.yf.Ticker = FakeTicker
        market_data._fetch_google_news = lambda symbol: (_ for _ in ()).throw(
            OSError("RSS unavailable")
        )
        try:
            result = market_data.fetch_market_data("TEST")
        finally:
            market_data.yf.Ticker = original_ticker
            market_data._fetch_google_news = original_google_news

        self.assertEqual(result["news"], [])
        self.assertEqual(result["news_source"], "Unavailable")
        self.assertTrue(result["news_unavailable"])
        self.assertTrue(any("news" in warning.lower() for warning in result["data_warnings"]))
        self.assertEqual(result["financial_history"][0]["revenue"], 1000.0)
        self.assertEqual(result["ohlc"][0], {"open": 99.5, "high": 101.0, "low": 99.0})


if __name__ == "__main__":
    unittest.main()

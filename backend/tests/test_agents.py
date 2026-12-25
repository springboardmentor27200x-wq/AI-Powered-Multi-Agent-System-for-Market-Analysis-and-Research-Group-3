import unittest

from app.agents import (
    build_fundamental_output,
    build_news_output,
    build_risk_output,
    build_technical_output,
    _historical_risk_level,
)
from app.schemas import FundamentalOutput, NewsOutput, RiskOutput, TechnicalOutput


def sample_market_data():
    closes = [100 + index * 0.5 for index in range(60)]
    return {
        "symbol": "TEST",
        "name": "Test Company",
        "currency": "USD",
        "exchange": "TEST",
        "sector": "Technology",
        "industry": "Software",
        "website": "https://example.com",
        "description": "A test company.",
        "price": closes[-1],
        "previous_close": closes[-2],
        "market_cap": 1_000_000,
        "dates": [f"2026-01-{(index % 28) + 1:02d}" for index in range(60)],
        "closes": closes,
        "ohlc": [
            {"open": close - 0.2, "high": close + 0.5, "low": close - 0.6}
            for close in closes
        ],
        "benchmark_closes": [100 + index * 0.2 for index in range(60)],
        "info": {
            "trailingPE": 20.0,
            "forwardPE": 18.0,
            "priceToBook": 4.0,
            "debtToEquity": 50.0,
            "currentRatio": 1.5,
            "returnOnEquity": 0.15,
            "profitMargins": 0.2,
            "revenueGrowth": 0.08,
            "earningsGrowth": 0.1,
            "freeCashflow": 500_000,
        },
        "financial_history": [
            {"period_ended": "2025-12-31", "revenue": 120, "net_income": 24},
            {"period_ended": "2024-12-31", "revenue": 100, "net_income": 18},
        ],
        "news": [
            {
                "title": "Company reports strong earnings growth",
                "url": "https://example.com/news",
                "source": "Example News",
                "published_at": "2026-11-14T01:00:00+00:00",
                "summary": "Revenue growth beats expectations.",
            }
        ],
        "news_source": "Example News",
        "news_unavailable": False,
        "data_warnings": [],
        "latest_price_date": "2026-11-13",
        "as_of": "2026-11-14T02:00:00+00:00",
    }


class IndividualAgentTests(unittest.TestCase):
    def test_each_agent_returns_its_validated_contract(self):
        data = sample_market_data()
        fundamental = build_fundamental_output(data)
        technical = build_technical_output(data)
        news = build_news_output(data)
        risk = build_risk_output(data)

        self.assertIsInstance(fundamental, FundamentalOutput)
        self.assertIsInstance(technical, TechnicalOutput)
        self.assertIsInstance(news, NewsOutput)
        self.assertIsInstance(risk, RiskOutput)
        self.assertEqual(fundamental.agent, "fundamental")
        self.assertEqual(technical.agent, "technical")
        self.assertEqual(news.agent, "news_sentiment")
        self.assertEqual(risk.agent, "risk")
        self.assertEqual(news.articles[0].url, "https://example.com/news")
        self.assertEqual(news.articles[0].published_at, "2026-11-14T01:00:00+00:00")
        self.assertEqual(news.articles[0].event_type, "Earnings announcement")
        self.assertTrue(fundamental.key_findings)
        self.assertTrue(fundamental.conclusion)
        self.assertTrue(fundamental.strengths)
        self.assertTrue(technical.sources)
        self.assertTrue(technical.sources[0].url)
        self.assertTrue(fundamental.sources[0].url)
        self.assertTrue(technical.conclusion)
        self.assertEqual(technical.status, "completed")
        self.assertEqual(len(technical.indicators), len(data["closes"]))
        self.assertEqual(technical.indicators[-1].open, data["ohlc"][-1]["open"])
        self.assertIsNotNone(technical.indicators[-1].macd)
        self.assertIsNotNone(technical.historical_volatility)

    def test_missing_news_and_fundamentals_are_identified_without_fabrication(self):
        data = sample_market_data()
        data["info"] = {}
        data["financial_history"] = []
        data["news"] = []
        data["news_source"] = "Unavailable"
        data["news_unavailable"] = True

        fundamental = build_fundamental_output(data)
        news = build_news_output(data)

        self.assertEqual(fundamental.status, "unavailable")
        self.assertIsNone(fundamental.ratios.trailing_pe)
        self.assertTrue(any("unavailable" in warning.lower() for warning in fundamental.warnings))
        self.assertEqual(news.status, "unavailable")
        self.assertEqual(news.articles, [])
        self.assertTrue(news.uncertainties)

    def test_risk_classification_uses_documented_volatility_boundaries(self):
        self.assertEqual(_historical_risk_level(None), "Insufficient data")
        self.assertEqual(_historical_risk_level(0.1999), "Low")
        self.assertEqual(_historical_risk_level(0.20), "Moderate")
        self.assertEqual(_historical_risk_level(0.3499), "Moderate")
        self.assertEqual(_historical_risk_level(0.35), "High")


if __name__ == "__main__":
    unittest.main()

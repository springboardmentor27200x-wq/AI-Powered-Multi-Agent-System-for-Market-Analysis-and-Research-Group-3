
import unittest
from unittest.mock import patch

from app.services.news_analysis import get_news_analysis


def create_article(title, published):
    return {
        "title": title,
        "summary": "Apple company financial news.",
        "publisher": "Mock News",
        "link": "",
        "providerPublishTime": published,
    }


class TestNewsDateFiltering(unittest.TestCase):

    @patch("app.services.news_analysis.yf.Ticker")
    @patch("app.services.news_analysis.classify_news_with_gemini")
    @patch(
        "app.services.news_analysis."
        "analyze_news_sentiment_with_gemini"
    )
    def test_date_range(
        self,
        mock_sentiment,
        mock_classification,
        mock_ticker,
    ):
        test_cases = [
            ("Apple before start", "2025-11-21T12:00:00Z", False),
            ("Apple on start", "2025-11-22T12:00:00Z", True),
            ("Apple within range", "2026-05-15T12:00:00Z", True),
            ("Apple on end", "2026-11-22T12:00:00Z", True),
            ("Apple after end", "2026-12-05T12:00:00Z", False),
            ("Apple missing date", None, False),
            ("Apple invalid date", "unknown", False),
        ]

        for title, published, expected in test_cases:
            with self.subTest(article=title):

                mock_classification.reset_mock()
                mock_sentiment.reset_mock()

                mock_ticker.return_value.news = [
                    create_article(title, published)
                ]

                mock_classification.return_value = {
                    0: {
                        "relevance": "highly_relevant",
                        "reason": "Mock relevant article",
                    }
                }

                mock_sentiment.return_value = {
                    0: {
                        "sentiment": "Positive",
                        "sentiment_score": 0.5,
                        "sentiment_reason": "Mock sentiment",
                        "sentiment_confidence": 0.9,
                    }
                }

                result = get_news_analysis(
                    symbol="AAPL",
                    limit=10,
                    start="2025-11-22",
                    end="2026-11-22",
                )

                accepted = len(result["articles"]) == 1

                self.assertEqual(accepted, expected)

                if expected:
                    mock_classification.assert_called_once()
                    mock_sentiment.assert_called_once()

                    self.assertEqual(
                        result["articles"][0]["title"],
                        title,
                    )
                else:
                    mock_classification.assert_not_called()
                    mock_sentiment.assert_not_called()

                print(f"PASS: {title}")


if __name__ == "__main__":
    unittest.main(verbosity=2)

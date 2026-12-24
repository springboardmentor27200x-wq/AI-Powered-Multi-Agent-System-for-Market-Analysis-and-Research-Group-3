"""Opt-in integration check. Uses Yahoo Finance and consumes Gemini quota."""
import os
import unittest
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.main import app


@unittest.skipUnless(os.getenv("RUN_LIVE_TESTS") == "1", "Live APIs disabled")
class LiveResearch(unittest.TestCase):
    def test_apple_report(self):
        client = TestClient(app)
        search = client.get("/api/market/search", params={"q": "Apple"})
        search.raise_for_status()
        self.assertIn("AAPL", [row["symbol"] for row in search.json()])
        today = date.today()
        params = dict(symbol="AAPL", start=(today - timedelta(days=365)).isoformat(),
                      end=(today + timedelta(days=1)).isoformat())
        history = client.get("/api/market/history", params=params)
        history.raise_for_status()
        self.assertGreater(history.json()["count"], 50)
        response = client.post("/api/research/analyze", json={"symbol": "AAPL"})
        response.raise_for_status()
        data = response.json()
        self.assertEqual(data["failed_agents"], [])
        report = data["report"]
        self.assertEqual(report["period"]["end"], params["end"])
        news = report["news_and_sentiment"]
        ai = report["ai_analysis"]
        print("Company:", report["fundamental_analysis"]["company_name"],
              "Prices:", history.json()["count"], "AI:", ai["status"],
              "Classified:", news.get("classification_status"),
              "Relevant:", news["total_articles"], "Sentiment:", news.get("sentiment_method"))
        self.assertTrue(report["technical_analysis"]["latest_close"])
        self.assertGreater(report["risk_assessment"]["data_points"], 50)
        self.assertEqual(ai["status"], "completed")
        self.assertTrue(ai["executive_summary"])
        self.assertEqual(news["classification_status"], "completed")
        if news["total_articles"]:
            self.assertEqual(news["sentiment_method"], "Gemini AI")
            self.assertTrue(news["sentiment_available"])
        pdf = client.post("/api/research/pdf", json=data)
        pdf.raise_for_status()
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        print("PDF bytes:", len(pdf.content))

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.main import app


class WorkflowTests(unittest.TestCase):
    client = TestClient(app)
    request = dict(symbol="demo", start="2024-01-01", end="2025-01-01")

    @patch("yfinance.Ticker", side_effect=AssertionError)
    @patch("app.agents.report_agent.generate_gemini_response")
    def test_demo(self, model, ticker):
        search = self.client.get("/api/market/search?q=DEMO")
        self.assertEqual(search.json()[0]["symbol"], "DEMO")
        history = self.client.get("/api/market/history", params=self.request).json()
        self.assertEqual(history["data"][-1]["date"][:10], "2024-12-31")
        response = self.client.post("/api/research/analyze", json=dict(self.request, interval="1wk"))
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["failed_agents"], [], data["errors"])
        report = data["report"]
        self.assertEqual(report["risk_assessment"]["data_points"], history["count"])
        self.assertIn("Synthetic", report["ai_analysis"]["executive_summary"])
        pdf = self.client.post("/api/research/pdf", json=data)
        self.assertTrue(pdf.content.startswith(b"%PDF"), pdf.content[:200])
        model.assert_not_called()
        ticker.assert_not_called()

    def test_validation(self):
        for changes in [dict(symbol=" "), dict(interval="bad"), dict(end="2023-01-01")]:
            response = self.client.post("/api/research/analyze", json=self.request | changes)
            self.assertIn(response.status_code, [400, 422])

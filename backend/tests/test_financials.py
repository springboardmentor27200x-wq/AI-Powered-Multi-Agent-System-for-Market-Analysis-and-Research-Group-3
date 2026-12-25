import math
import unittest

from app.financials import (
    calculate_financial_ratios,
    calculate_risk_metrics,
    exponential_moving_average,
    historical_volatility,
    historical_volatility_series,
    moving_average_convergence_divergence,
    relative_strength_index,
    simple_moving_average,
)


class FinancialIndicatorTests(unittest.TestCase):
    def test_sma_uses_a_rolling_arithmetic_mean(self):
        self.assertEqual(
            simple_moving_average([1, 2, 3, 4], 2),
            [None, 1.5, 2.5, 3.5],
        )

    def test_ema_is_seeded_with_a_simple_average(self):
        self.assertEqual(
            exponential_moving_average([1, 2, 3, 4, 5], 3),
            [None, None, 2, 3, 4],
        )

    def test_rsi_handles_rising_and_flat_series(self):
        self.assertEqual(relative_strength_index([1, 2, 3, 4], 2), [None, None, 100, 100])
        self.assertEqual(relative_strength_index([1, 1, 1], 2), [None, None, 50])

    def test_macd_and_signal_are_aligned_with_the_input_series(self):
        result = moving_average_convergence_divergence(
            [1, 2, 3, 4, 5], fast_period=2, slow_period=3, signal_period=2
        )
        self.assertEqual(result["macd"], [None, None, 0.5, 0.5, 0.5])
        self.assertEqual(result["signal"], [None, None, None, 0.5, 0.5])
        self.assertEqual(result["histogram"], [None, None, None, 0, 0])

    def test_indicators_reject_invalid_periods(self):
        with self.assertRaises(ValueError):
            simple_moving_average([1, 2], 0)
        with self.assertRaises(ValueError):
            moving_average_convergence_divergence([1, 2], fast_period=3, slow_period=2)

    def test_historical_volatility_matches_independent_daily_return_calculation(self):
        closes = [100, 110, 99, 108.9]
        returns = [0.1, -0.1, 0.1]
        expected = math.sqrt(sum((value - sum(returns) / 3) ** 2 for value in returns) / 2)
        expected *= math.sqrt(252)
        self.assertAlmostEqual(historical_volatility(closes, window=3), expected)
        series = historical_volatility_series(closes, window=3)
        self.assertEqual(series[:3], [None, None, None])
        self.assertAlmostEqual(series[3], expected)
        self.assertIsNone(historical_volatility([100, 101], window=3))


class FinancialRatioAndRiskTests(unittest.TestCase):
    def test_financial_ratios_use_provider_values_and_derive_missing_ratios(self):
        ratios = calculate_financial_ratios(
            {
                "trailingPE": 12,
                "debtToEquity": 150,
                "totalCurrentAssets": 300,
                "totalCurrentLiabilities": 150,
                "profitMargins": 0.2,
            }
        )
        self.assertEqual(ratios["trailing_pe"], 12)
        self.assertEqual(ratios["debt_to_equity"], 1.5)
        self.assertEqual(ratios["current_ratio"], 2)
        self.assertEqual(ratios["profit_margin"], 0.2)
        self.assertIsNone(ratios["forward_pe"])

    def test_ratios_derive_growth_and_reject_non_finite_provider_values(self):
        ratios = calculate_financial_ratios(
            {"trailingPE": float("inf"), "profitMargins": float("nan")},
            [
                {"revenue": 120.0},
                {"revenue": 100.0},
            ],
        )
        self.assertIsNone(ratios["trailing_pe"])
        self.assertIsNone(ratios["profit_margin"])
        self.assertAlmostEqual(ratios["revenue_growth"], 0.2)

    def test_earnings_growth_is_derived_from_annual_statement_history(self):
        ratios = calculate_financial_ratios(
            {},
            [
                {"revenue": 120.0, "net_income": 30.0},
                {"revenue": 100.0, "net_income": 20.0},
            ],
        )
        self.assertAlmostEqual(ratios["revenue_growth"], 0.2)
        self.assertAlmostEqual(ratios["earnings_growth"], 0.5)

    def test_risk_metrics_match_independent_two_return_calculation(self):
        metrics = calculate_risk_metrics([100, 110, 99])
        expected_volatility = math.sqrt(0.02) * math.sqrt(252)
        self.assertAlmostEqual(metrics["annualized_volatility"], expected_volatility)
        self.assertAlmostEqual(metrics["max_drawdown"], -0.1)
        self.assertAlmostEqual(metrics["daily_var_95"], -0.1)
        self.assertAlmostEqual(metrics["sharpe_ratio"], 0)
        self.assertIsNone(metrics["beta"])


if __name__ == "__main__":
    unittest.main()

from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.agents import build_fundamental_output
from app.intelligence import (
    build_anomaly_analysis,
    build_relationship_analysis,
    calculate_scenario,
    evaluate_directional_signal,
)
from app.schemas import ScenarioInput


def _sample_data():
    start = datetime.now(timezone.utc).date() - timedelta(days=110)
    closes = [100 + index * 0.2 for index in range(100)]
    closes[-1] = closes[-2] * 1.12
    volumes = [1000.0] * 99 + [4000.0]
    return {
        "symbol": "TEST",
        "name": "Test Company",
        "currency": "USD",
        "exchange": "TEST",
        "sector": "Technology",
        "industry": "Software",
        "website": None,
        "description": None,
        "price": closes[-1],
        "previous_close": closes[-2],
        "market_cap": 5000.0,
        "dates": [(start + timedelta(days=index)).isoformat() for index in range(100)],
        "closes": closes,
        "volumes": volumes,
        "ohlc": [],
        "benchmark_closes": [],
        "benchmark_dates": [],
        "info": {
            "totalRevenue": 100.0,
            "operatingIncome": 20.0,
            "netIncomeToCommon": 10.0,
            "totalDebt": 50.0,
            "totalStockholderEquity": 100.0,
        },
        "financial_history": [
            {
                "period_ended": "2025-12-31",
                "revenue": 100.0,
                "operating_income": 20.0,
                "net_income": 10.0,
            }
        ],
        "news": [],
        "news_source": "Unavailable",
        "data_warnings": [],
        "news_unavailable": True,
        "latest_price_date": (start + timedelta(days=99)).isoformat(),
        "as_of": datetime.now(timezone.utc).isoformat(),
    }


def test_anomaly_detection_flags_extreme_price_and_volume_with_source_context():
    data = _sample_data()
    data["news"] = [
        {
            "title": "Company reports a major event",
            "url": "https://example.com/news",
            "source": "Example",
            "published_at": f'{data["latest_price_date"]}T12:00:00+00:00',
        }
    ]

    analysis = build_anomaly_analysis(data)

    assert analysis.status == "completed"
    assert {event.anomaly_type for event in analysis.events} >= {
        "price_movement",
        "volume",
    }
    assert all(event.symbol == "TEST" for event in analysis.events)
    assert any(event.related_news for event in analysis.events)
    assert all("not proof of cause" in event.explanation or event.anomaly_type != "price_movement" for event in analysis.events)


def test_scenario_uses_documented_hypothetical_arithmetic_and_missing_data():
    data = _sample_data()
    fundamental = build_fundamental_output(data)
    output = calculate_scenario(
        data,
        fundamental,
        ScenarioInput(
            name="Cost and rate shock",
            revenue_change=0.1,
            interest_rate_change=0.01,
            operating_cost_change=0.1,
            market_drawdown=0.2,
            debt_change=0.1,
        ),
    )
    values = {metric.name: metric for metric in output.metrics}

    assert output.hypothetical is True
    assert values["Annual revenue"].scenario == pytest.approx(110)
    assert values["Annual operating income"].scenario == pytest.approx(22)
    assert values["Annual net income"].scenario == pytest.approx(11.45)
    assert values["Total debt"].scenario == pytest.approx(55)
    assert values["Share price"].scenario == pytest.approx(data["price"] * 0.8)
    assert "not forecasts" in output.assumptions[-1]


def test_relationships_only_report_provider_classifications():
    analysis = build_relationship_analysis(_sample_data())

    assert {edge.relationship_type for edge in analysis.edges} == {
        "same_industry",
        "same_sector",
    }
    assert all(edge.evidence for edge in analysis.edges)
    assert any("omitted" in warning for warning in analysis.warnings)


def test_scenario_rejects_boolean_and_out_of_range_financial_inputs():
    with pytest.raises(ValidationError):
        ScenarioInput(revenue_change=True)
    with pytest.raises(ValidationError):
        ScenarioInput(market_drawdown=1.1)


def test_signal_evaluation_waits_for_the_full_horizon_and_records_actual_return():
    dates = [
        (datetime(2026, 1, 1).date() + timedelta(days=index)).isoformat()
        for index in range(24)
    ]
    closes = [100.0] * 20 + [105.0, 106.0, 107.0, 108.0]
    pending = evaluate_directional_signal("Bullish", 100, dates[0], dates[:20], closes[:20])
    evaluated = evaluate_directional_signal("Bullish", 100, dates[0], dates, closes)

    assert pending is None
    assert evaluated["actual_date"] == dates[20]
    assert evaluated["actual_return"] == pytest.approx(0.05)
    assert evaluated["direction_correct"] is True

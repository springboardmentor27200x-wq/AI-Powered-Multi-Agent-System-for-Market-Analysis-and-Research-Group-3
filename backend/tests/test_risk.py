import json
from datetime import date
from math import sqrt

import pytest

from app import cli
from app.services.risk import price_metrics


def test_hand_calculated_risk():
    # Returns +50%, -50%, 0%. Sample variance is 0.25.
    volatility, drawdown, missing = price_metrics([100, 150, 75, 75])
    assert volatility == pytest.approx(0.5 * sqrt(252))
    assert drawdown == -0.5
    assert missing == 0


@pytest.mark.parametrize(
    ("closes", "expected"),
    [
        ([], (None, None, 0)),
        ([10], (None, None, 0)),
        ([10, 10, 10], (0, 0, 0)),
        ([100, None, 50], (None, -0.5, 1)),
        ([float("nan"), 0], (None, None, 2)),
    ],
)
def test_short_flat_and_missing(closes, expected):
    assert price_metrics(closes) == expected


@pytest.mark.parametrize(("symbol", "exchange"), [("AAPL", "NASDAQ"), ("RELIANCE", "NSE")])
def test_risk_cli(seeded, capsys, symbol, exchange):
    assert cli.main(["risk", symbol, "--exchange", exchange]) == 0
    body = json.loads(capsys.readouterr().out)
    assert body["status"] == "success"
    assert -1 <= body["maximum_drawdown"] < 0 < body["annualized_volatility"]
    assert body["sources"]


def test_evidence_conflict_cutoff_and_instrument(seeded, capsys, tmp_path):
    def run(args):
        assert cli.main(args) == 0
        return json.loads(capsys.readouterr().out)

    def save(name, payload):
        path = tmp_path / name
        path.write_text(json.dumps(payload))
        return str(path)

    tech = run(["technical", "AAPL"])
    fund = run(["fundamentals", "AAPL", "--as-of", tech["request"]["as_of"]])
    fund["ratios"]["revenue_growth"] = -0.1
    tech["indicators"][-1]["macd"] = 5
    args = [
        "risk",
        "AAPL",
        "--evidence",
        save("tech.json", tech),
        "--evidence",
        save("fund.json", fund),
    ]
    assert any("Diverging signals" in msg for msg in run(args)["findings"])
    fund["request"]["as_of"] = date.max.isoformat()
    save("fund.json", fund)
    assert run(args)["status"] == "partial"
    args[1] = "RELIANCE"
    assert cli.main(args) == 2
    assert "same instrument" in capsys.readouterr().err


def test_zero_macd_is_still_a_signal():
    from app.providers.base import InstrumentRef
    from app.schemas.agents import AnalysisInput, IndicatorPoint, Source, TechnicalResult
    from app.services.risk import directional_signal

    request = AnalysisInput(
        instrument=InstrumentRef(
            id=1,
            symbol="AAPL",
            exchange="NASDAQ",
            market="US",
            provider_symbol="AAPL",
            currency="USD",
            timezone="America/New_York",
        ),
        period="1Y",
        as_of=date(2025, 1, 1),
    )
    result = TechnicalResult(
        agent="technical",
        request=request,
        status="success",
        findings=[],
        sources=[
            Source(
                title="Prices",
                url="https://example.com/prices",
                retrieved_at="2025-01-01T00:00:00Z",
            )
        ],
        limitations=[],
        indicators=[IndicatorPoint(date=date(2025, 1, 1), sma=None, ema=None, rsi=None, macd=0)],
        annualized_volatility=None,
    )

    assert directional_signal(result) == (False, "MACD 0 on 2025-01-01")


def test_risk_explains_financial_and_peer_signals_with_sources(auth_client, seeded):
    from app.schemas.agents import FundamentalResult, RiskResult
    from app.services.risk import compare_evidence
    from tests.conftest import instrument_id

    iid = instrument_id(seeded, "AAPL", "NASDAQ")
    brief = auth_client.post(f"/api/instruments/{iid}/research").json()
    financials = FundamentalResult.model_validate(brief["fundamentals"])
    financials.ratios = {"net_margin": -0.02, "debt_to_equity": 1.5}
    financials.peer_symbol, financials.peer_margin = "Peer", 0.08
    risk = RiskResult.model_validate(brief["risk"])
    risk.sources = []
    compare_evidence(risk, [financials], financials.request.as_of)
    assert any("-2.0%" in finding for finding in risk.findings)
    assert any("1.50 times" in finding for finding in risk.findings)
    assert any("10.0 percentage points" in finding for finding in risk.findings)
    assert financials.sources[0] in risk.sources


@pytest.mark.parametrize(
    ("fund_growth", "macd_val", "news_sentiments", "expected_substrings"),
    [
        (0.15, -1.5, None, ["Diverging signals: fundamental", "expanding revenue", "MACD"]),
        (-0.12, 2.0, None, ["Diverging signals: fundamental", "contracting revenue", "positive"]),
        (
            0.15,
            None,
            ["negative"],
            ["Diverging signals: fundamental", "annual revenue grew", "negative"],
        ),
        (
            -0.10,
            None,
            ["positive"],
            ["Diverging signals: fundamental", "annual revenue declined", "positive"],
        ),
        (None, 1.5, ["negative"], ["Diverging signals: technical", "MACD", "negative"]),
        (None, -1.5, ["positive"], ["Diverging signals: technical", "MACD", "positive"]),
    ],
)
def test_conflicting_findings_give_pair_specific_explanations(
    fund_growth, macd_val, news_sentiments, expected_substrings
):
    from datetime import UTC, datetime

    from app.providers.base import InstrumentRef
    from app.schemas.agents import (
        AnalysisInput,
        FundamentalResult,
        IndicatorPoint,
        NewsItem,
        NewsResult,
        Source,
        TechnicalResult,
    )
    from app.services.risk import conflicting_findings

    as_of = date(2025, 6, 1)
    request = AnalysisInput(
        instrument=InstrumentRef(
            id=1,
            symbol="AAPL",
            exchange="NASDAQ",
            market="US",
            provider_symbol="AAPL",
            currency="USD",
            timezone="America/New_York",
        ),
        period="1Y",
        as_of=as_of,
    )
    src = Source(
        title="Demo",
        url="https://example.org/demo",
        retrieved_at=datetime(2025, 6, 1, tzinfo=UTC),
        published_at=datetime(2025, 5, 15, tzinfo=UTC),
    )
    evidence = []
    if fund_growth is not None:
        evidence.append(
            FundamentalResult(
                agent="fundamental",
                request=request,
                status="success",
                ratios={"revenue_growth": fund_growth},
                findings=[],
                sources=[src],
                limitations=[],
            )
        )
    if macd_val is not None:
        evidence.append(
            TechnicalResult(
                agent="technical",
                request=request,
                status="success",
                indicators=[IndicatorPoint(date=as_of, sma=100, ema=100, rsi=50, macd=macd_val)],
                findings=[],
                sources=[src],
                limitations=[],
            )
        )
    if news_sentiments is not None:
        evidence.append(
            NewsResult(
                agent="news",
                request=request,
                status="success",
                articles=[
                    NewsItem(summary="Headline", sentiment=label, source=src)
                    for label in news_sentiments
                ],
                findings=[],
                sources=[src],
                limitations=[],
            )
        )

    conflicts = conflicting_findings(evidence, as_of)
    assert len(conflicts) == 1
    for fragment in expected_substrings:
        assert fragment in conflicts[0].text

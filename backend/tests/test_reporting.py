from datetime import UTC, date, datetime

import pytest
from pydantic import SecretStr

from app.models import Instrument, Period, ResearchTask, User
from app.providers.base import InstrumentRef
from app.schemas.agents import (
    AnalysisInput,
    FundamentalResult,
    IndicatorPoint,
    NewsItem,
    NewsResult,
    PeerComparisonRow,
    RiskFinding,
    RiskResult,
    SectorBenchmark,
    Source,
    TechnicalResult,
)
from app.schemas.reports import Evidence, Interpretation, Narration
from app.services import reporting
from tests.conftest import instrument_id


def _source(title: str = "Demo Filing", currency: str = "USD") -> Source:
    return Source(
        publisher="Demo Publisher",
        currency=currency,
        title=title,
        url="https://example.org/source",
        retrieved_at=datetime(2025, 12, 1, tzinfo=UTC),
        published_at=datetime(2025, 11, 15, tzinfo=UTC),
    )


def _sample_results(instrument: Instrument) -> dict:
    ref = InstrumentRef(
        id=instrument.id,
        symbol=instrument.symbol,
        exchange=instrument.exchange.value,
        market=instrument.market.value,
        provider_symbol=instrument.provider_symbol,
        currency=instrument.currency,
        timezone=instrument.timezone,
    )
    as_of = date(2025, 12, 1)
    src = _source(currency=instrument.currency)
    benchmark = SectorBenchmark(
        sector=instrument.sector or "Information Technology",
        peer_count=1,
        median_net_margin=0.18,
        peers=[
            PeerComparisonRow(
                symbol="MSFT",
                name="Microsoft Corporation",
                exchange="NASDAQ",
                market="US",
                fiscal_year_end=date(2025, 6, 30),
                net_margin=0.18,
            )
        ],
        sources=[_source("MSFT Filing")],
    )
    fundamental = FundamentalResult(
        agent="fundamental",
        request=AnalysisInput(instrument=ref, period=Period.Y1, as_of=as_of),
        status="success",
        ratios={"revenue_growth": 0.15, "net_margin": 0.22, "debt_to_equity": 0.4},
        fiscal_year_end=date(2025, 9, 30),
        peer_symbol="MSFT",
        peer_margin=0.18,
        sector_benchmark=benchmark,
        findings=["Annual revenue growth was 15.0%."],
        sources=[src],
        limitations=[],
    )
    technical = TechnicalResult(
        agent="technical",
        request=AnalysisInput(instrument=ref, period=Period.Y1, as_of=as_of),
        status="success",
        indicators=[
            IndicatorPoint(
                date=as_of,
                sma=180.0,
                ema=182.0,
                rsi=61.5,
                macd=1.25,
                macd_signal=0.95,
                macd_histogram=0.30,
            )
        ],
        annualized_volatility=0.24,
        findings=[
            "RSI(14) was 61.50 on 2025-12-01.",
            "Upward trend on 2025-12-01: adjusted close 186.40, "
            "20-session average 180.00, MACD 1.25.",
        ],
        sources=[_source("Prices")],
        limitations=[],
    )
    news = NewsResult(
        agent="news",
        request=AnalysisInput(instrument=ref, period=Period.Y1, as_of=as_of),
        status="partial",
        articles=[
            NewsItem(
                summary="Company beats quarterly estimates.",
                sentiment="positive",
                event_type="earnings",
                source=_source("Headline 1"),
            ),
            NewsItem(
                summary="Company faces regulatory probe.",
                sentiment="negative",
                event_type="regulatory",
                source=_source("Headline 2"),
            ),
        ],
        findings=["2 dated items in the available feed (1 earnings, 1 regulatory)."],
        sources=[_source("Headline 1"), _source("Headline 2")],
        limitations=["Uncertain or mixed wording in one headline."],
    )
    risk = RiskResult(
        agent="risk",
        request=AnalysisInput(instrument=ref, period=Period.Y1, as_of=as_of),
        status="partial",
        annualized_volatility=0.24,
        maximum_drawdown=-0.18,
        findings=["Maximum observed peak-to-trough decline was 18.00%."],
        attributed_findings=[
            RiskFinding(
                text="Maximum observed peak-to-trough decline was 18.00%.",
                section="risk",
                sources=[_source("Prices")],
            )
        ],
        sources=[_source("Prices")],
        limitations=["news: mixed wording"],
    )
    return {
        "fundamental": fundamental,
        "technical": technical,
        "news": news,
        "risk": risk,
    }


def test_deterministic_narrate_enforces_quantity_and_citation_invariants():
    evidence = {
        1: Evidence(
            section="fundamental",
            kind="calculated_metric",
            text="revenue_growth = 0.15 (2025-09-30)",
            source_ids=[1],
        ),
        2: Evidence(
            section="fundamental",
            kind="calculated_metric",
            text="net_margin = 0.22 (2025-09-30)",
            source_ids=[1],
        ),
        3: Evidence(
            section="technical",
            kind="calculated_metric",
            text="Upward trend on 2025-12-01: adjusted close 186.40, "
            "20-session average 180.00, MACD 1.25.",
            source_ids=[2],
        ),
        4: Evidence(
            section="news",
            kind="calculated_metric",
            text="Headline sentiment: positive.",
            source_ids=[3],
        ),
        5: Evidence(
            section="risk",
            kind="calculated_metric",
            text="Maximum observed peak-to-trough decline was 18.00%.",
            source_ids=[2],
        ),
        6: Evidence(
            section="conflicts",
            kind="calculated_metric",
            text="Diverging signals: fundamental and news.",
            source_ids=[1, 3],
        ),
    }
    limitations = {
        "fundamental": [],
        "technical": [],
        "news": ["Feed missing 1 day."],
        "risk": [],
    }
    narration = reporting.deterministic_narrate(
        evidence,
        limitations,
        question="What is the 2-year risk and 50% drawdown?",
    )
    assert 1 <= len(narration.interpretations) <= 8
    for item in narration.interpretations:
        assert 1 <= len(item.text) <= 700
        assert reporting.QUANTITY.search(item.text) is None, item.text
        assert item.evidence_ids
        assert all(eid in evidence for eid in item.evidence_ids)


def test_deterministic_narrate_rejects_empty_evidence():
    with pytest.raises(reporting.ReportError):
        reporting.deterministic_narrate({}, {})


def test_build_report_populates_deterministic_fallback_and_metrics(seeded, app_settings):
    user = User(email="rep@example.com", password_hash="x")
    seeded.add(user)
    seeded.flush()
    instrument = seeded.get(Instrument, instrument_id(seeded, "AAPL", "NASDAQ"))
    task = ResearchTask(
        user_id=user.id,
        instrument_id=instrument.id,
        ticker=instrument.symbol,
        market=instrument.market,
        requested_period=Period.Y1,
        question=None,
        provider_mode="recorded",
    )
    seeded.add(task)
    seeded.commit()

    results = _sample_results(instrument)
    settings = app_settings.model_copy(update={"gemini_api_key": None})
    report = reporting.build_report(seeded, task, instrument, results, settings)

    assert report.synthesis_mode == "deterministic"
    assert report.model == "deterministic-fallback"
    assert report.fallback_reason == reporting.FALLBACK_REASON
    assert report.skipped_sections == []
    assert report.scope_note is None
    assert 1 <= len(report.interpretations) <= 8
    for item in report.interpretations:
        assert reporting.QUANTITY.search(item.text) is None

    assert report.metrics is not None
    assert report.metrics.fundamentals is not None
    assert report.metrics.fundamentals.ratios["net_margin"] == 0.22
    assert report.metrics.fundamentals.sector_benchmark is not None
    assert report.metrics.fundamentals.sector_benchmark.peer_count == 1
    assert report.metrics.technical is not None
    assert report.metrics.technical.trend == "Upward"
    assert report.metrics.technical.latest_close == pytest.approx(186.4)
    assert report.metrics.technical.rsi == pytest.approx(61.5)
    assert report.metrics.risk is not None
    assert report.metrics.risk.maximum_drawdown == pytest.approx(-0.18)
    assert report.metrics.risk.currency == "USD"
    assert report.metrics.news is not None
    assert report.metrics.news.total == 2
    assert report.metrics.news.positive == 1
    assert report.metrics.news.negative == 1
    assert report.metrics.news.neutral == 0


def test_build_report_ai_mode_and_partial_scope_metrics(seeded, app_settings, monkeypatch):
    user = User(email="rep-ai@example.com", password_hash="x")
    seeded.add(user)
    seeded.flush()
    instrument = seeded.get(Instrument, instrument_id(seeded, "AAPL", "NASDAQ"))
    task = ResearchTask(
        user_id=user.id,
        instrument_id=instrument.id,
        ticker=instrument.symbol,
        market=instrument.market,
        requested_period=Period.Y1,
        question="What is the maximum drawdown?",
        provider_mode="recorded",
    )
    seeded.add(task)
    seeded.commit()

    all_results = _sample_results(instrument)
    partial_results = {"risk": all_results["risk"]}
    settings = app_settings.model_copy(update={"gemini_api_key": SecretStr("fake-key")})
    monkeypatch.setattr(
        reporting,
        "narrate",
        lambda *args, **kwargs: Narration(
            interpretations=[
                Interpretation(text="Historical swings were moderate.", evidence_ids=[1])
            ]
        ),
    )

    report = reporting.build_report(seeded, task, instrument, partial_results, settings)
    assert report.synthesis_mode == "ai"
    assert report.fallback_reason is None
    assert report.model == settings.report_model
    assert report.skipped_sections == ["fundamental", "technical", "news"]
    assert report.scope_note is not None
    assert "risk" in report.scope_note
    assert report.metrics is not None
    assert report.metrics.fundamentals is None
    assert report.metrics.technical is None
    assert report.metrics.news is None
    assert report.metrics.risk is not None
    assert report.metrics.risk.maximum_drawdown == pytest.approx(-0.18)


def test_summary_cites_only_relevant_metrics_and_includes_late_headlines():
    def item(section, text, kind="calculated_metric"):
        return Evidence(section=section, kind=kind, text=text, source_ids=[1])

    evidence = {
        1: item("fundamental", "roe = 0.1"),
        2: item("fundamental", "net_margin = -0.14"),
        3: item("technical", "RSI(14) was 41.2."),
        4: item("news", "Headline sentiment: positive.", "fact"),
        5: item("news", "Headline sentiment: positive."),
        6: item("news", "Headline sentiment: negative."),
        7: item("news", "Headline sentiment: negative."),
        8: item("risk", "Financial risk: total debt was 1.4 times book equity."),
    }
    result = reporting.deterministic_narrate(evidence, {"technical": ["No MACD."]})
    margin, headlines, risk = result.interpretations
    assert margin.evidence_ids == [2]
    assert "negative" in margin.text
    assert headlines.evidence_ids == [5, 6, 7]
    assert "Negative headlines outnumbered" in headlines.text
    assert risk.evidence_ids == [8]
    assert "price swings" not in risk.text


def test_debt_ratio_compares_levels_without_claiming_a_change():
    ratio = Evidence(
        section="fundamental",
        kind="calculated_metric",
        text="debt_to_equity = 0.4 (2025-09-30)",
        source_ids=[1],
    )
    interpretation = reporting.deterministic_narrate({1: ratio}, {}).interpretations[0]
    assert interpretation.text == "Total debt was less than book equity."
    assert interpretation.evidence_ids == [1]

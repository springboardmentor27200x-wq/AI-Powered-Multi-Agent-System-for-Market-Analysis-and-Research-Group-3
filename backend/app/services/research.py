"""Collect specialist results for an on-demand research brief."""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import AppError
from app.models import Instrument, Period
from app.schemas.agents import AnalysisInput, ResearchBrief, TechnicalSummary
from app.services import fundamentals, news, risk, technical
from app.services.ingestion import get_price_series, instrument_ref


def build_brief(
    db: Session, instrument: Instrument, period: Period, settings: Settings
) -> ResearchBrief:
    request = AnalysisInput(
        instrument=instrument_ref(instrument), period=period, as_of=datetime.now(UTC).date()
    )
    financials = fundamentals.analyze(request, settings, db)
    headlines = news.analyze(instrument, settings, period=period)
    price_source = None
    try:
        prices = get_price_series(db, instrument, period, settings=settings)
    except AppError as exc:
        if exc.status_code < 500:
            raise
        technical_summary = TechnicalSummary(
            request=request,
            status="unavailable",
            latest=None,
            findings=[],
            sources=[],
            limitations=[exc.message],
        )
        risk_result = risk.unavailable(request, exc.message)
    else:
        price_source = prices.source
        technical_result = technical.analyze_prices(instrument, prices)
        technical_summary = TechnicalSummary(
            request=technical_result.request,
            status=technical_result.status,
            latest=technical_result.indicators[-1] if technical_result.indicators else None,
            findings=technical_result.findings,
            sources=technical_result.sources,
            annualized_volatility=technical_result.annualized_volatility,
            limitations=technical_result.limitations,
        )
        risk_result = risk.analyze_prices(
            request, prices, [technical_result, financials, headlines], evidence_as_of=request.as_of
        )
    return ResearchBrief(
        generated_at=datetime.now(UTC),
        mode=settings.provider_mode,
        fundamentals=financials,
        technical=technical_summary,
        news=headlines,
        risk=risk_result,
        price_source=price_source,
    )

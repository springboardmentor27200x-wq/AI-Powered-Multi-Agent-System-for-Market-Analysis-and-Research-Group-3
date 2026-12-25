"""Historical price risk and comparisons with supplied specialist evidence."""

from collections.abc import Iterable
from datetime import UTC, date, datetime
from itertools import combinations

from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import AppError
from app.models import Instrument, Period
from app.schemas.agents import (
    AnalysisInput,
    FundamentalResult,
    NewsResult,
    RiskFinding,
    RiskResult,
    TechnicalResult,
)
from app.schemas.instruments import PriceSeriesOut
from app.services.ingestion import get_price_series, instrument_ref, price_source
from app.services.technical import price_metrics

Evidence = FundamentalResult | TechnicalResult | NewsResult


def directional_signal(result: Evidence):
    if isinstance(result, FundamentalResult):
        growth = result.ratios.get("revenue_growth")
        if growth:
            return growth > 0, f"annual revenue growth {growth:.1%}"
    elif isinstance(result, TechnicalResult) and result.indicators:
        point = result.indicators[-1]
        if point.macd is not None and point.date == result.request.as_of:
            return point.macd > 0, f"MACD {point.macd:.3g} on {point.date}"
    elif isinstance(result, NewsResult):
        positive = sum(a.sentiment == "positive" for a in result.articles)
        negative = sum(a.sentiment == "negative" for a in result.articles)
        if positive != negative:
            return positive > negative, f"{positive} positive and {negative} negative headlines"
    return None


def _explain_conflict(left: str, left_positive: bool, right: str, right_positive: bool) -> str:
    directions = {left: left_positive, right: right_positive}
    pair = frozenset(directions)
    if pair == {"fundamental", "technical"}:
        if directions["fundamental"]:
            return (
                "Annual financial statements show expanding revenue, whereas recent price "
                "momentum (MACD) has turned negative. Backward-looking annual filings reflect "
                "past operating performance, while technical indicators react to recent market "
                "sentiment and short-term selling pressure — check whether recent news or "
                "valuation explains the price weakness."
            )
        return (
            "Annual financial statements show contracting revenue, even though recent price "
            "momentum (MACD) is positive. Stock prices often move ahead of annual filings on "
            "recovery expectations or sector rotation, while reported revenue lags — verify "
            "whether recent news or margin trends support the rally."
        )
    if pair == {"fundamental", "news"}:
        if directions["fundamental"]:
            return (
                "Reported annual revenue grew, while recent news headlines lean negative. "
                "Annual filings measure past full-year performance, whereas dated headlines "
                "reflect emerging developments, guidance risks, or market concerns not yet in "
                "annual statements — read the negative headlines to see if they affect future "
                "earnings."
            )
        return (
            "Reported annual revenue declined, yet recent news headlines lean positive. "
            "Annual statements capture historical fiscal results, while recent headlines may "
            "reflect newer contract wins, cost actions, or an improved outlook — review the "
            "headlines to judge whether business momentum is turning."
        )
    if pair == {"technical", "news"}:
        if directions["technical"]:
            return (
                "Price momentum (MACD) remains positive despite predominantly negative recent "
                "headlines. Multi-week moving-average trends can lag sudden news shocks or look "
                "past isolated stories — check whether the negative headlines represent a "
                "lasting business risk or short-lived noise."
            )
        return (
            "Price momentum (MACD) is negative even though recent headlines lean positive. "
            "The broader price downtrend may reflect valuation pressure, sector weakness, or "
            "skepticism beyond individual announcements — check recent support levels and "
            "trading volume alongside the news."
        )
    return (
        "These indicators measure different time horizons and data types (annual filings, "
        "price momentum, or recent headlines); review each source separately before drawing "
        "a conclusion."
    )


def conflicting_findings(evidence: Iterable[Evidence], as_of: date) -> list[RiskFinding]:
    signals = {}
    for item in evidence:
        if item.status == "unavailable" or item.request.as_of > as_of:
            continue
        if signal := directional_signal(item):
            refs = item.sources[:1] if isinstance(item, FundamentalResult) else item.sources
            signals[item.agent] = (*signal, refs)

    conflicts = []
    for (left, first), (right, second) in combinations(signals.items(), 2):
        if first[0] != second[0]:
            explanation = _explain_conflict(left, first[0], right, second[0])
            text = (
                f"Diverging signals: {left} ({first[1]}) and {right} ({second[1]}). {explanation}"
            )
            conflicts.append(
                RiskFinding(text=text, section="conflicts", sources=first[2] + second[2])
            )
    return conflicts


def compare_evidence(result: RiskResult, evidence: list[Evidence], evidence_as_of: date | None):
    as_of = evidence_as_of or result.request.as_of
    for item in evidence:
        if item.request.instrument != result.request.instrument:
            raise ValueError("Evidence must refer to the same instrument")
        if item.request.as_of > as_of:
            result.limitations.append(
                f"Skipped {item.agent} evidence dated after the price window."
            )
            continue
        if item.status != "success":
            result.limitations.extend(f"{item.agent}: {message}" for message in item.limitations)
        if item.status == "unavailable":
            continue
        if isinstance(item, FundamentalResult):
            margin = item.ratios.get("net_margin")
            debt = item.ratios.get("debt_to_equity")
            risks = []
            if margin is not None and margin < 0:
                risks.append(f"Financial risk: the latest annual net margin was {margin:.1%}.")
            if debt is not None and debt > 1:
                risks.append(f"Financial risk: total debt was {debt:.2f} times book equity.")
            if margin is not None and item.peer_margin is not None and margin < item.peer_margin:
                risks.append(
                    f"Sector comparison: net margin trailed {item.peer_symbol} by "
                    f"{(item.peer_margin - margin) * 100:.1f} percentage points. "
                    "A single peer gives limited evidence about the wider sector."
                )
            result.findings.extend(risks)
            for finding in risks:
                peer_comparison = finding.startswith("Sector comparison:")
                refs = item.sources if peer_comparison else item.sources[:1]
                result.attributed_findings.append(
                    RiskFinding(text=finding, section="risk", sources=refs)
                )
            if risks:
                result.sources.extend(source for source in item.sources
                                      if source not in result.sources)
        if directional_signal(item):
            for source in item.sources:
                if source not in result.sources:
                    result.sources.append(source)
    conflicts = conflicting_findings(evidence, as_of)
    result.findings.extend(finding.text for finding in conflicts)
    result.attributed_findings.extend(conflicts)


def analyze(
    db: Session,
    instrument: Instrument,
    period: Period,
    settings: Settings,
    evidence: list[Evidence] | None = None,
) -> RiskResult:
    request = AnalysisInput(
        instrument=instrument_ref(instrument), period=period, as_of=datetime.now(UTC).date()
    )
    try:
        prices = get_price_series(db, instrument, period, settings=settings)
    except AppError as exc:
        if exc.status_code < 500:
            raise
        return unavailable(request, exc.message)
    return analyze_prices(request, prices, evidence or [])


def unavailable(request: AnalysisInput, reason: str) -> RiskResult:
    return RiskResult(
        request=request, agent="risk", status="unavailable", findings=[], sources=[],
        limitations=[reason], annualized_volatility=None, maximum_drawdown=None,
    )


def analyze_prices(
    request: AnalysisInput,
    prices: PriceSeriesOut,
    evidence: list[Evidence],
    *,
    evidence_as_of: date | None = None,
) -> RiskResult:
    if prices.bars:
        request = request.model_copy(update={"as_of": prices.bars[-1].date})
    volatility, drawdown, missing = price_metrics(bar.adj_close for bar in prices.bars)
    limitations = [
        f"{f.code}: {f.message}"
        for f in prices.quality.findings
        if f.severity in {"error", "warning"}
    ]
    if missing:
        limitations.append(f"{missing} missing or invalid adjusted closes; returns skip gaps.")
    if volatility is None:
        limitations.append("Volatility requires at least two valid adjacent-bar returns.")
    if drawdown is None:
        limitations.append("Drawdown requires at least two valid adjusted closes.")
    findings = []
    if drawdown is not None:
        findings.append(f"Maximum observed peak-to-trough decline was {abs(drawdown):.2%}.")
    if volatility is not None:
        findings.append(f"Annualized historical volatility was {volatility:.2%}.")
    if drawdown is not None and prices.bars[-1].adj_close is not None:
        last_close = prices.bars[-1].adj_close
        findings.append(
            f"Historical stress scenario: repeating this window's {abs(drawdown):.1%} drawdown "
            f"from the last adjusted close of {last_close:.2f} would give "
            f"{last_close * (1 + drawdown):.2f} {request.instrument.currency}. "
            "This scenario has no assigned probability."
        )
    price_ref = price_source(request.instrument.provider_symbol, prices)
    result = RiskResult(
        agent="risk",
        request=request,
        status="success",
        findings=findings,
        limitations=limitations,
        sources=[price_ref],
        attributed_findings=[RiskFinding(text=line, section="risk", sources=[price_ref])
                             for line in findings],
        annualized_volatility=volatility,
        maximum_drawdown=drawdown,
    )
    compare_evidence(result, evidence, evidence_as_of)
    if result.limitations:
        result.status = "unavailable" if drawdown is None else "partial"
    return result

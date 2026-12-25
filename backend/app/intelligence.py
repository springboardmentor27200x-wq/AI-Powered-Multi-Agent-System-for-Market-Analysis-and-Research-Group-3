from datetime import date, datetime, timezone
from math import isfinite, sqrt
from statistics import median, stdev
from typing import Optional, Sequence
from urllib.parse import quote

from .schemas import (
    AnomalyAnalysis,
    AnomalyEvent,
    EvidenceVerificationOutput,
    EvidenceRecord,
    FundamentalOutput,
    NewsOutput,
    RelationshipAnalysis,
    RelationshipEdge,
    RiskOutput,
    ResearchReport,
    ScenarioInput,
    ScenarioMetric,
    ScenarioOutput,
    SignalAccountability,
    SourceInformation,
    TechnicalOutput,
)

ANOMALY_LOOKBACK = 60
ANOMALY_Z_THRESHOLD = 2.5
ACCOUNTABILITY_HORIZON = 20


def build_anomaly_analysis(data: dict) -> AnomalyAnalysis:
    dates = data.get("dates") or []
    closes = data.get("closes") or []
    volumes = data.get("volumes") or []
    warnings = list(data.get("data_warnings", []))
    if len(volumes) != len(closes) or sum(value is not None for value in volumes) < 20:
        warnings.append("Trading volume history is unavailable or incomplete; volume anomalies may be missed.")
    events = []
    if len(dates) != len(closes) or len(closes) < ANOMALY_LOOKBACK + 2:
        warnings.append(
            f"At least {ANOMALY_LOOKBACK + 2} aligned daily observations are required "
            "for anomaly detection."
        )
        return AnomalyAnalysis(
            symbol=data["symbol"],
            generated_at=data["as_of"],
            status="unavailable",
            events=[],
            warnings=list(dict.fromkeys(warnings)),
        )

    returns = [
        (closes[index] / closes[index - 1]) - 1
        if closes[index - 1] else 0
        for index in range(1, len(closes))
    ]
    news = data.get("news") or []
    for index in range(max(ANOMALY_LOOKBACK + 1, len(closes) - 30), len(closes)):
        return_window = returns[index - ANOMALY_LOOKBACK - 1:index - 1]
        current_return = returns[index - 1]
        return_z = _z_score(current_return, return_window)
        if return_z is not None and abs(return_z) >= ANOMALY_Z_THRESHOLD:
            events.append(
                _anomaly_event(
                    data,
                    dates[index],
                    "price_movement",
                    current_return,
                    median(return_window),
                    return_z,
                    f"One-session price return was {current_return:.2%}, "
                    f"unusually far from the prior {ANOMALY_LOOKBACK}-session mean. "
                    "Nearby news is temporal context, not proof of cause.",
                    news,
                )
            )

        if index < len(volumes) and volumes[index] is not None:
            volume_window = [
                value for value in volumes[max(0, index - ANOMALY_LOOKBACK):index]
                if value is not None and value >= 0
            ]
            volume_z = _z_score(volumes[index], volume_window)
            if volume_z is not None and volume_z >= ANOMALY_Z_THRESHOLD:
                events.append(
                    _anomaly_event(
                        data,
                        dates[index],
                        "volume",
                        volumes[index],
                        median(volume_window),
                        volume_z,
                        f"Reported trading volume was {volume_z:.1f} standard deviations "
                        f"above the preceding {ANOMALY_LOOKBACK}-session mean.",
                        news,
                    )
                )

        first_volatility_index = max(20, index - ANOMALY_LOOKBACK)
        prior_volatilities = [
            stdev(returns[end - 20:end])
            for end in range(first_volatility_index, index)
            if len(returns[end - 20:end]) == 20
        ]
        recent_returns = returns[index - 20:index]
        if len(prior_volatilities) >= 20 and len(recent_returns) == 20:
            recent_volatility = stdev(recent_returns)
            volatility_z = _z_score(recent_volatility, prior_volatilities)
            if volatility_z is not None and abs(volatility_z) >= ANOMALY_Z_THRESHOLD:
                events.append(
                    _anomaly_event(
                        data,
                        dates[index],
                        "volatility",
                        recent_volatility,
                        median(prior_volatilities),
                        volatility_z,
                        f"Recent 20-session realized volatility is {recent_volatility:.2%}; "
                        "the robust z-score compares it with preceding 20-session windows.",
                        news,
                    )
                )

    events.sort(
        key=lambda event: (event.event_date, abs(event.z_score)), reverse=True
    )
    return AnomalyAnalysis(
        symbol=data["symbol"],
        generated_at=data["as_of"],
        status="completed" if not warnings else "partial",
        events=events[:20],
        warnings=list(dict.fromkeys(warnings)),
    )


def calculate_scenario(
    data: dict, fundamental: FundamentalOutput, inputs: ScenarioInput
) -> ScenarioOutput:
    info = data.get("info") or {}
    financial_history = data.get("financial_history") or []
    latest = financial_history[0] if financial_history else {}
    revenue = _finite(latest.get("revenue")) or _finite(info.get("totalRevenue"))
    operating_income = (
        _finite(latest.get("operating_income"))
        if latest.get("operating_income") is not None
        else _finite(info.get("operatingIncome"))
    )
    net_income = (
        _finite(latest.get("net_income"))
        if latest.get("net_income") is not None
        else _finite(info.get("netIncomeToCommon"))
    )
    debt = _finite(info.get("totalDebt"))
    market_cap = _finite(data.get("market_cap"))
    price = _finite(data.get("price"))
    warnings = list(data.get("data_warnings", []))
    assumptions = [
        "The latest provider-reported annual financial values are the baseline.",
        "Revenue and operating-cost changes apply once to that annual baseline.",
        "Interest-rate changes are applied to reported total debt as incremental interest expense; taxes and debt repricing schedules are not modeled.",
        "Market-wide drawdown is applied proportionally to the latest price and market capitalization.",
        "All outputs are deterministic hypothetical arithmetic, not forecasts or investment advice.",
    ]
    metrics: list[ScenarioMetric] = []

    scenario_revenue = revenue * (1 + inputs.revenue_change) if revenue is not None else None
    baseline_cost = (
        revenue - operating_income
        if revenue is not None and operating_income is not None else None
    )
    scenario_cost = (
        baseline_cost * (1 + inputs.operating_cost_change)
        if baseline_cost is not None else None
    )
    scenario_operating_income = (
        scenario_revenue - scenario_cost
        if scenario_revenue is not None and scenario_cost is not None else None
    )
    scenario_debt = debt * (1 + inputs.debt_change) if debt is not None else None
    incremental_interest = (
        scenario_debt * inputs.interest_rate_change
        if scenario_debt is not None
        else 0.0 if inputs.interest_rate_change == 0 else None
    )
    scenario_net_income = (
        net_income
        + (scenario_operating_income - operating_income)
        - incremental_interest
        if net_income is not None
        and scenario_operating_income is not None
        and operating_income is not None
        and incremental_interest is not None
        else None
    )
    for label, baseline, scenario, unit in (
        ("Annual revenue", revenue, scenario_revenue, fundamental.currency),
        ("Annual operating income", operating_income, scenario_operating_income, fundamental.currency),
        ("Annual net income", net_income, scenario_net_income, fundamental.currency),
        ("Total debt", debt, scenario_debt, fundamental.currency),
        (
            "Debt / equity",
            fundamental.ratios.debt_to_equity,
            (
                scenario_debt / _finite(info.get("totalStockholderEquity"))
                if scenario_debt is not None
                and (_finite(info.get("totalStockholderEquity")) or 0) > 0
                else None
            ),
            "ratio",
        ),
        ("Share price", price, price * (1 - inputs.market_drawdown) if price is not None else None, fundamental.currency),
        ("Market capitalization", market_cap, market_cap * (1 - inputs.market_drawdown) if market_cap is not None else None, fundamental.currency),
    ):
        metrics.append(
            ScenarioMetric(
                name=label,
                baseline=baseline,
                scenario=scenario,
                unit=unit,
                status="calculated" if baseline is not None and scenario is not None else "unavailable",
            )
        )
    missing = [metric.name for metric in metrics if metric.status == "unavailable"]
    if missing:
        warnings.append("Unavailable baseline data prevented calculating: " + ", ".join(missing) + ".")
    return ScenarioOutput(
        symbol=fundamental.symbol,
        name=inputs.name,
        status="partial" if missing or warnings else "completed",
        generated_at=datetime.now(timezone.utc).isoformat(),
        assumptions=assumptions,
        limitations=list(dict.fromkeys(warnings)),
        inputs=inputs,
        metrics=metrics,
    )


def build_relationship_analysis(data: dict) -> RelationshipAnalysis:
    symbol = data["symbol"]
    source_url = _quote_url(symbol)
    edges = []
    for field, relationship_type in (
        ("industry", "same_industry"),
        ("sector", "same_sector"),
    ):
        value = data.get(field)
        if value:
            edges.append(
                RelationshipEdge(
                    source_symbol=symbol,
                    target=value,
                    relationship_type=relationship_type,
                    confidence=0.65,
                    evidence=[
                        SourceInformation(
                            source="Yahoo Finance",
                            source_type="company_classification",
                            url=source_url,
                            published_at=data.get("latest_price_date"),
                        )
                    ],
                    explanation=f"Provider-reported {field} classification; this is a classification link, not evidence of a business or causal relationship.",
                )
            )
    warnings = [
        "Competitor, supplier, and customer relationships are omitted unless independently sourced; sector or industry similarity does not verify a direct relationship."
    ]
    return RelationshipAnalysis(
        symbol=symbol,
        generated_at=data["as_of"],
        status="partial" if edges else "unavailable",
        edges=edges,
        warnings=warnings,
    )


def build_evidence_records(
    data: dict,
    fundamental: FundamentalOutput,
    technical: TechnicalOutput,
    news: NewsOutput,
    risk: RiskOutput,
    conflicts: Optional[Sequence[str]] = None,
) -> list[EvidenceRecord]:
    retrieved_at = data["as_of"]
    latest_price_date = data.get("latest_price_date")
    fresh = _is_fresh(latest_price_date)
    quote_source = SourceInformation(
        source="Yahoo Finance",
        source_type="adjusted_daily_price_history",
        url=_quote_url(fundamental.symbol),
        published_at=latest_price_date,
    )
    fundamentals_source = SourceInformation(
        source="Yahoo Finance",
        source_type="company_fundamentals",
        url=_quote_url(fundamental.symbol),
    )
    records = [
        EvidenceRecord(
            subject_type="fact",
            subject="latest_adjusted_close",
            statement=f"{fundamental.symbol} latest adjusted daily close: {fundamental.price} {fundamental.currency}.",
            source=quote_source,
            retrieved_at=retrieved_at,
            supporting_evidence=["Provider-returned adjusted daily closing price."],
            confidence=0.75,
            freshness="current" if fresh else "stale",
            verification_status="source_linked",
        ),
        EvidenceRecord(
            subject_type="interpretation",
            subject="technical_trend",
            statement=f"Technical indicators classify the historical trend as {technical.trend}.",
            source=quote_source,
            retrieved_at=retrieved_at,
            supporting_evidence=list(technical.conditions),
            contradictory_evidence=list(conflicts or []),
            confidence=0.5 if technical.status == "completed" else 0.25,
            freshness="current" if fresh else "stale",
            verification_status="interpretation",
        ),
        EvidenceRecord(
            subject_type="interpretation",
            subject="fundamental_summary",
            statement=fundamental.conclusion or fundamental.summary,
            source=fundamentals_source,
            retrieved_at=retrieved_at,
            supporting_evidence=[
                f"{name.replace('_', ' ')}: {value}"
                for name, value in fundamental.ratios.model_dump().items()
                if value is not None
            ],
            confidence=0.45 if fundamental.status == "completed" else 0.25,
            freshness="current" if _is_fresh(latest_price_date) else "stale",
            verification_status="interpretation",
        ),
        EvidenceRecord(
            subject_type="interpretation",
            subject="news_sentiment",
            statement=(
                f"Headline-keyword sentiment was classified as {news.sentiment}."
                if news.articles
                else "No dated linked news items were available; news sentiment was not assessed."
            ),
            source=(
                SourceInformation(
                    source=news.source,
                    source_type="financial_news",
                    url=news.articles[0].url,
                    published_at=news.articles[0].published_at,
                )
                if news.articles else None
            ),
            retrieved_at=retrieved_at,
            supporting_evidence=[
                f"{article.sentiment}: {article.title}" for article in news.articles
            ],
            contradictory_evidence=list(news.uncertainties),
            confidence=0.35 if news.articles else 0.1,
            freshness=(
                "current"
                if news.articles and any(_is_fresh(item.published_at, 30) for item in news.articles)
                else "stale" if news.articles else "unknown"
            ),
            verification_status="interpretation",
        ),
    ]
    for article in news.articles:
        source = SourceInformation(
            source=article.source,
            source_type="financial_news",
            url=article.url,
            published_at=article.published_at,
        )
        records.append(
            EvidenceRecord(
                subject_type="fact",
                subject=f"news:{article.url}",
                statement=article.title,
                source=source,
                retrieved_at=retrieved_at,
                supporting_evidence=[article.summary] if article.summary else [],
                confidence=0.55,
                freshness="current" if _is_fresh(article.published_at, days=30) else "stale",
                verification_status="source_linked",
            )
        )
    if technical.historical_volatility is not None:
        records.append(
            EvidenceRecord(
                subject_type="calculation",
                subject="annualized_historical_volatility",
                statement=f"Annualized historical volatility calculated from available daily returns: {technical.historical_volatility}.",
                source=quote_source,
                retrieved_at=retrieved_at,
                supporting_evidence=["Calculated from the source-linked adjusted daily close series."],
                confidence=0.85,
                freshness="current" if fresh else "stale",
                verification_status="calculated",
            )
        )
    financial_history = fundamental.financial_history
    if (
        len(financial_history) >= 2
        and financial_history[1].revenue not in (None, 0)
        and financial_history[0].revenue is not None
    ):
        revenue_growth = (
            financial_history[0].revenue / financial_history[1].revenue - 1
        )
        records.append(
            EvidenceRecord(
                subject_type="calculation",
                subject="annual_revenue_growth",
                statement=f"Annual revenue changed by {revenue_growth:.2%} between the two latest reported annual periods.",
                source=fundamentals_source,
                retrieved_at=retrieved_at,
                supporting_evidence=[
                    f"{financial_history[1].period_ended} revenue: {financial_history[1].revenue}",
                    f"{financial_history[0].period_ended} revenue: {financial_history[0].revenue}",
                ],
                confidence=0.85,
                freshness="current" if _is_fresh(financial_history[0].period_ended, 550) else "stale",
                verification_status="calculated",
            )
        )
    elif fundamental.ratios.revenue_growth is not None:
        records.append(
            EvidenceRecord(
                subject_type="fact",
                subject="provider_reported_revenue_growth",
                statement=f"Provider-reported revenue growth: {fundamental.ratios.revenue_growth}.",
                source=fundamentals_source,
                retrieved_at=retrieved_at,
                confidence=0.7,
                freshness="current" if fresh else "stale",
                verification_status="source_linked",
            )
        )
    risk_source = SourceInformation(
        source="Yahoo Finance",
        source_type="adjusted_daily_price_history",
        url=_quote_url(fundamental.symbol),
        published_at=latest_price_date,
    )
    records.append(
        EvidenceRecord(
            subject_type="calculation",
            subject="historical_risk_metrics",
            statement=f"Historical risk level: {risk.risk_level}; metrics are calculated from available historical prices.",
            source=risk_source,
            retrieved_at=retrieved_at,
            supporting_evidence=[
                f"{name.replace('_', ' ')}: {value}"
                for name, value in risk.metrics.model_dump(exclude_none=True).items()
            ],
            contradictory_evidence=list(conflicts or []),
            confidence=0.85,
            freshness="current" if fresh else "stale",
            verification_status="calculated",
        )
    )
    return records


def build_signal_accountability(
    technical: TechnicalOutput,
    data: Optional[dict] = None,
    risk_level: Optional[str] = None,
) -> SignalAccountability:
    last_point = technical.indicators[-1] if technical.indicators else None
    if last_point is None:
        return SignalAccountability(
            symbol=technical.symbol,
            generated_at=technical.generated_at,
            status="partial",
            signal="Insufficient data",
            signal_date=technical.generated_at[:10],
            baseline_price=0,
            evaluation_status="not_directional",
            risk_level=risk_level,
        )
    status = "pending" if technical.trend in {"Bullish", "Bearish"} else "not_directional"
    market_condition = "unavailable"
    if data:
        try:
            benchmark_index = data.get("benchmark_dates", []).index(last_point.date)
            benchmark = data.get("benchmark_closes", [])
            if benchmark_index >= 20 and benchmark[benchmark_index - 20] > 0:
                market_return = (
                    benchmark[benchmark_index] / benchmark[benchmark_index - 20] - 1
                )
                market_condition = (
                    "bullish" if market_return > 0.03
                    else "bearish" if market_return < -0.03
                    else "neutral"
                )
        except (ValueError, IndexError, TypeError):
            pass
    return SignalAccountability(
        symbol=technical.symbol,
        generated_at=(data or {}).get("as_of", technical.generated_at),
        signal=technical.trend if technical.trend in {"Bullish", "Bearish", "Neutral"} else "Insufficient data",
        status="completed" if technical.trend in {"Bullish", "Bearish", "Neutral"} else "partial",
        signal_date=last_point.date,
        baseline_price=last_point.close,
        evaluation_status=status,
        market_condition=market_condition,
        risk_level=risk_level,
    )


def build_evidence_verification(
    data: dict,
    fundamental: FundamentalOutput,
    technical: TechnicalOutput,
    news: NewsOutput,
    risk: RiskOutput,
    anomalies: AnomalyAnalysis,
    relationships: RelationshipAnalysis,
    conflicts: Sequence[str],
) -> EvidenceVerificationOutput:
    records = build_evidence_records(
        data, fundamental, technical, news, risk, conflicts
    )
    price_source = SourceInformation(
        source="Yahoo Finance",
        source_type="adjusted_daily_price_history",
        url=_quote_url(fundamental.symbol),
        published_at=data.get("latest_price_date"),
    )
    for event in anomalies.events:
        records.append(
            EvidenceRecord(
                subject_type="hypothesis",
                subject=f"anomaly:{event.event_date}:{event.anomaly_type}",
                statement=f"Statistical {event.anomaly_type.replace('_', ' ')} deviation detected; this does not establish a cause.",
                source=price_source,
                retrieved_at=data["as_of"],
                supporting_evidence=[
                    event.explanation,
                    f"Observed={event.observed_value}; baseline={event.expected_value}; robust z-score={event.z_score:.2f}.",
                ],
                confidence=0.6,
                freshness="current" if _is_fresh(event.event_date) else "stale",
                verification_status="unverified",
            )
        )
    for edge in relationships.edges:
        source = edge.evidence[0] if edge.evidence else None
        records.append(
            EvidenceRecord(
                subject_type="interpretation",
                subject=f"relationship:{edge.source_symbol}:{edge.relationship_type}:{edge.target}",
                statement=edge.explanation,
                source=source,
                retrieved_at=data["as_of"],
                supporting_evidence=[f"Relationship type: {edge.relationship_type}."],
                confidence=edge.confidence,
                freshness="current" if _is_fresh(data.get("latest_price_date")) else "stale",
                verification_status="source_linked" if source else "unverified",
            )
        )
    warnings = list(data.get("data_warnings", []))
    warnings.extend(anomalies.warnings)
    warnings.extend(relationships.warnings)
    if any(record.freshness == "stale" for record in records):
        warnings.append("One or more evidence records use stale source data.")
    warnings.append(
        "Source links and provider-reported values are preserved, but linked pages and claim entailment are not independently audited."
    )
    return EvidenceVerificationOutput(
        symbol=fundamental.symbol,
        generated_at=data["as_of"],
        status="partial" if warnings else "completed",
        records=records,
        warnings=list(dict.fromkeys(warnings)),
    )


def evaluate_directional_signal(
    signal: str,
    baseline_price: float,
    signal_date: str,
    dates: Sequence[str],
    closes: Sequence[float],
    horizon_sessions: int = ACCOUNTABILITY_HORIZON,
) -> Optional[dict]:
    if signal not in {"Bullish", "Bearish"} or len(dates) != len(closes):
        return None
    try:
        baseline_index = dates.index(signal_date)
    except ValueError:
        return None
    target_index = baseline_index + horizon_sessions
    if target_index >= len(closes) or baseline_price <= 0:
        return None
    actual_return = closes[target_index] / baseline_price - 1
    direction_correct = (
        actual_return > 0 if signal == "Bullish" else actual_return < 0
    )
    return {
        "actual_date": dates[target_index],
        "actual_return": actual_return,
        "direction_correct": direction_correct,
    }


def build_timeline_events(report: ResearchReport) -> list[dict]:
    events = []
    for point in report.technical.indicators:
        events.append(
            {
                "event_date": point.date,
                "event_type": "price",
                "title": "Adjusted daily close",
                "summary": f"Close: {point.close} {report.fundamental.currency}",
                "evidence": ["adjusted_daily_price_history"],
            }
        )
    for period in report.fundamental.financial_history:
        events.append(
            {
                "event_date": period.period_ended,
                "event_type": "financial_result",
                "title": "Reported financial period",
                "summary": f"Revenue: {period.revenue}; operating income: {period.operating_income}; net income: {period.net_income}",
                "evidence": ["annual_financial_statements"],
            }
        )
    for article in report.news.articles:
        events.append(
            {
                "event_date": article.published_at,
                "event_type": "news",
                "title": article.title,
                "summary": article.summary or "",
                "evidence": [article.url],
            }
        )
    risk_metrics = {
        name: value
        for name, value in report.risk.metrics.model_dump(exclude_none=True).items()
    }
    events.append(
        {
            "event_date": report.technical.sources[0].published_at
            if report.technical.sources and report.technical.sources[0].published_at
            else report.generated_at[:10],
            "event_type": "risk",
            "title": "Historical risk assessment",
            "summary": f"{report.risk.risk_level} historical risk · {risk_metrics}",
            "evidence": ["historical_risk_metrics"],
        }
    )
    if report.anomalies:
        for anomaly in report.anomalies.events:
            events.append(
                {
                    "event_date": anomaly.event_date,
                    "event_type": "anomaly",
                    "title": f"{anomaly.severity.title()} {anomaly.anomaly_type.replace('_', ' ')} anomaly",
                    "summary": anomaly.explanation,
                    "evidence": [
                        str(source.url)
                        for source in anomaly.related_news
                        if source.url
                    ],
                }
            )
    return sorted(events, key=lambda event: event["event_date"])


def _anomaly_event(
    data: dict,
    event_date: str,
    anomaly_type: str,
    observed: float,
    expected: float,
    z_score: float,
    explanation: str,
    news: list[dict],
) -> AnomalyEvent:
    nearby = []
    event_day = date.fromisoformat(event_date)
    for article in news:
        published = article.get("published_at")
        try:
            article_day = datetime.fromisoformat(published.replace("Z", "+00:00")).date()
        except (AttributeError, TypeError, ValueError):
            continue
        if abs((article_day - event_day).days) <= 2:
            nearby.append(
                SourceInformation(
                    source=article.get("source", "Unknown"),
                    source_type="financial_news",
                    url=article.get("url"),
                    published_at=published,
                )
            )
    absolute_z = abs(z_score)
    severity = "high" if absolute_z >= 4 else "moderate" if absolute_z >= 3 else "low"
    return AnomalyEvent(
        symbol=data["symbol"],
        event_date=event_date,
        anomaly_type=anomaly_type,
        severity=severity,
        observed_value=observed,
        expected_value=expected,
        z_score=z_score,
        explanation=explanation,
        related_news=nearby,
    )


def _z_score(value: float, baseline: Sequence[float]) -> Optional[float]:
    clean = [item for item in baseline if isfinite(item)]
    if len(clean) < 20:
        return None
    center = median(clean)
    deviation = median(abs(item - center) for item in clean) * 1.4826
    if deviation == 0:
        return 10.0 if value > center else -10.0 if value < center else None
    return (value - center) / deviation


def _finite(value: object) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if isfinite(result) else None


def _is_fresh(value: Optional[str], days: int = 7) -> bool:
    if not value:
        return False
    try:
        parsed = date.fromisoformat(value[:10])
    except ValueError:
        return False
    age_days = (datetime.now(timezone.utc).date() - parsed).days
    return 0 <= age_days <= days


def _quote_url(symbol: str) -> str:
    return f"https://finance.yahoo.com/quote/{quote(symbol, safe='')}/"

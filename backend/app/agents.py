from typing import Optional
from urllib.parse import quote

from .financials import (
    calculate_financial_ratios,
    calculate_risk_metrics,
    exponential_moving_average,
    historical_volatility,
    historical_volatility_series,
    moving_average_convergence_divergence,
    relative_strength_index,
    simple_moving_average,
)
from .schemas import (
    FundamentalOutput,
    FinancialPeriod,
    NewsItem,
    NewsOutput,
    RatioSet,
    RiskMetrics,
    RiskOutput,
    SourceInformation,
    TechnicalOutput,
    TechnicalPoint,
)

POSITIVE_WORDS = {
    "beat",
    "boost",
    "growth",
    "gain",
    "improve",
    "launch",
    "optimistic",
    "profit",
    "record",
    "surge",
    "upgrade",
}
NEGATIVE_WORDS = {
    "decline",
    "drop",
    "fall",
    "fraud",
    "investigation",
    "lawsuit",
    "loss",
    "miss",
    "risk",
    "slump",
    "downgrade",
}


def _quote_url(symbol: str) -> str:
    return f"https://finance.yahoo.com/quote/{quote(symbol, safe='')}/"


def build_fundamental_output(data: dict) -> FundamentalOutput:
    financial_history = data.get("financial_history") or []
    ratio_values = calculate_financial_ratios(data["info"], financial_history)
    fundamental_insights = _fundamental_insights(ratio_values)
    missing_ratios = [
        name.replace("_", " ")
        for name, value in ratio_values.items()
        if value is None
    ]
    fundamental_warnings = list(data.get("data_warnings", []))
    if missing_ratios:
        fundamental_warnings.append(
            "Unavailable or invalid financial metrics: " + ", ".join(missing_ratios) + "."
        )
    fundamental_warnings.extend(
        _ratio_consistency_warnings(data["info"], ratio_values)
    )
    if len(financial_history) < 2:
        fundamental_warnings.append(
            "At least two annual statement periods are needed to compare historical performance."
        )
    revenue_values = [
        value for period in financial_history
        if (value := period.get("revenue")) is not None
    ]
    net_income_values = [
        value for period in financial_history
        if (value := period.get("net_income")) is not None
    ]
    profitability_analysis = _profitability_analysis(ratio_values)
    financial_stability_analysis = _financial_stability_analysis(ratio_values)
    strengths, weaknesses = _fundamental_strengths_and_weaknesses(ratio_values)
    if len(revenue_values) >= 2:
        fundamental_insights.append(
            f"Reported annual revenue changed from {revenue_values[1]:,.0f} to "
            f"{revenue_values[0]:,.0f} in the latest available statements."
        )
    if len(net_income_values) >= 2:
        fundamental_insights.append(
            f"Reported annual net income changed from {net_income_values[1]:,.0f} to "
            f"{net_income_values[0]:,.0f} in the latest available statements."
        )
    available_ratios = any(value is not None for value in ratio_values.values())
    return FundamentalOutput(
        agent="fundamental",
        symbol=data["symbol"],
        generated_at=data["as_of"],
        status=(
            "completed"
            if not missing_ratios
            else "partial"
            if available_ratios
            else "unavailable"
        ),
        summary=(
            f"Fundamental snapshot for {data['name']}. "
            "Ratios and statement comparisons use available provider-reported data."
        ),
        insights=fundamental_insights,
        key_findings=fundamental_insights,
        sources=[
            SourceInformation(
                source="Yahoo Finance",
                source_type="company_fundamentals",
                url=_quote_url(data["symbol"]),
            ),
            SourceInformation(
                source="Yahoo Finance",
                source_type="annual_financial_statements",
                url=_quote_url(data["symbol"]),
            ),
        ],
        warnings=fundamental_warnings,
        company_name=data["name"],
        currency=data["currency"],
        exchange=data.get("exchange", ""),
        sector=data.get("sector"),
        industry=data.get("industry"),
        website=data.get("website"),
        description=data.get("description"),
        price=data["price"],
        market_cap=data.get("market_cap"),
        ratios=RatioSet(**ratio_values),
        financial_history=[FinancialPeriod(**period) for period in financial_history],
        strengths=strengths,
        weaknesses=weaknesses,
        conclusion=_fundamental_conclusion(
            data["name"], ratio_values, available_ratios
        ),
        profitability_analysis=profitability_analysis,
        financial_stability_analysis=financial_stability_analysis,
    )


def build_technical_output(data: dict) -> TechnicalOutput:
    closes = data["closes"]
    dates = data["dates"]
    sma_20 = simple_moving_average(closes, 20)
    sma_50 = simple_moving_average(closes, 50)
    ema_12 = exponential_moving_average(closes, 12)
    ema_26 = exponential_moving_average(closes, 26)
    rsi_14 = relative_strength_index(closes, 14)
    volatility_20 = historical_volatility_series(closes, 20)
    macd = moving_average_convergence_divergence(closes)
    ohlc = data.get("ohlc") or [{}] * len(closes)
    technical_points = [
        TechnicalPoint(
            date=dates[index],
            open=ohlc[index].get("open") if index < len(ohlc) else None,
            high=ohlc[index].get("high") if index < len(ohlc) else None,
            low=ohlc[index].get("low") if index < len(ohlc) else None,
            close=closes[index],
            volume=(
                data.get("volumes", [None] * len(closes))[index]
                if index < len(data.get("volumes", []))
                else None
            ),
            sma_20=sma_20[index],
            sma_50=sma_50[index],
            ema_12=ema_12[index],
            ema_26=ema_26[index],
            rsi_14=rsi_14[index],
            historical_volatility=volatility_20[index],
            macd=macd["macd"][index],
            macd_signal=macd["signal"][index],
            macd_histogram=macd["histogram"][index],
        )
        for index in range(len(closes))
    ]
    latest = technical_points[-1]
    trend = _technical_trend(latest)
    technical_findings = _technical_insights(latest, trend)
    return TechnicalOutput(
        agent="technical",
        symbol=data["symbol"],
        generated_at=data["as_of"],
        status="completed" if trend != "Insufficient data" else "partial",
        summary=f"Price trend is {trend.lower()} based on moving averages and MACD.",
        insights=technical_findings,
        key_findings=technical_findings,
        sources=[
            SourceInformation(
                source="Yahoo Finance",
                source_type="adjusted_daily_price_history",
                url=_quote_url(data["symbol"]),
                published_at=data.get("latest_price_date"),
            )
        ],
        warnings=[
            *data.get("data_warnings", []),
            "Technical conditions describe historical prices and are not guaranteed predictions.",
        ],
        currency=data["currency"],
        trend=trend,
        conclusion=(
            f"Historical price indicators suggest a {trend.lower()} trend. "
            "This is a technical signal based on available daily prices, not a forecast."
        ),
        historical_volatility=historical_volatility(closes),
        conditions=technical_findings,
        indicators=technical_points,
    )


def build_news_output(data: dict) -> NewsOutput:
    articles = []
    scores = []
    for item in data.get("news", []):
        if item is None:
            continue
        score = _sentiment_score(f"{item['title']} {item.get('summary') or ''}")
        sentiment = "Positive" if score > 0 else "Negative" if score < 0 else "Neutral"
        scores.append(score)
        articles.append(
            NewsItem(
                **item,
                sentiment=sentiment,
                event_type=_event_type(f"{item['title']} {item.get('summary') or ''}"),
            )
        )
    average_score = sum(scores) / len(scores) if scores else 0.0
    overall_sentiment = (
        "Positive"
        if average_score > 0.1
        else "Negative"
        if average_score < -0.1
        else "Neutral"
    )
    summary = (
        f"Reviewed {len(articles)} recent articles from {data.get('news_source', 'reported news source')}. "
        "Sentiment is a keyword-based signal, not investment advice."
        if articles
        else "No recent linked news articles were returned by the news source."
    )
    insights = [
        "Sentiment is derived from headline and summary keywords; review the linked source articles for context."
    ]
    if not articles:
        insights.append("No news items with both a publication date and source link were available.")
    event_articles = [article for article in articles if article.event_type != "General"]
    if event_articles:
        insights.append(
            "Potential company events identified: "
            + ", ".join(sorted({article.event_type for article in event_articles}))
            + ". Confirm details in the linked source articles."
        )
    conflicting = any(article.sentiment == "Positive" for article in articles) and any(
        article.sentiment == "Negative" for article in articles
    )
    uncertainties = []
    if conflicting:
        uncertainties.append(
            "Articles contain both positive and negative sentiment signals; reports may reflect different events or perspectives."
        )
    if not articles:
        uncertainties.append("No news feed supplied verifiable articles for this ticker.")
    news_warnings = list(data.get("data_warnings", []))
    if data.get("news_unavailable"):
        news_warnings.append("News sources were unavailable or returned no dated, linked articles.")
    news_sources = [
        SourceInformation(
            source=article.source,
            source_type="financial_news",
            url=article.url,
            published_at=article.published_at,
        )
        for article in articles
    ]
    insights.extend(uncertainties)
    return NewsOutput(
        agent="news_sentiment",
        symbol=data["symbol"],
        generated_at=data["as_of"],
        status="completed" if articles else "unavailable",
        summary=summary,
        insights=insights,
        key_findings=insights,
        sources=news_sources,
        warnings=news_warnings,
        sentiment=overall_sentiment,
        sentiment_score=average_score,
        source=data.get("news_source", "Unavailable"),
        articles=articles,
        conflicting_reports=conflicting,
        uncertainties=uncertainties,
    )


def build_risk_output(data: dict) -> RiskOutput:
    risk_values = calculate_risk_metrics(
        data["closes"], data.get("benchmark_closes", [])
    )
    volatility = risk_values["annualized_volatility"]
    risk_level = _historical_risk_level(volatility)
    fundamental = build_fundamental_output(data)
    technical = build_technical_output(data)
    return RiskOutput(
        agent="risk",
        symbol=data["symbol"],
        generated_at=data["as_of"],
        status="completed" if volatility is not None else "partial",
        summary=(
            f"Historical risk is {risk_level.lower()} based on annualized volatility. "
            "Historical measures do not predict future performance."
        ),
        insights=_risk_insights(risk_values, data),
        key_findings=_risk_insights(risk_values, data),
        sources=[
            SourceInformation(
                source="Yahoo Finance",
                source_type="adjusted_daily_price_history",
                url=_quote_url(data["symbol"]),
                published_at=data.get("latest_price_date"),
            ),
            SourceInformation(
                source="SPY",
                source_type="market_benchmark",
                url=_quote_url("SPY"),
            ),
        ],
        warnings=[
            *data.get("data_warnings", []),
            "Historical risk estimates do not predict future losses or returns.",
        ],
        risk_level=risk_level,
        metrics=RiskMetrics(**risk_values),
        sector_risks=[
            "Sector-specific risk measurements are unavailable; no sector risk data was supplied."
        ],
        conflicting_findings=_risk_conflicts(
            fundamental, technical, risk_values
        ),
    )


def _historical_risk_level(annualized_volatility: Optional[float]) -> str:
    if annualized_volatility is None:
        return "Insufficient data"
    if annualized_volatility >= 0.35:
        return "High"
    if annualized_volatility >= 0.20:
        return "Moderate"
    return "Low"


def _sentiment_score(text: str) -> float:
    words = {word.strip(".,:;!?()[]{}\"'").lower() for word in text.split()}
    positive = len(words & POSITIVE_WORDS)
    negative = len(words & NEGATIVE_WORDS)
    total = positive + negative
    return (positive - negative) / total if total else 0.0


def _fundamental_insights(ratios: dict) -> list[str]:
    insights = []
    pe = ratios.get("trailing_pe")
    if pe is not None:
        insights.append(f"Trailing P/E is {pe:.2f} based on provider-reported earnings.")
    margin = ratios.get("profit_margin")
    if margin is not None:
        insights.append(f"Reported profit margin is {margin * 100:.1f}%.")
    if ratios.get("debt_to_equity") is not None:
        insights.append(
            f"Debt-to-equity is {ratios['debt_to_equity']:.2f}."
        )
    if not insights:
        insights.append("The provider did not return enough fundamental ratios for this symbol.")
    insights.append("Valuation ratios should be compared with peers and business context.")
    return insights


def _fundamental_strengths_and_weaknesses(
    ratios: dict,
) -> tuple[list[str], list[str]]:
    strengths = []
    weaknesses = []
    margin = ratios.get("profit_margin")
    if margin is not None:
        (strengths if margin > 0 else weaknesses).append(
            f"Reported profit margin is {margin * 100:.1f}%."
        )
    roe = ratios.get("return_on_equity")
    if roe is not None:
        (strengths if roe > 0 else weaknesses).append(
            f"Reported return on equity is {roe * 100:.1f}%."
        )
    revenue_growth = ratios.get("revenue_growth")
    if revenue_growth is not None:
        (strengths if revenue_growth > 0 else weaknesses).append(
            f"Reported revenue growth is {revenue_growth * 100:.1f}%."
        )
    earnings_growth = ratios.get("earnings_growth")
    if earnings_growth is not None:
        (strengths if earnings_growth > 0 else weaknesses).append(
            f"Reported earnings growth is {earnings_growth * 100:.1f}%."
        )
    debt_to_equity = ratios.get("debt_to_equity")
    if debt_to_equity is not None and debt_to_equity > 2:
        weaknesses.append(
            f"Reported debt-to-equity is {debt_to_equity:.2f}; leverage warrants review."
        )
    current_ratio = ratios.get("current_ratio")
    if current_ratio is not None and current_ratio < 1:
        weaknesses.append(
            f"Reported current ratio is {current_ratio:.2f}, below 1.0."
        )
    return strengths, weaknesses


def _fundamental_conclusion(name: str, ratios: dict, has_data: bool) -> str:
    if not has_data:
        return (
            f"A fundamental conclusion for {name} is unavailable because the provider "
            "returned no usable financial ratios."
        )
    strengths, weaknesses = _fundamental_strengths_and_weaknesses(ratios)
    if strengths and not weaknesses:
        assessment = "available indicators are generally positive"
    elif weaknesses and not strengths:
        assessment = "available indicators show areas that warrant review"
    elif strengths and weaknesses:
        assessment = "available indicators are mixed"
    else:
        assessment = "available ratios require company and peer context"
    return (
        f"Based on the available provider-reported ratios, {name}'s {assessment}. "
        "Missing metrics are not treated as positive or negative evidence."
    )


def _profitability_analysis(ratios: dict) -> str:
    margin = ratios.get("profit_margin")
    roe = ratios.get("return_on_equity")
    if margin is None and roe is None:
        return "Profitability cannot be assessed because margin and return-on-equity data are unavailable."
    details = []
    if margin is not None:
        details.append(f"reported profit margin is {margin * 100:.1f}%")
    if roe is not None:
        details.append(f"reported return on equity is {roe * 100:.1f}%")
    return "Profitability indicators: " + "; ".join(details) + "."


def _financial_stability_analysis(ratios: dict) -> str:
    debt = ratios.get("debt_to_equity")
    current = ratios.get("current_ratio")
    if debt is None and current is None:
        return "Financial stability cannot be assessed because debt and liquidity data are unavailable."
    details = []
    if debt is not None:
        details.append(f"debt-to-equity is {debt:.2f}")
    if current is not None:
        details.append(f"current ratio is {current:.2f}")
    return "Available leverage and liquidity indicators: " + "; ".join(details) + "."


def _ratio_consistency_warnings(info: dict, ratios: dict) -> list[str]:
    warnings = []
    provider_debt_equity = info.get("debtToEquity")
    total_debt = info.get("totalDebt")
    total_equity = info.get("totalStockholderEquity")
    if (
        isinstance(provider_debt_equity, (int, float))
        and isinstance(total_debt, (int, float))
        and isinstance(total_equity, (int, float))
        and total_equity != 0
    ):
        derived = total_debt / total_equity
        reported = provider_debt_equity / 100
        if abs(derived - reported) > max(0.1, abs(derived) * 0.2):
            warnings.append(
                "Provider debt-to-equity conflicts with the ratio derived from reported debt and equity."
            )

    provider_current = info.get("currentRatio")
    assets = info.get("totalCurrentAssets")
    liabilities = info.get("totalCurrentLiabilities")
    if (
        isinstance(provider_current, (int, float))
        and isinstance(assets, (int, float))
        and isinstance(liabilities, (int, float))
        and liabilities != 0
    ):
        derived = assets / liabilities
        if abs(derived - provider_current) > max(0.1, abs(derived) * 0.2):
            warnings.append(
                "Provider current ratio conflicts with the ratio derived from reported current assets and liabilities."
            )
    return warnings


def _technical_trend(point: TechnicalPoint) -> str:
    if point.sma_50 is None or point.macd is None or point.macd_signal is None:
        return "Insufficient data"
    bullish_signals = int(point.close > point.sma_50) + int(point.macd > point.macd_signal)
    return "Bullish" if bullish_signals == 2 else "Bearish" if bullish_signals == 0 else "Neutral"


def _technical_insights(point: TechnicalPoint, trend: str) -> list[str]:
    insights = [f"Moving-average and MACD signals currently indicate a {trend.lower()} setup."]
    if point.rsi_14 is not None:
        state = "overbought" if point.rsi_14 >= 70 else "oversold" if point.rsi_14 <= 30 else "neutral"
        insights.append(f"14-day RSI is {point.rsi_14:.1f}, in the {state} range.")
    else:
        insights.append("More price history is needed to calculate the 14-day RSI.")
    if point.historical_volatility is not None:
        insights.append(
            f"20-day annualized historical volatility is {point.historical_volatility * 100:.1f}%."
        )
    return insights


def _risk_insights(metrics: dict[str, Optional[float]], data: dict) -> list[str]:
    insights = ["Sharpe ratio assumes a zero risk-free return; VaR is a historical percentile estimate."]
    if metrics["annualized_volatility"] is not None:
        insights.append(
            f"Annualized historical volatility is {metrics['annualized_volatility'] * 100:.1f}%."
        )
    if metrics["max_drawdown"] is not None:
        insights.append(f"Maximum observed drawdown is {metrics['max_drawdown'] * 100:.1f}%.")
    if metrics["daily_var_95"] is not None:
        insights.append(
            f"Historical 95% daily VaR estimate is {metrics['daily_var_95'] * 100:.2f}%."
        )
    if metrics["beta"] is not None:
        insights.append(f"Beta versus SPY over the matching history is {metrics['beta']:.2f}.")
    if not data.get("benchmark_closes"):
        insights.append("Beta cannot be compared because SPY benchmark history is unavailable.")
    if not metrics["annualized_volatility"]:
        insights.append("More daily price history is needed to estimate historical risk.")
    return insights


def _event_type(text: str) -> str:
    lowered = text.lower()
    event_terms = {
        "Earnings announcement": ("earnings", "quarterly results", "financial results"),
        "Acquisition": ("acquisition", "acquire", "merger", "buyout"),
        "Regulatory development": (
            "regulator",
            "regulatory",
            "antitrust",
            "sec ",
            "investigation",
            "approval",
        ),
    }
    for event, terms in event_terms.items():
        if any(term in lowered for term in terms):
            return event
    return "General"


def _risk_conflicts(fundamental, technical, metrics: dict) -> list[str]:
    findings = []
    if fundamental.ratios.revenue_growth is not None and fundamental.ratios.revenue_growth > 0:
        if fundamental.ratios.debt_to_equity is not None and fundamental.ratios.debt_to_equity > 1:
            findings.append(
                "Positive reported revenue growth coexists with debt-to-equity above 1; growth does not remove leverage risk."
            )
    if technical.trend in {"Bullish", "Bearish"} and metrics["max_drawdown"] is not None:
        if metrics["max_drawdown"] <= -0.2:
            findings.append(
                f"The current {technical.trend.lower()} technical signal coexists with a historical drawdown of {metrics['max_drawdown'] * 100:.1f}%."
            )
    return findings

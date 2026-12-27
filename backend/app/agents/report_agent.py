from datetime import datetime, timezone

from app.workflows.research_state import ResearchState


def detect_conflicts(
    fundamental: dict | None,
    technical: dict | None,
    news: dict | None,
    risk: dict | None
) -> list[dict]:
    """
    Detect disagreements between available agent results.

    Conflicts are informational warnings, not investment
    recommendations.
    """

    conflicts = []

    if technical is not None and news is not None:
        indicators = technical.get("indicators", {})
        macd = indicators.get("macd")
        macd_signal = indicators.get("macd_signal")

        company_news = news.get("company_news", [])

        positive_count = sum(
            article.get("sentiment") == "positive"
            for article in company_news
        )

        negative_count = sum(
            article.get("sentiment") == "negative"
            for article in company_news
        )

        if macd is not None and macd_signal is not None:
            if macd < macd_signal and positive_count > negative_count:
                conflicts.append({
                    "agents": ["technical", "news"],
                    "description": (
                        "MACD indicates bearish momentum, "
                        "while company news is predominantly positive."
                    )
                })

            elif macd > macd_signal and negative_count > positive_count:
                conflicts.append({
                    "agents": ["technical", "news"],
                    "description": (
                        "MACD indicates bullish momentum, "
                        "while company news is predominantly negative."
                    )
                })

    if technical is not None and risk is not None:
        indicators = technical.get("indicators", {})
        rsi = indicators.get("rsi_14")
        risk_level = (risk.get("risk_level") or "").lower()

        if rsi is not None and rsi < 30 and risk_level == "high":
            conflicts.append({
                "agents": ["technical", "risk"],
                "description": (
                    "RSI is below 30, indicating an oversold "
                    "condition, while the Risk Agent reports high risk."
                )
            })

    return conflicts


def generate_research_report(state: ResearchState) -> dict:
    """
    Report Generation Agent.

    Combines the results of all four analysis agents into
    a single structured research report.
    """

    fundamental = state.get("fundamental_result")
    technical = state.get("technical_result")
    news = state.get("news_result")
    risk = state.get("risk_result")

    errors = state.get("errors", {})

    results = {
        "fundamental": fundamental,
        "technical": technical,
        "news": news,
        "risk": risk
    }

    completed_agents = [
        name for name, result in results.items()
        if result is not None
    ]

    failed_agents = [
        name for name, result in results.items()
        if result is None
    ]

    if not completed_agents:
        status = "failed"
    elif failed_agents:
        status = "partial"
    else:
        status = "completed"

    observations = []

    for result in results.values():
        if result is not None:
            observations.extend(
                result.get("observations", [])
            )

    conflicts = detect_conflicts(
        fundamental,
        technical,
        news,
        risk
    )

    limitations = [
        "Historical performance does not guarantee future results.",
        "This report is for educational and research purposes.",
        "News sentiment uses rule-based keyword classification.",
        "Risk calculations use a default risk-free rate of 0%."
    ]

    if fundamental is not None:
        limitations.extend(
            fundamental.get("limitations", [])
        )

    if failed_agents:
        limitations.append(
            "Some analysis sections could not be generated."
        )

    if conflicts:
        limitations.append(
            "Agent signals may disagree and should be "
            "interpreted with additional context."
        )

    return {
        "agent_name": "Report Generation Agent",
        "ticker": state["ticker"],
        "period": state["period"],
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "status": status,
        "completed_agents": completed_agents,
        "failed_agents": failed_agents,
        "fundamental_analysis": fundamental,
        "technical_analysis": technical,
        "news_analysis": news,
        "risk_analysis": risk,
        "key_observations": observations,
        "conflicts": conflicts,
        "errors": errors,
        "limitations": limitations
    }
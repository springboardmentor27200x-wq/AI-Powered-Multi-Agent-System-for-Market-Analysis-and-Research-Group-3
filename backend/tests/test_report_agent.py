from app.agents.report_agent import (
    detect_conflicts,
    generate_research_report
)


def make_technical(macd, signal, rsi):
    return {
        "indicators": {
            "macd": macd,
            "macd_signal": signal,
            "rsi_14": rsi
        },
        "observations": []
    }


def make_news(sentiments):
    return {
        "company_news": [
            {"sentiment": sentiment}
            for sentiment in sentiments
        ],
        "observations": []
    }


def make_risk(level):
    return {
        "risk_level": level,
        "observations": []
    }


def test_bearish_technical_positive_news_conflict():
    conflicts = detect_conflicts(
        None,
        make_technical(-5, -2, 45),
        make_news(["positive", "positive", "negative"]),
        None
    )

    assert len(conflicts) == 1
    assert conflicts[0]["agents"] == ["technical", "news"]


def test_bullish_technical_negative_news_conflict():
    conflicts = detect_conflicts(
        None,
        make_technical(5, 2, 55),
        make_news(["negative", "negative"]),
        None
    )

    assert len(conflicts) == 1


def test_oversold_high_risk_conflict():
    conflicts = detect_conflicts(
        None,
        make_technical(2, 1, 25),
        None,
        make_risk("High")
    )

    assert len(conflicts) == 1
    assert conflicts[0]["agents"] == ["technical", "risk"]


def test_no_conflict_when_signals_agree():
    conflicts = detect_conflicts(
        None,
        make_technical(5, 2, 55),
        make_news(["positive"]),
        make_risk("Low")
    )

    assert conflicts == []


def test_missing_agent_data():
    conflicts = detect_conflicts(
        None,
        None,
        make_news(["positive"]),
        None
    )

    assert conflicts == []


def test_report_includes_conflicts():
    state = {
        "ticker": "TCS.NS",
        "period": "1y",
        "fundamental_result": None,
        "technical_result": make_technical(-5, -2, 45),
        "news_result": make_news(["positive"]),
        "risk_result": make_risk("Moderate"),
        "errors": {}
    }

    report = generate_research_report(state)

    assert report["status"] == "partial"
    assert len(report["conflicts"]) == 1
    assert "fundamental" in report["failed_agents"]
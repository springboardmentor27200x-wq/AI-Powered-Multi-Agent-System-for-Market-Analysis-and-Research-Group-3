from unittest.mock import patch

from app.workflows.research_supervisor import run_research


def make_result(name, ticker="TCS.NS"):
    return {
        "agent_name": name,
        "ticker": ticker,
        "status": "completed",
        "observations": []
    }


def test_successful_research():
    with (
        patch(
            "app.workflows.research_supervisor.generate_fundamental_analysis",
            return_value=make_result("Fundamental")
        ),
        patch(
            "app.workflows.research_supervisor.generate_technical_analysis",
            return_value=make_result("Technical")
        ),
        patch(
            "app.workflows.research_supervisor.analyze_news",
            return_value=make_result("News")
        ),
        patch(
            "app.workflows.research_supervisor.generate_risk_analysis",
            return_value=make_result("Risk")
        )
    ):
        report = run_research("TCS.NS")

    assert report["status"] == "completed"
    assert len(report["completed_agents"]) == 4
    assert report["failed_agents"] == []


def test_failed_agent_is_retried():
    with (
        patch(
            "app.workflows.research_supervisor.generate_fundamental_analysis",
            return_value=make_result("Fundamental")
        ),
        patch(
            "app.workflows.research_supervisor.generate_technical_analysis",
            side_effect=[
                ValueError("Temporary failure"),
                make_result("Technical")
            ]
        ) as technical,
        patch(
            "app.workflows.research_supervisor.analyze_news",
            return_value=make_result("News")
        ),
        patch(
            "app.workflows.research_supervisor.generate_risk_analysis",
            return_value=make_result("Risk")
        )
    ):
        report = run_research("TCS.NS")

    assert report["status"] == "completed"
    assert technical.call_count == 2
    assert report["errors"] == {}


def test_partial_report_after_two_failures():
    with (
        patch(
            "app.workflows.research_supervisor.generate_fundamental_analysis",
            return_value=make_result("Fundamental")
        ),
        patch(
            "app.workflows.research_supervisor.generate_technical_analysis",
            side_effect=ValueError("Technical unavailable")
        ) as technical,
        patch(
            "app.workflows.research_supervisor.analyze_news",
            return_value=make_result("News")
        ),
        patch(
            "app.workflows.research_supervisor.generate_risk_analysis",
            return_value=make_result("Risk")
        )
    ):
        report = run_research("TCS.NS")

    assert report["status"] == "partial"
    assert technical.call_count == 2
    assert report["failed_agents"] == ["technical"]
    assert "technical" in report["errors"]


def test_all_agents_fail():
    with (
        patch(
            "app.workflows.research_supervisor.generate_fundamental_analysis",
            side_effect=ValueError("Unavailable")
        ),
        patch(
            "app.workflows.research_supervisor.generate_technical_analysis",
            side_effect=ValueError("Unavailable")
        ),
        patch(
            "app.workflows.research_supervisor.analyze_news",
            side_effect=ValueError("Unavailable")
        ),
        patch(
            "app.workflows.research_supervisor.generate_risk_analysis",
            side_effect=ValueError("Unavailable")
        )
    ):
        report = run_research("TCS.NS")

    assert report["status"] == "failed"
    assert len(report["failed_agents"]) == 4
    assert len(report["errors"]) == 4
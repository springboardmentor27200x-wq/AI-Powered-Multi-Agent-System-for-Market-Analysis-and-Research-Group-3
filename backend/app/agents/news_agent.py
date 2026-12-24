
from datetime import date, timedelta
from app.agents.state import ResearchState
from app.services.news_analysis import get_news_analysis


def news_agent(state: ResearchState) -> dict:
    """
    News and Sentiment Agent:
    Retrieves date-filtered company news and provides
    explicit information about news coverage limitations.
    """

    symbol = state.get("symbol", "").strip().upper()

    start = state.get("start")
    end = state.get("end")

    if not symbol:
        return {
            "failed_agents": ["news"],
            "errors": ["News Agent: Stock symbol is missing."],
            "status": "news_failed",
        }

    try:
        result = get_news_analysis(
            symbol=symbol,
            limit=10,
            start=start,
            end=(date.fromisoformat(end) - timedelta(days=1)).isoformat() if end else None,
        )

        # Determine whether sentiment evidence is available.
        sentiment_available = (
            bool(result.get("articles"))
            and result.get("classification_status") == "completed"
            and result.get("sentiment_analysis_status")
            in {"completed", "fallback"}
        )

        # Add explicit news coverage metadata.
        result.update({
            "news_scope": (
                "date_filtered"
                if start or end
                else "latest_available"
            ),
            "requested_start": start,
            "requested_end": end,
            "historical_coverage_guaranteed": False,
            "sentiment_available": sentiment_available,
            "coverage_note": "Simulation contains no news articles." if symbol == "DEMO" else (
                "Yahoo Finance provides limited available news "
                "and does not guarantee complete historical "
                "news coverage for the selected research period."
            ),
        })

        # Prevent unavailable sentiment from being
        # interpreted as a neutral numerical score.
        if not sentiment_available:
            result["overall_score"] = None

            result["sentiment_limitation"] = (
                "Insufficient classified news evidence to "
                "determine overall sentiment. This must not "
                "be interpreted as neutral sentiment."
            )

        else:
            result["sentiment_limitation"] = (
                "Sentiment reflects only the available analyzed "
                "articles and may not represent the entire "
                "research period or overall market sentiment."
            )

        return {
            "news_result": result,
            "completed_agents": ["news"],
            "status": "news_completed",
        }

    except Exception as exc:
        return {
            "failed_agents": ["news"],
            "errors": [
                f"News Agent failed for {symbol}: {exc}"
            ],
            "status": "news_failed",
        }

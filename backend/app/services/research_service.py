import hashlib
import json

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.models import (
    ResearchTask,
    AgentResult,
    ResearchReport,
    SourceDocument
)

from app.workflows.research_supervisor import run_research


AGENT_SECTIONS = {
    "fundamental": "fundamental_analysis",
    "technical": "technical_analysis",
    "news": "news_analysis",
    "risk": "risk_analysis"
}


def save_news_sources(
    db: Session,
    task_id: int,
    news_analysis: dict
) -> None:
    """
    Save unique news article sources for a research task.
    """

    articles = (
        news_analysis.get("company_news", [])
        + news_analysis.get("market_news", [])
    )

    seen_urls = set()

    for article in articles:

        url = article.get("url")

        # Skip articles without a usable source URL.
        if not url or url in seen_urls:
            continue

        seen_urls.add(url)

        published_at = None
        published_date = article.get("published_at")

        if published_date:
            try:
                published_at = datetime.fromisoformat(
                    published_date.replace("Z", "+00:00")
                )

                if published_at.tzinfo is not None:
                    published_at = published_at.astimezone(
                        timezone.utc
                    ).replace(tzinfo=None)

            except (TypeError, ValueError):
                published_at = None

        # Create a reproducible SHA-256 content fingerprint.
        content = json.dumps(
            {
                "headline": article.get("headline"),
                "summary": article.get("summary"),
                "url": url
            },
            sort_keys=True,
            ensure_ascii=False
        )

        content_hash = hashlib.sha256(
            content.encode("utf-8")
        ).hexdigest()

        source = SourceDocument(
            task_id=task_id,
            source_type="news_article",
            title=article.get("headline"),
            source_url=url,
            published_at=published_at,
            retrieved_at=datetime.now(
                timezone.utc
            ).replace(tzinfo=None),
            content_hash=content_hash
        )

        db.add(source)


def create_research(
    db: Session,
    ticker: str,
    period: str = "1y",
    user_id: int | None = None
) -> dict:
    """
    Execute a research workflow and persist its results.
    """

    ticker = ticker.strip().upper()

    # Associate the research task with the logged-in user.
    task = ResearchTask(
        user_id=user_id,
        ticker=ticker,
        market="NSE",
        requested_period=period,
        status="running"
    )

    db.add(task)
    db.commit()
    db.refresh(task)

    try:
        report = run_research(ticker, period)

        for agent_name, section_name in AGENT_SECTIONS.items():

            result = report.get(section_name)
            error = report.get("errors", {}).get(agent_name)

            agent_result = AgentResult(
                task_id=task.task_id,
                agent_name=agent_name,
                status=(
                    "completed" if result is not None
                    else "failed"
                ),
                output_json=result,
                error_message=error
            )

            db.add(agent_result)

        # Save news article sources.
        news_analysis = report.get("news_analysis")

        if news_analysis is not None:
            save_news_sources(
                db,
                task.task_id,
                news_analysis
            )

        research_report = ResearchReport(
            task_id=task.task_id,
            report_content=json.dumps(
                report,
                default=str
            ),
            summary="\n".join(
                report.get("key_observations", [])
            ),
            limitations="\n".join(
                report.get("limitations", [])
            )
        )

        db.add(research_report)

        task.status = report["status"]
        task.completed_at = datetime.now(
            timezone.utc
        ).replace(tzinfo=None)

        db.commit()

        return {
            "task_id": task.task_id,
            "status": task.status,
            "report": report
        }

    except Exception:
        db.rollback()

        task = db.get(
            ResearchTask,
            task.task_id
        )

        if task is not None:
            task.status = "failed"
            task.completed_at = datetime.now(
                timezone.utc
            ).replace(tzinfo=None)
            db.commit()

        raise
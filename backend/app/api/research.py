import json
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.models import ResearchTask, ResearchReport, User
from app.services.research_service import create_research
from app.security import get_current_user


router = APIRouter(
    prefix="/api/research",
    tags=["Research"]
)


class ResearchRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=20)
    period: Literal[
        "1mo", "3mo", "6mo", "1y", "2y", "5y"
    ] = "1y"


def format_heading(key):
    heading = str(key).replace("_", " ").title()

    replacements = {
        "Sma": "SMA",
        "Ema": "EMA",
        "Rsi": "RSI",
        "Macd": "MACD",
        "Pe": "P/E",
        "Pb": "P/B",
        "Roe": "ROE",
        "Url": "URL",
        "Api": "API",
        "Id": "ID",
    }

    return " ".join(
        replacements.get(word, word)
        for word in heading.split()
    )


def format_scalar(value):
    if value is None or value == "":
        return "Not available"

    if isinstance(value, bool):
        return "Yes" if value else "No"

    if isinstance(value, (int, float)):
        if abs(value) >= 1000:
            return f"{value:,}"
        return str(value)

    return str(value)


def format_news_article(article, level):
    lines = []
    headline = article.get("headline") or "Untitled article"
    url = article.get("url")

    headline = str(headline).replace("[", "\\[").replace("]", "\\]")

    if isinstance(url, str) and url.startswith(("https://", "http://")):
        lines.append(f"- [{headline}]({url})")
    else:
        lines.append(f"- **{headline}**")

    indent = "  "

    for key in ("source", "published_at", "sentiment", "summary"):
        value = article.get(key)

        if value:
            lines.append(
                f"{indent}- **{format_heading(key)}:** "
                f"{format_scalar(value)}"
            )

    return "\n".join(lines)


def format_markdown_value(value, level=2):
    if isinstance(value, dict):
        if not value:
            return "None"

        lines = []

        for key, item in value.items():
            heading = format_heading(key)

            if isinstance(item, (dict, list)):
                lines.append(
                    f"{'#' * min(level, 6)} {heading}\n\n"
                    f"{format_markdown_value(item, level + 1)}"
                )
            else:
                lines.append(
                    f"- **{heading}:** {format_scalar(item)}"
                )

        return "\n\n".join(lines)

    if isinstance(value, list):
        if not value:
            return "None"

        if all(
            isinstance(item, dict) and "headline" in item
            for item in value
        ):
            return "\n\n".join(
                format_news_article(item, level)
                for item in value
            )

        if all(
            not isinstance(item, (dict, list))
            for item in value
        ):
            return "\n".join(
                f"- {format_scalar(item)}"
                for item in value
            )

        return "\n\n".join(
            format_markdown_value(item, level)
            for item in value
        )

    return format_scalar(value)


@router.post("")
def generate_report(
    request: ResearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    ticker = request.ticker.strip().upper()

    if not ticker:
        raise HTTPException(
            status_code=422,
            detail="Ticker cannot be empty."
        )

    return create_research(
        db=db,
        ticker=ticker,
        period=request.period,
        user_id=current_user.user_id
    )


@router.get("")
def get_research_history(
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if limit < 1 or limit > 100:
        raise HTTPException(
            status_code=422,
            detail="Limit must be between 1 and 100."
        )

    tasks = (
        db.query(ResearchTask)
        .filter(ResearchTask.user_id == current_user.user_id)
        .order_by(ResearchTask.task_id.desc())
        .limit(limit)
        .all()
    )

    return [
        {
            "task_id": task.task_id,
            "ticker": task.ticker,
            "period": task.requested_period,
            "status": task.status,
            "created_at": task.created_at,
            "completed_at": task.completed_at
        }
        for task in tasks
    ]


@router.get("/{task_id}/export")
def export_report_markdown(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    task = (
        db.query(ResearchTask)
        .filter(
            ResearchTask.task_id == task_id,
            ResearchTask.user_id == current_user.user_id
        )
        .first()
    )

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Research task not found."
        )

    report = (
        db.query(ResearchReport)
        .filter_by(task_id=task_id)
        .first()
    )

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not available for this task."
        )

    try:
        report_data = json.loads(report.report_content)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=500,
            detail="Stored report could not be read."
        )

    markdown = (
        f"# Stock Research Report: {task.ticker}\n\n"
        f"**Task ID:** {task.task_id}\n\n"
        f"**Analysis Period:** {task.requested_period}\n\n"
        f"**Status:** {task.status}\n\n"
        "---\n\n"
        f"{format_markdown_value(report_data)}\n"
    )

    safe_ticker = "".join(
        char for char in task.ticker
        if char.isascii() and (
            char.isalnum() or char in ".-_"
        )
    ) or "stock"

    return Response(
        content=markdown,
        media_type="text/markdown",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{safe_ticker}_{task_id}_report.md"'
            )
        }
    )


@router.get("/{task_id}")
def get_saved_report(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    task = (
        db.query(ResearchTask)
        .filter(
            ResearchTask.task_id == task_id,
            ResearchTask.user_id == current_user.user_id
        )
        .first()
    )

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Research task not found."
        )

    report = (
        db.query(ResearchReport)
        .filter_by(task_id=task_id)
        .first()
    )

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not available for this task."
        )

    return {
        "task_id": task.task_id,
        "status": task.status,
        "report": json.loads(report.report_content)
    }
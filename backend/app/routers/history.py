"""API router for persisted research history and Markdown report export."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import PlainTextResponse

from app.db.persistence import get_user_task_detail, list_user_history
from app.routers.auth import verify_jwt

router = APIRouter(prefix="/api/history", tags=["history"])


@router.get("")
def list_history(
    limit: int = Query(20, ge=1, le=50),
    user: dict = Depends(verify_jwt),
):
    """Returns the authenticated user's past StockSage research tasks."""
    user_id = user.get("sub")
    raw_token = user.get("_raw_token")
    items = list_user_history(user_id=user_id, raw_token=raw_token, limit=limit)
    return {"items": items}


@router.get("/{task_id}")
def get_history_detail(
    task_id: str,
    user: dict = Depends(verify_jwt),
):
    """Returns full task details, consolidated report, agent results, and source citations."""
    user_id = user.get("sub")
    raw_token = user.get("_raw_token")
    detail = get_user_task_detail(task_id=task_id, user_id=user_id, raw_token=raw_token)
    if not detail:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found for this user.",
        )
    return detail


@router.get("/{task_id}/export")
def export_history_markdown(
    task_id: str,
    user: dict = Depends(verify_jwt),
):
    """Exports the consolidated Markdown report for a persisted research task."""
    user_id = user.get("sub")
    raw_token = user.get("_raw_token")
    detail = get_user_task_detail(task_id=task_id, user_id=user_id, raw_token=raw_token)
    if not detail or not detail.get("report"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research report not found for this user.",
        )

    task = detail["task"]
    report = detail["report"]
    sources = detail.get("source_documents") or []
    ticker = task.get("ticker_symbol", "STOCK")

    lines = [
        f"# StockSage Research Report — {ticker} ({task.get('requested_period', '3mo')})",
        f"_Generated: {report.get('created_at', task.get('created_at', ''))} | Stance: {report.get('recommendation', 'NEUTRAL')} | Confidence: {round(float(report.get('confidence_score') or 0.5) * 100)}%_",
        "",
        report.get("report_content") or "",
    ]
    if sources:
        lines.extend(["", "### Grounding Sources"])
        for s in sources:
            title = s.get("title") or s.get("source_type") or "Source"
            url = s.get("source_url") or ""
            pub = s.get("published_at") or s.get("retrieved_at") or ""
            if url:
                lines.append(f"- [{title}]({url}) ({pub})")
            else:
                lines.append(f"- {title} ({pub})")

    return PlainTextResponse(
        content="\n".join(lines),
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="StockSage_{ticker}_Report.md"'},
    )

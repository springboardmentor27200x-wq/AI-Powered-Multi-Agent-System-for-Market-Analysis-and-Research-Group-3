
from datetime import date
from typing import Optional, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.agents.supervisor import build_research_graph


router = APIRouter(
    prefix="/api/research",
    tags=["Multi-Agent Research"]
)


class ResearchRequest(BaseModel):
    symbol: str = Field(
        ...,
        min_length=1,
        max_length=20,
        description="Stock ticker symbol, for example AAPL"
    )

    start: Optional[date] = Field(
        default=None,
        description="Research start date (YYYY-MM-DD)"
    )

    end: Optional[date] = Field(
        default=None,
        description="Research end date (YYYY-MM-DD)"
    )

    interval: Literal["1d", "5d", "1wk", "1mo", "3mo"] = Field(
        default="1d",
        description="Historical data interval"
    )


@router.post("/analyze")
def analyze_stock(request: ResearchRequest):
    """
    Run the complete multi-agent stock research workflow.
    """

    symbol = request.symbol.strip().upper()

    if not symbol:
        raise HTTPException(
            status_code=400,
            detail="Stock symbol cannot be empty."
        )

    start = (
        request.start.isoformat()
        if request.start
        else None
    )

    end = (
        request.end.isoformat()
        if request.end
        else None
    )

    if start and end:
        if request.start >= request.end:
            raise HTTPException(
                status_code=400,
                detail="Start date must be earlier than end date."
            )

    try:
        # Build the LangGraph workflow
        graph = build_research_graph()

        # Prepare initial research state
        initial_state = {
            "symbol": symbol,
            "start": start,
            "end": end,
            "interval": request.interval,
            "completed_agents": [],
            "failed_agents": [],
            "errors": []
        }

        # Execute all research agents
        result = graph.invoke(initial_state)

        if result.get("status") == "validation_failed":
            raise HTTPException(status_code=400, detail="Invalid research period.")

        # Extract the final report
        final_report = result.get("final_report", {})

        if not final_report:
            raise HTTPException(
                status_code=500,
                detail={
                    "message": "Research workflow did not generate a report.",
                    "errors": result.get("errors", [])
                }
            )

        return {
            "success": True,
            "symbol": symbol,
            "status": result.get("status"),
            "completed_agents": result.get("completed_agents", []),
            "failed_agents": result.get("failed_agents", []),
            "errors": result.get("errors", []),
            "report": final_report
        }

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Stock research failed: {str(exc)}"
        )

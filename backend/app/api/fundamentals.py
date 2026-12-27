from fastapi import APIRouter, HTTPException

from app.agents.fundamental_agent import (
    generate_fundamental_analysis
)

router = APIRouter(
    prefix="/api/fundamentals",
    tags=["Fundamental Analysis"]
)


@router.get("/{ticker}")
def fundamental_analysis(ticker: str):

    try:
        return generate_fundamental_analysis(ticker.upper())

    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"Fundamental analysis failed: {str(error)}"
        )

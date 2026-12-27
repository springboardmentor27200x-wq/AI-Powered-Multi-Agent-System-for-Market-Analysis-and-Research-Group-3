
from fastapi import APIRouter, HTTPException

from app.agents.risk_agent import generate_risk_analysis

router = APIRouter(
    prefix="/api/risk",
    tags=["Risk Analysis"]
)


@router.get("/{ticker}")
def risk_analysis(ticker: str, period: str = "1y"):

    try:
        return generate_risk_analysis(
            ticker.upper(),
            period
        )

    except ValueError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"Risk analysis failed: {str(error)}"
        )

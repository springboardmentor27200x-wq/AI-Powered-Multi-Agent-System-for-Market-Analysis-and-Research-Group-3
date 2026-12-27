from fastapi import APIRouter, HTTPException

from app.agents.technical_agent import generate_technical_analysis

router = APIRouter(
    prefix="/api/technical",
    tags=["Technical Analysis"]
)


@router.get("/{ticker}")
def technical_analysis(ticker: str, period: str = "1y"):
    try:
        return generate_technical_analysis(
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
            detail=f"Technical analysis failed: {str(error)}"
        )

from fastapi import APIRouter, HTTPException

from app.agents.news_agent import analyze_news

router = APIRouter(
    prefix="/api/news",
    tags=["News and Sentiment"]
)


@router.get("/{ticker}")
def news_analysis(ticker: str):
    try:
        return analyze_news(ticker.upper())

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"News analysis failed: {str(error)}"
        )

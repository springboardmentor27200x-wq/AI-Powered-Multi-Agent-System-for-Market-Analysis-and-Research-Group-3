from datetime import date, timedelta
from app.services.risk_analysis import calculate_risk_metrics
from fastapi import APIRouter, HTTPException, Query
from app.services.news_analysis import get_news_analysis

from app.schemas.analysis import TechnicalAnalysisResponse
from app.services.market_data import get_historical_data
from app.services.technical_analysis import (
    calculate_technical_indicators,
)
from app.services.fundamental_analysis import (
    get_fundamental_analysis,
)

router = APIRouter(
    prefix="/api/analysis",
    tags=["AI Stock Analysis"],
)


@router.get(
    "/technical",
    response_model=TechnicalAnalysisResponse,
)
def technical_analysis(
    symbol: str = Query(..., min_length=1),
    start: date = Query(
        default_factory=lambda: date.today() - timedelta(days=365)
    ),
    end: date = Query(default_factory=date.today),
    interval: str = Query(default="1d"),
):
    try:
        prices = get_historical_data(
            symbol=symbol,
            start=start,
            end=end,
            interval=interval,
        )

        result = calculate_technical_indicators(prices)

        return {
            "symbol": symbol.upper(),
            **result,
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Technical analysis failed: {exc}",
        ) from exc
@router.get("/fundamental")
def fundamental_analysis(
    symbol: str = Query(..., min_length=1),
):
    try:
        result = get_fundamental_analysis(symbol)
        return result

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Fundamental analysis failed: {exc}",
        ) from exc

@router.get("/news")
def news_analysis(
    symbol: str = Query(..., min_length=1),
    limit: int = Query(default=10, ge=1, le=50),
):
    try:
        return get_news_analysis(
            symbol=symbol,
            limit=limit,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"News analysis failed: {exc}",
        ) from exc


@router.get("/risk")
def risk_analysis(
    symbol: str = Query(..., min_length=1),
    start: date = Query(
        default_factory=lambda: date.today() - timedelta(days=365)
    ),
    end: date = Query(default_factory=date.today),
    interval: str = Query(default="1d", pattern="^1d$"),
):
    try:
        prices = get_historical_data(
            symbol=symbol,
            start=start.isoformat(),
            end=end.isoformat(),
            interval=interval,
        )

        result = calculate_risk_metrics(prices)

        return {
            "symbol": symbol.upper(),
            **result,
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Risk analysis failed: {exc}",
        ) from exc

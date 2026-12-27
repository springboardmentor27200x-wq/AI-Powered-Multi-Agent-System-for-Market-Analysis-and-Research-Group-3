from fastapi import APIRouter, HTTPException, Query
import pandas as pd

from app.services.stock_service import (
    get_stock_history,
    search_stocks
)
from app.analysis.technical_indicators import calculate_technical_indicators


router = APIRouter(
    prefix="/api/stocks",
    tags=["Stocks"]
)


# Search stocks by company name or ticker
@router.get("/search")
def stock_search(
    query: str = Query(default="")
):
    return {
        "query": query,
        "results": search_stocks(query)
    }


# Retrieve historical stock prices
@router.get("/{ticker}/history")
def stock_history(
    ticker: str,
    period: str = Query(default="1y")
):
    allowed_periods = [
        "1mo",
        "3mo",
        "6mo",
        "1y",
        "2y",
        "5y"
    ]

    if period not in allowed_periods:
        raise HTTPException(
            status_code=400,
            detail="Invalid analysis period"
        )

    try:
        data = get_stock_history(
            ticker.upper(),
            period
        )

        # Calculate technical indicators
        data = calculate_technical_indicators(data)

        # Get the latest indicator values
        indicator_columns = [
            "sma_20",
            "sma_50",
            "ema_12",
            "ema_26",
            "rsi_14",
            "macd",
            "macd_signal",
            "macd_histogram"
        ]

        latest = data.iloc[-1]

        indicators = {
            column: (
                None
                if pd.isna(latest[column])
                else round(float(latest[column]), 4)
            )
            for column in indicator_columns
        }

        # Convert missing indicator values to JSON null
        records = (
            data.astype(object)
            .where(pd.notna(data), None)
            .to_dict(orient="records")
        )

        return {
            "ticker": ticker.upper(),
            "period": period,
            "records": len(data),
            "indicators": indicators,
            "data": records
        }

    except ValueError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve stock data"
        )
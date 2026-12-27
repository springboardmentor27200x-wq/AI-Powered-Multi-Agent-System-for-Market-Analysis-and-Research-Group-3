from app.core.stock_universe import INITIAL_STOCKS
import yfinance as yf
import pandas as pd


def get_stock_history(ticker: str, period: str = "1y"):
    stock = yf.Ticker(ticker)
    data = stock.history(period=period)

    if data.empty:
        raise ValueError(
            "No stock data available for this ticker"
        )

    data = data.reset_index()

    data.columns = [
        str(column).lower().replace(" ", "_")
        for column in data.columns
    ]

    # Convert dates into a consistent format
    if "date" in data.columns:
        data["date"] = pd.to_datetime(
            data["date"]
        ).dt.strftime("%Y-%m-%d")

    # Remove identical duplicate records
    data = data.drop_duplicates()

    # Detect conflicting records for the same trading date
    if "date" in data.columns:
        if data["date"].duplicated().any():
            raise ValueError(
                "Conflicting records found for the same trading date"
            )

    # Validate required columns
    required_columns = [
        "open",
        "high",
        "low",
        "close",
        "volume"
    ]

    for column in required_columns:
        if column not in data.columns:
            raise ValueError(
                f"Missing required column: {column}"
            )

    # Remove records with missing values
    data = data.dropna(subset=required_columns)

    if data.empty:
        raise ValueError(
            "No valid stock records available"
        )

    # Validate stock prices
    price_columns = [
        "open",
        "high",
        "low",
        "close"
    ]

    for column in price_columns:
        if (data[column] <= 0).any():
            raise ValueError(
                f"Invalid stock prices in {column}"
            )

    # Validate trading volume
    if (data["volume"] < 0).any():
        raise ValueError(
            "Trading volume cannot be negative"
        )

    # Validate High-Low price range
    if (data["high"] < data["low"]).any():
        raise ValueError(
            "High price cannot be lower than Low price"
        )

    # Validate Open price
    if (
        (data["open"] > data["high"]) |
        (data["open"] < data["low"])
    ).any():
        raise ValueError(
            "Open price is outside the High-Low range"
        )

    # Validate Close price
    if (
        (data["close"] > data["high"]) |
        (data["close"] < data["low"])
    ).any():
        raise ValueError(
            "Close price is outside the High-Low range"
        )

    return data


def search_stocks(query: str):
    query = query.strip().lower()

    if not query:
        return INITIAL_STOCKS

    return [
        stock
        for stock in INITIAL_STOCKS
        if query in stock["ticker"].lower()
        or query in stock["company"].lower()
    ]
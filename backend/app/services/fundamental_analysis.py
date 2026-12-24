
import math
import yfinance as yf


def clean_number(value):
    """Convert financial values into JSON-safe numbers."""
    if value is None:
        return None

    try:
        number = float(value)

        if not math.isfinite(number):
            return None

        return round(number, 4)

    except (TypeError, ValueError):
        return None


def get_fundamental_analysis(symbol: str) -> dict:
    """
    Retrieve important company financial information
    using Yahoo Finance.
    """

    symbol = symbol.strip().upper()

    if not symbol:
        raise ValueError("Stock symbol cannot be empty.")

    try:
        if symbol == "DEMO":
            info = dict(longName="Demo Labs (synthetic)", sector="Technology",
                        currency="USD", marketCap=500000000, trailingPE=18,
                        profitMargins=0.12, revenueGrowth=0.08)
        else:
            info = yf.Ticker(symbol).info

        if not info:
            raise ValueError(
                f"No fundamental information found for {symbol}."
            )

        return {
            "symbol": symbol,
            "company_name": info.get("longName"),
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "currency": info.get("currency"),

            # Company valuation
            "market_cap": clean_number(info.get("marketCap")),
            "pe_ratio": clean_number(info.get("trailingPE")),
            "forward_pe": clean_number(info.get("forwardPE")),
            "peg_ratio": clean_number(info.get("pegRatio")),
            "price_to_book": clean_number(info.get("priceToBook")),

            # Profitability
            "profit_margin": clean_number(info.get("profitMargins")),
            "operating_margin": clean_number(
                info.get("operatingMargins")
            ),
            "return_on_equity": clean_number(
                info.get("returnOnEquity")
            ),

            # Financial health
            "debt_to_equity": clean_number(
                info.get("debtToEquity")
            ),
            "current_ratio": clean_number(
                info.get("currentRatio")
            ),

            # Business growth
            "revenue_growth": clean_number(
                info.get("revenueGrowth")
            ),
            "earnings_growth": clean_number(
                info.get("earningsGrowth")
            ),

            # Dividend and analyst information
            "dividend_yield": clean_number(
                info.get("dividendYield")
            ),
            "analyst_recommendation": info.get(
                "recommendationKey"
            ),
            "analyst_target_price": clean_number(
                info.get("targetMeanPrice")
            ),

            "business_summary": info.get(
                "longBusinessSummary"
            ),
        }

    except ValueError:
        raise

    except Exception as exc:
        raise RuntimeError(
            f"Fundamental analysis failed for {symbol}: {exc}"
        ) from exc

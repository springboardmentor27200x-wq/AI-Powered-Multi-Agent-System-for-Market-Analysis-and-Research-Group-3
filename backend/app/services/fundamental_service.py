import yfinance as yf

from app.analysis.financial_ratios import calculate_financial_ratios


def get_statement_value(statement, possible_names):
    """Find a financial value using alternative statement row names."""

    if statement is None or statement.empty:
        return None

    for name in possible_names:
        if name in statement.index:
            values = statement.loc[name].dropna()

            if not values.empty:
                return float(values.iloc[0])

    return None


def get_fundamental_data(ticker: str) -> dict:
    """Retrieve company financial information from Yahoo Finance."""

    stock = yf.Ticker(ticker)

    try:
        info = stock.info or {}
    except Exception:
        info = {}

    try:
        income_statement = stock.financials
    except Exception:
        income_statement = None

    try:
        balance_sheet = stock.balance_sheet
    except Exception:
        balance_sheet = None

    financial_data = {
        "market_cap": info.get("marketCap"),

        "revenue": get_statement_value(
            income_statement,
            ["Total Revenue", "Operating Revenue"]
        ),

        "net_income": get_statement_value(
            income_statement,
            ["Net Income", "Net Income Common Stockholders"]
        ),

        "gross_profit": get_statement_value(
            income_statement,
            ["Gross Profit"]
        ),

        "operating_income": get_statement_value(
            income_statement,
            ["Operating Income", "Operating Income Loss"]
        ),

        "total_equity": get_statement_value(
            balance_sheet,
            [
                "Stockholders Equity",
                "Total Stockholder Equity",
                "Total Equity Gross Minority Interest"
            ]
        ),

        "total_debt": get_statement_value(
            balance_sheet,
            ["Total Debt"]
        )
    }

    ratios = calculate_financial_ratios(financial_data)

    available_fields = [
        key for key, value in financial_data.items()
        if value is not None
    ]

    missing_fields = [
        key for key, value in financial_data.items()
        if value is None
    ]

    return {
        "ticker": ticker.upper(),
        "company_name": info.get("longName", ticker.upper()),
        "currency": info.get("currency"),
        "financial_data": financial_data,
        "ratios": ratios,
        "data_quality": {
            "available_fields": available_fields,
            "missing_fields": missing_fields,
            "complete": len(missing_fields) == 0
        },
        "source": "Yahoo Finance",
        "limitations": [
            "Financial information depends on Yahoo Finance availability.",
            "Missing financial values are not estimated.",
            "Ratios may be unavailable when required inputs are missing.",
            "The latest available annual financial statement is used."
        ]
    }

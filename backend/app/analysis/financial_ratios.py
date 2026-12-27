from typing import Optional


def safe_divide(numerator, denominator) -> Optional[float]:
    """Safely divide two financial values."""

    if numerator is None or denominator is None:
        return None

    try:
        numerator = float(numerator)
        denominator = float(denominator)

        if denominator == 0:
            return None

        return numerator / denominator

    except (ValueError, TypeError):
        return None


def calculate_financial_ratios(data: dict) -> dict:
    """
    Calculate fundamental financial ratios from company data.
    All monetary inputs must use the same currency and scale.
    """

    market_cap = data.get("market_cap")
    net_income = data.get("net_income")
    total_equity = data.get("total_equity")
    total_debt = data.get("total_debt")
    revenue = data.get("revenue")
    gross_profit = data.get("gross_profit")
    operating_income = data.get("operating_income")

    # P/E ratio
    pe_ratio = safe_divide(market_cap, net_income)

    # P/B ratio
    pb_ratio = safe_divide(market_cap, total_equity)

    # Return on Equity
    roe = safe_divide(net_income, total_equity)

    # Debt-to-Equity ratio
    debt_to_equity = safe_divide(total_debt, total_equity)

    # Profit margins
    net_profit_margin = safe_divide(net_income, revenue)
    gross_profit_margin = safe_divide(gross_profit, revenue)
    operating_profit_margin = safe_divide(operating_income, revenue)

    def percentage(value):
        return round(value * 100, 2) if value is not None else None

    return {
        "pe_ratio": round(pe_ratio, 2) if pe_ratio is not None else None,
        "pb_ratio": round(pb_ratio, 2) if pb_ratio is not None else None,
        "roe_percent": percentage(roe),
        "debt_to_equity_percent": percentage(debt_to_equity),
        "net_profit_margin_percent": percentage(net_profit_margin),
        "gross_profit_margin_percent": percentage(gross_profit_margin),
        "operating_profit_margin_percent": percentage(operating_profit_margin)
    }

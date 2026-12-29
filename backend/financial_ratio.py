
def calculate_financial_ratios(
    current_assets,
    current_liabilities,
    total_debt,
    total_equity,
    net_income,
    revenue,
    shares_outstanding=None
):
    ratios = {}

    # 1. Current Ratio
    if current_liabilities:
        ratios["current_ratio"] = round(
            current_assets / current_liabilities, 2
        )
    else:
        ratios["current_ratio"] = None

    # 2. Debt to Equity Ratio
    if total_equity:
        ratios["debt_to_equity"] = round(
            total_debt / total_equity, 2
        )
    else:
        ratios["debt_to_equity"] = None

    # 3. Return on Equity
    if total_equity:
        ratios["roe"] = round(
            (net_income / total_equity) * 100, 2
        )
    else:
        ratios["roe"] = None

    # 4. Net Profit Margin
    if revenue:
        ratios["net_profit_margin"] = round(
            (net_income / revenue) * 100, 2
        )
    else:
        ratios["net_profit_margin"] = None

    # 5. Earnings Per Share
    if shares_outstanding:
        ratios["eps"] = round(
            net_income / shares_outstanding, 2
        )
    else:
        ratios["eps"] = None

    return ratios

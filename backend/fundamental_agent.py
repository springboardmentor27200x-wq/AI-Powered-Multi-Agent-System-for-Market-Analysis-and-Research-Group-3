
def analyze_fundamentals(ratios):

    analysis = {}

    # Current Ratio Analysis
    current_ratio = ratios.get("current_ratio")

    if current_ratio is not None:
        if current_ratio >= 2:
            analysis["current_ratio"] = "Strong liquidity"
        elif current_ratio >= 1:
            analysis["current_ratio"] = "Moderate liquidity"
        else:
            analysis["current_ratio"] = "Low liquidity"
    else:
        analysis["current_ratio"] = "Data unavailable"

    # Debt to Equity Analysis
    debt_equity = ratios.get("debt_to_equity")

    if debt_equity is not None:
        if debt_equity < 1:
            analysis["debt_to_equity"] = "Low debt level"
        elif debt_equity <= 2:
            analysis["debt_to_equity"] = "Moderate debt level"
        else:
            analysis["debt_to_equity"] = "High debt level"
    else:
        analysis["debt_to_equity"] = "Data unavailable"

    # Return on Equity Analysis
    roe = ratios.get("roe")

    if roe is not None:
        if roe >= 15:
            analysis["roe"] = "Good profitability"
        elif roe >= 8:
            analysis["roe"] = "Moderate profitability"
        else:
            analysis["roe"] = "Low profitability"
    else:
        analysis["roe"] = "Data unavailable"

    # Net Profit Margin Analysis
    margin = ratios.get("net_profit_margin")

    if margin is not None:
        if margin >= 15:
            analysis["net_profit_margin"] = "High profit margin"
        elif margin >= 5:
            analysis["net_profit_margin"] = "Moderate profit margin"
        else:
            analysis["net_profit_margin"] = "Low profit margin"
    else:
        analysis["net_profit_margin"] = "Data unavailable"

    # EPS
    analysis["eps"] = ratios.get("eps")

    return {
        "agent": "Fundamental Analysis Agent",
        "status": "success",
        "analysis": analysis
    }

from app.services.fundamental_service import get_fundamental_data


def generate_fundamental_analysis(ticker: str) -> dict:
    """
    Fundamental Analysis Agent.
    Retrieves company financial data and generates observations.
    """

    result = get_fundamental_data(ticker)

    ratios = result["ratios"]
    observations = []

    # Profitability analysis
    roe = ratios.get("roe_percent")

    if roe is not None:
        if roe >= 15:
            observations.append(
                "ROE is relatively high, indicating stronger returns on equity."
            )
        elif roe >= 8:
            observations.append(
                "ROE indicates moderate returns on equity."
            )
        else:
            observations.append(
                "ROE is relatively low and requires further examination."
            )
    else:
        observations.append("ROE cannot be calculated due to missing data.")

    # Debt analysis
    debt = ratios.get("debt_to_equity_percent")

    if debt is not None:
        if debt <= 50:
            observations.append(
                "Debt-to-equity is relatively low."
            )
        elif debt <= 100:
            observations.append(
                "Debt-to-equity indicates moderate leverage."
            )
        else:
            observations.append(
                "Debt-to-equity is high and financial leverage requires attention."
            )
    else:
        observations.append(
            "Debt-to-equity cannot be calculated due to missing data."
        )

    # Profit margin analysis
    margin = ratios.get("net_profit_margin_percent")

    if margin is not None:
        if margin >= 15:
            observations.append("Net profit margin is relatively strong.")
        elif margin >= 5:
            observations.append("Net profit margin is moderate.")
        else:
            observations.append("Net profit margin is relatively low.")
    else:
        observations.append(
            "Net profit margin is unavailable."
        )

    # Valuation observations
    pe = ratios.get("pe_ratio")

    if pe is not None:
        if pe > 0:
            observations.append(
                f"P/E ratio is {pe}. Compare it with industry peers for context."
            )
        else:
            observations.append(
                "P/E ratio is negative because reported net income is negative."
            )
    else:
        observations.append("P/E ratio is unavailable.")

    pb = ratios.get("pb_ratio")

    if pb is not None:
        observations.append(
            f"P/B ratio is {pb}. Compare it with companies in the same industry."
        )
    else:
        observations.append("P/B ratio is unavailable.")

    return {
        "agent_name": "Fundamental Analysis Agent",
        "ticker": result["ticker"],
        "company_name": result["company_name"],
        "currency": result["currency"],
        "financial_data": result["financial_data"],
        "ratios": ratios,
        "observations": observations,
        "data_quality": result["data_quality"],
        "source": result["source"],
        "limitations": result["limitations"],
        "status": "completed"
    }

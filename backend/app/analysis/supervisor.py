"""LangGraph workflow for validated, persisted stock research reports."""
from __future__ import annotations

from datetime import date, datetime, timezone
from time import perf_counter
from typing import Any, TypedDict
from urllib.parse import quote

from fastapi import HTTPException
from langgraph.graph import END, START, StateGraph

from app.analysis.schemas import StockAnalysis

MAX_STAGE_ATTEMPTS = 3


class ResearchState(TypedDict, total=False):
    db: Any
    user: Any
    request: Any
    task_ref: dict
    task_id: int
    workflow_started_at: float
    symbol: str
    year: int
    month: int
    start: date
    end: date
    range_label: str
    analysis_attempts: int
    price_attempts: int
    context: dict
    fundamental: dict
    technical: dict
    news: dict
    risk: dict
    analysis: dict
    price: dict
    report: dict
    task: Any
    error_message: str
    error_status: int


def find_conflicting_findings(analysis: dict) -> list[dict]:
    """Flag opposing technical readings for reviewer attention, without resolving them."""
    technical = analysis["technical"]["data"]["latest"]
    rsi = technical.get("rsi_14")
    macd = technical.get("macd")
    signal = technical.get("macd_signal")
    if rsi is None or macd is None or signal is None:
        return []
    histogram = macd - signal
    if rsi >= 70 and histogram < 0:
        return [{"category": "technical", "findings": ["RSI is overbought", "MACD is below its signal"],
                 "detail": "Momentum indicators point in different directions; review both with the underlying data."}]
    if rsi <= 30 and histogram > 0:
        return [{"category": "technical", "findings": ["RSI is oversold", "MACD is above its signal"],
                 "detail": "Momentum indicators point in different directions; review both with the underlying data."}]
    return []


def _bounded_score(value: float) -> int:
    return round(max(0.0, min(100.0, value)))


def _score_assessment(score: int | None, risk_agent: bool = False) -> tuple[str, str]:
    if score is None:
        return "Score unavailable", "unscored"
    if risk_agent:
        if score >= 80:
            return "Lower measured risk", "favorable"
        if score >= 60:
            return "Moderate measured risk", "positive"
        if score >= 40:
            return "Elevated measured risk", "caution"
        return "Higher measured risk", "negative"
    if score >= 80:
        return "Strong signal", "favorable"
    if score >= 60:
        return "Constructive signal", "positive"
    if score >= 40:
        return "Mixed / neutral", "caution"
    return "Weak / adverse signal", "negative"


def _fundamental_score(data: dict, status: str) -> tuple[int | None, str]:
    roe = data["ratios"].get("roe")
    if status in ("unavailable", "failed") or roe is None:
        return None, "Withheld because a usable reported ROE is required."
    return _bounded_score(50 + roe * 100), (
        "ROE-only screen: start at 50 and add 100 times reported ROE (as a decimal), "
        "bounded to 0–100. "
        "P/E and P/B are explained above but excluded without sector and peer benchmarks."
    )


def _technical_score(data: dict, price: float, status: str) -> tuple[int | None, str]:
    if status in ("unavailable", "failed"):
        return None, "Withheld because the technical agent did not complete."
    latest = data["latest"]
    score = 50
    has_evidence = False
    components = ["Starts at 50."]
    macd, signal = latest.get("macd"), latest.get("macd_signal")
    if macd is not None and signal is not None:
        score += 15 if macd > signal else -15 if macd < signal else 0
        has_evidence = True
        components.append("MACD above/below signal: +15/−15 (equal: 0).")
    for key, label in (("sma_20", "SMA 20"), ("ema_20", "EMA 20")):
        average = latest.get(key)
        if average is not None:
            score += 10 if price > average else -10 if price < average else 0
            has_evidence = True
            components.append(f"Close above/below {label}: +10/−10 (equal: 0).")
    rsi = latest.get("rsi_14")
    if rsi is not None:
        has_evidence = True
        if 55 <= rsi < 70:
            score += 8
        elif 30 <= rsi < 45:
            score -= 8
        elif rsi >= 70:
            score -= 10
        components.append(
            "RSI: add 8 from 55 to below 70, subtract 8 from 30 to below 45, "
            "subtract 10 at 70 or above, otherwise add 0; "
            "below 30 is not assumed bullish because oversold readings can persist."
        )
    if not has_evidence:
        return None, "Withheld because no scoreable RSI, MACD, or moving-average signal is available."
    components.append("Total is bounded to 0–100; this is a short-term indicator screen.")
    return _bounded_score(score), " ".join(components)


def _news_score(data: dict, status: str) -> tuple[int | None, str]:
    sentiment = data.get("mean_entity_sentiment")
    if status in ("unavailable", "failed") or sentiment is None or data.get("sentiment_observations", 0) < 1:
        return None, "Withheld because no usable provider sentiment observations are available."
    normalized = max(-1.0, min(1.0, sentiment))
    return _bounded_score((normalized + 1) * 50), (
        "Normalized provider sentiment from −1…+1 to 0…100; capped to that range. "
        "The score reflects headline tone, not source reliability or likely price movement."
    )


def _risk_score(data: dict, status: str) -> tuple[int | None, str]:
    if status in ("unavailable", "failed") or data.get("observations", 0) < 20:
        return None, "Withheld until at least 20 daily-return observations are available."
    components = []
    for key, weight, cap in (
        ("annualized_volatility", 0.4, 0.5),
        ("historical_var_95_daily", 0.3, 0.05),
        ("max_drawdown", 0.3, 0.5),
    ):
        value = data.get(key)
        if value is not None:
            components.append((weight, min(1.0, abs(value) / cap)))
    if not components:
        return None, "Withheld because no historical risk measures are available."
    total_weight = sum(weight for weight, _ in components)
    normalized_risk = sum(weight * scaled for weight, scaled in components) / total_weight
    return _bounded_score(100 * (1 - normalized_risk)), (
        "Historical risk screen: lower annualized volatility (cap 50%), daily 95% VaR (cap 5%), "
        "and absolute drawdown (cap 50%) raise the score; weights are 40/30/30 and rescaled "
        "when a measure is missing. These are comparison anchors, not safety guarantees."
    )


def _describe_fundamentals(ratios: dict) -> str:
    pe, pb, roe = ratios.get("pe"), ratios.get("pb"), ratios.get("roe")
    details = []
    if pe is None:
        details.append("Trailing P/E is unavailable")
    elif pe <= 0:
        details.append(f"Trailing P/E is {pe:.2f}, which is not conventionally interpretable with non-positive trailing earnings")
    else:
        details.append(f"Trailing P/E is {pe:.2f}, the price paid per unit of trailing earnings")
    if pb is None:
        details.append("Price-to-book is unavailable")
    else:
        details.append(f"Price-to-book is {pb:.2f}, comparing market price with reported book value")
    if roe is None:
        details.append("ROE is unavailable")
    else:
        details.append(f"Reported ROE is {roe:.1%}, measuring reported earnings relative to equity")
    return (
        ". ".join(details)
        + ". P/E and P/B need industry, peer, and growth context before they can support a valuation conclusion; "
        "ROE alone does not establish earnings quality or sustainability."
    )


def _describe_technical(data: dict, price: float) -> str:
    latest = data["latest"]
    details = []
    rsi = latest.get("rsi_14")
    if rsi is None:
        details.append("RSI (14) is unavailable")
    elif rsi >= 70:
        details.append(f"RSI (14) is {rsi:.2f}, in the commonly watched overbought zone")
    elif rsi <= 30:
        details.append(f"RSI (14) is {rsi:.2f}, in the commonly watched oversold zone")
    else:
        details.append(f"RSI (14) is {rsi:.2f}, between the commonly watched 30 and 70 levels")
    macd, signal = latest.get("macd"), latest.get("macd_signal")
    if macd is None or signal is None:
        details.append("MACD-versus-signal direction is unavailable")
    else:
        direction = "above" if macd > signal else "below" if macd < signal else "equal to"
        details.append(f"MACD ({macd:.2f}) is {direction} its signal ({signal:.2f})")
    for key, label in (("sma_20", "SMA 20"), ("ema_20", "EMA 20")):
        average = latest.get(key)
        if average is not None:
            relation = "above" if price > average else "below" if price < average else "at"
            details.append(f"The latest close is {relation} {label} ({average:.2f})")
    return (
        ". ".join(details)
        + ". These are lagging, short-horizon indicators; they can conflict and do not predict future returns."
    )


def _describe_news(data: dict) -> str:
    count = data.get("article_count", 0)
    window = data.get("window_days", 7)
    sentiment = data.get("mean_entity_sentiment")
    observations = data.get("sentiment_observations", 0)
    if sentiment is None:
        return (
            f"The news agent matched {count} article(s) in a {window}-day window, "
            "but has no provider sentiment observations to classify tone or score."
        )
    tone = (
        "strongly negative" if sentiment < -0.5 else "negative" if sentiment < -0.1
        else "near neutral" if sentiment <= 0.1 else "positive" if sentiment <= 0.5
        else "strongly positive"
    )
    return (
        f"The news agent matched {count} article(s) in a {window}-day window; "
        f"{observations} had provider sentiment scores. Mean sentiment is {sentiment:.2f} ({tone}). "
        "This describes the sampled headlines only and can miss context, source quality, or later developments."
    )


def _describe_risk(data: dict) -> str:
    details = []
    volatility = data.get("annualized_volatility")
    var = data.get("historical_var_95_daily")
    drawdown = data.get("max_drawdown")
    if volatility is not None:
        details.append(f"annualized historical volatility is {volatility:.2%}")
    if var is not None:
        details.append(f"historical 95% daily VaR is {var:.2%}")
    if drawdown is not None:
        details.append(f"peak-to-trough maximum drawdown is {drawdown:.2%}")
    if not details:
        return (
            f"The risk agent has {data.get('observations', 0):,} daily-return observations "
            "but no computable risk measures."
        )
    return (
        f"Risk measures use {data.get('observations', 0):,} daily-return observations: "
        + "; ".join(details)
        + ". VaR is a historical percentile estimate, not a maximum-loss bound; past risk can change."
    )


def build_research_report(analysis: dict, range_label: str, price: dict) -> dict:
    """Combine typed agent outputs into a concise, source-aware research report."""
    analysis = StockAnalysis.model_validate(analysis).model_dump(mode="json")
    fundamental = analysis["fundamental"]
    technical = analysis["technical"]
    news = analysis["news"]
    risk = analysis["risk"]
    ratios = fundamental["data"]["ratios"]
    latest = technical["data"]["latest"]
    risk_data = risk["data"]

    findings = []
    for label, value, format_string in (
        ("P/E", ratios.get("pe"), "{:.2f}"),
        ("Price to book", ratios.get("pb"), "{:.2f}"),
        ("ROE", ratios.get("roe"), "{:.1%}"),
    ):
        findings.append({"category": "fundamental", "metric": label,
                         "value": format_string.format(value) if value is not None else None,
                         "status": fundamental["status"]})
    for key, label in (("rsi_14", "RSI (14)"), ("macd", "MACD"),
                       ("macd_signal", "MACD signal"), ("sma_20", "SMA (20)"), ("ema_20", "EMA (20)")):
        findings.append({"category": "technical", "metric": label, "value": latest.get(key),
                         "status": technical["status"]})
    for key, label in (("annualized_volatility", "Annualized volatility"),
                       ("historical_var_95_daily", "Daily historical VaR (95%)"),
                       ("max_drawdown", "Maximum drawdown")):
        value = risk_data.get(key)
        findings.append({"category": "risk", "metric": label,
                         "value": f"{value:.2%}" if value is not None else None,
                         "status": risk["status"]})

    price_change = price.get("change_percent")
    overview = (f"{analysis['symbol']} closed at {price['price']:.2f} {price['currency']}"
                + (f" ({price_change})" if price_change else "")
                + f" over {range_label}.")
    statuses = [analysis[name]["status"] for name in ("fundamental", "technical", "news", "risk")]
    caveats = []
    for name in ("fundamental", "technical", "news", "risk"):
        for limitation in analysis[name].get("limitations", []):
            caveats.append({"agent": name, "detail": limitation})
    if any(status in ("partial", "unavailable", "failed") for status in statuses):
        quality = "partial"
    else:
        quality = "completed"
    articles = news["data"].get("articles", [])
    generated_at = datetime.now(timezone.utc).isoformat()
    market_source = {
        "id": "market_data",
        "provider": "Yahoo Finance via yfinance",
        "url": f"https://finance.yahoo.com/quote/{quote(analysis['data_symbol'], safe='.')}/",
        "retrieved_at": generated_at,
    }
    report_sources = [market_source]
    cited_articles = []
    for index, article in enumerate(articles, start=1):
        source_id = f"news_{index}"
        cited_article = {**article, "source_id": source_id, "retrieved_at": generated_at}
        cited_articles.append(cited_article)
        if article.get("url"):
            report_sources.append({
                "id": source_id,
                "provider": article.get("source") or "NewsData.io",
                "title": article.get("title") or "Untitled news article",
                "url": article["url"],
                "published_at": article.get("published_at"),
                "retrieved_at": generated_at,
            })
    conflicts = find_conflicting_findings(analysis)
    agent_names = {"fundamental": "Fundamental Agent", "technical": "Technical Agent",
                   "news": "News Sentiment Agent", "risk": "Risk & Conflict Agent"}
    agent_summaries = {}
    for name, output in ((key, analysis[key]) for key in agent_names):
        data = output["data"]
        if name == "fundamental":
            summary = _describe_fundamentals(data["ratios"])
            score, score_basis = _fundamental_score(data, output["status"])
        elif name == "technical":
            summary = _describe_technical(data, price["price"])
            score, score_basis = _technical_score(data, price["price"], output["status"])
        elif name == "news":
            summary = _describe_news(data)
            score, score_basis = _news_score(data, output["status"])
        else:
            summary = _describe_risk(data)
            score, score_basis = _risk_score(data, output["status"])
        score_label, score_tone = _score_assessment(score, risk_agent=name == "risk")
        agent_summaries[name] = {"name": agent_names[name], "execution_status": output["status"],
                                 "summary": summary, "score": score, "score_label": score_label,
                                 "score_tone": score_tone, "score_basis": score_basis,
                                 "limitations": output.get("limitations", []),
                                 "source_ids": ([article["source_id"] for article in cited_articles
                                                if article.get("url")]
                                               if name == "news" else ["market_data"])}

    positives, risks = [], []
    if latest.get("macd") is not None and latest.get("macd_signal") is not None:
        if latest["macd"] > latest["macd_signal"]:
            positives.append("MACD is above its signal line.")
        else:
            risks.append("MACD is below its signal line.")
    sentiment = news["data"].get("mean_entity_sentiment")
    if sentiment is not None:
        (positives if sentiment > 0 else risks if sentiment < 0 else []).append(
            f"Provider news sentiment is {sentiment:.2f}.")
    volatility = risk_data.get("annualized_volatility")
    if volatility is not None:
        risks.append(f"Observed annualized volatility is {volatility:.1%}; this describes historical price variation.")
    if conflicts:
        risks.extend(item["detail"] for item in conflicts)
    directional = "INSUFFICIENT DATA" if not positives and not risks else "MIXED" if positives and risks else "POSITIVE INDICATORS" if positives else "RISKS IDENTIFIED"
    completed_agents = sum(status == "completed" for status in statuses)
    return {
        "generated_at": generated_at,
        "symbol": analysis["symbol"], "data_symbol": analysis["data_symbol"],
        "range": range_label, "currency": price["currency"],
        "price_snapshot": {"price": price["price"], "change": price.get("change"),
                           "change_percent": price_change,
                           "as_of": price["points"][-1]["date"] if price.get("points") else None},
        "overall_status": quality,
        "executive_summary": overview,
        "executive_summary_source_ids": ["market_data"],
        "citation_claims": [
            {"claim": overview, "source_ids": ["market_data"]},
            *[{"claim": f"{item['metric']}: {item['value']}", "source_ids": ["market_data"]}
              for item in findings],
            *[{"claim": item["summary"], "source_ids": item["source_ids"]}
              for item in agent_summaries.values()],
            *[{"claim": item, "source_ids": ["market_data"]} for item in positives],
            *[{"claim": item, "source_ids": ["market_data"]} for item in risks],
            *[{"claim": item["detail"], "source_ids": ["market_data"]} for item in conflicts],
        ],
        "executive_report": {
            "directional_reading": directional,
            "evidence_coverage_percent": round(completed_agents / len(statuses) * 100),
            "agent_summaries": agent_summaries,
            "key_strengths": positives,
            "key_risks_and_conflicts": risks,
            "conclusion": (f"Available evidence for {analysis['symbol']} is summarized above. "
                           "This report describes observed indicators and data coverage; it is not a price forecast."),
        },
        "findings": [{**finding, "source_ids": ["market_data"]} for finding in findings],
        "conflicting_findings": conflicts,
        "agent_statuses": {name: analysis[name]["status"] for name in
                           ("fundamental", "technical", "news", "risk")},
        "news": {"article_count": len(articles), "articles": cited_articles},
        "sources": report_sources,
        "limitations": caveats,
        "methodology": {
            "fundamental": fundamental["data"].get("method"),
            "technical": technical["data"].get("method"),
            "risk": risk_data.get("method"),
            "sources": ["Yahoo Finance via yfinance", "NewsData.io"],
        },
        "disclaimer": "This report is informational research, not investment advice. Provider data may be delayed, incomplete, or unavailable.",
    }


def _message(exc: Exception) -> str:
    if isinstance(exc, HTTPException):
        return str(exc.detail)[:500]
    return "Research workflow stage failed after bounded retries."


def _status_code(exc: Exception) -> int:
    return exc.status_code if isinstance(exc, HTTPException) else 502


def _create_task(state: ResearchState) -> dict:
    from app.db.models import ResearchTask
    from app.routes.stock import resolve_date_range, validate_symbol

    request = state["request"]
    symbol = validate_symbol(request.symbol)
    today = date.today()
    year, month = request.year or today.year, request.month or today.month
    start, end, range_label = resolve_date_range(request.range_mode, request.start_year,
                                                 request.years, year, month)
    workflow_started_at = perf_counter()
    task = ResearchTask(user_id=state["user"].id, symbol=symbol, range_mode=request.range_mode,
                        start_date=start, end_date=end,
                        market="BSE" if symbol.endswith(".BO") else "NSE" if symbol.endswith(".NS") else None,
                        currency="INR" if symbol.endswith((".BO", ".NS")) else "USD", status="running")
    db = state["db"]
    db.add(task)
    db.commit()
    db.refresh(task)
    # Keep the id outside LangGraph's returned state as well, so an unexpected
    # exception from any later node can still be recorded against this task.
    state["task_ref"]["id"] = task.id
    return {"task_id": task.id, "workflow_started_at": workflow_started_at,
            "symbol": symbol, "year": year, "month": month,
            "start": start, "end": end, "range_label": range_label,
            "analysis_attempts": 0, "price_attempts": 0}


def _run_analysis(state: ResearchState) -> dict:
    from app.routes.analysis import prepare_stock_analysis_context
    request = state["request"]
    attempts = state.get("analysis_attempts", 0) + 1
    try:
        context = prepare_stock_analysis_context(
            symbol=state["symbol"], range_mode=request.range_mode, start_year=request.start_year,
            years=request.years, year=state["year"], month=state["month"],
            force_exchange=request.force_exchange, current_user=state["user"],
        )
        return {"context": context, "analysis_attempts": attempts, "error_message": "", "error_status": 0}
    except Exception as exc:
        return {"context": {}, "analysis_attempts": attempts,
                "error_message": _message(exc), "error_status": _status_code(exc)}


def _run_fundamental_agent(state: ResearchState) -> dict:
    from app.analysis.agents import fundamental_agent, fundamental_unavailable_agent
    from app.db.models import AgentSetting
    context = state["context"]
    setting = state["db"].query(AgentSetting).filter(AgentSetting.agent_name == "fundamental").first()
    if setting and not setting.enabled:
        return {"fundamental": fundamental_unavailable_agent(
            "Fundamental Agent is temporarily disabled by an administrator."
        )}
    result = (fundamental_unavailable_agent(context["fundamental_error"])
              if context["fundamental_error"] else fundamental_agent(context["info"]))
    return {"fundamental": result}


def _run_technical_agent(state: ResearchState) -> dict:
    from app.analysis.agents import technical_agent
    from app.db.models import AgentSetting
    context = state["context"]
    setting = state["db"].query(AgentSetting).filter(AgentSetting.agent_name == "technical").first()
    result = technical_agent(context["technical_closes"], visible_from=context["start"])
    if setting and not setting.enabled:
        result["status"] = "unavailable"
        result["limitations"].append("Technical Agent is temporarily disabled by an administrator.")
    return {"technical": result}


def _run_news_agent(state: ResearchState) -> dict:
    from app.analysis.agents import news_agent
    from app.db.models import AgentSetting
    context = state["context"]
    setting = state["db"].query(AgentSetting).filter(AgentSetting.agent_name == "news").first()
    if setting and not setting.enabled:
        return {"news": news_agent(
            context["data_symbol"],
            unavailable_reason="News Sentiment Agent is temporarily disabled by an administrator.",
        )}
    return {"news": news_agent(context["data_symbol"], context["news_result"],
                                unavailable_reason=context["news_error"])}


def _run_risk_agent(state: ResearchState) -> dict:
    from app.analysis.agents import risk_agent
    from app.db.models import AgentSetting
    setting = state["db"].query(AgentSetting).filter(AgentSetting.agent_name == "risk").first()
    result = risk_agent(state["context"]["closes"])
    if setting and not setting.enabled:
        result["status"] = "unavailable"
        result["limitations"].append("Risk & Conflict Agent is temporarily disabled by an administrator.")
    return {"risk": result}


def _validate_analysis(state: ResearchState) -> dict:
    try:
        context = state["context"]
        analysis = StockAnalysis.model_validate({
            "symbol": context["symbol"], "data_symbol": context["data_symbol"],
            "fundamental": state["fundamental"], "technical": state["technical"],
            "news": state["news"], "risk": state["risk"],
        }).model_dump(mode="json")
        required = ("fundamental", "technical", "news", "risk")
        if any(analysis[name].get("status") not in ("completed", "partial", "unavailable", "failed")
               for name in required):
            raise ValueError("An agent returned an unsupported status.")
        return {"analysis": analysis, "error_message": "", "error_status": 0}
    except Exception as exc:
        return {"analysis": {}, "error_message": _message(exc), "error_status": 502}


def _run_price(state: ResearchState) -> dict:
    from app.routes.stock import fetch_stock_research
    attempts = state.get("price_attempts", 0) + 1
    try:
        price = fetch_stock_research(state["symbol"], state["start"], state["end"], state["range_label"],
                                     force_exchange=state["request"].force_exchange)
        if not isinstance(price, dict) or price.get("price") is None or not price.get("currency"):
            raise ValueError("Price snapshot was incomplete.")
        return {"price": price, "price_attempts": attempts, "error_message": "", "error_status": 0}
    except Exception as exc:
        return {"price_attempts": attempts, "error_message": _message(exc), "error_status": _status_code(exc)}


def _build_report(state: ResearchState) -> dict:
    report = build_research_report(state["analysis"], state["range_label"], state["price"])
    report["performance"] = {
        "workflow_duration_ms": round((perf_counter() - state["workflow_started_at"]) * 1000, 2),
    }
    return {"report": report}


def _persist(state: ResearchState) -> dict:
    from app.db.models import AgentResult, ResearchReport, ResearchTask, SourceDocument

    db, task_id, analysis = state["db"], state["task_id"], state["analysis"]
    task = db.query(ResearchTask).filter(ResearchTask.id == task_id).first()
    if task is None:
        raise RuntimeError("Research task disappeared before persistence.")
    now = datetime.now(timezone.utc)
    for name in ("fundamental", "technical", "news", "risk"):
        output = analysis[name]
        db.add(AgentResult(research_task_id=task.id, agent_name=name,
                           attempt=state["analysis_attempts"], status=output["status"],
                           result_json=output, started_at=now, completed_at=now))
    seen_urls = set()
    for article in analysis["news"]["data"].get("articles", []):
        url = article.get("url")
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        published_at = None
        raw_date = article.get("published_at")
        if raw_date:
            try:
                published_at = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                pass
        db.add(SourceDocument(research_task_id=task.id, provider="NewsData.io",
                              external_id=article.get("id"), title=article.get("title") or "Untitled",
                              url=url, snippet=article.get("snippet"), source_name=article.get("source"),
                              published_at=published_at, metadata_json={"sentiment": article.get("sentiment")}))
    report = state["report"]
    db.add(ResearchReport(research_task_id=task.id, title=f"{state['symbol']} research report",
                          executive_summary=report["executive_summary"], report_json=report,
                          generated_at=now))
    price = state["price"]
    task.status = "completed"
    task.market = ("BSE" if analysis["data_symbol"].endswith(".BO") else
                   "NSE" if analysis["data_symbol"].endswith(".NS") else task.market)
    task.currency = price["currency"]
    db.commit()
    db.refresh(task)
    return {"task": task}


def _persist_safely(state: ResearchState) -> dict:
    try:
        return _persist(state)
    except Exception as exc:
        state["db"].rollback()
        return {"error_message": _message(exc), "error_status": _status_code(exc)}


def _after_persist(state: ResearchState) -> str:
    return "failed" if not state.get("task") else "done"


def _fail(state: ResearchState) -> dict:
    from app.db.models import ResearchTask

    db = state["db"]
    db.rollback()
    task = db.query(ResearchTask).filter(ResearchTask.id == state.get("task_id"),
                                         ResearchTask.user_id == state["user"].id).first()
    if task:
        task.status = "failed"
        task.error_message = state.get("error_message") or "Research workflow failed."
        db.commit()
    return {}


def _after_analysis(state: ResearchState) -> str:
    if state.get("context") and not state.get("error_message"):
        return "validate"
    return "retry_analysis" if state.get("analysis_attempts", 0) < MAX_STAGE_ATTEMPTS else "failed"


def _after_validation(state: ResearchState) -> str:
    return "price" if state.get("analysis") and not state.get("error_message") else (
        "retry_analysis" if state.get("analysis_attempts", 0) < MAX_STAGE_ATTEMPTS else "failed")


def _after_price(state: ResearchState) -> str:
    if state.get("price") and not state.get("error_message"):
        return "report"
    return "retry_price" if state.get("price_attempts", 0) < MAX_STAGE_ATTEMPTS else "failed"


def _build_workflow():
    graph = StateGraph(ResearchState)
    graph.add_node("create_task", _create_task)
    graph.add_node("analysis", _run_analysis)
    graph.add_node("fundamental_agent", _run_fundamental_agent)
    graph.add_node("technical_agent", _run_technical_agent)
    graph.add_node("news_agent", _run_news_agent)
    graph.add_node("risk_agent", _run_risk_agent)
    graph.add_node("validate_outputs", _validate_analysis)
    graph.add_node("price_snapshot", _run_price)
    graph.add_node("report_generation", _build_report)
    graph.add_node("persist_results", _persist_safely)
    graph.add_node("mark_failed", _fail)
    graph.add_edge(START, "create_task")
    graph.add_edge("create_task", "analysis")
    graph.add_conditional_edges("analysis", _after_analysis,
                                {"validate": "fundamental_agent", "retry_analysis": "analysis", "failed": "mark_failed"})
    graph.add_edge("fundamental_agent", "technical_agent")
    graph.add_edge("technical_agent", "news_agent")
    graph.add_edge("news_agent", "risk_agent")
    graph.add_edge("risk_agent", "validate_outputs")
    graph.add_conditional_edges("validate_outputs", _after_validation,
                                {"price": "price_snapshot", "retry_analysis": "analysis", "failed": "mark_failed"})
    graph.add_conditional_edges("price_snapshot", _after_price,
                                {"report": "report_generation", "retry_price": "price_snapshot", "failed": "mark_failed"})
    graph.add_edge("report_generation", "persist_results")
    graph.add_conditional_edges("persist_results", _after_persist,
                                {"done": END, "failed": "mark_failed"})
    graph.add_edge("mark_failed", END)
    return graph.compile()


research_workflow = _build_workflow()


def run_supervised_research(db, user, request):
    """Invoke the bounded LangGraph workflow and return its persisted task."""
    task_ref = {}
    try:
        result = research_workflow.invoke({"db": db, "user": user, "request": request,
                                           "task_ref": task_ref})
    except Exception as exc:
        db.rollback()
        task_id = task_ref.get("id")
        if task_id is not None:
            from app.db.models import ResearchTask

            task = db.query(ResearchTask).filter(
                ResearchTask.id == task_id, ResearchTask.user_id == user.id
            ).first()
            if task is not None:
                task.status = "failed"
                task.error_message = _message(exc)
                db.commit()
        raise HTTPException(status_code=_status_code(exc), detail=_message(exc)) from exc
    if result.get("error_message"):
        raise HTTPException(status_code=result.get("error_status") or 502,
                            detail=result["error_message"])
    return result["task"]

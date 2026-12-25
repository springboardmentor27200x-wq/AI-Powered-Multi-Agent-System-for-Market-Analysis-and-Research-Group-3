"""LangGraph research supervisor. Each node commits its own durable checkpoint."""

import logging
import re
from collections.abc import Callable, Sequence
from functools import partial
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app.config import Settings
from app.db import get_sessionmaker
from app.errors import AppError
from app.models import AgentResult as Node
from app.models import Instrument, ResearchReport, ResearchTask, TaskStatus, utcnow
from app.providers.base import ProviderUnavailableError
from app.schemas.agents import AgentResult, AnalysisInput
from app.schemas.instruments import PriceSeriesOut
from app.services import fundamentals, news, reporting, risk, technical
from app.services.ingestion import get_price_series, instrument_ref

logger = logging.getLogger(__name__)
SPECIALISTS = ("fundamental", "technical", "news", "risk")
INDEPENDENT = SPECIALISTS[:3]
NODE_NAMES = (*SPECIALISTS, "report")
TOPICS = {
    "fundamental": r"\b(?:fundamentals?|valuation|financial statements?|revenue|profit\w*|"
                   r"margins?|cash flow|balance sheet|debt.to.equity|p/e|eps|roe|roa)\b",
    "technical": r"\b(?:technicals?|price (?:trends?|action|momentum|history)|stock price|"
                 r"moving averages?|charts?|macd|rsi|sma|ema)\b",
    "news": r"\b(?:news|headlines?|announcements?|sentiment|press releases?|recent events?)\b",
    "risk": r"\b(?:risks?|volatil\w*|drawdowns?|downside|stress tests?)\b",
}
OUTPUT = TypeAdapter(AgentResult)
EMPTY = {
    "fundamental": {"ratios": {}},
    "technical": {"indicators": []},
    "news": {"articles": []},
    "risk": {"annualized_volatility": None, "maximum_drawdown": None},
}


class State(TypedDict):
    task_id: int


def plan_research(question: str | None) -> tuple[str, ...]:
    if not question:
        return NODE_NAMES
    selected = tuple(name for name, pattern in TOPICS.items() if re.search(pattern, question, re.I))
    if selected:
        return (*selected, "report")
    if re.search(r"\b(?:financ(?:e|es|ial\w*)|earnings)\b", question, re.I):
        return ("fundamental", "technical", "report")
    return NODE_NAMES


def skipped_sections_for_plan(plan: Sequence[str]) -> list[str]:
    return [name for name in SPECIALISTS if name not in plan]


def scope_note_for_plan(plan: Sequence[str], question: str | None) -> str | None:
    skipped = skipped_sections_for_plan(plan)
    if not skipped:
        return None
    included = [name for name in SPECIALISTS if name in plan]
    focus = ", ".join(included) if included else "selected sections"
    reason = " based on your question" if question else ""
    return (
        f"Focused on {focus}{reason}. "
        f"Skipped sections: {', '.join(skipped)}. "
        "Leave the question blank to run all four analyses."
    )


def nodes(db, task_id):
    return {row.agent_name: row for row in db.scalars(select(Node).where(Node.task_id == task_id))}


def checkpoint_result(row):
    return OUTPUT.validate_python(row.output_json["result"])


def analyze_node(name, db, task, instrument, request, settings):
    prices = None
    if name == "fundamental":
        result = fundamentals.analyze(request, settings, db, raise_transient=True)
    elif name == "news":
        result = news.analyze(instrument, settings, period=request.period, raise_transient=True)
    elif name == "technical":
        prices = get_price_series(db, instrument, request.period, settings=settings)
        result = technical.analyze_prices(instrument, prices)
    else:
        rows = nodes(db, task.id)
        evidence = [checkpoint_result(rows[key]) for key in INDEPENDENT if key in rows]
        missing_prices = "Validated prices unavailable."
        if "technical" in rows:
            raw = rows["technical"].output_json.get("prices")
            risk_prices = PriceSeriesOut.model_validate(raw) if raw else None
        else:
            try:
                risk_prices = get_price_series(db, instrument, request.period, settings=settings)
            except AppError as exc:
                if exc.code == "provider_unavailable":
                    raise
                risk_prices, missing_prices = None, exc.message
        if risk_prices is None:
            result = risk.unavailable(request, missing_prices)
            risk.compare_evidence(result, evidence, request.as_of)
            if result.attributed_findings:
                result.status = "partial"
        else:
            result = risk.analyze_prices(
                request, risk_prices, evidence, evidence_as_of=request.as_of
            )
    result = OUTPUT.validate_python(result.model_dump())
    if (
        result.agent != name
        or result.request.instrument != request.instrument
        or result.request.period != request.period
    ):
        raise ValueError("Specialist returned evidence for a different request.")
    payload = {"result": result.model_dump(mode="json")}
    if prices is not None:
        payload["prices"] = prices.model_dump(mode="json")
    return payload


def failure(exc):
    if isinstance(exc, reporting.ReportError):
        return str(exc), exc.retryable
    if isinstance(exc, AppError):
        return exc.message, exc.code == "provider_unavailable"
    if isinstance(exc, OperationalError):
        return "Research database temporarily unavailable.", True
    if isinstance(exc, (TimeoutError, ConnectionError, ProviderUnavailableError)):
        return "Specialist provider temporarily unavailable.", True
    logger.warning("Research node rejected output or failed (%s)", type(exc).__name__)
    return f"Research step failed ({type(exc).__name__}).", False


def run_node(name: str, state: State, *, settings: Settings):
    with get_sessionmaker()() as db:
        task = db.get(ResearchTask, state["task_id"])
        instrument = db.get(Instrument, task.instrument_id)
        request = AnalysisInput(
            instrument=instrument_ref(instrument),
            period=task.requested_period,
            as_of=task.created_at.date(),
        )
        settings = settings.model_copy(update={"provider_mode": task.provider_mode})
        row = nodes(db, task.id)[name]
        if row.status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
            return {}
        message = "Interrupted during the final allowed attempt."
        while row.attempts < settings.research_max_attempts:
            row.attempts += 1
            row.status = TaskStatus.RUNNING
            db.commit()
            try:
                if name == "report":
                    rows = nodes(db, task.id)
                    results = {
                        key: checkpoint_result(rows[key]) for key in SPECIALISTS if key in rows
                    }
                    plan = tuple(rows.keys())
                    def record_usage(usage):
                        previous = (row.output_json or {}).get("usage", [])
                        row.output_json = {"usage": [*previous, usage.model_dump()]}
                        # Preserve the charge even if a subsequent citation check rejects the text.
                        db.commit()

                    report = reporting.build_report(
                        db,
                        task,
                        instrument,
                        results,
                        settings,
                        record_usage=record_usage,
                        skipped_sections=skipped_sections_for_plan(plan),
                        scope_note=scope_note_for_plan(plan, task.question),
                    )
                    db.add(
                        ResearchReport(
                            task_id=task.id,
                            report_content=report.model_dump_json(),
                            summary=report.interpretations[0].text,
                            limitations=report.model_dump_json(include={"limitations"}),
                        )
                    )
                    task.status, task.completed_at = TaskStatus.COMPLETED, utcnow()
                else:
                    row.output_json = analyze_node(name, db, task, instrument, request, settings)
            except Exception as exc:
                db.rollback()
                message, transient = failure(exc)
                row.error_message = message
                db.commit()
                if transient:
                    continue
                break
            row.status, row.error_message = TaskStatus.COMPLETED, None
            db.commit()
            return {}
        row.status, row.error_message = TaskStatus.FAILED, message
        if name == "report":
            task.status, task.error_message = TaskStatus.FAILED, message
            task.completed_at = utcnow()
        else:
            result = OUTPUT.validate_python(
                dict(
                    agent=name,
                    request=request,
                    status="unavailable",
                    findings=[],
                    sources=[],
                    limitations=[message],
                    **EMPTY[name],
                )
            )
            row.output_json = {"result": result.model_dump(mode="json")}
        db.commit()
    return {}


def start_route(state: State) -> list[str]:
    with get_sessionmaker()() as db:
        rows = nodes(db, state["task_id"])
        return [name for name in INDEPENDENT if name in rows] or ["risk"]


def report_route(state: State, *, run_risk: bool = False):
    with get_sessionmaker()() as db:
        rows = nodes(db, state["task_id"])
        if run_risk and "risk" in rows:
            return "risk"
        results = (checkpoint_result(rows[name]) for name in SPECIALISTS if name in rows)
        if any(result.status != "unavailable" for result in results):
            return "report"
        task = db.get(ResearchTask, state["task_id"])
        task.status, task.completed_at = TaskStatus.FAILED, utcnow()
        task.error_message = "None of the requested analyses produced usable evidence."
        rows["report"].status = TaskStatus.FAILED
        rows["report"].error_message = task.error_message
        db.commit()
    return END


def compile_workflow(settings: Settings) -> Callable:
    graph = StateGraph(State)
    for name in NODE_NAMES:
        graph.add_node(name, partial(run_node, name, settings=settings))
    graph.add_conditional_edges(START, start_route, {name: name for name in SPECIALISTS})
    graph.add_node("collect", lambda state: {})
    for name in INDEPENDENT:
        graph.add_edge(name, "collect")
    graph.add_conditional_edges(
        "collect",
        partial(report_route, run_risk=True),
        {"risk": "risk", "report": "report", END: END},
    )
    graph.add_conditional_edges("risk", report_route, {"report": "report", END: END})
    graph.add_edge("report", END)
    return graph.compile().invoke

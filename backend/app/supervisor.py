import json
import logging
from datetime import datetime, timezone
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from .agents import (
    build_fundamental_output,
    build_news_output,
    build_risk_output,
    build_technical_output,
)
from .intelligence import (
    build_anomaly_analysis,
    build_evidence_verification,
    build_relationship_analysis,
    build_signal_accountability,
    calculate_scenario,
)
from .schemas import (
    AnomalyAnalysis,
    EvidenceRecord,
    EvidenceVerificationOutput,
    FundamentalOutput,
    NewsOutput,
    RelationshipAnalysis,
    ResearchReport,
    RiskOutput,
    ScenarioInput,
    ScenarioOutput,
    SignalAccountability,
    SourceInformation,
    TechnicalOutput,
)

MAX_AGENT_ATTEMPTS = 2
logger = logging.getLogger(__name__)


class ResearchState(TypedDict, total=False):
    data: dict
    fundamental: FundamentalOutput
    technical: TechnicalOutput
    news: NewsOutput
    risk: RiskOutput
    anomalies: AnomalyAnalysis
    relationships: RelationshipAnalysis
    evidence: EvidenceVerificationOutput
    signal_accountability: SignalAccountability
    report: ResearchReport
    task_id: int
    validation_errors: list[str]


def _build_with_retry(
    builder,
    data: dict,
    agent_name: str,
    expected_type=None,
    expected_agent: str | None = None,
):
    for attempt in range(1, MAX_AGENT_ATTEMPTS + 1):
        try:
            output = builder(data)
            if expected_type is not None:
                if not isinstance(output, expected_type):
                    raise TypeError(
                        f"Expected {expected_type.__name__}, "
                        f"received {type(output).__name__}"
                    )
                if output.symbol != data["symbol"]:
                    raise ValueError(
                        f"Output symbol {output.symbol} does not match requested "
                        f"symbol {data['symbol']}"
                    )
                if expected_agent is not None and output.agent != expected_agent:
                    raise ValueError(
                        f"Expected agent '{expected_agent}', received '{output.agent}'"
                    )
                if output.status not in {"completed", "partial", "unavailable"}:
                    raise ValueError(f"Unexpected agent status '{output.status}'")
            json.dumps(output.model_dump(mode="json"), allow_nan=False)
            return output
        except Exception as error:
            logger.warning(
                "%s agent attempt %s/%s failed (%s)",
                agent_name,
                attempt,
                MAX_AGENT_ATTEMPTS,
                type(error).__name__,
            )
            if attempt == MAX_AGENT_ATTEMPTS:
                raise RuntimeError(
                    f"{agent_name} analysis failed after {MAX_AGENT_ATTEMPTS} attempts: {error}"
                ) from error
    raise RuntimeError(f"{agent_name} analysis did not complete")


def _fundamental_node(state: ResearchState) -> dict:
    return {
        "fundamental": _build_with_retry(
            build_fundamental_output,
            state["data"],
            "Fundamental",
            FundamentalOutput,
            "fundamental",
        )
    }


def _technical_node(state: ResearchState) -> dict:
    return {
        "technical": _build_with_retry(
            build_technical_output,
            state["data"],
            "Technical",
            TechnicalOutput,
            "technical",
        )
    }


def _news_node(state: ResearchState) -> dict:
    return {
        "news": _build_with_retry(
            build_news_output,
            state["data"],
            "News",
            NewsOutput,
            "news_sentiment",
        )
    }


def _risk_node(state: ResearchState) -> dict:
    return {
        "risk": _build_with_retry(
            build_risk_output,
            state["data"],
            "Risk",
            RiskOutput,
            "risk",
        )
    }


def _anomaly_node(state: ResearchState) -> dict:
    return {
        "anomalies": _build_with_retry(
            build_anomaly_analysis,
            state["data"],
            "Market anomaly",
            AnomalyAnalysis,
            "market_anomaly",
        )
    }


def _relationship_node(state: ResearchState) -> dict:
    return {
        "relationships": _build_with_retry(
            build_relationship_analysis,
            state["data"],
            "Hidden connections",
            RelationshipAnalysis,
            "hidden_connections",
        )
    }


def _accountability_node(state: ResearchState) -> dict:
    output = _build_with_retry(
        lambda data: build_signal_accountability(
            state["technical"], data, state["risk"].risk_level
        ),
        state["data"],
        "Prediction accountability",
        SignalAccountability,
        "prediction_accountability",
    )
    return {"signal_accountability": output}


def _collect_conflicts(state: ResearchState) -> list[str]:
    technical = state["technical"]
    news = state["news"]
    risk = state["risk"]
    fundamental = state["fundamental"]
    conflicts = list(risk.conflicting_findings)
    if (
        technical.trend == "Bullish" and news.sentiment == "Negative"
    ) or (technical.trend == "Bearish" and news.sentiment == "Positive"):
        conflicts.append(
            "Recent news sentiment and historical technical direction point in different directions."
        )
    if risk.risk_level == "High" and technical.trend == "Bullish":
        conflicts.append(
            "The historical price trend is bullish while measured volatility indicates elevated risk."
        )
    if fundamental.ratios.revenue_growth is not None and technical.trend == "Bearish":
        if fundamental.ratios.revenue_growth > 0:
            conflicts.append(
                "Reported revenue growth is positive, while recent technical indicators are bearish."
            )
    if news.conflicting_reports:
        conflicts.append(
            "Recent news articles contain both positive and negative sentiment signals."
        )
    return list(dict.fromkeys(conflicts))


def _evidence_node(state: ResearchState) -> dict:
    output = _build_with_retry(
        lambda data: build_evidence_verification(
            data,
            state["fundamental"],
            state["technical"],
            state["news"],
            state["risk"],
            state["anomalies"],
            state["relationships"],
            _collect_conflicts(state),
        ),
        state["data"],
        "Evidence verification",
        EvidenceVerificationOutput,
        "evidence_verification",
    )
    executive_summary = _build_executive_summary(
        state["fundamental"], state["technical"], state["news"], state["risk"]
    )
    evidence_records = [
        *output.records,
        EvidenceRecord(
            subject_type="interpretation",
            subject="executive_summary",
            statement=executive_summary,
            retrieved_at=state["data"]["as_of"],
            supporting_evidence=[
                f"Related evidence record: {record.subject}"
                for record in output.records
                if record.subject_type in {"fact", "calculation"}
            ],
            contradictory_evidence=_collect_conflicts(state),
            confidence=0.35,
            freshness=(
                "current"
                if not any(record.freshness == "stale" for record in output.records)
                else "stale"
            ),
            verification_status="interpretation",
        ),
    ]
    output = output.model_copy(update={"records": evidence_records})
    return {"evidence": output}


def _build_executive_summary(
    fundamental: FundamentalOutput,
    technical: TechnicalOutput,
    news: NewsOutput,
    risk: RiskOutput,
) -> str:
    return (
        f"{fundamental.company_name} ({fundamental.symbol}) is trading at "
        f"{fundamental.price:,.2f} {fundamental.currency}. "
        f"Valuation and financial condition: {fundamental.profitability_analysis} "
        f"{fundamental.financial_stability_analysis} "
        f"Technical analysis indicates a {technical.trend.lower()} trend; "
        f"recent news sentiment is {news.sentiment.lower()}, and measured historical risk is "
        f"{risk.risk_level.lower()}. These perspectives are historical research signals, "
        "not a prediction or investment recommendation."
    )


def _report_node(state: ResearchState) -> dict:
    fundamental = state["fundamental"]
    technical = state["technical"]
    news = state["news"]
    risk = state["risk"]
    conflicts = _collect_conflicts(state)

    overall_assessment = (
        f"{technical.trend} technical trend · {news.sentiment.lower()} news sentiment · "
        f"{risk.risk_level.lower()} historical risk"
    )
    executive_summary = _build_executive_summary(
        fundamental, technical, news, risk
    )

    sources = []
    seen_sources = set()
    for output in (fundamental, technical, news, risk):
        for source in output.sources:
            key = (source.source, source.source_type, str(source.url or ""))
            if key not in seen_sources:
                sources.append(source)
                seen_sources.add(key)
    for article in news.articles:
        key = (article.source, "financial_news", article.url)
        if key not in seen_sources:
            sources.append(
                SourceInformation(
                    source=article.source,
                    source_type="financial_news",
                    url=article.url,
                    published_at=article.published_at,
                )
            )
            seen_sources.add(key)

    anomalies = state["anomalies"]
    relationships = state["relationships"]
    for event in anomalies.events:
        for source in event.related_news:
            key = (source.source, source.source_type, str(source.url or ""))
            if key not in seen_sources:
                sources.append(source)
                seen_sources.add(key)
    for edge in relationships.edges:
        for source in edge.evidence:
            key = (source.source, source.source_type, str(source.url or ""))
            if key not in seen_sources:
                sources.append(source)
                seen_sources.add(key)

    evidence_output = state["evidence"]
    limitations = list(
        dict.fromkeys(
            warning
            for output in (fundamental, technical, news, risk, anomalies, relationships)
            for warning in output.warnings
        )
    )
    limitations.append(
        "Market data and news availability depend on third-party providers; "
        "indicators describe historical data and are not investment advice."
    )
    return {
        "report": ResearchReport(
            task_id=state.get("task_id", 0),
            symbol=fundamental.symbol,
            generated_at=datetime.now(timezone.utc).isoformat(),
            overall_assessment=overall_assessment,
            executive_summary=executive_summary,
            fundamental=fundamental,
            technical=technical,
            news=news,
            risk=risk,
            anomalies=anomalies,
            relationships=relationships,
            evidence=evidence_output.records,
            evidence_verification=evidence_output,
            signal_accountability=state["signal_accountability"],
            conflicting_findings=conflicts,
            sources=sources,
            limitations=list(dict.fromkeys(limitations)),
        )
    }


def _validate_agents_node(state: ResearchState) -> dict:
    data = state.get("data", {})
    expected_outputs = (
        ("fundamental", FundamentalOutput, "fundamental"),
        ("technical", TechnicalOutput, "technical"),
        ("news", NewsOutput, "news_sentiment"),
        ("risk", RiskOutput, "risk"),
        ("anomalies", AnomalyAnalysis, "market_anomaly"),
        ("relationships", RelationshipAnalysis, "hidden_connections"),
        (
            "signal_accountability",
            SignalAccountability,
            "prediction_accountability",
        ),
    )
    errors = []
    for name, output_type, expected_agent in expected_outputs:
        output = state.get(name)
        if output is None:
            errors.append(f"{name} agent did not return an output")
        elif not isinstance(output, output_type):
            errors.append(
                f"{name} agent returned {type(output).__name__}, "
                f"expected {output_type.__name__}"
            )
        elif output.agent != expected_agent:
            errors.append(
                f"{name} agent reported identity {output.agent}, "
                f"expected {expected_agent}"
            )
        elif output.symbol != data.get("symbol"):
            errors.append(
                f"{name} agent returned symbol {output.symbol}, "
                f"expected {data.get('symbol')}"
            )
        elif output.status not in {"completed", "partial", "unavailable"}:
            errors.append(f"{name} agent reported invalid status {output.status}")
    return {"validation_errors": errors}


def _route_after_agents(state: ResearchState) -> str:
    return "failure" if state.get("validation_errors") else "report"


def _failure_node(state: ResearchState) -> dict:
    errors = state.get("validation_errors") or ["unknown validation failure"]
    raise RuntimeError(
        "The supervisor could not validate agent outputs: " + "; ".join(errors)
    )


def build_research_graph():
    graph = StateGraph(ResearchState)
    graph.add_node("fundamental", _fundamental_node)
    graph.add_node("technical", _technical_node)
    graph.add_node("news", _news_node)
    graph.add_node("risk", _risk_node)
    graph.add_node("anomalies", _anomaly_node)
    graph.add_node("relationships", _relationship_node)
    graph.add_node("accountability", _accountability_node)
    graph.add_node("validate", _validate_agents_node)
    graph.add_node("evidence", _evidence_node)
    graph.add_node("report", _report_node)
    graph.add_node("failure", _failure_node)
    agent_names = (
        "fundamental",
        "technical",
        "news",
        "risk",
        "anomalies",
        "relationships",
    )
    for agent_name in agent_names:
        graph.add_edge(START, agent_name)
    graph.add_edge(list(agent_names), "accountability")
    graph.add_edge("accountability", "validate")
    graph.add_conditional_edges(
        "validate",
        _route_after_agents,
        {"report": "evidence", "failure": "failure"},
    )
    graph.add_edge("evidence", "report")
    graph.add_edge("report", END)
    graph.add_edge("failure", END)
    return graph.compile()


research_graph = build_research_graph()


class ScenarioState(TypedDict, total=False):
    data: dict
    inputs: ScenarioInput
    output: ScenarioOutput


def _scenario_node(state: ScenarioState) -> dict:
    def build(data: dict) -> ScenarioOutput:
        return calculate_scenario(
            data,
            build_fundamental_output(data),
            state["inputs"],
        )

    return {
        "output": _build_with_retry(
            build,
            state["data"],
            "Scenario simulation",
            ScenarioOutput,
            "scenario_simulation",
        )
    }


def build_scenario_graph():
    graph = StateGraph(ScenarioState)
    graph.add_node("scenario_simulation", _scenario_node)
    graph.add_edge(START, "scenario_simulation")
    graph.add_edge("scenario_simulation", END)
    return graph.compile()


scenario_graph = build_scenario_graph()

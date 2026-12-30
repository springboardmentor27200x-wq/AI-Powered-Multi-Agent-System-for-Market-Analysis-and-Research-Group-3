"""Milestone 3: planning, routing, validation, bounded retries, conflicts, report, persistence.
Runs the real LangGraph graph (offline: fake data providers, scripted LLM, mongomock)."""
import mongomock

from app.agents.common import failed
from app.agents.schemas import AgentOutput, AgentStatus, Finding, Metric
from app.analysis.conflicts import detect_conflicts
from app.llm import LLMError
from app.models import AGENT_RESULTS, RESEARCH_REPORTS, RESEARCH_TASKS, SOURCE_DOCUMENTS, utcnow
from app.services.analysis import AnalysisService
from app.services.market_data import MarketDataService
from app.services.store import ResearchStore
from app.supervisor.guard import check_llm_text
from app.supervisor.planner import keyword_plan, make_plan, sanitize_plan
from app.supervisor.report import render_markdown
from app.supervisor.supervisor import Supervisor
from app.supervisor.validation import has_errors, validate_output
from tests.fakes import AnalysisFakeProvider, FakeLLM, FakeNewsProvider


# ----------------------------------------------------------------------------- helpers
class RecordingStore(ResearchStore):
    def __init__(self, db):
        super().__init__(db)
        self.snapshots = []

    def save_workflow(self, task_id, doc):
        self.snapshots.append(doc)
        super().save_workflow(task_id, doc)


def build(news="default", llm=None, history_failures=0, max_retries=2, svc_cls=AnalysisService):
    db = mongomock.MongoClient(tz_aware=True)["sup_test"]
    provider = AnalysisFakeProvider(history_failures=history_failures)
    svc = svc_cls(db, MarketDataService(provider, cache_ttl=60),
                  FakeNewsProvider() if news == "default" else news, max_retries=0)  # the supervisor owns retries
    store = RecordingStore(db)
    sup = Supervisor(svc, store, llm, max_retries=max_retries, backoff_seconds=0, sleep=lambda s: None)
    return sup, db, provider, store


def make_task(db, ticker="BIG.NS", period="1y"):
    task = {"_id": "task1", "user_id": "u1", "ticker": ticker, "market": "NSE", "requested_period": period,
            "status": "data_collected", "created_at": utcnow(), "completed_at": None}
    db[RESEARCH_TASKS].insert_one(task)
    return task


# ----------------------------------------------------------------------------- full workflow
def test_full_workflow_runs_all_agents_and_stores_the_report():
    sup, db, _, _ = build()
    final = sup.run(make_task(db))
    assert final["status"] == "completed"
    assert final["plan"] == ["technical", "fundamental", "news", "risk"] and final["plan_source"] == "default"
    assert all(final["results"][a].status == AgentStatus.SUCCESS for a in final["plan"])
    assert all(final["agents"][a]["state"] == "done" and final["agents"][a]["attempts"] == 1 for a in final["plan"])

    task = db[RESEARCH_TASKS].find_one({"_id": "task1"})
    assert task["status"] == "completed" and task["completed_at"] is not None
    assert task["workflow"]["state"] == "completed" and task["workflow"]["report_ready"] is True
    assert db[AGENT_RESULTS].count_documents({"task_id": "task1"}) == 4
    reports = list(db[RESEARCH_REPORTS].find({"task_id": "task1"}))
    assert len(reports) == 1 and "Executive summary" in reports[0]["report_content"] and reports[0]["summary"]
    kinds = [e["kind"] for e in final["events"]]
    assert kinds[0] == "start" and kinds[1] == "plan" and "conflicts" in kinds and kinds[-2:] == ["report", "finish"]


def test_report_has_every_required_part_with_sources_and_limitations():
    sup, db, _, _ = build()
    report = sup.run(make_task(db))["report"]
    assert [s["id"] for s in report["sections"]] == ["fundamental", "technical", "news", "risk"]
    assert report["completeness"] == {"planned": 4, "completed": 4, "failed": [], "score": 1.0, "all_sections_present": True}
    assert all(i["kind"] in {"fact", "calculated", "interpretation"} for s in report["sections"] for i in s["items"])
    assert report["executive_summary"]["generated_by"] == "template" and report["executive_summary"]["text"]
    assert report["limitations"] and report["disclaimer"]
    types = {s["type"] for s in report["sources"]}
    assert {"market_data", "news", "financial_statement"} <= types
    assert all(s["retrieved_at"] for s in report["sources"])
    news = next(s for s in report["sections"] if s["id"] == "news")
    assert len(news["articles"]) == 3 and all(a["url"] and a["published_at"] for a in news["articles"])
    assert any(o["label"] == "Company" for o in report["overview"])


def test_markdown_report_contains_all_sections_and_tags():
    sup, db, _, _ = build()
    md = render_markdown(sup.run(make_task(db))["report"])
    for heading in ("# Research report", "## Executive summary", "## Company overview", "## Fundamental analysis", "## Technical analysis",
                    "## News and sentiment", "## Risk assessment", "## Conflicting findings", "## Sources", "## Data limitations",
                    "## Report completeness"):
        assert heading in md, heading
    assert "[Calculated]" in md and "https://news.test/1" in md and "rule-based summary" in md
    assert "NaN" not in md and "(None)" not in md and ": None" not in md and "| None |" not in md   # no leaked Python values


def test_rerunning_replaces_the_report_and_results():
    sup, db, _, _ = build()
    task = make_task(db)
    sup.run(task)
    sup.run(task)
    assert db[RESEARCH_REPORTS].count_documents({"task_id": "task1"}) == 1
    assert db[AGENT_RESULTS].count_documents({"task_id": "task1"}) == 4
    assert db[SOURCE_DOCUMENTS].count_documents({"task_id": "task1", "source_type": "news"}) == 3


# ----------------------------------------------------------------------------- planning and routing
def test_keywords_choose_the_agents_and_risk_always_runs_last():
    sup, db, _, _ = build()
    final = sup.run(make_task(db), question="How is the news sentiment lately?")
    assert final["plan"] == ["news", "risk"] and final["plan_source"] == "keywords"
    assert set(final["results"]) == {"news", "risk"}
    assert final["agents"]["technical"]["state"] == "skipped"
    report = final["report"]
    assert report["completeness"]["planned"] == 2 and report["completeness"]["score"] == 1.0
    assert next(s for s in report["sections"] if s["id"] == "technical")["status"] == "not_requested"
    assert any("Not part of this research plan" in l for l in report["limitations"])
    assert db[AGENT_RESULTS].count_documents({"task_id": "task1"}) == 2


def test_sanitize_and_keyword_plans():
    assert sanitize_plan(["risk", "technical", "astrology", "technical"]) == ["technical", "risk"]
    assert sanitize_plan(["risk"]) == ["technical", "fundamental", "news", "risk"]       # no analysis agent: run everything
    assert sanitize_plan([]) == ["technical", "fundamental", "news", "risk"]
    assert keyword_plan("Is the valuation and debt level healthy?") == ["fundamental", "risk"]
    assert keyword_plan("show me the chart trend and rsi") == ["technical", "risk"]
    assert keyword_plan("tell me something") is None


def test_llm_plan_is_used_when_valid_and_sanitised():
    llm = FakeLLM('Sure: {"agents": ["risk", "fundamental", "astrology"], "reason": "valuation question"}')
    usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "used_for": []}
    plan, source, reason = make_plan("is it expensive?", llm, usage)
    assert (plan, source, reason) == (["fundamental", "risk"], "llm", "valuation question")
    assert usage == {"calls": 1, "input_tokens": 100, "output_tokens": 40, "used_for": ["planning"]}


def test_bad_llm_plan_falls_back_to_rules():
    for reply in ("I think you should look at everything", "{not json}", LLMError("rate limited")):
        plan, source, reason = make_plan("what about the news?", FakeLLM(reply), None)
        assert plan == ["news", "risk"] and source == "keywords" and "LLM planning unavailable" in reason
    plan, source, _ = make_plan("", FakeLLM(), None)          # no question: the LLM is not even asked
    assert source == "default" and len(plan) == 4


# ----------------------------------------------------------------------------- retries and failures
def test_transient_failure_is_retried_until_it_succeeds():
    sup, db, provider, _ = build(history_failures=2)               # first two price downloads time out
    final = sup.run(make_task(db))
    assert final["agents"]["technical"]["attempts"] == 3 and final["results"]["technical"].status == AgentStatus.SUCCESS
    assert [e["kind"] for e in final["events"]].count("retry") == 2
    assert final["status"] == "completed"


def test_retries_are_bounded_and_the_workflow_still_finishes():
    sup, db, provider, _ = build(history_failures=99, max_retries=2)
    final = sup.run(make_task(db))
    assert final["agents"]["technical"]["attempts"] == 3          # 1 + max_retries, then it stops
    assert final["results"]["technical"].status == AgentStatus.UNAVAILABLE
    assert final["status"] == "completed_with_gaps"
    assert provider.history_calls <= 8                            # no runaway loop
    report = final["report"]
    assert any("technical analysis (unavailable" in g for g in report["gaps"])
    assert report["completeness"]["failed"] == ["technical"] and report["completeness"]["score"] < 1
    assert db[RESEARCH_TASKS].find_one({"_id": "task1"})["status"] == "completed_with_gaps"


def test_max_retries_zero_means_a_single_attempt():
    sup, db, _, _ = build(history_failures=99, max_retries=0)
    assert sup.run(make_task(db))["agents"]["technical"]["attempts"] == 1


def test_permanent_failures_are_not_retried():
    sup, db, _, _ = build()
    final = sup.run(make_task(db, ticker="NOPE.NS"))
    assert final["agents"]["technical"]["attempts"] == 1 and final["agents"]["fundamental"]["attempts"] == 1
    assert final["results"]["technical"].status == AgentStatus.UNAVAILABLE and final["report"] is not None
    assert final["status"] == "completed_with_gaps"


def test_news_outage_is_retried_by_the_supervisor_and_invents_nothing():
    sup, db, _, _ = build(news=FakeNewsProvider(fail_times=1))
    final = sup.run(make_task(db))
    assert final["agents"]["news"]["attempts"] == 2 and final["results"]["news"].status == AgentStatus.SUCCESS

    sup, db, _, _ = build(news=FakeNewsProvider(fail=True))
    final = sup.run(make_task(db))
    out = final["results"]["news"]
    assert final["agents"]["news"]["attempts"] == 3 and out.status == AgentStatus.UNAVAILABLE and out.artifacts == {}
    assert db[SOURCE_DOCUMENTS].count_documents({"task_id": "task1", "source_type": "news"}) == 0
    assert next(s for s in final["report"]["sections"] if s["id"] == "news")["articles"] == []


def test_missing_news_key_is_not_retried():
    sup, db, _, _ = build(news=None)
    final = sup.run(make_task(db))
    assert final["agents"]["news"]["attempts"] == 1 and final["status"] == "completed_with_gaps"


class BrokenTechnical(AnalysisService):
    """Returns a 'successful' technical output that is missing its chart data, every time."""
    def run_agent(self, task, name, peers=()):
        if name != "technical":
            return super().run_agent(task, name, peers)
        out = AgentOutput(agent_name="technical", ticker=task["ticker"], status=AgentStatus.SUCCESS,
                          metrics={"last_close": Metric(name="last_close", value=10.0)})
        self.save(task, out)
        return out


def test_invalid_output_is_retried_then_downgraded_to_partial():
    sup, db, _, _ = build(svc_cls=BrokenTechnical)
    final = sup.run(make_task(db))
    out = final["results"]["technical"]
    assert final["agents"]["technical"]["attempts"] == 3
    assert out.status == AgentStatus.PARTIAL and any("failed validation" in l for l in out.limitations)
    stored = db[AGENT_RESULTS].find_one({"task_id": "task1", "agent_name": "technical"})
    assert stored["status"] == "partial"                                   # the downgrade was saved
    assert any("chart data" in m for m in final["agents"]["technical"]["issues"])
    assert any("failed validation" in l for l in final["report"]["limitations"])


class ExplodingNews(AnalysisService):
    def run_agent(self, task, name, peers=()):
        if name == "news":
            raise RuntimeError("database went away")
        return super().run_agent(task, name, peers)


def test_an_agent_that_raises_is_contained():
    sup, db, _, _ = build(svc_cls=ExplodingNews)
    final = sup.run(make_task(db))
    assert final["results"]["news"].status == AgentStatus.FAILED and "database went away" in final["results"]["news"].error
    assert final["agents"]["news"]["attempts"] == 3 and final["status"] == "completed_with_gaps"
    assert final["results"]["technical"].status == AgentStatus.SUCCESS


def test_report_failure_marks_the_workflow_failed():
    sup, db, _, store = build()
    store.save_report = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("disk full"))
    final = sup.run(make_task(db))
    assert final["status"] == "failed" and final["report"] is None
    assert db[RESEARCH_TASKS].find_one({"_id": "task1"})["status"] == "failed"
    assert any("Report generation failed" in e["message"] for e in final["events"])


def test_unexpected_graph_crash_is_recorded_not_raised():
    sup, db, _, _ = build()
    sup.find_conflicts = lambda state: (_ for _ in ()).throw(RuntimeError("bug"))
    final = sup.run(make_task(db))
    assert final["status"] == "failed"
    task = db[RESEARCH_TASKS].find_one({"_id": "task1"})
    assert task["status"] == "failed" and task["workflow"]["state"] == "failed"
    assert "Workflow stopped" in task["workflow"]["events"][-1]["message"]


# ----------------------------------------------------------------------------- progress
def test_progress_is_published_while_agents_run():
    sup, db, _, store = build()
    sup.run(make_task(db))
    states = [s["state"] for s in store.snapshots]
    assert states[0] == "running" and states[-1] == "completed"
    seen = [s["agents"]["technical"]["state"] for s in store.snapshots]
    assert "running" in seen and seen[-1] == "done"
    assert all(s["started_at"] for s in store.snapshots) and store.snapshots[-1]["duration_ms"] >= 0
    assert store.snapshots[-1]["agents"]["risk"]["ms"] >= 0


# ----------------------------------------------------------------------------- conflicts
def _tech(trend):
    return AgentOutput(agent_name="technical", ticker="T", status=AgentStatus.SUCCESS, artifacts={"trend": trend})


def _fund(growth=None, margin=0.1):
    metrics = {"net_margin": Metric(name="net_margin", value=margin)}
    if growth is not None:
        metrics["net_income_growth_yoy"] = Metric(name="net_income_growth_yoy", value=growth)
    return AgentOutput(agent_name="fundamental", ticker="T", status=AgentStatus.SUCCESS, metrics=metrics)


def _news(net):
    return AgentOutput(agent_name="news", ticker="T", status=AgentStatus.SUCCESS,
                       metrics={"net_sentiment": Metric(name="net_sentiment", value=net)})


def test_conflicts_between_analyses_are_detected_as_structured_records():
    found = detect_conflicts(_tech("upward"), _fund(growth=-0.2), _news(-0.5))
    assert {c["id"] for c in found} == {"technical_up_profit_down", "technical_up_news_negative"}
    assert all(c["agents"] and c["severity"] and c["statement"] for c in found)
    assert [c["id"] for c in detect_conflicts(_tech("downward"), _fund(growth=0.3), _news(0.5))] == [
        "technical_down_profit_up", "technical_down_news_positive"]
    assert detect_conflicts(_tech("upward"), _fund(growth=0.1), _news(0.4)) == []
    assert detect_conflicts(None, None, None) == []
    failed_tech = failed("technical", "T", "boom")
    assert detect_conflicts(failed_tech, _fund(growth=-0.2), None) == []          # a failed agent is ignored


def test_conflicts_flow_into_the_report():
    sup, db, _, _ = build()
    state = sup.initial_state(make_task(db))
    state["results"] = {"technical": _tech("upward"), "fundamental": _fund(growth=-0.2)}
    update = sup.find_conflicts(state)
    assert update["conflicts"][0]["id"] == "technical_up_profit_down"
    assert any(e["kind"] == "conflicts" and "1 conflict" in e["message"] for e in update["events"])


# ----------------------------------------------------------------------------- validation
def test_validation_catches_malformed_outputs():
    ok = AgentOutput(agent_name="risk", ticker="T", status=AgentStatus.PARTIAL)
    assert validate_output("risk", ok) == []                                  # partial risk without prices is legitimate
    assert has_errors(validate_output("technical", AgentOutput(agent_name="news", ticker="T", status=AgentStatus.SUCCESS)))
    nan = AgentOutput(agent_name="technical", ticker="T", status=AgentStatus.PARTIAL,
                      metrics={"last_close": Metric(name="last_close", value=float("nan"))})
    assert any("finite" in i["message"] for i in validate_output("technical", nan))
    assert has_errors(validate_output("technical", None))
    news_bad = AgentOutput(agent_name="news", ticker="T", status=AgentStatus.SUCCESS,
                           metrics={"article_count": Metric(name="article_count", value=1)},
                           artifacts={"items": [{"title": "x", "url": "", "published_at": None, "sentiment": "neutral"}]})
    assert any("missing its link" in i["message"] for i in validate_output("news", news_bad))
    err = AgentOutput(agent_name="risk", ticker="T", status=AgentStatus.FAILED)
    assert [i["severity"] for i in validate_output("risk", err)] == ["warning"]


# ----------------------------------------------------------------------------- LLM summary and guard
def test_guard_accepts_supported_text_and_rejects_invented_numbers_and_advice():
    facts = "Revenue growth (YoY): 9.6%\nP/E: 22.23x\nMaximum drawdown: -27.3%\nArticles: 13"
    assert check_llm_text("Revenue grew 9.6% and the P/E is 22.2x across 13 articles.", facts) == (True, "")
    assert check_llm_text("Revenue grew 12.5%.", facts)[0] is False                  # invented number
    assert check_llm_text("The drawdown reached -27.3% in 2026 after four steps.", facts)[0] is True   # years and small counts are fine
    assert check_llm_text("Analysts should buy this stock.", facts)[0] is False       # advice
    assert check_llm_text("  ", facts)[0] is False


def test_llm_summary_is_used_only_when_it_passes_the_guard():
    llm = FakeLLM("The company was analysed on four dimensions, and the analyses are broadly consistent with data gaps noted.")
    sup, db, _, _ = build(llm=llm)
    final = sup.run(make_task(db))
    es = final["report"]["executive_summary"]
    assert es["generated_by"] == "llm" and es["model"] == "fake-model" and es["rejected_reason"] is None
    assert "AI-written" in render_markdown(final["report"])
    prompt = llm.calls[0][1]
    assert "Technical analysis" in prompt and "Company:" in prompt              # the model only sees the facts
    assert final["llm_usage"]["calls"] == 1 and final["llm_usage"]["used_for"] == ["summary"]
    assert db[RESEARCH_TASKS].find_one({"_id": "task1"})["workflow"]["llm"]["model"] == "fake-model"


def test_hallucinated_llm_summary_falls_back_to_the_template():
    sup, db, _, _ = build(llm=FakeLLM("Revenue exploded by 987.65 percent this year."))
    final = sup.run(make_task(db))
    es = final["report"]["executive_summary"]
    assert es["generated_by"] == "template" and "987.65" in es["rejected_reason"] and "987.65" not in es["text"]
    assert any(e["kind"] == "guard" for e in final["events"])
    assert "was not used" in render_markdown(final["report"])


def test_unreachable_llm_does_not_stop_the_report():
    sup, db, _, _ = build(llm=FakeLLM(LLMError("timeout")))
    final = sup.run(make_task(db))
    es = final["report"]["executive_summary"]
    assert final["status"] == "completed" and es["generated_by"] == "template" and "could not be reached" in es["rejected_reason"]

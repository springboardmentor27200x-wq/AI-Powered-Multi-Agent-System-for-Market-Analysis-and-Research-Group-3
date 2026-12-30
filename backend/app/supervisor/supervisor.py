"""The Supervisor Agent: plans the research, runs the agents, validates and retries, finds conflicts,
triggers report generation and records its progress.

Each step is an ordinary method that takes the workflow state and returns the keys it changed, so the
logic is testable without LangGraph. `build_graph` wires them into a LangGraph StateGraph:

    START -> make_plan -> select_next --run--> run_agent -> check_output --retry--> run_agent
                              |                                   |
                              |                                   +--next--> select_next
                              +--finish--> find_conflicts -> write_report -> finish -> END

Node names must differ from state keys (a LangGraph rule), hence 'check_output', 'finish', etc.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Callable, Optional

from app.agents.common import failed
from app.agents.schemas import AgentOutput, AgentStatus, utcnow
from app.analysis.conflicts import detect_conflicts
from app.llm import LLMClient
from app.services.analysis import AnalysisService
from app.services.store import ResearchStore
from app.supervisor.planner import make_plan as plan_research
from app.supervisor.report import build_report, compact, render_markdown
from app.supervisor.state import AGENT_ORDER, ResearchState
from app.supervisor.validation import has_errors, validate_output

log = logging.getLogger(__name__)
_OK = (AgentStatus.SUCCESS, AgentStatus.PARTIAL)


def _iso(d: Optional[datetime]) -> Optional[str]:
    return d.isoformat() if d else None


class Supervisor:
    def __init__(self, svc: AnalysisService, store: ResearchStore, llm: Optional[LLMClient] = None,
                 max_retries: int = 2, backoff_seconds: float = 1.0,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], datetime] = utcnow):
        """`max_retries` = extra attempts per agent, so an agent runs at most 1 + max_retries times."""
        self.svc, self.store, self.llm = svc, store, llm
        self.max_retries, self.backoff, self.sleep, self.clock = max_retries, backoff_seconds, sleep, clock

    # ------------------------------------------------------------------ helpers
    def _event(self, kind: str, message: str, agent: Optional[str] = None) -> dict:
        return {"ts": self.clock().isoformat(), "kind": kind, "agent": agent, "message": message}

    def initial_state(self, task: dict, question: str = "", peers: tuple[str, ...] = ()) -> ResearchState:
        return ResearchState(
            task=task, question=(question or "").strip(), peers=peers, plan=[], plan_source="", plan_reason="",
            cursor=0, current=None, retry=False,
            agents={a: {"state": "waiting", "attempts": 0, "status": None, "ms": 0, "error": None, "issues": []} for a in AGENT_ORDER},
            attempts={}, results={}, validation={}, conflicts=[], report=None,
            events=[self._event("start", f"Research started for {task['ticker']}.")],
            llm_usage={"calls": 0, "input_tokens": 0, "output_tokens": 0, "used_for": []},
            status="running", started_at=self.clock(), finished_at=None)

    def workflow_doc(self, state: ResearchState) -> dict:
        started, finished = state["started_at"], state.get("finished_at")
        end = finished or self.clock()
        return {
            "state": state["status"], "question": state.get("question") or None, "plan": state.get("plan", []),
            "plan_source": state.get("plan_source") or None, "plan_reason": state.get("plan_reason") or None,
            "agents": state["agents"], "events": state["events"], "conflicts": len(state.get("conflicts", [])),
            "report_ready": bool(state.get("report")), "started_at": _iso(started), "finished_at": _iso(finished),
            "duration_ms": int((end - started).total_seconds() * 1000),
            "llm": {"enabled": self.llm is not None, "model": getattr(self.llm, "model", None), **state["llm_usage"]},
        }

    def publish(self, state: ResearchState) -> None:
        """Write progress where the UI can poll it. A failed progress write must never stop the research."""
        try:
            self.store.save_workflow(state["task"]["_id"], self.workflow_doc(state))
        except Exception:  # noqa: BLE001
            log.exception("Could not save workflow progress")

    # ------------------------------------------------------------------ nodes
    def make_plan(self, state: ResearchState) -> dict:
        usage = dict(state["llm_usage"], used_for=list(state["llm_usage"]["used_for"]))
        plan, source, reason = plan_research(state["question"], self.llm, usage)
        agents = {a: {**v, "state": "waiting" if a in plan else "skipped"} for a, v in state["agents"].items()}
        events = state["events"] + [self._event("plan", f"Plan ({source}): {' → '.join(plan)}. {reason}")]
        return {"plan": plan, "plan_source": source, "plan_reason": reason, "agents": agents, "events": events,
                "llm_usage": usage, "cursor": 0}

    def select_next(self, state: ResearchState) -> dict:
        i, plan = state["cursor"], state["plan"]
        return {"current": plan[i] if i < len(plan) else None, "retry": False}

    def route_after_select(self, state: ResearchState) -> str:
        return "run" if state.get("current") else "finish"

    def run_agent(self, state: ResearchState) -> dict:
        name = state["current"]
        attempt = state["attempts"].get(name, 0) + 1
        if attempt > 1:
            self.sleep(self.backoff * 2 ** (attempt - 2))   # 1s, 2s, 4s ... between attempts
        agents = {k: dict(v) for k, v in state["agents"].items()}
        agents[name].update(state="running", attempts=attempt)
        label = f"Running {name} (attempt {attempt} of {1 + self.max_retries})" if attempt > 1 else f"Running {name}"
        events = state["events"] + [self._event("run", label, name)]
        self.publish({**state, "agents": agents, "events": events})    # shows 'running' while the agent works

        started = time.perf_counter()
        try:
            out = self.svc.run_agent(state["task"], name, state["peers"])
        except Exception as exc:  # noqa: BLE001 - agents do not raise, but storage might
            log.exception("Agent %s raised", name)
            out = failed(name, state["task"]["ticker"], f"{type(exc).__name__}: {exc}", retryable=True)
        agents[name]["ms"] += int((time.perf_counter() - started) * 1000)
        return {"attempts": {**state["attempts"], name: attempt}, "results": {**state["results"], name: out},
                "agents": agents, "events": events}

    def check_output(self, state: ResearchState) -> dict:
        name = state["current"]
        out: AgentOutput = state["results"][name]
        attempt = state["attempts"][name]
        issues = validate_output(name, out)
        transient = out.status in (AgentStatus.FAILED, AgentStatus.UNAVAILABLE) and out.retryable
        agents = {k: dict(v) for k, v in state["agents"].items()}
        events = list(state["events"])

        if (transient or has_errors(issues)) and attempt <= self.max_retries:
            why = out.error if transient else "; ".join(i["message"] for i in issues if i["severity"] == "error")
            agents[name].update(state="retrying", error=why)
            events.append(self._event("retry", f"{name} needs another attempt: {why}", name))
            return {"retry": True, "agents": agents, "events": events}

        validation = {**state["validation"], name: issues}
        if has_errors(issues):
            out.status = AgentStatus.PARTIAL if out.status == AgentStatus.SUCCESS else out.status
            out.limitations.append("Output failed validation after " + f"{attempt} attempt(s): "
                                   + "; ".join(i["message"] for i in issues if i["severity"] == "error"))
            self.svc.save(state["task"], out)
            events.append(self._event("validation", f"{name} output still invalid; marked as partial.", name))
        agents[name].update(state="done", status=out.status.value, error=out.error,
                            issues=[i["message"] for i in issues])
        events.append(self._event("done", f"{name} finished: {out.status.value}" + (f" ({out.error})" if out.error else ""), name))
        return {"retry": False, "cursor": state["cursor"] + 1, "validation": validation, "agents": agents, "events": events}

    def route_after_check(self, state: ResearchState) -> str:
        return "retry" if state.get("retry") else "next"

    def find_conflicts(self, state: ResearchState) -> dict:
        r = state["results"]
        conflicts = detect_conflicts(r.get("technical"), r.get("fundamental"), r.get("news"))
        msg = f"{len(conflicts)} conflict(s) between analyses found." if conflicts else "No conflicts between analyses."
        return {"conflicts": conflicts, "events": state["events"] + [self._event("conflicts", msg)]}

    def _report_context(self, task: dict) -> dict:
        ctx: dict = {"company": None, "currency": None, "overview": [], "price_source": None}
        facts: list[tuple[str, str]] = []
        profile: dict = {}
        try:
            profile = self.svc.market.profile(task["ticker"], task["market"]) or {}
        except Exception:  # noqa: BLE001 - the profile only decorates the report
            pass
        ctx["company"] = profile.get("name")
        try:
            hist = self.svc.market.collect_history(task["ticker"], task["market"], "1y", "1d")
            data = hist.validation.data
            ctx["currency"] = hist.currency
            ctx["price_source"] = {"type": "market_data", "title": f"{hist.ticker} OHLCV, {hist.period}, {hist.interval} ({hist.provider})",
                                   "url": hist.source_url, "published_at": None, "retrieved_at": _iso(hist.retrieved_at)}
            facts.append(("Last close", f"{float(data['Close'].iloc[-1]):,.2f} {hist.currency or ''} ({data.index[-1].date()})".replace("  ", " ")))
        except Exception:  # noqa: BLE001
            pass
        head = [("Company", ctx["company"] or task["ticker"]), ("Ticker", task["ticker"]), ("Market", task["market"]),
                ("Exchange", profile.get("exchange")), ("Sector", profile.get("sector")), ("Industry", profile.get("industry")),
                ("Currency", ctx["currency"]),
                ("Market cap", f"{compact(profile['market_cap'])} {ctx['currency'] or ''}".strip() if profile.get("market_cap") else None)]
        ctx["overview"] = [{"label": k, "value": v} for k, v in head + facts if v]
        return ctx

    def write_report(self, state: ResearchState) -> dict:
        usage = dict(state["llm_usage"], used_for=list(state["llm_usage"]["used_for"]))
        events = list(state["events"])
        try:
            report = build_report(task=state["task"], question=state["question"], plan=state["plan"],
                                  plan_source=state["plan_source"], plan_reason=state["plan_reason"],
                                  results=state["results"], conflicts=state["conflicts"], validation=state["validation"],
                                  context=self._report_context(state["task"]), llm=self.llm, llm_usage=usage,
                                  generated_at=self.clock())
            self.store.save_report(state["task"]["_id"], report, render_markdown(report))
            es = report["executive_summary"]
            how = "AI-written summary" if es["generated_by"] == "llm" else "rule-based summary"
            events.append(self._event("report", f"Report generated ({how}); {report['completeness']['completed']} of "
                                                f"{report['completeness']['planned']} analyses complete."))
            if es.get("rejected_reason"):
                events.append(self._event("guard", f"AI summary not used: {es['rejected_reason']}."))
            return {"report": report, "events": events, "llm_usage": usage}
        except Exception as exc:  # noqa: BLE001
            log.exception("Report generation failed")
            events.append(self._event("error", f"Report generation failed: {type(exc).__name__}: {exc}"))
            return {"report": None, "events": events, "llm_usage": usage}

    def finish(self, state: ResearchState) -> dict:
        planned = state["plan"]
        complete = all(state["results"].get(a) and state["results"][a].status in _OK for a in planned)
        status = "failed" if not state.get("report") else "completed" if complete else "completed_with_gaps"
        finished = self.clock()
        events = state["events"] + [self._event("finish", f"Research {status.replace('_', ' ')}.")]
        self.store.finish_task(state["task"]["_id"], status)
        return {"status": status, "finished_at": finished, "events": events}

    # ------------------------------------------------------------------ graph
    def tracked(self, fn):
        """Publish progress after a node runs."""
        def wrapper(state):
            update = fn(state)
            self.publish({**state, **update})
            return update
        wrapper.__name__ = fn.__name__
        return wrapper

    def build_graph(self):
        from langgraph.graph import END, START, StateGraph  # imported here so the rest works without it

        g = StateGraph(ResearchState)
        for name in ("make_plan", "select_next", "run_agent", "check_output", "find_conflicts", "write_report", "finish"):
            g.add_node(name, self.tracked(getattr(self, name)))
        g.add_edge(START, "make_plan")
        g.add_edge("make_plan", "select_next")
        g.add_conditional_edges("select_next", self.route_after_select, {"run": "run_agent", "finish": "find_conflicts"})
        g.add_edge("run_agent", "check_output")
        g.add_conditional_edges("check_output", self.route_after_check, {"retry": "run_agent", "next": "select_next"})
        g.add_edge("find_conflicts", "write_report")
        g.add_edge("write_report", "finish")
        g.add_edge("finish", END)
        return g.compile()

    def run(self, task: dict, question: str = "", peers: tuple[str, ...] = ()) -> ResearchState:
        """Run the whole workflow. Always leaves a final workflow document, even on an unexpected error."""
        state = self.initial_state(task, question, peers)
        self.publish(state)
        try:
            return self.build_graph().invoke(state, {"recursion_limit": 100})
        except Exception as exc:  # noqa: BLE001
            log.exception("Research workflow crashed")
            state["status"], state["finished_at"] = "failed", self.clock()
            state["events"] = state["events"] + [self._event("error", f"Workflow stopped: {type(exc).__name__}: {exc}")]
            self.publish(state)
            try:
                self.store.finish_task(task["_id"], "failed")
            except Exception:  # noqa: BLE001
                pass
            return state

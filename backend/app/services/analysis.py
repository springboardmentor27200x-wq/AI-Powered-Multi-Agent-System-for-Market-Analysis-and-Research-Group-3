"""Runs the Milestone 2 agents for a saved research task and stores their output.

Deliberately free of FastAPI imports so it can be unit-tested with a fake database.
This is *not* the Milestone 3 supervisor: there is no planning, routing or conflict
loop here, just "run this agent (or all four, in a fixed order) and persist the result".
The supervisor will reuse the same agent classes.
"""
from __future__ import annotations

import hashlib
import logging
import math
from dataclasses import dataclass
from datetime import date
from typing import Any, Optional

import pandas as pd

from app.agents.common import failed
from app.agents.fundamental import FundamentalAnalysisAgent
from app.agents.news import NewsSentimentAgent
from app.agents.risk import RiskAnalysisAgent
from app.agents.schemas import (AgentOutput, AgentStatus, FinancialPeriod, FinancialSnapshot,
                                SourceRef)
from app.agents.technical import TechnicalAnalysisAgent
from app.models import AGENT_RESULTS, RESEARCH_TASKS, SOURCE_DOCUMENTS, utcnow
from app.services.market_data import MarketDataService, ProviderError, SymbolNotFoundError
from app.services.news_provider import NewsProvider

log = logging.getLogger(__name__)

AGENT_NAMES = ("technical", "fundamental", "news", "risk")
# Indicators need history: the 200-day SMA alone needs ~200 trading days. If the user
# asked for a shorter window we still fetch one year and say so in the limitations.
LONG_PERIODS = {"1y", "2y", "5y", "max"}
MAX_PEERS = 4
_DATA_ERRORS = (ProviderError, SymbolNotFoundError, ValueError)


def jsonable(value: Any) -> Any:
    """Make a model_dump(mode='json') tree safe for MongoDB/JSON: NaN and inf become None."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return value


@dataclass
class _Context:
    ticker: str
    market: str
    requested_period: str
    analysis_period: str
    prices: Optional[pd.DataFrame] = None
    currency: Optional[str] = None
    last_close: Optional[float] = None
    last_date: Optional[date] = None
    error: Optional[str] = None            # why prices are missing, if they are
    transient: bool = False                # True when that failure looks temporary (provider error)


class AnalysisService:
    def __init__(self, db, market: MarketDataService, news_provider: Optional[NewsProvider] = None,
                 news_days: int = 14, news_max_items: int = 20, max_retries: int = 2,
                 summarizer=None):
        self.db = db
        self.market = market
        self.news_provider = news_provider
        self.news_days = news_days
        self.news_max_items = news_max_items
        self.max_retries = max_retries
        self.summarizer = summarizer

    # ------------------------------------------------------------------ public
    def run_agent(self, task: dict, name: str, peers: tuple[str, ...] = ()) -> AgentOutput:
        if name not in AGENT_NAMES:
            raise ValueError(f"Unknown agent '{name}'.")
        prior = self._load_stored(task["_id"]) if name == "risk" else {}
        out = self._run(task, name, self._context(task, fetch_prices=name != "news"), peers, prior)
        self._persist(task, out)
        return out

    def run_all(self, task: dict, peers: tuple[str, ...] = ()) -> dict[str, AgentOutput]:
        ctx = self._context(task)          # prices fetched once and shared
        results: dict[str, AgentOutput] = {}
        for name in AGENT_NAMES:           # risk last: it cross-checks the others
            results[name] = self._run(task, name, ctx, peers, results)
            self._persist(task, results[name])
        self.db[RESEARCH_TASKS].update_one({"_id": task["_id"]}, {"$set": {"status": "analyzed"}})
        return results

    def stored_results(self, task_id) -> list[dict]:
        return list(self.db[AGENT_RESULTS].find({"task_id": task_id}))

    # ------------------------------------------------------------------ context
    def _context(self, task: dict, fetch_prices: bool = True) -> _Context:
        requested = task["requested_period"]
        ctx = _Context(ticker=task["ticker"], market=task["market"], requested_period=requested,
                       analysis_period=requested if requested in LONG_PERIODS else "1y")
        if not fetch_prices:
            return ctx
        try:
            hist = self.market.collect_history(ctx.ticker, ctx.market, ctx.analysis_period, "1d")
            if not hist.validation.usable:
                raise ValueError("Price data failed validation.")
            ctx.prices = hist.validation.data
            ctx.currency = hist.currency
            ctx.last_close = float(ctx.prices["Close"].iloc[-1])
            ctx.last_date = ctx.prices.index[-1].date()
        except _DATA_ERRORS as exc:
            log.warning("Price data unavailable for %s: %s", ctx.ticker, exc)
            ctx.error = str(exc)
            ctx.transient = isinstance(exc, ProviderError)   # an unknown symbol will not fix itself
        return ctx

    # ------------------------------------------------------------------ agents
    def _run(self, task, name, ctx: _Context, peers, prior: dict[str, AgentOutput]) -> AgentOutput:
        ticker = ctx.ticker
        if name == "technical":
            if ctx.prices is None:
                return failed("technical", ticker, f"Price data unavailable: {ctx.error}",
                              status=AgentStatus.UNAVAILABLE, retryable=ctx.transient)
            out = TechnicalAnalysisAgent().run(ticker, ctx.prices)
            self._note_period(out, ctx)
            return out
        if name == "fundamental":
            return self._fundamental(ctx, peers)
        if name == "news":
            return self._news(ctx)
        # risk
        out = RiskAnalysisAgent().run(ticker, ctx.prices, prior.get("fundamental"),
                                      prior.get("technical"), prior.get("news"))
        if ctx.prices is None:
            out.limitations.append(f"Price data unavailable: {ctx.error}")
        self._note_period(out, ctx)
        return out

    @staticmethod
    def _note_period(out: AgentOutput, ctx: _Context) -> None:
        if ctx.analysis_period != ctx.requested_period and out.status != AgentStatus.UNAVAILABLE:
            out.limitations.append(
                f"You asked for {ctx.requested_period}; indicators and risk metrics use "
                f"{ctx.analysis_period} of history so long-window averages can be calculated.")

    def _fundamental(self, ctx: _Context, peers: tuple[str, ...]) -> AgentOutput:
        try:
            snap = self._snapshot(ctx.ticker, ctx.market, ctx.last_close, ctx.last_date, ctx.currency)
        except _DATA_ERRORS as exc:
            return failed("fundamental", ctx.ticker, str(exc), status=AgentStatus.UNAVAILABLE,
                          retryable=isinstance(exc, ProviderError),
                          limitations=["Financial statements could not be retrieved; nothing was estimated."])
        peer_snaps, skipped = [], []
        for sym in list(dict.fromkeys(peers))[:MAX_PEERS]:
            try:
                peer_snaps.append(self._peer_snapshot(sym, ctx.market))
            except _DATA_ERRORS as exc:
                skipped.append(f"{sym} ({exc})")
        out = FundamentalAnalysisAgent().run(snap, peer_snaps or None)
        if skipped:
            out.limitations.append("Peers skipped: " + "; ".join(skipped))
        return out

    def _peer_snapshot(self, symbol: str, market: str) -> FinancialSnapshot:
        hist = self.market.collect_history(symbol, market, "1mo", "1d")
        if not hist.validation.usable:
            raise ValueError("price data failed validation")
        data = hist.validation.data
        return self._snapshot(hist.ticker, market, float(data["Close"].iloc[-1]),
                              data.index[-1].date(), hist.currency)

    def _snapshot(self, ticker, market, price, price_date, price_currency) -> FinancialSnapshot:
        fin = self.market.financials(ticker, market)
        periods = sorted((FinancialPeriod(**p) for p in fin["periods"]), key=lambda p: p.fiscal_year)
        return FinancialSnapshot(
            ticker=ticker, company_name=fin.get("company_name"), sector=fin.get("sector"), industry=fin.get("industry"),
            currency=fin.get("currency"),
            price_currency=price_currency, periods=periods, price=price, price_date=price_date,
            source=SourceRef(title=f"Annual financial statements for {ticker} (Yahoo Finance)",
                             url=fin.get("source_url"), source_type="financial_statement",
                             retrieved_at=fin["retrieved_at"]))

    def _news(self, ctx: _Context) -> AgentOutput:
        if self.news_provider is None:
            return failed("news", ctx.ticker, "No news provider is configured (set NEWS_API_KEY).",
                          status=AgentStatus.UNAVAILABLE,
                          limitations=["News analysis is unavailable; no news was inferred."])
        name = None
        try:
            name = self.market.financials(ctx.ticker, ctx.market).get("company_name")
        except _DATA_ERRORS:
            pass
        if not name:
            try:
                name = self.market.profile(ctx.ticker, ctx.market).get("name")
            except _DATA_ERRORS:
                pass
        agent = NewsSentimentAgent(self.news_provider, max_retries=self.max_retries,
                                   summarizer=self.summarizer)
        return agent.run(ctx.ticker, name, days=self.news_days, max_items=self.news_max_items)

    # ------------------------------------------------------------------ persistence
    def save(self, task: dict, out: AgentOutput) -> None:
        """Store an agent output again after the supervisor adjusted it (for example a validation note)."""
        self._persist(task, out)

    def _persist(self, task: dict, out: AgentOutput) -> None:
        """One stored result per (task, agent): re-running replaces the previous result."""
        doc = {"task_id": task["_id"], "agent_name": out.agent_name, "status": out.status.value,
               "output_json": jsonable(out.model_dump(mode="json")),
               "error_message": out.error, "created_at": utcnow()}
        self.db[AGENT_RESULTS].replace_one(
            {"task_id": task["_id"], "agent_name": out.agent_name}, doc, upsert=True)

        # Sources this agent cited (news articles, statements) replace its previous ones.
        self.db[SOURCE_DOCUMENTS].delete_many({"task_id": task["_id"], "agent_name": out.agent_name})
        sources = [{
            "task_id": task["_id"], "agent_name": out.agent_name, "source_type": s.source_type,
            "title": s.title, "source_url": s.url, "published_at": s.published_at,
            "retrieved_at": s.retrieved_at,
            "content_hash": hashlib.sha256(f"{s.url}|{s.title}".encode()).hexdigest(),
        } for s in out.sources]
        if sources:
            self.db[SOURCE_DOCUMENTS].insert_many(sources)

        # Agents may be run one at a time (the UI shows progress); once all four have a stored
        # result the task counts as analyzed.
        if self.db[AGENT_RESULTS].count_documents({"task_id": task["_id"]}) >= len(AGENT_NAMES):
            self.db[RESEARCH_TASKS].update_one({"_id": task["_id"]}, {"$set": {"status": "analyzed"}})

    def _load_stored(self, task_id) -> dict[str, AgentOutput]:
        loaded = {}
        for doc in self.stored_results(task_id):
            try:
                loaded[doc["agent_name"]] = AgentOutput.model_validate(doc["output_json"])
            except Exception:  # noqa: BLE001 - an old/corrupt result is treated as missing
                log.warning("Ignoring unreadable stored %s result", doc.get("agent_name"))
        return loaded

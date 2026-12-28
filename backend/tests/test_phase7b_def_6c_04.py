"""Targeted tests for Phase 7B DEF-6C-04 unknown source attribution & intraday session labeling."""

import datetime
import types

from backend.app.api.routes.market_data import _evaluate_market_freshness
from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.services.agents.technical_agent import technical_agent
from backend.app.services.market_intelligence import get_index_trend, get_indices_snapshot, reset_market_intelligence_runtime_cache
from backend.app.services.research_persistence_service import research_persistence_service


def test_def_6c_04_missing_source_never_defaults_to_yfinance():
    price_obj = types.SimpleNamespace(
        id=1,
        date=datetime.date(2026, 12, 24),
        open=100.0,
        high=102.0,
        low=99.0,
        close=101.0,
        adj_close=101.0,
        volume=1000,
        source=None,
        retrieved_at=datetime.datetime(2026, 12, 24, 10, 0, tzinfo=datetime.timezone.utc),
    )

    ev_sources = research_persistence_service._build_evidence_sources({"sliced_prices": [price_obj]})
    assert ev_sources
    assert "Source unavailable" in ev_sources[0]
    assert "yfinance" not in ev_sources[0].lower()

    stock_stub = types.SimpleNamespace(id=999, ticker="TEST", name="Test Corp", exchange="NSE")
    valid_prices = [
        types.SimpleNamespace(
            date=datetime.date(2026, 12, 1) + datetime.timedelta(days=i),
            open=100.0 + i,
            high=102.0 + i,
            low=99.0 + i,
            close=101.0 + i,
            adj_close=101.0 + i,
            volume=1000,
            source=None,
        )
        for i in range(22)
    ]
    tech_snap = technical_agent.compute_deterministic_snapshot(
        db=None,
        stock_id=999,
        analysis_period="1y",
        input_bundle={"stock": stock_stub, "sliced_prices": valid_prices, "evidence_sources": []},
    )
    refs = tech_snap["interpretation"]["source_references"]
    assert refs and "Source unavailable" in refs[0]
    assert "yfinance" not in refs[0].lower()


def test_def_6c_04_market_intelligence_null_source_attribution():
    reset_market_intelligence_runtime_cache()
    db = SessionLocal()
    try:
        nifty = db.query(models.Stock).filter(models.Stock.ticker == "NIFTY50", models.Stock.instrument_type == "INDEX").first()
        if not nifty:
            return
        rows = db.query(models.MarketPrice).filter(models.MarketPrice.stock_id == nifty.id).order_by(models.MarketPrice.date.desc()).limit(5).all()
        if not rows:
            return
        saved = {r.id: r.source for r in rows}
        for r in rows:
            r.source = None
        db.commit()
        try:
            snap = get_indices_snapshot(db, refresh=False)
            nifty_card = next(c for c in snap["indices"] if c["symbol"] == "NIFTY50")
            assert "Source unavailable" in nifty_card["source_attribution"]
            assert "yfinance" not in nifty_card["source_attribution"].lower()

            trend = get_index_trend(db, index_symbol="NIFTY50", period="3mo", refresh=False)
            assert "Source unavailable" in trend["source_attribution"]
        finally:
            for r in db.query(models.MarketPrice).filter(models.MarketPrice.id.in_(list(saved.keys()))).all():
                r.source = saved[r.id]
            db.commit()
    finally:
        db.close()


def test_intraday_session_candle_not_labeled_finalized_eod():
    now_utc = datetime.datetime(2026, 12, 28, 7, 30, tzinfo=datetime.timezone.utc)  # 13:00 IST
    res = _evaluate_market_freshness(datetime.date(2026, 12, 28), now_utc, now_utc)
    assert res["freshness_status"] == "CURRENT_EOD"
    assert res["is_stale"] is False
    assert "delayed in-session observation" in res["freshness_note"].lower()
    assert "not a finalized eod close or real-time quote" in res["freshness_note"].lower()

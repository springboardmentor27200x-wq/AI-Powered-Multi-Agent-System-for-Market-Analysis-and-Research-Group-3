"""Targeted regression tests for Phase 6C.10 (DEF-6C-02) provenance and synthetic data disclosures."""

import datetime
import types
import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import settings
from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.services.auth_service import auth_service
from backend.app.services.market_intelligence import (
    DISABLED_NO_DATA_DISCLOSURE,
    PROVIDER_USAGE_DISCLOSURE,
    SYNTHETIC_DEMO_USAGE_DISCLOSURE,
    get_index_trend,
    get_indices_snapshot,
    reset_market_intelligence_runtime_cache,
)
from backend.app.services.orchestration.pdf_export import generate_research_report_pdf
from backend.app.services.orchestration.report_synthesis import synthesize_supervisor_and_build_report
from backend.app.services.provider_governance import classify_source_provenance
from backend.app.services.stock_comparison import build_company_comparison


def test_classify_source_provenance_distinguishes_synthetic_and_genuine():
    syn = classify_source_provenance(["synthetic_demo_fixture"], provider_enabled=False)
    assert syn["is_synthetic_demo"] is True
    assert syn["data_mode"] == "SYNTHETIC_DEMO"

    gen = classify_source_provenance(["yfinance"], provider_enabled=True)
    assert gen["is_synthetic_demo"] is False
    assert gen["data_mode"] == "STORED_PROVIDER"

    mix = classify_source_provenance(["yfinance", "synthetic_demo_fixture"], provider_enabled=False)
    assert mix["is_synthetic_demo"] is True
    assert mix["data_mode"] == "MIXED_SYNTHETIC_AND_PROVIDER"

    off = classify_source_provenance([], provider_enabled=False)
    assert off["is_synthetic_demo"] is False
    assert off["data_mode"] == "NO_DATA_PROVIDER_DISABLED"


def test_market_overview_and_market_data_disclosures_for_synthetic_vs_genuine(monkeypatch):
    reset_market_intelligence_runtime_cache()
    monkeypatch.setattr(settings, "MARKET_DATA_PROVIDER_ENABLED", False)

    db = SessionLocal()
    created_bar_ids = []
    try:
        nifty = (
            db.query(models.Stock)
            .filter(models.Stock.ticker == "NIFTY50", models.Stock.instrument_type == "INDEX")
            .first()
        )
        if not nifty:
            nifty = models.Stock(
                ticker="NIFTY50",
                name="NIFTY 50",
                exchange="NSE_INDEX",
                instrument_type="INDEX",
                sector="Market Benchmark",
                industry="Broad Index",
                currency="INR",
                provider_symbol="^NSEI",
            )
            db.add(nifty)
            db.commit()
            db.refresh(nifty)

        orig_sources = {}
        existing_idx_bars = db.query(models.MarketPrice).filter(models.MarketPrice.stock_id == nifty.id).all()
        if len(existing_idx_bars) < 2:
            d1 = datetime.date(2026, 12, 24)
            d2 = datetime.date(2026, 12, 25)
            for dt, px in ((d1, 24100.0), (d2, 24220.0)):
                row = models.MarketPrice(
                    stock_id=nifty.id, date=dt, open=px, high=px + 50, low=px - 50,
                    close=px, adj_close=px, volume=100000, source="synthetic_demo_fixture"
                )
                db.add(row)
                db.commit()
                db.refresh(row)
                created_bar_ids.append(row.id)
        else:
            for r in existing_idx_bars:
                orig_sources[r.id] = r.source
                r.source = "synthetic_demo_fixture"
            db.commit()

        try:
            snap_syn = get_indices_snapshot(db, refresh=False)
            assert snap_syn["is_synthetic_demo"] is True
            assert snap_syn["data_mode"] in ("SYNTHETIC_DEMO", "MIXED_SYNTHETIC_AND_PROVIDER")
            assert "synthetic demonstration" in snap_syn["usage_disclosure"].lower()
            assert snap_syn["usage_disclosure"] != PROVIDER_USAGE_DISCLOSURE

            trend_syn = get_index_trend(db, index_symbol="NIFTY50", period="3mo", refresh=False)
            assert trend_syn["is_synthetic_demo"] is True
            assert "synthetic_demo_fixture" in trend_syn["source_attribution"]

            all_idx_rows = db.query(models.MarketPrice).join(models.Stock).filter(models.Stock.instrument_type == "INDEX").all()
            saved_all_idx = {r.id: r.source for r in all_idx_rows}
            for r in all_idx_rows:
                r.source = "yfinance"
            db.commit()
            try:
                snap_gen = get_indices_snapshot(db, refresh=False)
                assert snap_gen["is_synthetic_demo"] is False
                assert snap_gen["data_mode"] == "STORED_PROVIDER"
                assert snap_gen["usage_disclosure"] == PROVIDER_USAGE_DISCLOSURE
            finally:
                for r in all_idx_rows:
                    r.source = saved_all_idx.get(r.id, "yfinance")
                db.commit()
        finally:
            if created_bar_ids:
                db.query(models.MarketPrice).filter(models.MarketPrice.id.in_(created_bar_ids)).delete(synchronize_session=False)
                db.commit()
            if orig_sources:
                for r in db.query(models.MarketPrice).filter(models.MarketPrice.id.in_(list(orig_sources.keys()))).all():
                    r.source = orig_sources[r.id]
                db.commit()
    finally:
        db.close()

    assert "disabled" in DISABLED_NO_DATA_DISCLOSURE.lower()


def test_market_data_api_and_stock_comparison_identify_synthetic_vs_genuine(monkeypatch, auth_client):
    monkeypatch.setattr(settings, "MARKET_DATA_PROVIDER_ENABLED", False)
    client = auth_client

    db = SessionLocal()
    try:
        equities = db.query(models.Stock).filter(models.Stock.instrument_type == "EQUITY").order_by(models.Stock.id.asc()).all()
        assert len(equities) >= 2
        st_a, st_b = equities[0], equities[1]

        prices_a = db.query(models.MarketPrice).filter(models.MarketPrice.stock_id == st_a.id).all()
        orig_a = {p.id: p.source for p in prices_a}
        assert len(prices_a) >= 2

        # Case 1: Genuine yfinance attribution preserved
        for p in prices_a:
            p.source = "yfinance"
        db.commit()
        r_gen = client.get(f"/api/v1/market-data/{st_a.id}?period=1mo&auto_fetch=false")
        assert r_gen.status_code == 200
        d_gen = r_gen.json()
        assert d_gen["is_synthetic_demo"] is False
        assert d_gen["source_mode"] == "STORED_PROVIDER"
        assert d_gen["source_disclosure"] is None

        # Case 2: Synthetic fixture attribution flagged accurately
        for p in prices_a:
            p.source = "synthetic_demo_fixture"
        db.commit()
        r_syn = client.get(f"/api/v1/market-data/{st_a.id}?period=1mo&auto_fetch=false")
        assert r_syn.status_code == 200
        d_syn = r_syn.json()
        assert d_syn["is_synthetic_demo"] is True
        assert d_syn["source_mode"] == "SYNTHETIC_DEMO"
        assert "synthetic_demo_fixture" in d_syn["source_disclosure"]

        cmp_syn = build_company_comparison(db, user_id=1, stock_a_id=st_a.id, stock_b_id=st_b.id, period="3mo", include_benchmark=False)
        assert any(d["code"] == "SYNTHETIC_DEMO_DATA" for d in cmp_syn["compatibility_disclosures"])

        # Restore genuine original sources
        for p in db.query(models.MarketPrice).filter(models.MarketPrice.id.in_(list(orig_a.keys()))).all():
            p.source = orig_a[p.id]
        db.commit()

        cmp_gen = build_company_comparison(db, user_id=1, stock_a_id=st_a.id, stock_b_id=st_b.id, period="3mo", include_benchmark=False)
        # Only verify absence if st_b also has genuine rows
        b_sources = {p.source for p in db.query(models.MarketPrice).filter(models.MarketPrice.stock_id == st_b.id).all()}
        if not any("synthetic" in str(s or "").lower() for s in b_sources):
            assert not any(d["code"] == "SYNTHETIC_DEMO_DATA" for d in cmp_gen["compatibility_disclosures"])
    finally:
        db.close()


def test_consolidated_report_and_pdf_identify_synthetic_sources_without_altering_genuine():
    stock_identity = {
        "ticker": "INFY",
        "company_name": "Infosys Limited",
        "exchange": "NSE",
        "sector": "Information Technology",
        "latest_market_price": 1620.0,
        "latest_price_date": "2026-12-25",
    }
    contracts = {
        "FUNDAMENTAL": {
            "execution_status": "FALLBACK",
            "deterministic_classification": {"label": "STRONG", "score_100": 80},
            "calculated_metrics": {"roe": {"value": 24.5, "formatted": "24.5%"}},
            "data_coverage_and_limitations": {"reporting_period": "2026", "limitations": []},
            "evidence_references": ["synthetic_demo_fixture"],
            "ai_available": False,
        },
        "TECHNICAL": {
            "execution_status": "FALLBACK",
            "deterministic_classification": {"label": "NEUTRAL"},
            "calculated_metrics": {"close": 1620.0, "rsi_14": 54.0, "sma_200": 1580.0},
            "data_coverage_and_limitations": {"price_basis": "RAW_CLOSE", "records_analyzed": 275, "limitations": []},
            "evidence_references": ["Stored Market OHLCV (synthetic_demo_fixture: 2025-12-08 to 2026-12-25, 275 sessions)"],
            "ai_available": False,
        },
        "NEWS_SENTIMENT": {
            "execution_status": "FALLBACK",
            "deterministic_classification": {"label": "NEUTRAL", "sentiment_score": 0.0},
            "calculated_metrics": {"analyzed_articles_count": 4},
            "data_coverage_and_limitations": {"recency_window_days": 90, "limitations": []},
            "evidence_references": ["Stored Financial News Publishers (Synthetic Financial Wire (Demo))"],
            "ai_available": False,
        },
        "RISK": {
            "execution_status": "FALLBACK",
            "deterministic_classification": {"label": "LOW", "risk_score": 25},
            "calculated_metrics": {"volatility_20d_pct": 18.0, "max_drawdown_pct": 10.0, "var_95_daily_pct": 2.1, "risk_score": 25},
            "data_coverage_and_limitations": {"limitations": []},
            "evidence_references": [],
            "ai_available": False,
        },
    }
    agent_statuses = {k: {"status": "FALLBACK"} for k in contracts}

    syn_prov = {
        "financial_metrics_sources": {"metrics_row_count": 98, "periods": ["2026"], "source_names": ["synthetic_demo_fixture"]},
        "market_price_meta": {"source": "synthetic_demo_fixture", "earliest_date": "2025-12-08", "latest_date": "2026-12-25", "all_prices_count": 275, "sliced_prices_count": 275},
        "documents_inventory": [{"id": 1, "title": "[Synthetic Demo] Infosys Annual Report", "extraction_status": "SUCCESS", "is_substantive_extraction": True}],
        "analyzed_news_inventory": [{"id": 1, "headline": "[Synthetic Demo] Q3 Margin Update", "source_name": "Synthetic Financial Wire (Demo)"}],
        "news_funnel": {"raw_collected": 4, "unique_collected": 4, "eligible_recent": 4, "analyzed_count": 4},
    }
    rep_syn, _, _, _ = synthesize_supervisor_and_build_report(
        stock_identity=stock_identity,
        analysis_period="1y",
        snapshot_capture_time="2026-12-27T12:00:00+00:00",
        workflow_input_snapshot_id="snap-test-syn",
        workflow_status="COMPLETED",
        contracts=contracts,
        conflicts=[],
        agent_statuses=agent_statuses,
        linked_result_ids={},
        methodology_versions={"SUPERVISOR": "sup-v2-grounded"},
        errors=[],
        warnings=[],
        use_gemini=False,
        source_provenance=syn_prov,
    )
    st_syn = rep_syn["evidence_and_limitations"]["source_transparency"]
    assert st_syn["is_synthetic_demo"] is True
    assert st_syn["data_provenance_mode"] == "SYNTHETIC_DEMO"
    assert "synthetic demonstration" in st_syn["synthetic_data_disclosure"].lower()
    assert "synthetic demonstration fixtures" in rep_syn["research_conclusion"]["advisory_disclaimer"].lower()

    wf_stub = types.SimpleNamespace(
        workflow_id="wf-syn-test-1",
        execution_status="COMPLETED",
        consolidated_report=rep_syn,
        methodology_versions={"SUPERVISOR": "sup-v2-grounded"},
        analysis_period="1y",
        report_generated_at=datetime.datetime.now(datetime.timezone.utc),
        completed_at=datetime.datetime.now(datetime.timezone.utc),
        created_at=datetime.datetime.now(datetime.timezone.utc),
    )
    pdf_bytes, _ = generate_research_report_pdf(wf_stub)
    assert pdf_bytes.startswith(b"%PDF-")

    # Now genuine provenance must NOT include synthetic warnings
    gen_contracts = {
        k: {**v, "evidence_references": ["yfinance"]} for k, v in contracts.items()
    }
    gen_prov = {
        "financial_metrics_sources": {"metrics_row_count": 98, "periods": ["2026"], "source_names": ["yfinance_financial_statements"]},
        "market_price_meta": {"source": "yfinance", "earliest_date": "2025-12-08", "latest_date": "2026-12-25", "all_prices_count": 275, "sliced_prices_count": 275},
        "documents_inventory": [{"id": 2, "title": "Infosys Annual Report 2026", "extraction_status": "SUCCESS", "is_substantive_extraction": True}],
        "analyzed_news_inventory": [{"id": 2, "headline": "Infosys Q3 Results", "source_name": "Economic Times"}],
        "news_funnel": {"raw_collected": 4, "unique_collected": 4, "eligible_recent": 4, "analyzed_count": 4},
    }
    rep_gen, _, _, _ = synthesize_supervisor_and_build_report(
        stock_identity=stock_identity,
        analysis_period="1y",
        snapshot_capture_time="2026-12-27T12:00:00+00:00",
        workflow_input_snapshot_id="snap-test-gen",
        workflow_status="COMPLETED",
        contracts=gen_contracts,
        conflicts=[],
        agent_statuses=agent_statuses,
        linked_result_ids={},
        methodology_versions={"SUPERVISOR": "sup-v2-grounded"},
        errors=[],
        warnings=[],
        use_gemini=False,
        source_provenance=gen_prov,
    )
    st_gen = rep_gen["evidence_and_limitations"]["source_transparency"]
    assert st_gen["is_synthetic_demo"] is False
    assert st_gen["data_provenance_mode"] == "STORED_PROVIDER"
    assert st_gen["synthetic_data_disclosure"] is None
    assert "synthetic" not in rep_gen["research_conclusion"]["advisory_disclaimer"].lower()

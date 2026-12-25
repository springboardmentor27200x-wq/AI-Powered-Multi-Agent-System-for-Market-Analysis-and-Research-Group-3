"""Automated Database Health, Source Integrity & Legacy Anomaly Detection Service (DATA-02 / DATA-03)."""

import datetime
import re
import time
from typing import Any, Dict, List
from sqlalchemy import func
from sqlalchemy.orm import Session
from backend.app.db import models
from backend.app.db.session import check_db_connection
from backend.app.services.research_persistence_service import METHODOLOGY_VERSIONS, prepare_eligible_news


SOURCE_DOMAIN_REGISTRY = {
    "yfinance_ohlcv": ("MARKET_DATA", models.MarketPrice),
    "google_news_rss": ("NEWS", models.FinancialNews),
    "official_ir_documents": ("DOCUMENTS", models.FinancialDocument),
    "bse_nse_announcements": ("DOCUMENTS", models.FinancialDocument),
    "financial_statements": ("FINANCIAL_STATEMENTS", models.FinancialMetric),
}


def compute_global_source_count(db: Session, source_name: str) -> int:
    """Computes authoritative total database records across all stocks for a DataSource."""
    if source_name == "yfinance_ohlcv":
        return db.query(func.count(models.MarketPrice.id)).scalar() or 0
    if source_name == "google_news_rss":
        return db.query(func.count(models.FinancialNews.id)).scalar() or 0
    if source_name == "financial_statements":
        return db.query(func.count(models.FinancialMetric.id)).scalar() or 0
    if source_name == "official_ir_documents":
        return (
            db.query(func.count(models.FinancialDocument.id))
            .filter(~models.FinancialDocument.source_name.ilike("%Corporate Announcements%"))
            .scalar()
            or 0
        )
    if source_name == "bse_nse_announcements":
        return (
            db.query(func.count(models.FinancialDocument.id))
            .filter(models.FinancialDocument.source_name.ilike("%Corporate Announcements%"))
            .scalar()
            or 0
        )
    return 0


def plan_data_source_count_reconciliation(db: Session) -> List[Dict[str, Any]]:
    """
    Read-only dry-run plan comparing stored DataSource.record_count against authoritative DB table counts (HARD-12).
    Performs zero database mutations; used by Phase 5A.4C operators and isolated tests.
    """
    sources = db.query(models.DataSource).order_by(models.DataSource.name.asc()).all()
    plan: List[Dict[str, Any]] = []
    for ds in sources:
        actual = compute_global_source_count(db, ds.name) if ds.name in SOURCE_DOMAIN_REGISTRY else int(ds.record_count or 0)
        stored = int(ds.record_count or 0)
        plan.append({
            "name": ds.name,
            "category": ds.category,
            "status": ds.status,
            "stored_record_count": stored,
            "actual_global_count": actual,
            "delta": actual - stored,
            "needs_reconciliation": (ds.name in SOURCE_DOMAIN_REGISTRY and stored != actual),
        })
    return plan


def compute_per_stock_source_counts(db: Session) -> Dict[str, List[Dict[str, Any]]]:
    """Returns per-stock record counts grouped cleanly by DataSource domain."""
    stocks = {s.id: s.ticker for s in db.query(models.Stock).all()}
    out: Dict[str, List[Dict[str, Any]]] = {k: [] for k in SOURCE_DOMAIN_REGISTRY}

    for sid, ticker in stocks.items():
        mp_cnt = db.query(func.count(models.MarketPrice.id)).filter(models.MarketPrice.stock_id == sid).scalar() or 0
        nw_cnt = db.query(func.count(models.FinancialNews.id)).filter(models.FinancialNews.stock_id == sid).scalar() or 0
        fm_cnt = db.query(func.count(models.FinancialMetric.id)).filter(models.FinancialMetric.stock_id == sid).scalar() or 0
        ir_cnt = (
            db.query(func.count(models.FinancialDocument.id))
            .filter(
                models.FinancialDocument.stock_id == sid,
                ~models.FinancialDocument.source_name.ilike("%Corporate Announcements%"),
            )
            .scalar()
            or 0
        )
        ex_cnt = (
            db.query(func.count(models.FinancialDocument.id))
            .filter(
                models.FinancialDocument.stock_id == sid,
                models.FinancialDocument.source_name.ilike("%Corporate Announcements%"),
            )
            .scalar()
            or 0
        )
        out["yfinance_ohlcv"].append({"stock_id": sid, "ticker": ticker, "count": mp_cnt})
        out["google_news_rss"].append({"stock_id": sid, "ticker": ticker, "count": nw_cnt})
        out["financial_statements"].append({"stock_id": sid, "ticker": ticker, "count": fm_cnt})
        out["official_ir_documents"].append({"stock_id": sid, "ticker": ticker, "count": ir_cnt})
        out["bse_nse_announcements"].append({"stock_id": sid, "ticker": ticker, "count": ex_cnt})

    return out


def detect_legacy_search_anomalies(db: Session) -> Dict[str, Any]:
    """Non-destructively identifies legacy duplicate search pairs and stock/query mismatches without mutating history."""
    rows = (
        db.query(models.SearchHistory, models.Stock)
        .outerjoin(models.Stock, models.SearchHistory.stock_id == models.Stock.id)
        .order_by(models.SearchHistory.searched_at.asc(), models.SearchHistory.id.asc())
        .all()
    )
    duplicate_pairs: List[Dict[str, Any]] = []
    query_stock_mismatches: List[Dict[str, Any]] = []

    prev = None
    for sh, stock in rows:
        if stock is not None:
            q_low = (sh.search_query or "").strip().lower()
            if q_low and q_low not in stock.ticker.lower() and q_low not in stock.name.lower() and stock.ticker.lower() not in q_low:
                query_stock_mismatches.append({
                    "id": sh.id,
                    "search_query": sh.search_query,
                    "linked_stock_id": sh.stock_id,
                    "linked_ticker": stock.ticker,
                })

        if prev is not None:
            delta_s = abs((sh.searched_at - prev.searched_at).total_seconds()) if (sh.searched_at and prev.searched_at) else 9999
            if (
                prev.user_id == sh.user_id
                and (prev.search_query or "").strip().lower() == (sh.search_query or "").strip().lower()
                and delta_s <= 10.0
                and prev.search_action_id is None
                and sh.search_action_id is None
            ):
                duplicate_pairs.append({
                    "first_id": prev.id,
                    "duplicate_id": sh.id,
                    "query": sh.search_query,
                    "delta_seconds": round(delta_s, 3),
                })
        prev = sh

    return {
        "legacy_duplicate_pairs_count": len(duplicate_pairs),
        "legacy_duplicate_pairs_sample": duplicate_pairs[:10],
        "query_stock_mismatches_count": len(query_stock_mismatches),
        "query_stock_mismatches": query_stock_mismatches[:10],
    }


def run_automated_integrity_checks(db: Session) -> Dict[str, Any]:
    """Runs lightweight automated database health and analytical integrity checks for Admin monitoring."""
    started = time.perf_counter()
    now = datetime.datetime.now(datetime.timezone.utc)
    db_conn = check_db_connection()

    checks: List[Dict[str, Any]] = []

    # 1. Database Connectivity
    checks.append({
        "check_id": "database_connectivity",
        "label": "PostgreSQL Connectivity",
        "status": "PASS" if db_conn.get("connected") else "FAIL",
        "details": f"Dialect={db_conn.get('dialect')} Connected={db_conn.get('connected')}",
    })

    # 2. Source Freshness & Global vs DataSource.record_count alignment
    sources = db.query(models.DataSource).all()
    mismatched_sources = []
    stale_sources = []
    for ds in sources:
        actual_global = compute_global_source_count(db, ds.name)
        if ds.name in SOURCE_DOMAIN_REGISTRY and ds.record_count != actual_global:
            mismatched_sources.append(f"{ds.name}: stored={ds.record_count} vs actual={actual_global}")
        if ds.last_successful_retrieval:
            ts = ds.last_successful_retrieval
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=datetime.timezone.utc)
            if (now - ts).total_seconds() > 86400 * 7:
                stale_sources.append(ds.name)

    checks.append({
        "check_id": "source_freshness",
        "label": "Data Source Freshness & Global Count Alignment",
        "status": "WARN" if (mismatched_sources or stale_sources) else "PASS",
        "details": (
            f"Count mismatches: {mismatched_sources or 'None'}; "
            f"Sources >7d since last retrieval: {stale_sources or 'None'}"
        ),
    })

    # 3. Duplicate Ingestion Attempts (News story overlap & legacy search duplicates)
    stocks = db.query(models.Stock).all()
    dup_news_total = 0
    for s in stocks:
        news_rows = db.query(models.FinancialNews).filter(models.FinancialNews.stock_id == s.id).all()
        if news_rows:
            prep = prepare_eligible_news(news_rows, stock=s, max_age_days=90, reference_now=now)
            dup_news_total += prep.get("duplicate_articles_collapsed", 0)
    search_anomalies = detect_legacy_search_anomalies(db)
    checks.append({
        "check_id": "duplicate_ingestion_attempts",
        "label": "Duplicate Ingestion & Search Anomalies",
        "status": "WARN" if (dup_news_total > 0 or search_anomalies["legacy_duplicate_pairs_count"] > 0 or search_anomalies["query_stock_mismatches_count"] > 0) else "PASS",
        "details": (
            f"Collapsed query-time duplicate news stories={dup_news_total}; "
            f"legacy duplicate search pairs={search_anomalies['legacy_duplicate_pairs_count']}; "
            f"legacy search-stock mismatches={search_anomalies['query_stock_mismatches_count']}"
        ),
        "anomalies": search_anomalies,
    })

    # 4. Missing Required Metadata (documents missing pages with SUCCESS or missing dates/years, undated news)
    false_success_docs = (
        db.query(func.count(models.FinancialDocument.id))
        .filter(
            models.FinancialDocument.extraction_status == "SUCCESS",
            models.FinancialDocument.page_count.is_(None),
        )
        .scalar()
        or 0
    )
    undated_news = (
        db.query(func.count(models.FinancialNews.id))
        .filter(models.FinancialNews.published_at.is_(None))
        .scalar()
        or 0
    )
    mislabeled_fy_docs = 0
    for d in db.query(models.FinancialDocument).all():
        if d.fiscal_year == "FY2022" and re.search(r"201[5-9]|201\d[-_/](?:1\d|20)", f"{d.title} {d.source_url}"):
            mislabeled_fy_docs += 1

    checks.append({
        "check_id": "missing_required_metadata",
        "label": "Metadata & Document Extraction Integrity",
        "status": "WARN" if (false_success_docs > 0 or mislabeled_fy_docs > 0 or undated_news > 0) else "PASS",
        "details": (
            f"Docs marked SUCCESS without page_count={false_success_docs}; "
            f"mislabeled historical FY2022 docs={mislabeled_fy_docs}; "
            f"undated news articles={undated_news}"
        ),
    })

    # 5. Invalid Financial Records
    invalid_metrics_cnt = (
        db.query(func.count(models.FinancialMetric.id))
        .filter(models.FinancialMetric.validation_status != "VALID")
        .scalar()
        or 0
    )
    checks.append({
        "check_id": "invalid_financial_records",
        "label": "Financial Metric Validation Status",
        "status": "WARN" if invalid_metrics_cnt > 0 else "PASS",
        "details": f"Non-VALID financial metrics flagged={invalid_metrics_cnt}",
    })

    # 6. Failed Ingestion Jobs
    failed_jobs_cnt = (
        db.query(func.count(models.IngestionJob.id))
        .filter(models.IngestionJob.status == "FAILED")
        .scalar()
        or 0
    )
    checks.append({
        "check_id": "failed_ingestion_jobs",
        "label": "Ingestion Job Reliability",
        "status": "WARN" if failed_jobs_cnt > 0 else "PASS",
        "details": f"Historical FAILED ingestion jobs={failed_jobs_cnt}",
    })

    # 7. Incomplete Financial & Market Coverage (financial statements apply strictly to EQUITY, not INDEX benchmarks)
    coverage_gaps: List[str] = []
    for s in stocks:
        inst_type = (getattr(s, "instrument_type", "EQUITY") or "EQUITY").upper()
        price_cnt = db.query(func.count(models.MarketPrice.id)).filter(models.MarketPrice.stock_id == s.id).scalar() or 0
        if price_cnt < 252:
            coverage_gaps.append(f"{s.ticker}: {price_cnt}/252 market sessions")
        if inst_type == "EQUITY":
            metric_cnt = db.query(func.count(models.FinancialMetric.id)).filter(models.FinancialMetric.stock_id == s.id).scalar() or 0
            if metric_cnt == 0:
                coverage_gaps.append(f"{s.ticker}: no financial statements")
    checks.append({
        "check_id": "incomplete_financial_coverage",
        "label": "Per-Stock Price & Statement Coverage",
        "status": "WARN" if coverage_gaps else "PASS",
        "details": "; ".join(coverage_gaps) if coverage_gaps else f"All {len(stocks)} tracked instruments meet price session and equity financial statement coverage criteria.",
    })

    # 8. Stale Research Results (methodology version lag vs current Wave C versions)
    current_versions = list(METHODOLOGY_VERSIONS.values())
    stale_results_cnt = (
        db.query(func.count(models.AgentResult.id))
        .filter(
            (models.AgentResult.methodology_version.is_(None))
            | (~models.AgentResult.methodology_version.in_(current_versions))
        )
        .scalar()
        or 0
    )
    checks.append({
        "check_id": "stale_research_results",
        "label": "Cached Research Methodology Currency",
        "status": "INFO" if stale_results_cnt > 0 else "PASS",
        "details": f"Historical/older-methodology AgentResult snapshots={stale_results_cnt} (auto-invalidated on live view, preserved for /history/{{id}} audit)",
    })

    # 9. Comprehensive Workflow Report Persistence & Linkage Integrity
    from backend.app.services.orchestration.pdf_export import (
        ReportPayloadError,
        validate_stored_consolidated_report,
    )

    wf_rows = db.query(models.WorkflowExecution).all()
    missing_payload_cnt = 0
    invalid_schema_cnt = 0
    specialist_only_cnt = 0
    broken_linkage_cnt = 0
    ownership_mismatch_cnt = 0
    duplicate_task_cnt = 0
    seen_task_ids: set[int] = set()
    for wf in wf_rows:
        if wf.research_task_id is not None:
            if wf.research_task_id in seen_task_ids:
                duplicate_task_cnt += 1
            seen_task_ids.add(wf.research_task_id)
        if wf.execution_status in ("COMPLETED", "PARTIAL"):
            if wf.consolidated_report is None or not getattr(wf, "is_report_persisted", True):
                missing_payload_cnt += 1
            elif isinstance(wf.consolidated_report, dict) and "agent_name" in wf.consolidated_report and "company_and_context" not in wf.consolidated_report:
                specialist_only_cnt += 1
            else:
                try:
                    validate_stored_consolidated_report(wf)
                except (ReportPayloadError, Exception):
                    invalid_schema_cnt += 1
        linked = wf.linked_result_ids or {}
        if isinstance(linked, dict):
            for rid in linked.values():
                if rid is not None:
                    res_row = db.query(models.AgentResult).filter(models.AgentResult.id == int(rid)).first()
                    if not res_row:
                        broken_linkage_cnt += 1
        if wf.research_task_id:
            task_row = db.query(models.ResearchTask).filter(models.ResearchTask.id == wf.research_task_id).first()
            if not task_row or task_row.user_id != wf.user_id or task_row.stock_id != wf.stock_id:
                ownership_mismatch_cnt += 1
            elif task_row.requested_agents and task_row.requested_agents != "COMPREHENSIVE_SUPERVISOR":
                specialist_only_cnt += 1

    wf_issues = (
        missing_payload_cnt
        + invalid_schema_cnt
        + specialist_only_cnt
        + broken_linkage_cnt
        + ownership_mismatch_cnt
        + duplicate_task_cnt
    )
    checks.append({
        "check_id": "comprehensive_workflow_integrity",
        "label": "Comprehensive Report Persistence & Linkage Integrity",
        "status": "FAIL" if wf_issues > 0 else "PASS",
        "details": (
            f"workflows={len(wf_rows)}, missing_report_payloads={missing_payload_cnt}, "
            f"incomplete_or_invalid_schemas={invalid_schema_cnt}, specialist_only_mismatches={specialist_only_cnt}, "
            f"broken_linked_results={broken_linkage_cnt}, ownership_mismatches={ownership_mismatch_cnt}, "
            f"duplicate_task_bindings={duplicate_task_cnt}"
        ),
    })

    # 10. Market & Index Data Freshness (EQUITY vs INDEX)
    idx_rows = db.query(models.Stock).filter(models.Stock.instrument_type == "INDEX").all()
    idx_stale_or_missing = []
    for ir in idx_rows:
        latest_idx_bar = (
            db.query(models.MarketPrice)
            .filter(models.MarketPrice.stock_id == ir.id)
            .order_by(models.MarketPrice.date.desc())
            .first()
        )
        if not latest_idx_bar or (now.date() - latest_idx_bar.date).days > 7:
            idx_stale_or_missing.append(ir.ticker)
    checks.append({
        "check_id": "market_index_freshness",
        "label": "Market Index Series Coverage & Freshness",
        "status": "INFO" if len(idx_rows) == 0 else ("WARN" if idx_stale_or_missing else "PASS"),
        "details": (
            f"Indices seeded={len(idx_rows)}; stale/missing(>7d)={idx_stale_or_missing or 'None'}"
        ),
    })

    # 11. Document Extraction Substance Quality (false SUCCESS guard)
    from backend.app.services.document_collector import evaluate_document_substantive_extraction

    all_docs = db.query(models.FinancialDocument).all()
    unsubstantive_success_docs = sum(
        1 for d in all_docs
        if str(d.extraction_status or "").upper() == "SUCCESS" and not evaluate_document_substantive_extraction(d)[0]
    )
    checks.append({
        "check_id": "document_extraction_quality",
        "label": "Corporate Filing Substantive Extraction Quality",
        "status": "WARN" if unsubstantive_success_docs > 0 else "PASS",
        "details": f"Total docs={len(all_docs)}, non-substantive SUCCESS docs={unsubstantive_success_docs}",
    })

    # 12. Multi-User Ownership & Instrument Isolation Invariants
    copilot_cross_user_leak = 0
    conv_owner = {c.id: c.user_id for c in db.query(models.AssistantConversation).all()}
    for m in db.query(models.AssistantMessage).all():
        if conv_owner.get(m.conversation_id) != m.user_id:
            copilot_cross_user_leak += 1
    index_contaminated_watchlist = (
        db.query(func.count(models.WatchlistItem.id))
        .join(models.Stock, models.WatchlistItem.stock_id == models.Stock.id)
        .filter(models.Stock.instrument_type != "EQUITY")
        .scalar()
        or 0
    )
    index_contaminated_workflows = (
        db.query(func.count(models.WorkflowExecution.id))
        .join(models.Stock, models.WorkflowExecution.stock_id == models.Stock.id)
        .filter(models.Stock.instrument_type != "EQUITY")
        .scalar()
        or 0
    )
    iso_issues = copilot_cross_user_leak + index_contaminated_watchlist + index_contaminated_workflows
    checks.append({
        "check_id": "isolation_invariants",
        "label": "Multi-User Ownership & Equity/Index Isolation",
        "status": "FAIL" if iso_issues > 0 else "PASS",
        "details": (
            f"copilot_owner_mismatches={copilot_cross_user_leak}, "
            f"index_watchlist_violations={index_contaminated_watchlist}, "
            f"index_workflow_violations={index_contaminated_workflows}"
        ),
    })

    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    return {
        "overall_status": "DEGRADED" if any(c["status"] == "FAIL" for c in checks) else ("ATTENTION" if any(c["status"] == "WARN" for c in checks) else "HEALTHY"),
        "checked_at": now.isoformat(),
        "duration_ms": duration_ms,
        "checks": checks,
    }

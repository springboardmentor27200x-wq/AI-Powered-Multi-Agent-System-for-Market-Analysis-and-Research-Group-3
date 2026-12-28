"""Research Results Persistence Service.

Manages durable storage and user-isolated retrieval of Research Tasks and Agent Results in PostgreSQL.
Enforces strict user ownership on authenticated queries while preserving legacy anonymous records.
"""

import datetime
import hashlib
import json
from threading import Lock
from types import SimpleNamespace
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import desc
from backend.app.db import models
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.schemas.agents import build_shared_agent_contract
from backend.app.services.news_collector import NewsCollector, classify_publisher
from backend.app.services.provider_governance import is_caller_authorized_for_gemini

METHODOLOGY_VERSIONS: Dict[str, str] = {
    "FUNDAMENTAL": "fund-v5-wave-d",
    "TECHNICAL": "tech-v4-wave-c",
    "NEWS_SENTIMENT": "news-v4-wave-c",
    "RISK": "risk-v5-wave-d",
}

PERIOD_DAYS_MAP: Dict[str, int] = {
    "1mo": 31,
    "3mo": 92,
    "6mo": 184,
    "1y": 380,
    "2y": 740,
    "5y": 1840,
}


def normalize_analysis_period(analysis_period: Optional[str]) -> str:
    cleaned = (analysis_period or "1y").strip().lower()
    return cleaned if cleaned else "1y"


def slice_prices_for_period(
    prices: List[models.MarketPrice],
    analysis_period: Optional[str] = "1y",
) -> List[models.MarketPrice]:
    """Slices chronologically ascending MarketPrice rows according to analysis_period."""
    if not prices:
        return []
    period = normalize_analysis_period(analysis_period)
    days = PERIOD_DAYS_MAP.get(period)
    if not days:
        return prices
    latest_date = prices[-1].date
    cutoff = latest_date - datetime.timedelta(days=days)
    return [p for p in prices if p.date >= cutoff]


def prepare_eligible_news(
    all_articles: List[Any],
    stock: Optional[Any] = None,
    max_age_days: Optional[int] = None,
    reference_now: Optional[datetime.datetime] = None,
) -> Dict[str, Any]:
    """
    Conservatively deduplicates collected news rows at query time (newest first) without altering
    DB rows, classifies publishers cleanly into eligible vs social-media exclusions, and optionally
    enforces company relevance, quote-stub exclusion, and documented recency cutoff (`published_at`).
    """
    seen_urls = set()
    seen_titles: Dict[str, List[tuple]] = {}
    unique_articles: List[Dict[str, Any]] = []
    eligible_articles: List[Dict[str, Any]] = []
    eligible_models: List[Any] = []

    now_utc = reference_now or datetime.datetime.now(datetime.timezone.utc)
    cutoff_dt = (now_utc - datetime.timedelta(days=max_age_days)) if max_age_days is not None else None
    excluded_social = 0
    excluded_irrelevant = 0
    excluded_outdated_or_undated = 0

    for a in all_articles:
        if NewsCollector.is_duplicate_story(
            seen_urls,
            seen_titles,
            getattr(a, "canonical_url", None),
            getattr(a, "url", None),
            getattr(a, "headline", None),
            getattr(a, "published_at", None),
            getattr(a, "retrieved_at", None),
        ):
            continue

        norm_url = NewsCollector.normalize_url(getattr(a, "canonical_url", None) or getattr(a, "url", None))
        pub_clean = (getattr(a, "publisher", None) or "Unknown").strip()
        cat = classify_publisher(pub_clean)
        pub_dt = getattr(a, "published_at", None)
        if pub_dt is not None and pub_dt.tzinfo is None:
            pub_dt = pub_dt.replace(tzinfo=datetime.timezone.utc)
        excerpt = getattr(a, "excerpt", None)
        item = {
            "id": a.id,
            "title": a.headline,
            "headline": a.headline,
            "publisher": pub_clean,
            "source_category": cat,
            "source_type": a.source_type,
            "published_at": pub_dt.isoformat() if pub_dt else None,
            "url": a.url,
            "canonical_url": norm_url or a.canonical_url or a.url,
            "summary": (excerpt or "")[:200],
            "excerpt": excerpt,
        }
        unique_articles.append(item)

        if cat == "SOCIAL_MEDIA":
            excluded_social += 1
            continue

        if stock is not None:
            combined = f"{a.headline or ''} {excerpt or ''}"
            if NewsCollector.is_quote_stub_article(a.headline, a.url) or not NewsCollector.is_relevant_article(combined, stock):
                excluded_irrelevant += 1
                continue

        if cutoff_dt is not None:
            # Never silently treat undated articles (`published_at is None`) as recently published
            if pub_dt is None or pub_dt < cutoff_dt or pub_dt > now_utc + datetime.timedelta(days=1):
                excluded_outdated_or_undated += 1
                continue

        eligible_articles.append(item)
        eligible_models.append(a)

    raw_cnt = len(all_articles)
    uniq_cnt = len(unique_articles)
    elig_cnt = len(eligible_articles)

    return {
        "total_collected_articles": raw_cnt,
        "unique_collected_articles": uniq_cnt,
        "eligible_articles_count": elig_cnt,
        "excluded_social_articles_count": excluded_social,
        "excluded_irrelevant_articles_count": excluded_irrelevant,
        "excluded_outdated_or_undated_count": excluded_outdated_or_undated,
        "duplicate_articles_collapsed": raw_cnt - uniq_cnt,
        "recency_window_days": max_age_days,
        "unique_articles": unique_articles,
        "eligible_articles": eligible_articles,
        "eligible_models": eligible_models,
    }


def _sha256_payload(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _max_ts(timestamps: List[Optional[datetime.datetime]]) -> datetime.datetime:
    valid = [t for t in timestamps if t is not None]
    if not valid:
        return datetime.datetime.now(datetime.timezone.utc)
    normalized = [
        t if t.tzinfo is not None else t.replace(tzinfo=datetime.timezone.utc)
        for t in valid
    ]
    return max(normalized)


class ResearchPersistenceService:
    """Handles persistence, input freshness validation, and user-isolated retrieval of agent executions."""

    def __init__(self):
        self._locks_guard = Lock()
        self._exec_locks: Dict[Tuple[Any, ...], Lock] = {}

    def get_execution_lock(
        self,
        stock_id: int,
        agent_name: str,
        user_id: Optional[int],
        analysis_period: str = "1y",
    ) -> Lock:
        """Returns a deterministic per-(stock, agent, user, period) lock to serialize concurrent runs."""
        key = (stock_id, agent_name.upper(), user_id, normalize_analysis_period(analysis_period))
        with self._locks_guard:
            if key not in self._exec_locks:
                self._exec_locks[key] = Lock()
            return self._exec_locks[key]

    def get_methodology_version(self, agent_name: str) -> str:
        return METHODOLOGY_VERSIONS.get(agent_name.upper(), "v1")

    @staticmethod
    def _clone_stock_dto(s: models.Stock) -> SimpleNamespace:
        return SimpleNamespace(
            id=s.id,
            ticker=s.ticker,
            name=s.name,
            exchange=s.exchange,
            sector=s.sector,
        )

    @staticmethod
    def _clone_metric_dto(m: models.FinancialMetric) -> SimpleNamespace:
        return SimpleNamespace(
            id=m.id,
            metric_name=m.metric_name,
            metric_value=m.metric_value,
            period_end=m.period_end,
            period_type=m.period_type,
            reporting_basis=m.reporting_basis,
            unit=m.unit,
            currency=m.currency,
            validation_status=m.validation_status,
            source_name=getattr(m, "source_name", None),
            source_url=getattr(m, "source_url", None),
            retrieved_at=m.retrieved_at,
        )

    @staticmethod
    def _clone_price_dto(p: models.MarketPrice) -> SimpleNamespace:
        return SimpleNamespace(
            id=p.id,
            date=p.date,
            open=p.open,
            high=p.high,
            low=p.low,
            close=p.close,
            adj_close=p.adj_close,
            volume=p.volume,
            source=getattr(p, "source", None),
            retrieved_at=p.retrieved_at,
        )

    @staticmethod
    def _clone_news_dto(n: models.FinancialNews) -> SimpleNamespace:
        return SimpleNamespace(
            id=n.id,
            headline=n.headline,
            publisher=n.publisher,
            url=n.url,
            canonical_url=n.canonical_url,
            published_at=n.published_at,
            retrieved_at=n.retrieved_at,
            source_type=n.source_type,
            source_name=getattr(n, "source_name", None),
            excerpt=n.excerpt,
        )

    def _query_bundle_from_session(
        self,
        snap_db: Session,
        stock_id: int,
        agent_upper: str,
        period: str,
    ) -> Dict[str, Any]:
        """Reads all inputs needed for `agent_upper` once inside a consistent snapshot and copies them to immutable DTOs."""
        stock_row = snap_db.query(models.Stock).filter(models.Stock.id == stock_id).first()
        if not stock_row:
            raise ValueError(f"Stock with ID {stock_id} not found.")
        stock_dto = self._clone_stock_dto(stock_row)

        bundle: Dict[str, Any] = {
            "agent": agent_upper,
            "period": period,
            "stock": stock_dto,
        }

        if agent_upper in ("FUNDAMENTAL", "RISK"):
            metrics_rows = (
                snap_db.query(models.FinancialMetric)
                .filter(models.FinancialMetric.stock_id == stock_id)
                .order_by(
                    models.FinancialMetric.period_type.asc(),
                    models.FinancialMetric.period_end.asc(),
                    models.FinancialMetric.metric_name.asc(),
                    models.FinancialMetric.reporting_basis.asc(),
                )
                .all()
            )
            bundle["metrics"] = [self._clone_metric_dto(m) for m in metrics_rows]
            doc_rows = (
                snap_db.query(models.FinancialDocument)
                .filter(models.FinancialDocument.stock_id == stock_id)
                .order_by(desc(models.FinancialDocument.retrieved_at))
                .limit(5)
                .all()
            )
            bundle["doc_sources"] = [
                f"{d.source_name}: {d.title}" + (f" ({d.source_url})" if d.source_url and d.extraction_status != "UNAVAILABLE" else "")
                for d in doc_rows
            ]

        if agent_upper in ("FUNDAMENTAL", "TECHNICAL", "RISK"):
            price_rows = (
                snap_db.query(models.MarketPrice)
                .filter(models.MarketPrice.stock_id == stock_id)
                .order_by(models.MarketPrice.date.asc(), models.MarketPrice.id.asc())
                .all()
            )
            all_prices = [self._clone_price_dto(p) for p in price_rows]
            bundle["all_prices"] = all_prices
            bundle["sliced_prices"] = slice_prices_for_period(all_prices, period)
            bundle["latest_price"] = all_prices[-1] if all_prices else None

        if agent_upper in ("NEWS_SENTIMENT", "RISK"):
            news_rows = (
                snap_db.query(models.FinancialNews)
                .filter(models.FinancialNews.stock_id == stock_id)
                .order_by(desc(models.FinancialNews.published_at), desc(models.FinancialNews.id))
                .all()
            )
            all_news = [self._clone_news_dto(n) for n in news_rows]
            bundle["all_news"] = all_news
            bundle["news_prep"] = prepare_eligible_news(all_news, stock=stock_dto, max_age_days=90)

        # Build deduplicated stored evidence references (never invented URLs)
        ev_refs: List[str] = []
        if bundle.get("metrics"):
            for m in bundle["metrics"]:
                s_lbl = m.source_name or "financial_metrics"
                if m.source_url:
                    s_lbl = f"{s_lbl} ({m.source_url})"
                if s_lbl not in ev_refs:
                    ev_refs.append(s_lbl)
        for doc_ref in bundle.get("doc_sources") or []:
            if doc_ref not in ev_refs and len(ev_refs) < 5:
                ev_refs.append(doc_ref)
        if bundle.get("sliced_prices"):
            p_sources = sorted({str(p.source or "Source unavailable") for p in bundle["sliced_prices"]})
            d0 = bundle["sliced_prices"][0].date.isoformat()
            d1 = bundle["sliced_prices"][-1].date.isoformat()
            ev_refs.append(f"Stored Market OHLCV ({', '.join(p_sources)}: {d0} to {d1}, {len(bundle['sliced_prices'])} sessions)")
        if bundle.get("news_prep"):
            prep_e = bundle["news_prep"].get("eligible_articles") or []
            n_pubs = []
            for item in prep_e[:10]:
                pub_lbl = item.get("publisher") or "News Source"
                if pub_lbl not in n_pubs:
                    n_pubs.append(pub_lbl)
            if n_pubs:
                ev_refs.append(f"Stored Financial News Publishers ({', '.join(n_pubs[:6])})")
        bundle["evidence_sources"] = ev_refs
        return self._finalize_bundle_hashes(bundle, agent_upper, period)

    @staticmethod
    def _finalize_bundle_hashes(bundle: Dict[str, Any], agent_upper: str, period: str) -> Dict[str, Any]:
        """Computes content-addressed SHA-256 hashes strictly from frozen DTOs already inside `bundle`."""
        if agent_upper in ("FUNDAMENTAL", "RISK"):
            metrics = bundle["metrics"]
            latest_price = bundle["latest_price"]
            metric_sig = [
                [
                    m.metric_name,
                    str(m.metric_value),
                    m.period_end.isoformat() if m.period_end else None,
                    m.period_type,
                    m.reporting_basis,
                    m.unit,
                    m.currency,
                    m.validation_status,
                ]
                for m in metrics
            ]
            price_sig = (
                [latest_price.date.isoformat(), str(latest_price.close)]
                if latest_price
                else None
            )
            fund_ver = _sha256_payload({"agent": "FUNDAMENTAL", "metrics": metric_sig, "latest_price": price_sig})
            fund_ts = _max_ts(
                [m.retrieved_at for m in metrics]
                + ([latest_price.retrieved_at] if latest_price else [])
            )
            bundle["fundamental_version"] = fund_ver
            bundle["fundamental_ts"] = fund_ts

        if agent_upper in ("TECHNICAL", "RISK"):
            sliced = bundle["sliced_prices"]
            price_sig = [
                [
                    p.date.isoformat(),
                    str(p.open),
                    str(p.high),
                    str(p.low),
                    str(p.close),
                    str(p.adj_close),
                    int(p.volume),
                ]
                for p in sliced
            ]
            tech_ver = _sha256_payload({"agent": "TECHNICAL", "period": period, "prices": price_sig})
            tech_ts = _max_ts([p.retrieved_at for p in sliced])
            bundle["technical_version"] = tech_ver
            bundle["technical_ts"] = tech_ts

        if agent_upper in ("NEWS_SENTIMENT", "RISK"):
            prep = bundle["news_prep"]
            eligible = prep["eligible_articles"]
            news_sig = [
                [
                    item["canonical_url"],
                    NewsCollector.normalize_headline(item["headline"]),
                    item["published_at"],
                    item["publisher"],
                    item["excerpt"],
                ]
                for item in eligible
            ]
            news_ver = _sha256_payload({
                "agent": "NEWS_SENTIMENT",
                "eligible_news": news_sig,
                "insufficient_recent_coverage": prep.get("eligible_articles_count", 0) < 3,
            })
            news_ts = _max_ts([m.retrieved_at for m in prep["eligible_models"]])
            bundle["news_version"] = news_ver
            bundle["news_ts"] = news_ts

        if agent_upper == "FUNDAMENTAL":
            bundle["input_version"] = bundle["fundamental_version"]
            bundle["input_ts"] = bundle["fundamental_ts"]
        elif agent_upper == "TECHNICAL":
            bundle["input_version"] = bundle["technical_version"]
            bundle["input_ts"] = bundle["technical_ts"]
        elif agent_upper == "NEWS_SENTIMENT":
            bundle["input_version"] = bundle["news_version"]
            bundle["input_ts"] = bundle["news_ts"]
        elif agent_upper == "RISK":
            trailing_52w = (bundle.get("all_prices") or [])[-252:]
            sig_52w = [[p.date.isoformat(), str(p.adj_close), str(p.close)] for p in trailing_52w]
            bundle["input_version"] = _sha256_payload(
                {
                    "agent": "RISK",
                    "period": period,
                    "tech": bundle["technical_version"],
                    "fund": bundle["fundamental_version"],
                    "news": bundle["news_version"],
                    "trailing_52w": sig_52w,
                    "peer_methodologies": {
                        "FUNDAMENTAL": METHODOLOGY_VERSIONS["FUNDAMENTAL"],
                        "TECHNICAL": METHODOLOGY_VERSIONS["TECHNICAL"],
                        "NEWS_SENTIMENT": METHODOLOGY_VERSIONS["NEWS_SENTIMENT"],
                    },
                }
            )
            bundle["input_ts"] = _max_ts([bundle["technical_ts"], bundle["fundamental_ts"], bundle["news_ts"]])

        return bundle

    @staticmethod
    def _build_evidence_sources(bundle: Dict[str, Any]) -> List[str]:
        ev_refs: List[str] = []
        if bundle.get("metrics"):
            for m in bundle["metrics"]:
                s_lbl = m.source_name or "financial_metrics"
                if m.source_url:
                    s_lbl = f"{s_lbl} ({m.source_url})"
                if s_lbl not in ev_refs:
                    ev_refs.append(s_lbl)
        for doc_ref in bundle.get("doc_sources") or []:
            if doc_ref not in ev_refs and len(ev_refs) < 5:
                ev_refs.append(doc_ref)
        if bundle.get("sliced_prices"):
            p_sources = sorted({str(p.source or "Source unavailable") for p in bundle["sliced_prices"]})
            d0 = bundle["sliced_prices"][0].date.isoformat()
            d1 = bundle["sliced_prices"][-1].date.isoformat()
            ev_refs.append(f"Stored Market OHLCV ({', '.join(p_sources)}: {d0} to {d1}, {len(bundle['sliced_prices'])} sessions)")
        if bundle.get("news_prep"):
            prep_e = bundle["news_prep"].get("eligible_articles") or []
            n_pubs = []
            for item in prep_e[:10]:
                pub_lbl = item.get("publisher") or "News Source"
                if pub_lbl not in n_pubs:
                    n_pubs.append(pub_lbl)
            if n_pubs:
                ev_refs.append(f"Stored Financial News Publishers ({', '.join(n_pubs[:6])})")
        return ev_refs

    def capture_comprehensive_workflow_snapshot(
        self,
        db: Session,
        stock_id: int,
        analysis_period: Optional[str] = "1y",
    ) -> Dict[str, Any]:
        """
        Captures a single consistent workflow-level REPEATABLE READ PostgreSQL snapshot covering
        all specialist inputs, closes the snapshot connection before any external LLM calls, and
        derives immutable per-agent DTO bundles and content-addressed SHA-256 fingerprints.
        """
        period = normalize_analysis_period(analysis_period)
        capture_time = datetime.datetime.now(datetime.timezone.utc)

        def _read_all(snap_db: Session) -> Dict[str, Any]:
            master = self._query_bundle_from_session(snap_db, stock_id, "RISK", period)
            doc_models = (
                snap_db.query(models.FinancialDocument)
                .filter(models.FinancialDocument.stock_id == stock_id)
                .order_by(desc(models.FinancialDocument.retrieved_at), desc(models.FinancialDocument.id))
                .all()
            )
            master["raw_doc_rows"] = [
                {
                    "id": d.id,
                    "document_type": d.document_type,
                    "title": d.title,
                    "fiscal_year": d.fiscal_year,
                    "reporting_period": getattr(d, "reporting_period", None),
                    "published_at": d.publication_date.isoformat() if d.publication_date else None,
                    "source_url": d.source_url,
                    "extraction_status": d.extraction_status,
                    "page_count": d.page_count,
                    "extracted_summary": d.extracted_summary,
                }
                for d in doc_models
            ]
            ds_rows = snap_db.query(models.DataSource).order_by(models.DataSource.name.asc()).all()
            freshness_info = {
                ds.name: {
                    "status": ds.status,
                    "last_successful_retrieval": ds.last_successful_retrieval.isoformat() if ds.last_successful_retrieval else None,
                    "last_failed_retrieval": ds.last_failed_retrieval.isoformat() if getattr(ds, "last_failed_retrieval", None) else None,
                }
                for ds in ds_rows
            }
            return master, freshness_info

        has_uncommitted = bool(db.new or db.dirty or db.deleted)
        bind = db.get_bind()
        if not has_uncommitted and bind is not None and bind.dialect.name == "postgresql":
            with bind.connect().execution_options(isolation_level="REPEATABLE READ") as snap_conn:
                snap_db = Session(bind=snap_conn)
                try:
                    master, freshness_info = _read_all(snap_db)
                finally:
                    snap_db.close()
        else:
            master, freshness_info = _read_all(db)

        stock_dto = master["stock"]
        all_prices = master.get("all_prices") or []
        sliced_prices = master.get("sliced_prices") or []
        latest_price = master.get("latest_price")
        metrics = master.get("metrics") or []
        doc_sources = master.get("doc_sources") or []
        all_news = master.get("all_news") or []
        news_prep = master.get("news_prep") or {}

        fund_bundle: Dict[str, Any] = {
            "agent": "FUNDAMENTAL",
            "period": period,
            "stock": stock_dto,
            "metrics": metrics,
            "doc_sources": doc_sources,
            "all_prices": all_prices,
            "sliced_prices": sliced_prices,
            "latest_price": latest_price,
        }
        fund_bundle["evidence_sources"] = self._build_evidence_sources(fund_bundle)
        self._finalize_bundle_hashes(fund_bundle, "FUNDAMENTAL", period)

        tech_bundle: Dict[str, Any] = {
            "agent": "TECHNICAL",
            "period": period,
            "stock": stock_dto,
            "all_prices": all_prices,
            "sliced_prices": sliced_prices,
            "latest_price": latest_price,
        }
        tech_bundle["evidence_sources"] = self._build_evidence_sources(tech_bundle)
        self._finalize_bundle_hashes(tech_bundle, "TECHNICAL", period)

        news_bundle: Dict[str, Any] = {
            "agent": "NEWS_SENTIMENT",
            "period": period,
            "stock": stock_dto,
            "all_news": all_news,
            "news_prep": news_prep,
        }
        news_bundle["evidence_sources"] = self._build_evidence_sources(news_bundle)
        self._finalize_bundle_hashes(news_bundle, "NEWS_SENTIMENT", period)

        risk_bundle = dict(master)
        agent_bundles = {
            "FUNDAMENTAL": fund_bundle,
            "TECHNICAL": tech_bundle,
            "NEWS_SENTIMENT": news_bundle,
            "RISK": risk_bundle,
        }
        agent_fingerprints = {
            "FUNDAMENTAL": fund_bundle["input_version"],
            "TECHNICAL": tech_bundle["input_version"],
            "NEWS_SENTIMENT": news_bundle["input_version"],
            "RISK": risk_bundle["input_version"],
        }
        workflow_snapshot_id = _sha256_payload({
            "stock_id": stock_id,
            "period": period,
            "agent_fingerprints": agent_fingerprints,
        })

        def _extract_attr(obj: Any, key: str, default: Any = None) -> Any:
            return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)

        # Build explicit source provenance so Supervisor synthesis & UI accurately separate
        # stored URLs/metadata placeholders from substantively extracted content and actual metrics.
        metric_periods: List[Dict[str, Any]] = []
        seen_period_keys = set()
        for m in metrics:
            stype = _extract_attr(m, "period_type") or _extract_attr(m, "statement_type")
            rper = _extract_attr(m, "reporting_period")
            rbasis = _extract_attr(m, "reporting_basis")
            rscope = _extract_attr(m, "reporting_scope")
            msrc = _extract_attr(m, "source_name") or _extract_attr(m, "source")
            pend = _extract_attr(m, "period_end") or _extract_attr(m, "period_ending")
            pend_iso = pend.isoformat() if hasattr(pend, "isoformat") else (str(pend) if pend else None)
            pkey = (stype, rper, rbasis, rscope, msrc, pend_iso)
            if pkey not in seen_period_keys:
                seen_period_keys.add(pkey)
                metric_periods.append({
                    "period_type": stype,
                    "reporting_period": rper or pend_iso,
                    "reporting_basis": rbasis,
                    "currency": _extract_attr(m, "currency"),
                    "units": _extract_attr(m, "unit") or _extract_attr(m, "units"),
                    "source": msrc,
                    "period_end": pend_iso,
                })

        raw_doc_rows = master.get("raw_doc_rows") or []
        documents_inventory: List[Dict[str, Any]] = []
        for d in raw_doc_rows:
            doc_id = _extract_attr(d, "id")
            ext_status = (_extract_attr(d, "extraction_status") or "UNAVAILABLE").upper()
            summary_txt = str(_extract_attr(d, "extracted_summary") or "").strip()
            page_cnt = _extract_attr(d, "page_count")
            is_substantive = (ext_status in ("SUCCESS", "PARTIAL")) and (
                (page_cnt is not None and int(page_cnt) > 0) or len(summary_txt) >= 150
            )
            pub_dt = _extract_attr(d, "published_at")
            pub_iso = pub_dt.isoformat() if hasattr(pub_dt, "isoformat") else (str(pub_dt) if pub_dt else None)
            documents_inventory.append({
                "id": doc_id,
                "evidence_id": f"doc:{doc_id}" if doc_id is not None else None,
                "document_type": _extract_attr(d, "document_type"),
                "title": _extract_attr(d, "title"),
                "fiscal_year": _extract_attr(d, "fiscal_year"),
                "reporting_period": _extract_attr(d, "reporting_period"),
                "published_at": pub_iso,
                "source_url": _extract_attr(d, "source_url"),
                "extraction_status": ext_status,
                "page_count": page_cnt,
                "extracted_summary_len": len(summary_txt),
                "is_substantive_extraction": is_substantive,
                "content_classification": (
                    "SUBSTANTIVE_EXTRACTION"
                    if is_substantive
                    else ("METADATA_PLACEHOLDER" if ext_status in ("SUCCESS", "PARTIAL") else ext_status)
                ),
            })

        eligible_list = news_prep.get("eligible_articles") or []
        analyzed_news_inventory: List[Dict[str, Any]] = []
        for n in eligible_list[:15]:
            nid = _extract_attr(n, "id")
            npub = _extract_attr(n, "published_at")
            npub_iso = npub.isoformat() if hasattr(npub, "isoformat") else (str(npub) if npub else None)
            analyzed_news_inventory.append({
                "id": nid,
                "evidence_id": f"article:{nid}" if nid is not None else None,
                "headline": _extract_attr(n, "headline"),
                "excerpt": _extract_attr(n, "excerpt") or _extract_attr(n, "summary"),
                "source_name": _extract_attr(n, "publisher") or _extract_attr(n, "source_name"),
                "source_url": _extract_attr(n, "url") or _extract_attr(n, "source_url"),
                "published_at": npub_iso,
            })

        earliest_price_dt = all_prices[0].date.isoformat() if all_prices and getattr(all_prices[0], "date", None) else None
        latest_price_dt = latest_price.date.isoformat() if latest_price and getattr(latest_price, "date", None) else None

        source_provenance = {
            "financial_metrics_sources": {
                "metrics_row_count": len(metrics),
                "periods": metric_periods[:16],
                "source_names": sorted({str(m.source_name) for m in metrics if getattr(m, "source_name", None)}),
            },
            "market_price_meta": {
                "source": getattr(latest_price, "source", None) if latest_price else "yfinance",
                "earliest_date": earliest_price_dt,
                "latest_date": latest_price_dt,
                "all_prices_count": len(all_prices),
                "sliced_prices_count": len(sliced_prices),
                "analysis_period": period,
            },
            "documents_inventory": documents_inventory,
            "analyzed_news_inventory": analyzed_news_inventory,
            "news_funnel": {
                "raw_collected": news_prep.get("total_collected_articles", len(all_news)),
                "unique_collected": news_prep.get("unique_collected_articles", 0),
                "eligible_recent": news_prep.get("eligible_articles_count", 0),
                "analyzed_count": len(analyzed_news_inventory),
            },
        }

        return {
            "workflow_input_snapshot_id": workflow_snapshot_id,
            "snapshot_capture_time": capture_time.isoformat(),
            "stock_identity": {
                "id": stock_dto.id,
                "ticker": stock_dto.ticker,
                "company_name": stock_dto.name,
                "exchange": stock_dto.exchange,
                "sector": stock_dto.sector,
                "latest_price": float(latest_price.close) if latest_price else None,
                "latest_price_date": latest_price.date.isoformat() if latest_price else None,
            },
            "analysis_period": period,
            "data_freshness": freshness_info,
            "agent_input_fingerprints": agent_fingerprints,
            "agent_bundles": agent_bundles,
            "source_provenance": source_provenance,
            "dataset_counts": {
                "metrics_count": len(metrics),
                "documents_count": len(doc_sources),
                "all_prices_count": len(all_prices),
                "sliced_prices_count": len(sliced_prices),
                "all_news_count": len(all_news),
                "eligible_news_count": news_prep.get("eligible_articles_count", 0),
            },
        }

    def capture_input_bundle(
        self,
        db: Session,
        stock_id: int,
        agent_name: str,
        analysis_period: Optional[str] = "1y",
    ) -> Dict[str, Any]:
        """
        Captures an atomic, immutable in-memory input bundle and matching SHA-256 `input_version`.
        Uses a short dedicated REPEATABLE READ snapshot transaction on PostgreSQL (released before
        any LLM network request runs) so concurrent ingestion cannot create snapshot skew.
        """
        agent_upper = agent_name.upper()
        if agent_upper not in ("FUNDAMENTAL", "TECHNICAL", "NEWS_SENTIMENT", "RISK"):
            raise ValueError(f"Unsupported agent_name for snapshot computation: {agent_name}")
        period = normalize_analysis_period(analysis_period)

        has_uncommitted = bool(db.new or db.dirty or db.deleted)
        bind = db.get_bind()
        if not has_uncommitted and bind is not None and bind.dialect.name == "postgresql":
            with bind.connect().execution_options(isolation_level="REPEATABLE READ") as snap_conn:
                snap_db = Session(bind=snap_conn)
                try:
                    return self._query_bundle_from_session(snap_db, stock_id, agent_upper, period)
                finally:
                    snap_db.close()

        return self._query_bundle_from_session(db, stock_id, agent_upper, period)

    def compute_input_snapshot(
        self,
        db: Session,
        stock_id: int,
        agent_name: str,
        analysis_period: Optional[str] = "1y",
    ) -> Tuple[str, datetime.datetime]:
        """
        Computes a content-based SHA-256 input fingerprint and latest data timestamp
        strictly scoped to the analytical dependencies of `agent_name`.
        """
        bundle = self.capture_input_bundle(db, stock_id, agent_name, analysis_period)
        return bundle["input_version"], bundle["input_ts"]

    def save_agent_result(
        self,
        db: Session,
        stock_id: int,
        agent_name: str,
        result_data: Dict[str, Any],
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
        duration_ms: Optional[int] = None,
        input_version: Optional[str] = None,
        methodology_version: Optional[str] = None,
        analysis_period: str = "1y",
        input_data_timestamp: Optional[datetime.datetime] = None,
        parent_research_task_id: Optional[int] = None,
    ) -> models.AgentResult:
        """Persists an agent analysis execution in PostgreSQL scoped to the owning user."""
        now = datetime.datetime.now(datetime.timezone.utc)
        period_norm = normalize_analysis_period(analysis_period)
        agent_upper = agent_name.upper()
        meth_ver = methodology_version or self.get_methodology_version(agent_upper)

        task = None
        if parent_research_task_id is not None:
            task = (
                db.query(models.ResearchTask)
                .filter(models.ResearchTask.id == parent_research_task_id)
                .first()
            )

        if task is None:
            # 1. Reuse active research task for the same user, stock, and period within 1 hour
            task_query = db.query(models.ResearchTask).filter(
                models.ResearchTask.stock_id == stock_id,
                models.ResearchTask.status == "COMPLETED",
                models.ResearchTask.analysis_period == period_norm,
            )
            if user_id is not None:
                task_query = task_query.filter(models.ResearchTask.user_id == user_id)
            else:
                task_query = task_query.filter(models.ResearchTask.user_id.is_(None))

            task = task_query.order_by(desc(models.ResearchTask.created_at)).first()

            if not task or (now - task.created_at).total_seconds() > 3600:
                task = models.ResearchTask(
                    stock_id=stock_id,
                    user_id=user_id,
                    session_id=session_id,
                    analysis_period=period_norm,
                    requested_agents=agent_upper,
                    status="COMPLETED",
                    created_at=now,
                    started_at=now,
                    completed_at=now
                )
                db.add(task)
                db.commit()
                db.refresh(task)

        interp = (
            result_data.get("interpretation")
            or result_data.get("sentiment_analysis")
            or result_data.get("risk_report")
            or {}
        )
        ai_available = interp.get("ai_available", False)
        model_name = interp.get("model_name") or interp.get("model_used")
        sources = interp.get("source_references", [])
        limitations = interp.get("limitations", [])

        if agent_upper == "NEWS_SENTIMENT":
            metrics = {
                "total_collected_articles": result_data.get("total_collected_articles", 0),
                "unique_collected_articles": result_data.get("unique_collected_articles", 0),
                "eligible_articles_count": result_data.get("eligible_articles_count", 0),
                "analyzed_articles_count": result_data.get("analyzed_articles_count", 0),
                "sentiment_score": interp.get("sentiment_score"),
                "overall_sentiment": interp.get("overall_sentiment"),
                "sentiment_distribution": interp.get("sentiment_distribution"),
            }
        else:
            metrics = (
                result_data.get("computed_ratios")
                or result_data.get("latest_indicators")
                or result_data.get("quantitative_risk")
                or {}
            )

        agent_res = models.AgentResult(
            research_task_id=task.id,
            stock_id=stock_id,
            agent_name=agent_upper,
            status="COMPLETED",
            calculated_metrics=metrics,
            analysis_output=result_data,
            source_references=sources if isinstance(sources, list) else [str(sources)],
            limitations=limitations if isinstance(limitations, list) else [str(limitations)],
            ai_available=bool(ai_available),
            model_name=str(model_name) if model_name else None,
            input_data_timestamp=input_data_timestamp or now,
            input_version=input_version,
            methodology_version=meth_ver,
            analysis_period=period_norm,
            created_at=now,
            completed_at=now,
            execution_duration_ms=duration_ms or 500
        )
        db.add(agent_res)
        db.commit()
        db.refresh(agent_res)
        logger.info(
            f"Persisted AgentResult ID={agent_res.id} agent={agent_upper} stock_id={stock_id} user_id={user_id} period={period_norm}"
        )
        return agent_res

    def get_latest_agent_result(
        self,
        db: Session,
        stock_id: int,
        agent_name: str,
        user_id: Optional[int] = None,
        analysis_period: Optional[str] = "1y",
        methodology_version: Optional[str] = None,
        input_version: Optional[str] = None,
    ) -> Optional[models.AgentResult]:
        """
        Fetches the latest stored execution result strictly owned by `user_id` AND validated
        against matching analysis_period, methodology_version, and input_version.
        """
        agent_upper = agent_name.upper()
        period_norm = normalize_analysis_period(analysis_period)
        meth_ver = methodology_version or self.get_methodology_version(agent_upper)
        if input_version is None:
            input_version, _ = self.compute_input_snapshot(db, stock_id, agent_upper, period_norm)

        query = (
            db.query(models.AgentResult)
            .join(models.ResearchTask, models.AgentResult.research_task_id == models.ResearchTask.id)
            .filter(
                models.AgentResult.stock_id == stock_id,
                models.AgentResult.agent_name == agent_upper,
                models.AgentResult.analysis_period == period_norm,
                models.AgentResult.methodology_version == meth_ver,
                models.AgentResult.input_version == input_version,
            )
        )
        if user_id is not None:
            query = query.filter(models.ResearchTask.user_id == user_id)
        else:
            query = query.filter(models.ResearchTask.user_id.is_(None))

        return query.order_by(desc(models.AgentResult.created_at), desc(models.AgentResult.id)).first()

    @staticmethod
    def _format_cached_payload(cached: models.AgentResult) -> Dict[str, Any]:
        output = dict(cached.analysis_output)
        output["is_persisted_result"] = True
        output["cache_reused"] = True
        output["persisted_result_id"] = cached.id
        output["persisted_at"] = cached.created_at.isoformat() if cached.created_at else None
        output["input_version"] = cached.input_version
        output["methodology_version"] = cached.methodology_version
        output["analysis_period"] = cached.analysis_period or output.get("analysis_period") or "1y"
        if cached.input_data_timestamp:
            output["input_data_timestamp"] = cached.input_data_timestamp.isoformat()
        return output

    @staticmethod
    def _overlay_live_news_collection_metadata(
        payload: Dict[str, Any],
        bundle: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Refreshes live collection metadata (raw, unique, eligible, social excluded, duplicates)
        when serving an active NEWS_SENTIMENT response without re-running Gemini or altering
        the immutable persisted AgentResult row.
        """
        prep = bundle.get("news_prep") or {}
        if not prep:
            return payload

        result = dict(payload)
        if "historical_snapshot_stats" not in result:
            result["historical_snapshot_stats"] = {
                "total_collected_articles": payload.get("total_collected_articles", 0),
                "unique_collected_articles": payload.get("unique_collected_articles", 0),
                "eligible_articles_count": payload.get("eligible_articles_count", 0),
                "analyzed_articles_count": payload.get("analyzed_articles_count", 0),
                "excluded_social_articles_count": payload.get("excluded_social_articles_count", 0),
                "excluded_irrelevant_articles_count": payload.get("excluded_irrelevant_articles_count", 0),
                "excluded_outdated_or_undated_count": payload.get("excluded_outdated_or_undated_count", 0),
                "duplicate_articles_collapsed": payload.get("duplicate_articles_collapsed", 0),
            }

        live_stats = {
            "total_collected_articles": prep["total_collected_articles"],
            "unique_collected_articles": prep["unique_collected_articles"],
            "eligible_articles_count": prep["eligible_articles_count"],
            "excluded_social_articles_count": prep.get("excluded_social_articles_count", 0),
            "excluded_irrelevant_articles_count": prep.get("excluded_irrelevant_articles_count", 0),
            "excluded_outdated_or_undated_count": prep.get("excluded_outdated_or_undated_count", 0),
            "duplicate_articles_collapsed": prep.get("duplicate_articles_collapsed", 0),
            "analyzed_articles_count": result.get("analyzed_articles_count", 0),
        }
        result["live_collection_stats"] = live_stats
        result["total_collected_articles"] = live_stats["total_collected_articles"]
        result["unique_collected_articles"] = live_stats["unique_collected_articles"]
        result["eligible_articles_count"] = live_stats["eligible_articles_count"]
        result["excluded_social_articles_count"] = live_stats["excluded_social_articles_count"]
        result["excluded_irrelevant_articles_count"] = live_stats["excluded_irrelevant_articles_count"]
        result["excluded_outdated_or_undated_count"] = live_stats["excluded_outdated_or_undated_count"]
        result["duplicate_articles_collapsed"] = live_stats["duplicate_articles_collapsed"]
        return result

    def execute_with_freshness_cache(
        self,
        db: Session,
        stock_id: int,
        agent_name: str,
        user_id: Optional[int],
        session_id: Optional[str],
        analysis_period: Optional[str],
        force_refresh: bool,
        compute_fn,
        skip_persist_if_insufficient: bool = False,
        pre_captured_bundle: Optional[Dict[str, Any]] = None,
        parent_research_task_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Shared cache-freshness and concurrency coordinator for research agents.
        Captures an atomic input bundle and matching input_version before analysis,
        serializes concurrent runs per (stock, agent, user, period) within the worker process,
        never serves stale cache when inputs or methodology change, and never falls back
        to stale cache if recomputation fails.
        """
        agent_upper = agent_name.upper()
        period_norm = normalize_analysis_period(analysis_period)
        meth_ver = self.get_methodology_version(agent_upper)

        if not force_refresh:
            pre_bundle = pre_captured_bundle if pre_captured_bundle is not None else self.capture_input_bundle(db, stock_id, agent_upper, period_norm)
            cached = self.get_latest_agent_result(
                db,
                stock_id,
                agent_upper,
                user_id=user_id,
                analysis_period=period_norm,
                methodology_version=meth_ver,
                input_version=pre_bundle["input_version"],
            )
            caller_ai_eligible = bool(getattr(settings, "GEMINI_ENABLED", True) and is_caller_authorized_for_gemini()[0])
            if cached and (not getattr(cached, "ai_available", False)) and caller_ai_eligible:
                cached = None
            if cached and cached.analysis_output:
                formatted = self._format_cached_payload(cached)
                if agent_upper == "NEWS_SENTIMENT":
                    formatted = self._overlay_live_news_collection_metadata(formatted, pre_bundle)
                if not formatted.get("error"):
                    formatted["agent_contract"] = build_shared_agent_contract(
                        agent_upper,
                        formatted,
                        analysis_period=period_norm,
                        input_snapshot_id=formatted.get("input_version"),
                        methodology_version=formatted.get("methodology_version"),
                    )
                return formatted

        lock = self.get_execution_lock(stock_id, agent_upper, user_id, period_norm)
        with lock:
            if not force_refresh:
                db.expire_all()
            bundle = pre_captured_bundle if pre_captured_bundle is not None else self.capture_input_bundle(db, stock_id, agent_upper, period_norm)
            input_ver = bundle["input_version"]
            input_ts = bundle["input_ts"]

            if not force_refresh:
                cached = self.get_latest_agent_result(
                    db,
                    stock_id,
                    agent_upper,
                    user_id=user_id,
                    analysis_period=period_norm,
                    methodology_version=meth_ver,
                    input_version=input_ver,
                )
                caller_ai_eligible = bool(getattr(settings, "GEMINI_ENABLED", True) and is_caller_authorized_for_gemini()[0])
                if cached and (not getattr(cached, "ai_available", False)) and caller_ai_eligible:
                    cached = None
                if cached and cached.analysis_output:
                    formatted = self._format_cached_payload(cached)
                    if agent_upper == "NEWS_SENTIMENT":
                        formatted = self._overlay_live_news_collection_metadata(formatted, bundle)
                    if not formatted.get("error"):
                        formatted["agent_contract"] = build_shared_agent_contract(
                            agent_upper,
                            formatted,
                            analysis_period=period_norm,
                            input_snapshot_id=formatted.get("input_version"),
                            methodology_version=formatted.get("methodology_version"),
                        )
                    return formatted

            # Release any clean read-only SQLAlchemy transaction before slow Gemini network requests
            if not (db.new or db.dirty or db.deleted) and db.in_transaction():
                db.rollback()

            start_dt = datetime.datetime.now(datetime.timezone.utc)
            response_payload = compute_fn(period_norm, input_ver, input_ts, meth_ver, bundle)
            duration_ms = int((datetime.datetime.now(datetime.timezone.utc) - start_dt).total_seconds() * 1000)

            response_payload.setdefault("execution_duration_ms", duration_ms)
            response_payload["analysis_period"] = period_norm
            response_payload["methodology_version"] = meth_ver
            response_payload["input_version"] = input_ver
            response_payload["input_data_timestamp"] = input_ts.isoformat()
            response_payload["is_persisted_result"] = False
            response_payload["cache_reused"] = False
            if agent_upper == "NEWS_SENTIMENT":
                response_payload = self._overlay_live_news_collection_metadata(response_payload, bundle)

            if response_payload.get("stock"):
                response_payload["agent_contract"] = build_shared_agent_contract(
                    agent_upper,
                    response_payload,
                    analysis_period=period_norm,
                    input_snapshot_id=input_ver,
                    methodology_version=meth_ver,
                )

            if skip_persist_if_insufficient and response_payload.get("error"):
                return response_payload

            try:
                saved_row = self.save_agent_result(
                    db=db,
                    stock_id=stock_id,
                    agent_name=agent_upper,
                    result_data=response_payload,
                    user_id=user_id,
                    session_id=session_id,
                    duration_ms=response_payload.get("execution_duration_ms"),
                    input_version=input_ver,
                    methodology_version=meth_ver,
                    analysis_period=period_norm,
                    input_data_timestamp=input_ts,
                    parent_research_task_id=parent_research_task_id,
                )
                response_payload["persisted_result_id"] = saved_row.id
            except Exception as e:
                logger.error(f"Failed to persist {agent_upper} Agent result: {e}")
                try:
                    db.rollback()
                except Exception:
                    pass

            return response_payload

    def list_saved_research(
        self,
        db: Session,
        user_id: Optional[int] = None,
        stock_id: Optional[int] = None,
        limit: int = 20,
        offset: int = 0
    ) -> Tuple[List[Dict[str, Any]], int]:
        """Lists historical completed research executions scoped strictly to the authenticated user."""
        query = (
            db.query(models.AgentResult, models.Stock, models.ResearchTask)
            .join(models.Stock, models.AgentResult.stock_id == models.Stock.id)
            .join(models.ResearchTask, models.AgentResult.research_task_id == models.ResearchTask.id)
        )

        if user_id is not None:
            query = query.filter(models.ResearchTask.user_id == user_id)
        else:
            query = query.filter(models.ResearchTask.user_id.is_(None))

        if stock_id:
            query = query.filter(models.AgentResult.stock_id == stock_id)

        total_count = query.count()
        rows = (
            query.order_by(desc(models.AgentResult.created_at))
            .offset(offset)
            .limit(limit)
            .all()
        )

        items = []
        for r, s, _t in rows:
            interp = (
                r.analysis_output.get("interpretation")
                or r.analysis_output.get("sentiment_analysis")
                or r.analysis_output.get("risk_report")
                or {}
            )
            items.append({
                "id": r.id,
                "task_id": r.research_task_id,
                "stock_id": r.stock_id,
                "ticker": s.ticker,
                "company_name": s.name,
                "exchange": s.exchange,
                "agent_name": r.agent_name,
                "status": r.status,
                "ai_available": r.ai_available,
                "model_name": r.model_name,
                "summary": interp.get("summary") or interp.get("executive_summary") or "",
                "created_at": r.created_at.isoformat() if r.created_at else None
            })

        return items, total_count


research_persistence_service = ResearchPersistenceService()

"""Supabase PostgREST persistence helpers for research tasks, agent results, sources, and reports."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import logging
from typing import Any, Dict, List, Optional
import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


def _rest_base_url() -> Optional[str]:
    if not settings.supabase_url or not settings.get_service_key:
        return None
    return f"{settings.supabase_url.rstrip('/')}/rest/v1"


def _headers(raw_token: Optional[str] = None, prefer: Optional[str] = None) -> Dict[str, str]:
    api_key = settings.get_service_key
    bearer = raw_token or api_key
    headers = {
        "apikey": api_key,
        "Authorization": f"Bearer {bearer}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    return headers


def _map_agent_status(raw_status: Optional[str]) -> str:
    """Maps agent output statuses into the PostgreSQL CHECK constraint values."""
    normalized = (raw_status or "").lower()
    if normalized in ("success", "fallback"):
        return "success"
    if normalized in ("pending", "running"):
        return normalized
    return "failed"


def _normalize_timestamp(value: Optional[str]) -> Optional[str]:
    """Best-effort ISO-8601 normalization for TIMESTAMPTZ columns; returns None if unparseable."""
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).isoformat()
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError):
        return None


def _build_agent_rows(task_id: str, state: Dict[str, Any]) -> List[Dict[str, Any]]:
    agent_outputs = state.get("agent_outputs") or {}
    report = state.get("report") or {}
    rows: List[Dict[str, Any]] = []

    for name in ("fundamental", "technical", "news", "risk"):
        out = agent_outputs.get(name) or {}
        raw_status = out.get("status", "failed")
        mapped_status = _map_agent_status(raw_status)
        error_msg = None
        if raw_status == "fallback":
            error_msg = "LLM unavailable; deterministic fallback output recorded."
        elif mapped_status == "failed":
            error_msg = f"Agent ended in status={raw_status}"
        rows.append({
            "task_id": task_id,
            "agent_name": name,
            "status": mapped_status,
            "output_json": out,
            "error_message": error_msg,
            "execution_time_ms": int(out.get("execution_time_ms") or 0),
        })

    rows.append({
        "task_id": task_id,
        "agent_name": "supervisor",
        "status": _map_agent_status(report.get("status", "success")),
        "output_json": {
            "retries": state.get("retries") or {},
            "failed_agents": state.get("failed_agents") or [],
            "execution_log": state.get("execution_log") or [],
            "recommendation": report.get("recommendation"),
            "confidence_score": report.get("confidence_score"),
        },
        "error_message": None,
        "execution_time_ms": int(state.get("total_execution_ms") or 0),
    })
    return rows


def _build_source_rows(task_id: str, state: Dict[str, Any]) -> List[Dict[str, Any]]:
    sources = state.get("source_documents") or []
    rows: List[Dict[str, Any]] = []
    for doc in sources[:40]:
        rows.append({
            "task_id": task_id,
            "agent_name": doc.get("agent_name") or "supervisor",
            "source_type": doc.get("source_type") or "market_data",
            "title": (doc.get("title") or "")[:500],
            "source_url": doc.get("source_url") or "",
            "published_at": _normalize_timestamp(doc.get("published_at")),
            "content_hash": doc.get("content_hash") or "",
        })
    return rows


def save_research_run(
    user_id: Optional[str],
    raw_token: Optional[str],
    symbol: str,
    period: str,
    state: Dict[str, Any],
) -> Optional[str]:
    """
    Persists a completed LangGraph research run to Supabase:
    research_tasks -> agent_results -> source_documents -> research_reports.
    Returns created task_id on success, or None if auth/config missing or DB unavailable.
    """
    base_url = _rest_base_url()
    if not base_url or not user_id:
        return None

    resolved = state.get("resolved") or {}
    report = state.get("report") or {}
    ticker_symbol = resolved.get("symbol") or symbol.upper()
    yf_symbol = resolved.get("yfinance_symbol") or ticker_symbol

    try:
        with httpx.Client(timeout=10.0) as client:
            task_res = client.post(
                f"{base_url}/research_tasks",
                headers=_headers(raw_token, prefer="return=representation"),
                json={
                    "user_id": user_id,
                    "ticker_symbol": ticker_symbol,
                    "yfinance_symbol": yf_symbol,
                    "market": resolved.get("market") or "NSE",
                    "requested_period": period,
                    "status": "running",
                },
            )
            if task_res.status_code not in (200, 201):
                logger.warning("Failed to insert research_tasks: %s %s", task_res.status_code, task_res.text[:200])
                return None

            created_rows = task_res.json()
            if not created_rows:
                return None
            task_id = created_rows[0]["id"]

            agent_rows = _build_agent_rows(task_id, state)
            ar_res = client.post(
                f"{base_url}/agent_results",
                headers=_headers(raw_token, prefer="return=minimal"),
                json=agent_rows,
            )
            if ar_res.status_code not in (200, 201, 204):
                logger.warning("Failed to insert agent_results: %s %s", ar_res.status_code, ar_res.text[:200])

            source_rows = _build_source_rows(task_id, state)
            if source_rows:
                src_res = client.post(
                    f"{base_url}/source_documents",
                    headers=_headers(raw_token, prefer="return=minimal"),
                    json=source_rows,
                )
                if src_res.status_code not in (200, 201, 204):
                    logger.warning("Failed to insert source_documents: %s %s", src_res.status_code, src_res.text[:200])

            rec = str(report.get("recommendation") or "NEUTRAL").upper()
            if rec not in ("BUY", "HOLD", "SELL", "NEUTRAL"):
                rec = "NEUTRAL"
            limitations_list = report.get("limitations") or []
            limitations_text = "\n".join(str(item) for item in limitations_list) if isinstance(limitations_list, list) else str(limitations_list)

            rep_res = client.post(
                f"{base_url}/research_reports",
                headers=_headers(raw_token, prefer="return=minimal"),
                json={
                    "task_id": task_id,
                    "report_content": report.get("report_markdown") or "",
                    "summary": report.get("executive_summary") or "",
                    "recommendation": rec,
                    "confidence_score": float(report.get("confidence_score") or 0.5),
                    "limitations": limitations_text,
                },
            )
            if rep_res.status_code not in (200, 201, 204):
                logger.warning("Failed to insert research_reports: %s %s", rep_res.status_code, rep_res.text[:200])

            upd_res = client.patch(
                f"{base_url}/research_tasks?id=eq.{task_id}",
                headers=_headers(raw_token, prefer="return=minimal"),
                json={
                    "status": "completed",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            if upd_res.status_code not in (200, 204):
                logger.warning("Failed to mark research_task completed: %s %s", upd_res.status_code, upd_res.text[:200])

            return task_id
    except Exception as exc:
        logger.warning("Supabase persistence error: %s", exc)
        return None


def list_user_history(user_id: str, raw_token: Optional[str], limit: int = 20) -> List[Dict[str, Any]]:
    """Lists recent research tasks joined with their consolidated report summaries."""
    base_url = _rest_base_url()
    if not base_url or not user_id:
        return []

    try:
        with httpx.Client(timeout=10.0) as client:
            res = client.get(
                f"{base_url}/research_tasks",
                headers=_headers(raw_token),
                params={
                    "select": "id,ticker_symbol,yfinance_symbol,requested_period,status,created_at,completed_at,research_reports(recommendation,confidence_score,summary)",
                    "user_id": f"eq.{user_id}",
                    "order": "created_at.desc",
                    "limit": str(limit),
                },
            )
            if res.status_code != 200:
                logger.warning("Failed to list user history: %s %s", res.status_code, res.text[:200])
                return []
            rows = res.json()
            items: List[Dict[str, Any]] = []
            for row in rows:
                rep_raw = row.get("research_reports")
                if isinstance(rep_raw, list):
                    rep = rep_raw[0] if rep_raw else {}
                elif isinstance(rep_raw, dict):
                    rep = rep_raw
                else:
                    rep = {}
                items.append({
                    "id": row["id"],
                    "ticker_symbol": row["ticker_symbol"],
                    "yfinance_symbol": row["yfinance_symbol"],
                    "requested_period": row.get("requested_period") or "3mo",
                    "status": row.get("status") or "completed",
                    "created_at": row.get("created_at"),
                    "completed_at": row.get("completed_at"),
                    "recommendation": rep.get("recommendation"),
                    "confidence_score": rep.get("confidence_score"),
                    "summary": rep.get("summary"),
                })
            return items
    except Exception as exc:
        logger.warning("History list error: %s", exc)
        return []


def get_user_task_detail(task_id: str, user_id: str, raw_token: Optional[str]) -> Optional[Dict[str, Any]]:
    """Fetches a full saved research run (task, report, agent results, source documents)."""
    base_url = _rest_base_url()
    if not base_url or not user_id:
        return None

    try:
        with httpx.Client(timeout=10.0) as client:
            task_res = client.get(
                f"{base_url}/research_tasks",
                headers=_headers(raw_token),
                params={
                    "select": "*",
                    "id": f"eq.{task_id}",
                    "user_id": f"eq.{user_id}",
                    "limit": "1",
                },
            )
            if task_res.status_code != 200 or not task_res.json():
                return None
            task = task_res.json()[0]

            rep_res = client.get(
                f"{base_url}/research_reports",
                headers=_headers(raw_token),
                params={"select": "*", "task_id": f"eq.{task_id}", "limit": "1"},
            )
            agents_res = client.get(
                f"{base_url}/agent_results",
                headers=_headers(raw_token),
                params={"select": "*", "task_id": f"eq.{task_id}"},
            )
            src_res = client.get(
                f"{base_url}/source_documents",
                headers=_headers(raw_token),
                params={"select": "*", "task_id": f"eq.{task_id}"},
            )

            report_rows = rep_res.json() if rep_res.status_code == 200 else []
            agent_rows = agents_res.json() if agents_res.status_code == 200 else []
            source_rows = src_res.json() if src_res.status_code == 200 else []

            return {
                "task": task,
                "report": report_rows[0] if report_rows else None,
                "agent_results": agent_rows,
                "source_documents": source_rows,
            }
    except Exception as exc:
        logger.warning("History detail error: %s", exc)
        return None


def list_saved_stocks(user_id: str, raw_token: Optional[str]) -> List[Dict[str, Any]]:
    """Lists the authenticated user's saved watchlist tickers."""
    base_url = _rest_base_url()
    if not base_url or not user_id:
        return []
    try:
        with httpx.Client(timeout=8.0) as client:
            res = client.get(
                f"{base_url}/saved_stocks",
                headers=_headers(raw_token),
                params={
                    "select": "id,ticker_symbol,company_name,created_at",
                    "user_id": f"eq.{user_id}",
                    "order": "created_at.desc",
                },
            )
            if res.status_code != 200:
                logger.warning("Failed to list saved_stocks: %s %s", res.status_code, res.text[:200])
                return []
            return res.json()
    except Exception as exc:
        logger.warning("Watchlist fetch error: %s", exc)
        return []


def add_saved_stock(
    user_id: str,
    raw_token: Optional[str],
    ticker_symbol: str,
    company_name: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Saves a stock ticker to the authenticated user's watchlist (idempotent on duplicate)."""
    base_url = _rest_base_url()
    if not base_url or not user_id:
        return None
    clean_sym = ticker_symbol.strip().upper()
    try:
        with httpx.Client(timeout=8.0) as client:
            res = client.post(
                f"{base_url}/saved_stocks?on_conflict=user_id,ticker_symbol",
                headers=_headers(raw_token, prefer="resolution=merge-duplicates,return=representation"),
                json={
                    "user_id": user_id,
                    "ticker_symbol": clean_sym,
                    "company_name": company_name or clean_sym,
                },
            )
            if res.status_code not in (200, 201):
                logger.warning("Failed to save stock: %s %s", res.status_code, res.text[:200])
                return None
            rows = res.json()
            return rows[0] if rows else {"ticker_symbol": clean_sym, "company_name": company_name or clean_sym}
    except Exception as exc:
        logger.warning("Watchlist add error: %s", exc)
        return None


def remove_saved_stock(user_id: str, raw_token: Optional[str], ticker_symbol: str) -> bool:
    """Removes a ticker from the authenticated user's watchlist."""
    base_url = _rest_base_url()
    if not base_url or not user_id:
        return False
    clean_sym = ticker_symbol.strip().upper()
    try:
        with httpx.Client(timeout=8.0) as client:
            res = client.delete(
                f"{base_url}/saved_stocks",
                headers=_headers(raw_token, prefer="return=minimal"),
                params={"user_id": f"eq.{user_id}", "ticker_symbol": f"eq.{clean_sym}"},
            )
            return res.status_code in (200, 204)
    except Exception as exc:
        logger.warning("Watchlist delete error: %s", exc)
        return False

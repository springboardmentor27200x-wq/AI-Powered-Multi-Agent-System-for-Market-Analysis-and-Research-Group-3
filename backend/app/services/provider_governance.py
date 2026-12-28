"""API Provider Governance, Quota Budgets, PII Prompt Scrubbing, and Licensing Inventory."""

import datetime
import re
import time
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock
from typing import Any, Deque, Dict, Iterable, Iterator, List, Optional, Tuple
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.db import models
from backend.app.db.session import SessionLocal


API_LICENSING_INVENTORY: List[Dict[str, str]] = [
    {
        "provider_id": "gemini",
        "provider_name": "Google Gemini Developer API (google-genai)",
        "data_scope": "AI narrative interpretation & structured JSON synthesis",
        "current_usage_tier": "Developer / Free-Tier Quota Key",
        "commercial_status": "PAID_BILLING_REQUIRED_FOR_PRODUCTION",
        "redistribution_allowed": "No (API key quota & Google AI Terms of Service apply)",
        "attribution_requirement": "Disclose AI-assisted interpretation vs deterministic computation",
        "rate_limit_controls": "Centralized BoundedSemaphore(2), app-wide RPM/RPD/Token budgets, Retry-After cooldown, deterministic fallback",
        "production_action_required": "Provision paid billing project tier, secret-manager key rotation, and SLA quota monitoring before public launch",
    },
    {
        "provider_id": "yfinance",
        "provider_name": "yfinance / Public Yahoo Finance Feeds",
        "data_scope": "NSE/BSE daily EOD OHLCV prices, corporate financial statements, and index proxies (^NSEI, ^BSESN, ^NSEBANK, ^INDIAVIX)",
        "current_usage_tier": "Unofficial Public Endpoint (Prototype Only)",
        "commercial_status": "PROTOTYPE_ONLY_NOT_FOR_COMMERCIAL_REDISTRIBUTION",
        "redistribution_allowed": "No (personal / educational research prototype only; subject to Yahoo Finance terms)",
        "attribution_requirement": "End-of-day / delayed attribution; explicitly labeled non-real-time",
        "rate_limit_controls": "Per-stock mutex lock, cache TTL cooldown, failure cooldown (300s), MARKET_DATA_PROVIDER_ENABLED toggle",
        "production_action_required": "Replace with licensed NSE/BSE/CMIE/Refinitiv commercial market data feed prior to commercial deployment",
    },
    {
        "provider_id": "google_news_rss",
        "provider_name": "Google News RSS & Exchange/Editorial Links",
        "data_scope": "Headline discovery, publication timestamps, editorial publisher classification, and short snippets",
        "current_usage_tier": "Public RSS Aggregation",
        "commercial_status": "HEADLINE_LINK_ATTRIBUTION_ONLY",
        "redistribution_allowed": "Links & short factual excerpts attributed to original publisher; full-article republishing prohibited",
        "attribution_requirement": "Always cite original publisher name, canonical URL, and publication timestamp",
        "rate_limit_controls": "Per-company ingestion lock, URL & story-fingerprint deduplication, NEWS_PROVIDER_ENABLED toggle",
        "production_action_required": "Evaluate licensed financial news API (e.g., licensed wire feed) if SLA guarantees or full-text analytics are needed",
    },
    {
        "provider_id": "ir_documents",
        "provider_name": "Corporate Investor Relations & BSE/NSE Disclosure PDFs",
        "data_scope": "Public statutory filings, quarterly results, and annual report metadata/excerpts",
        "current_usage_tier": "Public Regulatory / Corporate Website Retrieval",
        "commercial_status": "PUBLIC_REGULATORY_SUBMISSION_WITH_SCRAPING_CONTROLS",
        "redistribution_allowed": "Attribution to original issuer filing & exchange portal URL required",
        "attribution_requirement": "Exact source_url, issuer name, reporting period, and extraction status disclosure",
        "rate_limit_controls": "SSRF IP validation, 10 MB PDF ceiling, portal-challenge detection, DOCUMENT_SCRAPER_ENABLED toggle",
        "production_action_required": "Prefer official exchange XBRL/structured announcement APIs over fragile HTML PDF scraping",
    },
]


# PII & Credential patterns redacted BEFORE outbound LLM prompt construction
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_AADHAAR_RE = re.compile(r"\b[2-9][0-9]{3}[\s-]?[0-9]{4}[\s-]?[0-9]{4}\b")
_PHONE_RE = re.compile(r"(?:\+91[\s-]?|(?<=\bphone[:\s])|(?<=\bmobile[:\s])|(?<=\bcall[:\s]))[6-9][0-9]{9}\b", re.IGNORECASE)
_SECRET_TOKEN_RE = re.compile(
    r"(?:AIza[0-9A-Za-z_-]{20,}|sk-[0-9A-Za-z_-]{16,}|ghp_[0-9A-Za-z]{20,}|postgres(?:ql)?(?:\+\w+)?://[^\s\"']+|Bearer\s+[A-Za-z0-9._-]{16,})",
    re.IGNORECASE,
)
_PASSWORD_KV_RE = re.compile(r"(?i)\b(?:password|passwd|pwd|secret|api_key|token)\s*[:=]\s*[^\s,;\"']+")


def scrub_sensitive_text(text: Optional[str]) -> Tuple[str, List[str]]:
    """
    Redacts personal identifiers (email, PAN, Aadhaar-like numbers, explicit phone contacts)
    and credential/secret patterns before user-supplied text enters outbound Gemini prompts.
    Preserves financial figures, percentages, tickers, and dates intact.
    """
    raw = str(text or "")
    if not raw:
        return "", []

    redactions: List[str] = []
    out = raw

    if _SECRET_TOKEN_RE.search(out):
        out = _SECRET_TOKEN_RE.sub("[REDACTED_SECRET]", out)
        redactions.append("API_OR_DB_SECRET")
    if _PASSWORD_KV_RE.search(out):
        out = _PASSWORD_KV_RE.sub("[REDACTED_CREDENTIAL]", out)
        redactions.append("CREDENTIAL_KV")
    if _EMAIL_RE.search(out):
        out = _EMAIL_RE.sub("[REDACTED_EMAIL]", out)
        redactions.append("EMAIL")
    if _PAN_RE.search(out):
        out = _PAN_RE.sub("[REDACTED_PAN]", out)
        redactions.append("PAN_ID")
    if _AADHAAR_RE.search(out):
        out = _AADHAAR_RE.sub("[REDACTED_GOV_ID]", out)
        redactions.append("GOV_ID")
    if _PHONE_RE.search(out):
        out = _PHONE_RE.sub("[REDACTED_PHONE]", out)
        redactions.append("PHONE")

    return out, redactions


def record_provider_event(
    provider_name: str,
    operation: str,
    status: str,
    *,
    model_name: Optional[str] = None,
    error_category: Optional[str] = None,
    http_status: Optional[int] = None,
    latency_ms: Optional[int] = None,
    prompt_tokens: Optional[int] = None,
    completion_tokens: Optional[int] = None,
    total_tokens: Optional[int] = None,
    retry_after_seconds: Optional[int] = None,
) -> None:
    """Persists non-PII technical provider invocation telemetry using a short-lived session."""
    db = SessionLocal()
    try:
        row = models.ProviderUsageLog(
            provider_name=str(provider_name)[:32],
            operation=str(operation)[:64],
            status=str(status)[:24],
            model_name=str(model_name)[:64] if model_name else None,
            error_category=str(error_category)[:64] if error_category else None,
            http_status=int(http_status) if http_status is not None else None,
            latency_ms=int(latency_ms) if latency_ms is not None else None,
            prompt_tokens=int(prompt_tokens) if prompt_tokens is not None else None,
            completion_tokens=int(completion_tokens) if completion_tokens is not None else None,
            total_tokens=int(total_tokens) if total_tokens is not None else None,
            retry_after_seconds=int(retry_after_seconds) if retry_after_seconds is not None else None,
        )
        db.add(row)
        db.commit()
    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass
        logger.debug(f"Provider telemetry log skipped ({type(exc).__name__})")
    finally:
        db.close()


class GeminiQuotaManager:
    """Thread-safe in-process RPM / RPD / daily token ceiling & Retry-After coordinator."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._minute_requests: Deque[float] = deque()
        self._utc_day: str = self._today_utc_str()
        self._daily_requests: int = 0
        self._daily_tokens: int = 0
        self._retry_after_until: float = 0.0
        self._blocked_count: int = 0
        self._hydrated_from_db: bool = False

    @staticmethod
    def _today_utc_str() -> str:
        return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

    def _roll_day_locked(self) -> None:
        today = self._today_utc_str()
        if today != self._utc_day:
            self._utc_day = today
            self._daily_requests = 0
            self._daily_tokens = 0

    def reset(self) -> None:
        with self._lock:
            self._minute_requests.clear()
            self._utc_day = self._today_utc_str()
            self._daily_requests = 0
            self._daily_tokens = 0
            self._retry_after_until = 0.0
            self._blocked_count = 0
            self._hydrated_from_db = False

    def hydrate_from_db(self, db: Optional[Any] = None) -> Dict[str, Any]:
        """
        Reconstructs today's UTC Gemini RPD, token usage, and trailing-60s RPM timestamps
        from persistent provider_usage_logs for restart-safe single-worker quota enforcement.
        """
        own_db = db is None
        session = SessionLocal() if own_db else db
        try:
            now_utc = datetime.datetime.now(datetime.timezone.utc)
            day_start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
            min_cutoff = now_utc - datetime.timedelta(seconds=60)
            rows = (
                session.query(models.ProviderUsageLog)
                .filter(
                    models.ProviderUsageLog.provider_name == "gemini",
                    models.ProviderUsageLog.created_at >= day_start,
                    ~models.ProviderUsageLog.status.in_(["DISABLED", "QUOTA_BLOCKED"]),
                )
                .all()
            )
            now_mono = time.monotonic()
            recent_mono: List[float] = []
            tot_tokens = 0
            for r in rows:
                if r.total_tokens is not None and int(r.total_tokens) > 0:
                    tot_tokens += int(r.total_tokens)
                ts = r.created_at if (r.created_at and r.created_at.tzinfo) else (
                    r.created_at.replace(tzinfo=datetime.timezone.utc) if r.created_at else None
                )
                if ts and ts >= min_cutoff:
                    age_sec = max(0.0, (now_utc - ts).total_seconds())
                    recent_mono.append(now_mono - age_sec)
            recent_mono.sort()
            with self._lock:
                self._utc_day = self._today_utc_str()
                self._daily_requests = len(rows)
                self._daily_tokens = tot_tokens
                self._minute_requests.clear()
                for t_val in recent_mono:
                    self._minute_requests.append(t_val)
                self._hydrated_from_db = True
            return {
                "hydrated": True,
                "rpd_used_process": len(rows),
                "tokens_used_process": tot_tokens,
                "rpm_used_current_window": len(recent_mono),
            }
        except Exception as exc:
            logger.debug(f"Quota hydration skipped ({type(exc).__name__})")
            return {"hydrated": False}
        finally:
            if own_db:
                session.close()

    def check_and_reserve(self) -> Tuple[bool, Optional[str]]:
        if not settings.GEMINI_ENABLED:
            return False, "GEMINI_DISABLED_BY_CONFIG: External Gemini calls disabled via GEMINI_ENABLED=false."

        now_mono = time.monotonic()
        with self._lock:
            self._roll_day_locked()

            if self._retry_after_until > now_mono:
                wait_rem = max(1, int(round(self._retry_after_until - now_mono)))
                self._blocked_count += 1
                return False, f"QUOTA_COOLDOWN_ACTIVE: Honoring provider Retry-After window ({wait_rem}s remaining)."

            # Purge timestamps older than 60s
            cutoff = now_mono - 60.0
            while self._minute_requests and self._minute_requests[0] < cutoff:
                self._minute_requests.popleft()

            if len(self._minute_requests) >= int(settings.GEMINI_RPM_LIMIT):
                self._blocked_count += 1
                return False, f"QUOTA_RPM_EXCEEDED: Configured RPM limit ({settings.GEMINI_RPM_LIMIT}/min) reached."

            if self._daily_requests >= int(settings.GEMINI_RPD_LIMIT):
                self._blocked_count += 1
                return False, f"QUOTA_RPD_EXCEEDED: Configured daily request budget ({settings.GEMINI_RPD_LIMIT}/day) reached."

            if self._daily_tokens >= int(settings.GEMINI_DAILY_TOKEN_BUDGET):
                self._blocked_count += 1
                return False, f"QUOTA_TOKEN_BUDGET_EXCEEDED: Daily token budget ({settings.GEMINI_DAILY_TOKEN_BUDGET}) reached."

            self._minute_requests.append(now_mono)
            self._daily_requests += 1
            return True, None

    def set_retry_after(self, seconds: Optional[int]) -> None:
        if not seconds or seconds <= 0:
            return
        bounded = min(int(seconds), 300)
        with self._lock:
            self._retry_after_until = max(self._retry_after_until, time.monotonic() + float(bounded))

    def record_tokens(self, total_tokens: Optional[int]) -> None:
        if total_tokens is None or total_tokens <= 0:
            return
        with self._lock:
            self._roll_day_locked()
            self._daily_tokens += int(total_tokens)

    def get_snapshot(self) -> Dict[str, Any]:
        now_mono = time.monotonic()
        with self._lock:
            self._roll_day_locked()
            cutoff = now_mono - 60.0
            while self._minute_requests and self._minute_requests[0] < cutoff:
                self._minute_requests.popleft()
            cooldown_rem = max(0, int(round(self._retry_after_until - now_mono)))
            return {
                "gemini_enabled": bool(settings.GEMINI_ENABLED),
                "utc_day": self._utc_day,
                "rpm_used_current_window": len(self._minute_requests),
                "rpm_limit": int(settings.GEMINI_RPM_LIMIT),
                "rpd_used_process": self._daily_requests,
                "rpd_limit": int(settings.GEMINI_RPD_LIMIT),
                "tokens_used_process": self._daily_tokens,
                "daily_token_budget": int(settings.GEMINI_DAILY_TOKEN_BUDGET),
                "retry_after_remaining_seconds": cooldown_rem,
                "quota_blocks_process": self._blocked_count,
                "hydrated_from_db": self._hydrated_from_db,
                "scope_note": "Single-worker atomic enforcement with PostgreSQL provider_usage_logs restart hydration; not distributed across multi-worker processes.",
                "concurrency_limit": 2,
            }


gemini_quota_manager = GeminiQuotaManager()

_gemini_caller_authorized: ContextVar[Optional[Tuple[bool, Optional[str]]]] = ContextVar(
    "_gemini_caller_authorized",
    default=None,
)


def is_gemini_restricted_mode() -> bool:
    """Returns True when Gemini access must be limited to explicitly authorized academic evaluation accounts."""
    return bool(
        getattr(settings, "ACADEMIC_DEMO_MODE", False)
        or getattr(settings, "GEMINI_RESTRICTED_ACCESS", False)
    )


def _get_authorized_email_set() -> set[str]:
    raw = str(getattr(settings, "GEMINI_AUTHORIZED_USER_EMAILS", "") or "")
    return {e.strip().lower() for e in raw.split(",") if e and e.strip()}


def is_user_authorized_for_gemini(user: Any) -> Tuple[bool, Optional[str]]:
    """Verifies whether `user` is authorized on the backend to consume Gemini AI quota."""
    if not is_gemini_restricted_mode():
        return True, None
    if user is None or not getattr(user, "is_active", True):
        return (
            False,
            "ACADEMIC_DEMO_AI_RESTRICTED: Live Gemini AI is restricted to authorized academic evaluation accounts.",
        )

    email = (getattr(user, "email", "") or "").strip().lower()
    role = (getattr(user, "role", "") or "").strip().upper()
    allowlist = _get_authorized_email_set()
    if allowlist:
        if email in allowlist:
            return True, None
        return (
            False,
            "ACADEMIC_DEMO_AI_RESTRICTED: Account is not in the authorized academic Gemini allowlist; using deterministic fallback.",
        )

    if role == "ADMIN":
        return True, None
    return (
        False,
        "ACADEMIC_DEMO_AI_RESTRICTED: Live Gemini AI requires explicit evaluator authorization.",
    )


def is_caller_authorized_for_gemini() -> Tuple[bool, Optional[str]]:
    """Fail-closed check inspecting active request/worker caller authorization context."""
    if not is_gemini_restricted_mode():
        return True, None
    ctx_val = _gemini_caller_authorized.get()
    if ctx_val is None:
        return (
            False,
            "ACADEMIC_DEMO_AI_RESTRICTED: Missing authorized evaluator context for live Gemini request.",
        )
    return ctx_val


@contextmanager
def gemini_user_scope(user: Any) -> Iterator[Tuple[bool, Optional[str]]]:
    """Binds backend per-user Gemini authorization status for the current request or worker context."""
    status_tuple = is_user_authorized_for_gemini(user)
    token = _gemini_caller_authorized.set(status_tuple)
    try:
        yield status_tuple
    finally:
        _gemini_caller_authorized.reset(token)


@contextmanager
def gemini_user_id_scope(db: Session, user_id: Optional[int]) -> Iterator[Tuple[bool, Optional[str]]]:
    """Loads user from PostgreSQL by user_id and binds backend Gemini authorization context cleanly."""
    user = None
    if user_id is not None:
        user = db.query(models.User).filter(models.User.id == user_id).first()
    with gemini_user_scope(user) as st:
        yield st


def is_synthetic_source(value: Optional[str]) -> bool:
    """Returns True when a source name, publisher, or document title denotes synthetic demonstration data."""
    low = str(value or "").strip().lower()
    return "synthetic" in low


def classify_source_provenance(
    observed_sources: Iterable[Optional[str]],
    *,
    provider_enabled: bool = True,
) -> Dict[str, Any]:
    """
    Classifies a collection of stored data source labels into deterministic provenance metadata
    without misattributing synthetic demonstration fixtures to live upstream providers.
    """
    cleaned = sorted({str(s).strip() for s in observed_sources if str(s or "").strip()})
    synthetic_sources = [s for s in cleaned if is_synthetic_source(s)]
    provider_sources = [s for s in cleaned if not is_synthetic_source(s)]

    has_synthetic = bool(synthetic_sources)
    has_provider = bool(provider_sources)

    if has_synthetic and has_provider:
        data_mode = "MIXED_SYNTHETIC_AND_PROVIDER"
    elif has_synthetic:
        data_mode = "SYNTHETIC_DEMO"
    elif has_provider:
        data_mode = "STORED_PROVIDER"
    elif not provider_enabled:
        data_mode = "NO_DATA_PROVIDER_DISABLED"
    else:
        data_mode = "NO_DATA"

    return {
        "sources": cleaned,
        "synthetic_sources": synthetic_sources,
        "provider_sources": provider_sources,
        "is_synthetic_demo": has_synthetic,
        "data_mode": data_mode,
    }

from pathlib import Path
from typing import List, Any, Dict
from urllib.parse import urlparse
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import AliasChoices, Field, field_validator

_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent  # backend/
_ROOT_DIR = _BACKEND_DIR.parent                               # repo root/
_ENV_CANDIDATES = [str(_BACKEND_DIR / ".env"), str(_ROOT_DIR / ".env")]
_ACTIVE_ENV_FILES = tuple(p for p in _ENV_CANDIDATES if Path(p).is_file())


class Settings(BaseSettings):
    PROJECT_NAME: str = "Multi-Agent Stock Research Analyst"
    BRAND_NAME: str = "EquityLens"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = "development"
    DEBUG: bool = Field(default=True)
    TESTING: bool = Field(default=False)

    @field_validator("DEBUG", mode="before")
    @classmethod
    def parse_debug(cls, v: Any) -> bool:
        if isinstance(v, bool):
            return v
        if isinstance(v, str):
            v_lower = v.strip().lower()
            if v_lower in ("true", "1", "yes", "on", "dev", "debug"):
                return True
            return False
        return bool(v)

    # Database: Default PostgreSQL connection
    DATABASE_URL: str = Field(
        default="postgresql+psycopg2://postgres:postgres@127.0.0.1:5432/stock_analyst",
        description="Database connection URL"
    )

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        "http://localhost:3000",
        "http://127.0.0.1:3000"
    ]

    # Authentication & Session Security
    AUTH_SESSION_COOKIE_NAME: str = "equitylens_session"
    CSRF_COOKIE_NAME: str = "equitylens_csrf"
    SESSION_EXPIRE_HOURS: int = 24
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"
    LOGIN_RATE_LIMIT_MAX_ATTEMPTS: int = 5
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = 300
    DEMO_SPAM_COOLDOWN_SECONDS: int = 300
    ADMIN_POLL_DEFAULT_SECONDS: int = 30

    # Data collection configuration
    MARKET_DATA_PROVIDER_ENABLED: bool = Field(
        default=True,
        description="Environment toggle to enable or disable external market data provider calls",
    )
    NEWS_PROVIDER_ENABLED: bool = Field(
        default=True,
        description="Environment toggle to enable or disable external financial news feed collection",
    )
    DOCUMENT_SCRAPER_ENABLED: bool = Field(
        default=True,
        description="Environment toggle to enable or disable corporate IR/exchange document scraping",
    )
    DEFAULT_HISTORICAL_PERIOD: str = "1y"
    DATA_CACHE_EXPIRY_MINUTES: int = 60
    NEWS_CACHE_EXPIRY_MINUTES: int = 30
    REQUEST_TIMEOUT_SECONDS: int = 15
    USER_AGENT: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )

    # Google Gemini AI Configuration & Quota Governance
    GEMINI_ENABLED: bool = Field(default=True, description="Environment toggle to enable or disable outbound Gemini API calls")
    GEMINI_API_KEY: str = Field(default="", description="Google Gemini API Key")
    GEMINI_MODEL: str = Field(default="gemini-3.5-flash-lite", description="Primary Gemini model name")
    GEMINI_FALLBACK_MODEL: str = Field(default="gemini-3.1-flash-lite", description="Fallback Gemini model name for rate limits")
    GEMINI_FALLBACK_MODELS: str = Field(
        default="gemini-3.1-flash-lite,gemini-3.5-flash",
        description="Explicit ordered comma-separated fallback Gemini model sequence",
    )
    GEMINI_TIMEOUT_SECONDS: int = Field(
        default=15,
        validation_alias=AliasChoices("GEMINI_TIMEOUT_SECONDS", "GEMINI_TIMEOUT"),
        description="Timeout for Gemini requests in seconds",
    )
    GEMINI_MAX_RETRIES: int = Field(default=2, description="Max retries for transient errors")
    GEMINI_RPM_LIMIT: int = Field(default=15, ge=1, description="App-wide Gemini requests per minute budget")
    GEMINI_RPD_LIMIT: int = Field(default=500, ge=1, description="App-wide Gemini requests per UTC day budget")
    GEMINI_DAILY_TOKEN_BUDGET: int = Field(default=500000, ge=1000, description="App-wide daily Gemini token ceiling")
    AUTO_COMPREHENSIVE_RESEARCH_ENABLED: bool = Field(
        default=True,
        description="Automatically initiate eligible cache-miss comprehensive research workflows when opened",
    )

    # Access Governance / Restricted Academic Demo Mode
    PUBLIC_REGISTRATION_ENABLED: bool = Field(
        default=True,
        description="Set false to restrict self-service public registration during controlled academic demo mode",
    )
    MAX_REGISTERED_USERS: int = Field(
        default=10,
        ge=0,
        description="Maximum number of standard USER accounts allowed via self-service registration (ADMIN accounts excluded)",
    )
    ACADEMIC_DEMO_MODE: bool = Field(
        default=False,
        description="Restrictive demo mode flag (disabled by default; never seeds hardcoded credentials)",
    )
    GEMINI_RESTRICTED_ACCESS: bool = Field(
        default=False,
        description="When true (or when ACADEMIC_DEMO_MODE=true), restrict outbound Gemini generation strictly to explicitly authorized evaluator accounts.",
    )
    GEMINI_AUTHORIZED_USER_EMAILS: str = Field(
        default="",
        description="Comma-separated lowercase emails of explicitly authorized academic demonstration evaluators.",
    )

    # Hybrid Scheduler Settings
    SCHEDULER_INTERVAL_SECONDS: int = Field(default=300, description="Background periodic refresh interval (5 mins)")
    SCHEDULER_ENABLED: bool = Field(default=True, description="Whether background refresh is active for selected companies")

    # Frontend Canonical URL & Password Recovery / Email Delivery Governance (HARD-01, HARD-14A, W1-SEC-01)
    FRONTEND_BASE_URL: str = Field(
        default="http://localhost:5173",
        description="Authoritative frontend base URL used for password reset links (never inferred from Host headers)",
    )
    PASSWORD_RESET_ENABLED: bool = Field(
        default=True,
        description="Enable self-service forgot-password and reset-password flows",
    )
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = Field(
        default=15,
        ge=5,
        le=60,
        description="Single-use password reset token validity window in minutes",
    )
    PASSWORD_RESET_QUEUE_MAXSIZE: int = Field(
        default=64,
        ge=1,
        le=1000,
        description="Bounded asynchronous password recovery queue capacity",
    )
    PASSWORD_RESET_WORKER_CONCURRENCY: int = Field(
        default=2,
        ge=1,
        le=8,
        description="Bounded asynchronous password recovery background worker threads",
    )
    PASSWORD_RESET_JOB_MAX_AGE_SECONDS: int = Field(
        default=120,
        ge=10,
        le=900,
        description="Maximum queued age for pending password recovery dispatch jobs",
    )
    EMAIL_DELIVERY_MODE: str = Field(
        default="disabled",
        description="Email adapter mode: disabled, smtp, or test",
    )
    EMAIL_FROM_ADDRESS: str = Field(
        default="noreply@equitylens.local",
        description="Configured sender email address",
    )
    EMAIL_FROM_NAME: str = Field(
        default="EquityLens Security",
        description="Configured sender display name",
    )
    SMTP_HOST: str = Field(default="127.0.0.1", description="SMTP server host")
    SMTP_PORT: int = Field(default=1025, ge=1, le=65535, description="SMTP server port")
    SMTP_USERNAME: str = Field(default="", description="Optional SMTP authentication username")
    SMTP_PASSWORD: str = Field(default="", description="Optional SMTP authentication password")
    SMTP_USE_TLS: bool = Field(default=False, description="Use STARTTLS encryption with strict certificate verification")
    SMTP_USE_SSL: bool = Field(default=False, description="Use implicit SMTPS TLS encryption with strict certificate verification")
    SMTP_TIMEOUT_SECONDS: int = Field(default=10, ge=1, le=60, description="SMTP socket timeout in seconds")

    # Manual Refresh Safeguards & Single-Process Topology Governance (HARD-11, HARD-14)
    MANUAL_REFRESH_COOLDOWN_SECONDS: int = Field(
        default=60,
        ge=0,
        le=3600,
        description="Per-stock cooldown between completed manual refresh requests",
    )
    MANUAL_REFRESH_USER_MAX_PER_WINDOW: int = Field(
        default=10,
        ge=1,
        le=200,
        description="Maximum manual refresh triggers per user within window",
    )
    MANUAL_REFRESH_USER_WINDOW_SECONDS: int = Field(
        default=300,
        ge=10,
        le=3600,
        description="Sliding window seconds for per-user manual refresh abuse control",
    )
    MANUAL_REFRESH_MAX_CONCURRENCY: int = Field(
        default=3,
        ge=1,
        le=20,
        description="Maximum simultaneous in-process manual refresh executions",
    )
    UVICORN_WORKERS: int = Field(
        default=1,
        ge=1,
        description="Supported single-worker topology setting; only UVICORN_WORKERS=1 is supported",
    )

    model_config = SettingsConfigDict(
        env_file=_ACTIVE_ENV_FILES if _ACTIVE_ENV_FILES else ".env",
        extra="ignore"
    )


def validate_frontend_base_url(raw_url: str) -> str:
    """Validates and normalizes FRONTEND_BASE_URL into canonical scheme://host[:port]."""
    val = (raw_url or "").strip().rstrip("/")
    parsed = urlparse(val)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https") or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError("Invalid FRONTEND_BASE_URL: must be an explicit http/https origin without credentials.")
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment or any(ch.isspace() for ch in val):
        raise ValueError("Invalid FRONTEND_BASE_URL: must be a root origin without path, query, or fragment.")
    return f"{scheme}://{parsed.netloc.lower()}"


def validate_single_worker_runtime(cfg: Settings) -> Dict[str, Any]:
    """Verifies configured process worker topology (HARD-14 single-worker, single-replica guarantee)."""
    import os

    configured_workers = int(getattr(cfg, "UVICORN_WORKERS", 1) or 1)
    web_concurrency_raw = (os.environ.get("WEB_CONCURRENCY") or "").strip()
    env_workers = int(web_concurrency_raw) if web_concurrency_raw.isdigit() else 1
    effective_workers = max(configured_workers, env_workers)
    return {
        "supported": effective_workers == 1,
        "configured_workers": configured_workers,
        "web_concurrency": env_workers,
        "effective_workers": effective_workers,
    }


def validate_production_security(cfg: Settings) -> Dict[str, List[str]]:
    """Audits runtime configuration against production security requirements without leaking secrets."""
    critical_errors: List[str] = []
    warnings: List[str] = []
    is_prod = (cfg.ENVIRONMENT or "").strip().lower() == "production"

    worker_state = validate_single_worker_runtime(cfg)
    if not worker_state["supported"]:
        msg = (
            f"Unsupported worker topology detected (workers={worker_state['effective_workers']}). "
            "EquityLens uses in-process rate limiters, locks, scheduler, and snapshot registry and must run with 1 worker."
        )
        if is_prod:
            critical_errors.append(msg)
        else:
            warnings.append(msg)

    try:
        normalized_fe = validate_frontend_base_url(cfg.FRONTEND_BASE_URL)
    except ValueError as exc:
        normalized_fe = None
        if is_prod:
            critical_errors.append(str(exc))
        else:
            warnings.append(str(exc))

    mode = (cfg.EMAIL_DELIVERY_MODE or "disabled").strip().lower()
    if mode not in ("disabled", "smtp", "test"):
        critical_errors.append(f"Unsupported EMAIL_DELIVERY_MODE '{cfg.EMAIL_DELIVERY_MODE}'.")

    if is_prod:
        if cfg.DEBUG:
            critical_errors.append("DEBUG must be disabled (false) when ENVIRONMENT=production.")
        if not cfg.COOKIE_SECURE:
            critical_errors.append("COOKIE_SECURE must be true over HTTPS when ENVIRONMENT=production.")
        if not cfg.CORS_ORIGINS or any("*" in o for o in cfg.CORS_ORIGINS):
            critical_errors.append("CORS_ORIGINS must explicitly list trusted origins without wildcards in production.")
        if normalized_fe and not normalized_fe.startswith("https://"):
            critical_errors.append("FRONTEND_BASE_URL must use https:// in production.")
        if "postgres:postgres@" in (cfg.DATABASE_URL or ""):
            critical_errors.append("Default PostgreSQL credentials must not be used in production.")
        if cfg.PASSWORD_RESET_ENABLED and mode != "smtp":
            warnings.append(
                "PASSWORD_RESET_ENABLED is true while EMAIL_DELIVERY_MODE is not 'smtp'; password recovery requests will return 503."
            )
        warnings.append(
            "Single-worker (--workers 1, no --reload) and single-replica deployment is required for in-process locks, snapshot registry, recovery queue, and rate limiters."
        )
    else:
        if mode == "disabled" and cfg.PASSWORD_RESET_ENABLED:
            warnings.append("EMAIL_DELIVERY_MODE=disabled: password recovery requests fail closed (503) until SMTP/test adapter is configured.")

    return {"critical_errors": critical_errors, "warnings": warnings}


settings = Settings()

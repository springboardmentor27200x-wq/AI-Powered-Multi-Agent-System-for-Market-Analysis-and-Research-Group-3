"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Stock Research Analyst API"
    version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"

    database_url: str = f"sqlite:///{BACKEND_ROOT / 'app.db'}"

    jwt_secret: str = Field(default="dev-secret-change-me-0123456789abcdef", min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 7
    refresh_token_retention_days: int = 7

    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    gemini_api_key: SecretStr | None = None
    report_model: str = Field(default="gemini-flash-lite-latest", pattern=r"^[a-zA-Z0-9._-]+$")
    report_input_usd_per_million: float | None = Field(None, ge=0, allow_inf_nan=False)
    report_output_usd_per_million: float | None = Field(None, ge=0, allow_inf_nan=False)
    research_max_attempts: int = Field(default=3, ge=1, le=10)

    sec_user_agent: str = ""

    # Only the test harness may select fixture providers.
    provider_mode: Literal["live", "recorded"] = "live"
    market_data_url: str = ""
    market_data_token: SecretStr | None = None
    price_cache_ttl_minutes: int = Field(default=15, ge=1, le=1440)
    stale_check: bool = True

    login_rate_limit_attempts: int = Field(5, ge=1)
    login_rate_limit_window_minutes: int = Field(15, ge=1)
    login_requests_per_minute: int = Field(30, ge=1)
    registrations_per_hour: int = Field(10, ge=1)
    market_requests_per_minute: int = Field(60, ge=1)
    briefs_per_minute: int = Field(6, ge=1)
    reports_per_hour: int = Field(12, ge=1)
    research_workers: int = Field(2, ge=1, le=4)
    research_queue_limit: int = Field(100, ge=1)
    research_user_limit: int = Field(2, ge=1)

    fixtures_dir: Path = BACKEND_ROOT / "app" / "data" / "fixtures"
    universe_path: Path = BACKEND_ROOT / "app" / "data" / "universe.csv"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @model_validator(mode="after")
    def _harden_production(self) -> "Settings":
        if self.environment != "test" and self.provider_mode != "live":
            raise ValueError("Only live market data is supported. Remove PROVIDER_MODE.")
        if self.market_data_url:
            url = AnyHttpUrl(self.market_data_url)
            if url.scheme != "https" or url.username or url.password or url.query or url.fragment:
                raise ValueError("market_data_url requires an HTTPS base URL")
            if not self.market_data_token or not self.market_data_token.get_secret_value().strip():
                raise ValueError("market_data_token is required with market_data_url")
        elif self.market_data_token:
            raise ValueError("market_data_url is required with market_data_token")
        if self.environment == "production":
            secret = self.jwt_secret.strip()
            if len(secret) < 32 or secret.startswith(("dev-secret", "change-me", "test-secret")):
                raise ValueError("jwt_secret must be overridden in production")
            if not self.cookie_secure:
                raise ValueError("cookie_secure must be true in production")
            if not self.cors_origin_list:
                raise ValueError("cors_origins must include the dashboard's HTTPS origin")
            for origin in self.cors_origin_list:
                try:
                    url = AnyHttpUrl(origin)
                except ValueError as exc:
                    raise ValueError("Invalid URL in cors_origins") from exc
                if (
                    url.scheme != "https"
                    or any(char in origin for char in "*@")
                    or url.path != "/"
                    or url.query is not None
                    or url.fragment is not None
                    or str(url) != origin + "/"
                ):
                    raise ValueError("cors_origins must contain only explicit HTTPS origins")
        if self.cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("cookie_samesite='none' requires cookie_secure")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

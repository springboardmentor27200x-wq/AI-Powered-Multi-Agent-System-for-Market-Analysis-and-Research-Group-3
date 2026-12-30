from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET = "dev-only-secret-change-before-deploying-1234567890"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "MarketPulse"
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db: str = "stock_research"
    jwt_secret: str = DEFAULT_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 720
    cors_origins: str = "http://localhost:5173"
    cache_ttl_seconds: int = 300
    log_level: str = "INFO"
    # Milestone 2: news. Leave the key empty to run without news (the agent reports 'unavailable').
    news_api_key: str = ""
    news_lookback_days: int = 14
    news_max_items: int = 20
    agent_max_retries: int = 2
    # Milestone 3: supervisor. Extra attempts per agent after a transient failure, and the wait before the first retry.
    supervisor_max_retries: int = 2
    supervisor_backoff_seconds: float = 1.0
    # Optional LLM for planning a focused question and writing the executive summary. Empty = rule-based text.
    anthropic_api_key: str = ""
    llm_model: str = "claude-sonnet-5-5"
    # Milestone 4: evaluation. How many of the user's most recent supervised tasks /api/evaluation/summary looks at.
    evaluation_max_tasks: int = 50
    # Optional: your model's current $ per million tokens, so operational cost can be estimated. Left at 0, cost
    # is reported as unknown rather than guessed (prices change and vary by provider).
    anthropic_input_cost_per_mtok: float = 0.0
    anthropic_output_cost_per_mtok: float = 0.0

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()

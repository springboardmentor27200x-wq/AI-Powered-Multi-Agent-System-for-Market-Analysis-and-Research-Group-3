import datetime
from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    Numeric,
    String,
    Text,
    Date,
    DateTime,
    ForeignKey,
    JSON,
    Boolean,
    UniqueConstraint,
    Index
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from backend.app.db.session import Base


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    full_name = Column(String(160), nullable=False)
    email = Column(String(256), nullable=False, unique=True, index=True)
    password_hash = Column(String(512), nullable=False)
    organization = Column(String(160), nullable=True)
    professional_role = Column(String(128), nullable=True)
    role = Column(String(32), nullable=False, default="USER")  # "USER" or "ADMIN"
    is_active = Column(Boolean, nullable=False, default=True)
    last_selected_stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    last_login_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    sessions = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")
    password_reset_tokens = relationship("PasswordResetToken", back_populates="user", cascade="all, delete-orphan")
    login_histories = relationship("LoginHistory", back_populates="user")
    search_histories = relationship("SearchHistory", back_populates="user")
    research_tasks = relationship("ResearchTask", back_populates="user")
    watchlist_items = relationship("WatchlistItem", back_populates="user", cascade="all, delete-orphan")
    assistant_conversations = relationship("AssistantConversation", back_populates="user", cascade="all, delete-orphan")
    last_selected_stock = relationship("Stock", foreign_keys=[last_selected_stock_id])


class UserSession(Base):
    __tablename__ = "user_sessions"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    csrf_token = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_user_sessions_expires_revoked", "expires_at", "revoked_at"),
    )

    user = relationship("User", back_populates="sessions")


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    used_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_pwd_reset_user_active", "user_id", "used_at", "revoked_at", "expires_at"),
    )

    user = relationship("User", back_populates="password_reset_tokens")


class LoginHistory(Base):
    __tablename__ = "login_history"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    attempted_email = Column(String(256), nullable=True)
    login_status = Column(String(32), nullable=False)  # SUCCESS, FAILED, RATE_LIMITED, INACTIVE
    failure_category = Column(String(64), nullable=True)
    attempted_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    user = relationship("User", back_populates="login_histories")


class DemoRequest(Base):
    __tablename__ = "demo_requests"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    full_name = Column(String(160), nullable=False)
    email = Column(String(256), nullable=False, index=True)
    organization = Column(String(160), nullable=False)
    professional_role = Column(String(128), nullable=False)
    preferred_datetime = Column(String(64), nullable=False)
    timezone = Column(String(64), nullable=False)
    requirements = Column(Text, nullable=True)
    status = Column(String(32), nullable=False, default="PENDING")  # PENDING, REVIEWED, CONFIRMED, CANCELLED
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class Stock(Base):
    __tablename__ = "stocks"

    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String(32), nullable=False, index=True)
    name = Column(String(256), nullable=False, index=True)
    exchange = Column(String(16), nullable=False, index=True)  # "NSE", "BSE", "NSE_INDEX", "BSE_INDEX"
    instrument_type = Column(String(24), nullable=False, default="EQUITY", server_default="EQUITY", index=True)  # "EQUITY" or "INDEX"
    isin = Column(String(32), nullable=True, index=True)
    sector = Column(String(128), nullable=True)
    industry = Column(String(128), nullable=True)
    currency = Column(String(8), nullable=False, default="INR")
    provider_symbol = Column(String(64), nullable=False)  # e.g., "RELIANCE.NS" or "500325.BO"
    bse_code = Column(String(32), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    __table_args__ = (
        UniqueConstraint("ticker", "exchange", name="uq_stock_ticker_exchange"),
    )

    # Relationships
    market_prices = relationship("MarketPrice", back_populates="stock", cascade="all, delete-orphan")
    financial_documents = relationship("FinancialDocument", back_populates="stock", cascade="all, delete-orphan")
    financial_news = relationship("FinancialNews", back_populates="stock", cascade="all, delete-orphan")
    ingestion_jobs = relationship("IngestionJob", back_populates="stock", cascade="all, delete-orphan")
    financial_metrics = relationship("FinancialMetric", back_populates="stock", cascade="all, delete-orphan")
    search_histories = relationship("SearchHistory", back_populates="stock")
    research_tasks = relationship("ResearchTask", back_populates="stock", cascade="all, delete-orphan")
    agent_results = relationship("AgentResult", back_populates="stock", cascade="all, delete-orphan")


class SearchHistory(Base):
    __tablename__ = "search_history"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    session_id = Column(String(36), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    search_action_id = Column(String(64), nullable=True, index=True)
    search_query = Column(String(256), nullable=False)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="SET NULL"), nullable=True, index=True)
    exchange = Column(String(16), nullable=True)
    result_count = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, default="FOUND")  # FOUND, NOT_FOUND, SELECTED, FAILED
    searched_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    selected_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_search_history_session_time", "session_id", "searched_at"),
        Index("ix_search_history_searched_at", "searched_at"),
        UniqueConstraint("user_id", "search_action_id", name="uq_search_history_user_action"),
    )

    stock = relationship("Stock", back_populates="search_histories")
    user = relationship("User", back_populates="search_histories")


class MarketPrice(Base):
    __tablename__ = "market_prices"

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    date = Column(Date, nullable=False, index=True)
    open = Column(Numeric(14, 4), nullable=False)
    high = Column(Numeric(14, 4), nullable=False)
    low = Column(Numeric(14, 4), nullable=False)
    close = Column(Numeric(14, 4), nullable=False)
    adj_close = Column(Numeric(14, 4), nullable=True)
    volume = Column(BigInteger, nullable=False)
    source = Column(String(64), nullable=False, default="yfinance")
    retrieved_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    __table_args__ = (
        UniqueConstraint("stock_id", "date", name="uq_stock_date_market_price"),
        Index("ix_market_prices_stock_date", "stock_id", "date"),
    )

    stock = relationship("Stock", back_populates="market_prices")


class FinancialDocument(Base):
    __tablename__ = "financial_documents"

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(512), nullable=False)
    document_type = Column(String(64), nullable=False)
    publication_date = Column(Date, nullable=True)
    fiscal_year = Column(String(32), nullable=True)
    fiscal_quarter = Column(String(16), nullable=True)
    reporting_period = Column(String(64), nullable=True)
    source_url = Column(Text, nullable=False)
    source_name = Column(String(128), nullable=False)
    file_format = Column(String(16), nullable=False, default="PDF")
    file_size_bytes = Column(BigInteger, nullable=True)
    page_count = Column(Integer, nullable=True)
    extraction_status = Column(String(32), nullable=False, default="PENDING")
    extracted_summary = Column(Text, nullable=True)
    raw_metadata = Column(JSON, nullable=True)
    retrieved_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    __table_args__ = (
        UniqueConstraint("stock_id", "source_url", name="uq_stock_document_source_url"),
        Index("ix_financial_docs_stock_type", "stock_id", "document_type"),
    )

    stock = relationship("Stock", back_populates="financial_documents")


class FinancialMetric(Base):
    __tablename__ = "financial_metrics"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    metric_name = Column(String(64), nullable=False, index=True)
    metric_value = Column(Numeric(18, 4), nullable=True)
    currency = Column(String(8), nullable=False, default="INR")
    unit = Column(String(32), nullable=False, default="standard")
    period_start = Column(Date, nullable=True)
    period_end = Column(Date, nullable=True, index=True)
    period_type = Column(String(16), nullable=False, default="annual")
    reporting_basis = Column(String(32), nullable=False, default="consolidated")
    source_name = Column(String(128), nullable=False)
    source_url = Column(Text, nullable=True)
    retrieved_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    validation_status = Column(String(32), nullable=False, default="VALID")

    __table_args__ = (
        UniqueConstraint("stock_id", "metric_name", "period_end", "period_type", "reporting_basis", name="uq_stock_metric_period"),
        Index("ix_financial_metrics_lookup", "stock_id", "metric_name", "period_end"),
    )

    stock = relationship("Stock", back_populates="financial_metrics")


class FinancialNews(Base):
    __tablename__ = "financial_news"

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    headline = Column(Text, nullable=False)
    publisher = Column(String(256), nullable=False)
    url = Column(Text, nullable=False)
    canonical_url = Column(Text, nullable=True, index=True)
    content_hash = Column(String(64), nullable=False, index=True)
    story_fingerprint = Column(String(64), nullable=True, index=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    retrieved_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    source_type = Column(String(64), nullable=False)
    source_name = Column(String(128), nullable=False)
    excerpt = Column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("stock_id", "content_hash", name="uq_stock_news_content_hash"),
        UniqueConstraint("stock_id", "story_fingerprint", name="uq_stock_news_story_fingerprint"),
        Index("ix_financial_news_stock_published", "stock_id", "published_at"),
    )

    stock = relationship("Stock", back_populates="financial_news")


class WorkspaceSelectionEvent(Base):
    __tablename__ = "workspace_selection_events"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    source_surface = Column(String(32), nullable=False, default="WORKSPACE_SWITCH")
    action_id = Column(String(64), nullable=True, index=True)
    selected_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    stock = relationship("Stock")
    user = relationship("User")


class DataSource(Base):
    __tablename__ = "data_sources"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(64), unique=True, nullable=False, index=True)
    category = Column(String(32), nullable=False)
    status = Column(String(32), nullable=False, default="AVAILABLE")
    last_successful_retrieval = Column(DateTime(timezone=True), nullable=True)
    last_failed_retrieval = Column(DateTime(timezone=True), nullable=True)
    record_count = Column(Integer, nullable=False, default=0)
    latest_ingestion_records = Column(Integer, nullable=True)
    last_stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="SET NULL"), nullable=True)
    last_stock_record_count = Column(Integer, nullable=True)
    error_message = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"

    id = Column(Integer, primary_key=True, index=True)
    job_type = Column(String(32), nullable=False)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=True, index=True)
    status = Column(String(32), nullable=False, default="RUNNING")
    records_ingested = Column(Integer, nullable=False, default=0)
    records_skipped = Column(Integer, nullable=False, default=0)
    error_details = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    stock = relationship("Stock", back_populates="ingestion_jobs")


class ResearchTask(Base):
    __tablename__ = "research_tasks"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    session_id = Column(String(64), nullable=True, index=True)
    analysis_period = Column(String(32), default="1y", nullable=False)
    requested_agents = Column(String(256), nullable=False, default="ALL")
    status = Column(String(32), nullable=False, default="COMPLETED")
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    started_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    error_details = Column(Text, nullable=True)

    stock = relationship("Stock", back_populates="research_tasks")
    user = relationship("User", back_populates="research_tasks")
    agent_results = relationship("AgentResult", back_populates="research_task", cascade="all, delete-orphan")


class AgentResult(Base):
    __tablename__ = "agent_results"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    research_task_id = Column(Integer, ForeignKey("research_tasks.id", ondelete="CASCADE"), nullable=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name = Column(String(64), nullable=False, index=True)
    status = Column(String(32), nullable=False, default="COMPLETED")
    calculated_metrics = Column(JSON, nullable=True)
    analysis_output = Column(JSON, nullable=False)
    source_references = Column(JSON, nullable=True)
    limitations = Column(JSON, nullable=True)
    ai_available = Column(Boolean, nullable=False, default=False)
    model_name = Column(String(64), nullable=True)
    input_data_timestamp = Column(DateTime(timezone=True), nullable=True)
    input_version = Column(String(128), nullable=True, index=True)
    methodology_version = Column(String(32), nullable=True, index=True)
    analysis_period = Column(String(32), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    execution_duration_ms = Column(Integer, nullable=True)
    error_details = Column(Text, nullable=True)

    __table_args__ = (
        Index("ix_agent_results_lookup", "stock_id", "agent_name", "created_at"),
        Index("ix_agent_results_created_agent", "created_at", "agent_name"),
    )

    stock = relationship("Stock", back_populates="agent_results")
    research_task = relationship("ResearchTask", back_populates="agent_results")


class WorkflowExecution(Base):
    __tablename__ = "workflow_executions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workflow_id = Column(String(64), unique=True, nullable=False, index=True)
    research_task_id = Column(Integer, ForeignKey("research_tasks.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    idempotency_key = Column(String(128), nullable=True, index=True)
    worker_instance_id = Column(String(64), nullable=True, index=True)
    analysis_period = Column(String(32), nullable=False, default="1y")
    force_refresh = Column(Boolean, nullable=False, default=False)
    workflow_input_snapshot_id = Column(String(128), nullable=True, index=True)
    snapshot_capture_time = Column(DateTime(timezone=True), nullable=True)
    agent_input_fingerprints = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=True)
    linked_result_ids = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=True)
    execution_status = Column(String(32), nullable=False, default="PENDING", index=True)
    node_statuses = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=False, default=dict)
    agent_execution_statuses = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=False, default=dict)
    errors = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=False, default=list)
    warnings = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=False, default=list)
    data_coverage_limitations = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=False, default=dict)
    detected_conflicts = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=False, default=list)
    consolidated_report = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=True)
    methodology_versions = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=True)
    validation_telemetry = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=True)
    report_schema_version = Column(String(32), nullable=False, default="1.0")
    is_report_persisted = Column(Boolean, nullable=False, default=False)
    ai_available = Column(Boolean, nullable=False, default=False)
    model_name = Column(String(64), nullable=True)
    execution_duration_ms = Column(Integer, nullable=True)
    report_generated_at = Column(DateTime(timezone=True), nullable=True)
    started_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_workflow_exec_user_idempotency"),
        Index("ix_workflow_exec_user_stock_created", "user_id", "stock_id", "created_at"),
        Index("ix_workflow_exec_created_status", "created_at", "execution_status"),
    )

    stock = relationship("Stock")
    user = relationship("User")
    research_task = relationship("ResearchTask")


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    __table_args__ = (
        UniqueConstraint("user_id", "stock_id", name="uq_watchlist_user_stock"),
    )

    user = relationship("User", back_populates="watchlist_items")
    stock = relationship("Stock")


class AssistantConversation(Base):
    __tablename__ = "assistant_conversations"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    conversation_uid = Column(String(64), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(200), nullable=False, default="New Research Conversation")
    last_intent = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False, index=True)

    __table_args__ = (
        Index("ix_assistant_conv_user_updated", "user_id", "updated_at"),
    )

    user = relationship("User", back_populates="assistant_conversations")
    stock = relationship("Stock")
    messages = relationship("AssistantMessage", back_populates="conversation", cascade="all, delete-orphan")


class AssistantMessage(Base):
    __tablename__ = "assistant_messages"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    conversation_id = Column(Integer, ForeignKey("assistant_conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(24), nullable=False)  # USER or ASSISTANT
    content = Column(Text, nullable=False)
    request_idempotency_key = Column(String(128), nullable=True, index=True)
    resolved_intent = Column(String(64), nullable=True)
    context_snapshot = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=True)
    evidence_references = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=True)
    execution_metadata = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=True)
    status = Column(String(32), nullable=False, default="COMPLETED")  # COMPLETED, FALLBACK, FAILED, UNSUPPORTED
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "user_id",
            "role",
            "request_idempotency_key",
            name="uq_assistant_msg_idempotency",
        ),
        Index("ix_assistant_msg_conv_created", "conversation_id", "created_at"),
        Index("ix_assistant_msg_created_role", "created_at", "role", "resolved_intent"),
    )

    conversation = relationship("AssistantConversation", back_populates="messages")
    user = relationship("User")


class ProviderUsageLog(Base):
    """Non-PII technical call telemetry for external AI/data providers and quota enforcement."""

    __tablename__ = "provider_usage_logs"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    provider_name = Column(String(32), nullable=False, index=True)
    operation = Column(String(64), nullable=False)
    status = Column(String(24), nullable=False, index=True)
    model_name = Column(String(64), nullable=True)
    error_category = Column(String(64), nullable=True)
    http_status = Column(Integer, nullable=True)
    latency_ms = Column(Integer, nullable=True)
    prompt_tokens = Column(Integer, nullable=True)
    completion_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    retry_after_seconds = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    __table_args__ = (
        Index("ix_provider_usage_provider_created", "provider_name", "created_at"),
    )

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    username = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    research_tasks = relationship("ResearchTask", back_populates="user", cascade="all, delete-orphan")
    saved_stocks = relationship("SavedStock", back_populates="user", cascade="all, delete-orphan")
    stock_history = relationship("StockHistory", back_populates="user", cascade="all, delete-orphan")


class ResearchTask(Base):
    __tablename__ = "research_tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name="ck_research_tasks_status",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String(24), nullable=False, index=True)
    market = Column(String(16), nullable=True)
    currency = Column(String(3), nullable=True)
    range_mode = Column(String(24), nullable=False, default="since_year")
    start_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)
    status = Column(String(16), nullable=False, default="queued", server_default="queued")
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    user = relationship("User", back_populates="research_tasks")
    agent_results = relationship("AgentResult", back_populates="research_task", cascade="all, delete-orphan")
    source_documents = relationship("SourceDocument", back_populates="research_task", cascade="all, delete-orphan")
    research_report = relationship(
        "ResearchReport",
        back_populates="research_task",
        cascade="all, delete-orphan",
        uselist=False,
    )


class AgentResult(Base):
    __tablename__ = "agent_results"
    __table_args__ = (
        UniqueConstraint("research_task_id", "agent_name", "attempt", name="uq_agent_result_attempt"),
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'partial', 'unavailable', 'failed')",
            name="ck_agent_results_status",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    research_task_id = Column(
        Integer,
        ForeignKey("research_tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    agent_name = Column(String(80), nullable=False)
    attempt = Column(Integer, nullable=False, default=1, server_default="1")
    status = Column(String(16), nullable=False, default="queued", server_default="queued")
    result_json = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    research_task = relationship("ResearchTask", back_populates="agent_results")


class SourceDocument(Base):
    __tablename__ = "source_documents"
    __table_args__ = (
        UniqueConstraint("research_task_id", "url", name="uq_source_document_task_url"),
    )

    id = Column(Integer, primary_key=True, index=True)
    research_task_id = Column(
        Integer,
        ForeignKey("research_tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider = Column(String(80), nullable=False)
    external_id = Column(String(160), nullable=True)
    title = Column(String(500), nullable=False)
    url = Column(Text, nullable=False)
    snippet = Column(Text, nullable=True)
    source_name = Column(String(200), nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    metadata_json = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    research_task = relationship("ResearchTask", back_populates="source_documents")


class ResearchReport(Base):
    __tablename__ = "research_reports"

    id = Column(Integer, primary_key=True, index=True)
    research_task_id = Column(
        Integer,
        ForeignKey("research_tasks.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    title = Column(String(300), nullable=False)
    executive_summary = Column(Text, nullable=True)
    report_json = Column(JSON, nullable=True)
    generated_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    research_task = relationship("ResearchTask", back_populates="research_report")


class SavedStock(Base):
    __tablename__ = "saved_stocks"
    __table_args__ = (
        UniqueConstraint("user_id", "symbol", name="uq_saved_stock_user_symbol"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String(24), nullable=False)
    company_name = Column(String(200), nullable=True)
    exchange = Column(String(32), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    user = relationship("User", back_populates="saved_stocks")


class StockHistory(Base):
    __tablename__ = "stock_history"
    __table_args__ = (
        UniqueConstraint("user_id", "symbol", name="uq_stock_history_user_symbol"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String(24), nullable=False, index=True)
    company_name = Column(String(200), nullable=True)
    exchange = Column(String(16), nullable=True)
    view_count = Column(Integer, nullable=False, default=1, server_default="1")
    last_viewed_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)

    user = relationship("User", back_populates="stock_history")


class ProviderSnapshot(Base):
    """Last successful provider response, retained across API restarts."""
    __tablename__ = "provider_snapshots"
    __table_args__ = (UniqueConstraint("provider", "cache_key", name="uq_provider_snapshot_key"),)

    id = Column(Integer, primary_key=True, index=True)
    provider = Column(String(80), nullable=False, index=True)
    cache_key = Column(String(300), nullable=False)
    payload = Column(JSON, nullable=False)
    fetched_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class AdminAccount(Base):
    __tablename__ = "admin_accounts"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(80), unique=True, index=True, nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=True)
    password_hash = Column(String, nullable=False)
    role = Column(String(32), nullable=False, default="superadmin", server_default="superadmin")
    is_active = Column(Boolean, nullable=False, default=True, server_default="1")
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class LoginSession(Base):
    __tablename__ = "login_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    admin_id = Column(Integer, ForeignKey("admin_accounts.id", ondelete="CASCADE"), nullable=True, index=True)
    logged_in_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    logged_out_at = Column(DateTime(timezone=True), nullable=True)
    ip_address = Column(String(64), nullable=True)
    user_agent = Column(String(300), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, server_default="1")


class ActivityEvent(Base):
    __tablename__ = "activity_events"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    event_type = Column(String(50), nullable=False, index=True)
    target = Column(String(300), nullable=True)
    status = Column(String(20), nullable=False, default="success", server_default="success")
    duration_ms = Column(Integer, nullable=True)
    error_message = Column(Text, nullable=True)
    metadata_json = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)


class AgentSetting(Base):
    __tablename__ = "agent_settings"

    id = Column(Integer, primary_key=True)
    agent_name = Column(String(80), unique=True, nullable=False)
    display_name = Column(String(120), nullable=False)
    description = Column(Text, nullable=False)
    enabled = Column(Boolean, nullable=False, default=True, server_default="1")
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class ChatbotUsage(Base):
    __tablename__ = "chatbot_usage"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    status = Column(String(20), nullable=False, default="success", server_default="success")
    source = Column(String(30), nullable=True)
    duration_ms = Column(Integer, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key = Column(String(100), primary_key=True)
    value = Column(JSON, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class AdminNotification(Base):
    __tablename__ = "admin_notifications"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    severity = Column(String(20), nullable=False, default="info", server_default="info")
    is_read = Column(Boolean, nullable=False, default=False, server_default="0")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)


class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    admin_id = Column(Integer, ForeignKey("admin_accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(100), nullable=False)
    target = Column(String(300), nullable=True)
    status = Column(String(20), nullable=False, default="success", server_default="success")
    details = Column(JSON, nullable=True)
    ip_address = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)

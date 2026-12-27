
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, JSON
from datetime import datetime

from app.db.database import Base


class User(Base):
    __tablename__ = "users"

    user_id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class ResearchTask(Base):
    __tablename__ = "research_tasks"

    task_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=True)
    ticker = Column(String, nullable=False)
    market = Column(String, default="NSE")
    requested_period = Column(String, default="1y")
    status = Column(String, default="pending")
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)


class AgentResult(Base):
    __tablename__ = "agent_results"

    result_id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("research_tasks.task_id"))
    agent_name = Column(String, nullable=False)
    status = Column(String, default="pending")
    output_json = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class SourceDocument(Base):
    __tablename__ = "source_documents"

    source_id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("research_tasks.task_id"))
    source_type = Column(String)
    title = Column(String)
    source_url = Column(Text)
    published_at = Column(DateTime, nullable=True)
    retrieved_at = Column(DateTime, default=datetime.utcnow)
    content_hash = Column(String)


class ResearchReport(Base):
    __tablename__ = "research_reports"

    report_id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("research_tasks.task_id"))
    report_content = Column(Text)
    summary = Column(Text)
    limitations = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class SavedStock(Base):
    __tablename__ = "saved_stocks"

    saved_stock_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id"))
    ticker = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

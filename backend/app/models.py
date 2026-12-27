from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from app.database import Base

def utcnow():
    return datetime.now(timezone.utc)

class User(Base):
    __tablename__ = "users"
    user_id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    preferred_market = Column(String(32), default="US")
    preferred_period = Column(String(16), default="6mo")
    created_at = Column(DateTime, default=utcnow)
    tasks = relationship("ResearchTask", back_populates="user")
    saved_stocks = relationship("SavedStock", back_populates="user")

class ResearchTask(Base):
    __tablename__ = "research_tasks"
    task_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False, index=True)
    ticker = Column(String(32), nullable=False, index=True)
    market = Column(String(32), default="US")
    requested_period = Column(String(16), default="6mo")
    status = Column(String(32), default="pending")
    created_at = Column(DateTime, default=utcnow)
    completed_at = Column(DateTime, nullable=True)
    user = relationship("User", back_populates="tasks")
    agent_results = relationship("AgentResult", back_populates="task", cascade="all, delete-orphan")
    source_documents = relationship("SourceDocument", back_populates="task", cascade="all, delete-orphan")
    report = relationship("ResearchReport", back_populates="task", uselist=False, cascade="all, delete-orphan")

class AgentResult(Base):
    __tablename__ = "agent_results"
    result_id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("research_tasks.task_id"), nullable=False, index=True)
    agent_name = Column(String(64), nullable=False)
    status = Column(String(32), default="pending")
    output_json = Column(Text, default="{}")
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    task = relationship("ResearchTask", back_populates="agent_results")

class SourceDocument(Base):
    __tablename__ = "source_documents"
    source_id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("research_tasks.task_id"), nullable=False, index=True)
    source_type = Column(String(32), nullable=False)
    title = Column(String(512), nullable=False)
    source_url = Column(String(1024), default="")
    published_at = Column(String(64), default="")
    retrieved_at = Column(DateTime, default=utcnow)
    content_hash = Column(String(64), default="")
    task = relationship("ResearchTask", back_populates="source_documents")

class ResearchReport(Base):
    __tablename__ = "research_reports"
    report_id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("research_tasks.task_id"), unique=True, nullable=False)
    report_content = Column(Text, nullable=False)
    summary = Column(Text, default="")
    limitations = Column(Text, default="")
    created_at = Column(DateTime, default=utcnow)
    task = relationship("ResearchTask", back_populates="report")

class SavedStock(Base):
    __tablename__ = "saved_stocks"
    saved_stock_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False, index=True)
    ticker = Column(String(32), nullable=False)
    created_at = Column(DateTime, default=utcnow)
    user = relationship("User", back_populates="saved_stocks")

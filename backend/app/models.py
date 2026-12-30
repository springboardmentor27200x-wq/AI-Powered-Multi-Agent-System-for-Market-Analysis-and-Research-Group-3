"""MongoDB collections and indexes (Section 8 of the project brief).

Document shapes (ids are ObjectIds, exposed to the API as strings):

users              {email, password_hash, preferences{default_market, default_period}, created_at}
research_tasks     {user_id, ticker, market, requested_period, status, created_at, completed_at}
agent_results      {task_id, agent_name, status, output_json, error_message, created_at}
source_documents   {task_id, source_type, title, source_url, published_at, retrieved_at, content_hash}
research_reports   {task_id, report_content, summary, limitations, created_at}
saved_stocks       {user_id, ticker, market, name, created_at}

MongoDB creates collections lazily; the indexes below are what enforce
uniqueness (one account per email, one saved entry per user+ticker).
"""
from datetime import datetime, timezone

from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database

USERS = "users"
RESEARCH_TASKS = "research_tasks"
AGENT_RESULTS = "agent_results"
SOURCE_DOCUMENTS = "source_documents"
RESEARCH_REPORTS = "research_reports"
SAVED_STOCKS = "saved_stocks"
ASSISTANT_CONVERSATIONS = "assistant_conversations"
ALERT_RULES = "alert_rules"
ALERT_EVENTS = "alert_events"

DEFAULT_PREFERENCES = {"default_market": "NSE", "default_period": "1y"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_indexes(db: Database) -> None:
    db[ALERT_RULES].create_index([("user_id", ASCENDING), ("ticker", ASCENDING), ("condition", ASCENDING), ("threshold", ASCENDING)], unique=True)
    db[ALERT_EVENTS].create_index([("user_id", ASCENDING), ("triggered_at", DESCENDING)])
    db[ASSISTANT_CONVERSATIONS].create_index([("user_id", ASCENDING), ("task_id", ASCENDING), ("created_at", DESCENDING)])
    db[USERS].create_index("email", unique=True)
    db[RESEARCH_TASKS].create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    db[AGENT_RESULTS].create_index("task_id")
    db[SOURCE_DOCUMENTS].create_index("task_id")
    db[RESEARCH_REPORTS].create_index("task_id", unique=True)
    db[SAVED_STOCKS].create_index([("user_id", ASCENDING), ("ticker", ASCENDING)], unique=True)

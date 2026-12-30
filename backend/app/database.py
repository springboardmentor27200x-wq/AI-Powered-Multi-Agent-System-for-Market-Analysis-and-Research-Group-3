"""MongoDB connection. One shared MongoClient (it manages its own connection pool)."""
from functools import lru_cache

from pymongo import MongoClient
from pymongo.database import Database

from app.config import get_settings


@lru_cache
def get_client() -> MongoClient:
    s = get_settings()
    return MongoClient(s.mongodb_uri, serverSelectionTimeoutMS=5000, tz_aware=True)


def get_db() -> Database:
    """FastAPI dependency; tests override it with an in-memory mongomock database."""
    return get_client()[get_settings().mongodb_db]

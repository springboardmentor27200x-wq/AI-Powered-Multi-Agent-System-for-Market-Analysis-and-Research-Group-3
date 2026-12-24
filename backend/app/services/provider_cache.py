"""Best-effort persistent cache for successful external provider responses."""
import logging
from datetime import datetime, timezone

from app.db.database import SessionLocal
from app.db.models import ProviderSnapshot

logger = logging.getLogger(__name__)


def save_snapshot(provider: str, key: str, payload):
    db = SessionLocal()
    try:
        row = db.query(ProviderSnapshot).filter_by(provider=provider, cache_key=key).first()
        if row is None:
            row = ProviderSnapshot(provider=provider, cache_key=key, payload=payload)
            db.add(row)
        else:
            row.payload = payload
            row.fetched_at = datetime.now(timezone.utc)
        db.commit()
        return row.fetched_at
    except Exception:
        db.rollback()
        logger.exception("Unable to persist %s provider snapshot", provider)
        return None
    finally:
        db.close()


def load_snapshot(provider: str, key: str):
    db = SessionLocal()
    try:
        row = db.query(ProviderSnapshot).filter_by(provider=provider, cache_key=key).first()
        if row is None:
            return None
        fetched_at = row.fetched_at
        if fetched_at.tzinfo is None:
            fetched_at = fetched_at.replace(tzinfo=timezone.utc)
        return row.payload, fetched_at
    except Exception:
        logger.exception("Unable to read %s provider snapshot", provider)
        return None
    finally:
        db.close()

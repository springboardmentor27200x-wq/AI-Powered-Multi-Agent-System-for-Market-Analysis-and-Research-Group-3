"""Short-lived thread-safe in-memory cache for deterministic market data bundles."""

from threading import Lock
import time
from typing import Any, Dict, Optional, Tuple

_CACHE: Dict[Tuple[str, str], Tuple[float, Dict[str, Any]]] = {}
_LOCK = Lock()
DEFAULT_TTL_SECONDS = 120.0


def get_cached_bundle(yf_symbol: str, period: str, ttl_seconds: float = DEFAULT_TTL_SECONDS) -> Optional[Dict[str, Any]]:
    key = (yf_symbol.upper(), period)
    now = time.monotonic()
    with _LOCK:
        entry = _CACHE.get(key)
        if not entry:
            return None
        stored_at, bundle = entry
        if (now - stored_at) > ttl_seconds:
            _CACHE.pop(key, None)
            return None
        return bundle


def set_cached_bundle(yf_symbol: str, period: str, bundle: Dict[str, Any]) -> None:
    key = (yf_symbol.upper(), period)
    with _LOCK:
        _CACHE[key] = (time.monotonic(), bundle)

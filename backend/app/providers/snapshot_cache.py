"""Process-local coalescing of public provider snapshots, never account data."""

from collections import OrderedDict
from collections.abc import Callable, Hashable
from concurrent.futures import Future
from copy import deepcopy
from threading import Lock
from time import monotonic
from urllib.error import HTTPError

from yfinance.exceptions import YFRateLimitError

from app.providers.base import ProviderUnavailableError


class ProviderThrottled(ProviderUnavailableError):
    """The upstream requested a pause or the local concurrency budget is full."""


class SnapshotCache[T]:
    """Bound completed entries and concurrent loads. Set ttl=0 to only share misses."""

    def __init__(self, *, ttl: int, size: int, concurrency: int):
        self.ttl = ttl
        self.size = size
        self.concurrency = concurrency
        self._lock = Lock()
        self._ready: OrderedDict[Hashable, tuple[float, T]] = OrderedDict()
        self._pending: dict[Hashable, Future[T]] = {}
        self._paused_until = 0.0

    def get(self, key: Hashable, load: Callable[[], T]) -> T:
        with self._lock:
            now = monotonic()
            entry = self._ready.pop(key, None)
            if entry and entry[0] > now:
                self._ready[key] = entry
            else:
                entry = None
                pending = self._pending.get(key)
                if pending is None:
                    if now < self._paused_until or len(self._pending) >= self.concurrency:
                        raise ProviderThrottled("Provider temporarily busy.")
                    self._pending[key] = future = Future()

        # Keep both public network access and snapshot copies outside the lock.
        if entry:
            return deepcopy(entry[1])
        if pending is not None:
            return deepcopy(pending.result(timeout=30))

        try:
            result = load()
        except BaseException as exc:
            with self._lock:
                if isinstance(exc, (ProviderThrottled, YFRateLimitError)) or (
                    isinstance(exc, HTTPError) and exc.code == 429
                ):
                    self._paused_until = monotonic() + 60
                    exc = ProviderThrottled("Provider rate limit reached.")
                self._pending.pop(key)
                future.set_exception(exc)
            raise exc

        with self._lock:
            if self.ttl:
                self._ready[key] = (monotonic() + self.ttl, result)
                if len(self._ready) > self.size:
                    self._ready.popitem(last=False)
            self._pending.pop(key)
            future.set_result(result)
        return deepcopy(result)

"""Bounded, thread-safe in-memory TTL cache for read-only analytics responses.

Designed for single-instance deployments (e.g. Render Web Service). Cache entries
live in process memory and are cleared when the Render instance restarts or redeploys.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Callable, Generic, TypeVar

T = TypeVar("T")


@dataclass
class _CacheEntry(Generic[T]):
    value: T
    expires_at: float


def _clone_value(value: T) -> T:
    """Return an isolated copy for Pydantic models so callers cannot mutate cached state."""
    model_copy = getattr(value, "model_copy", None)
    if callable(model_copy):
        return model_copy(deep=True)
    return value


class AnalyticsTTLCache:
    """Bounded LRU + TTL in-memory cache safe across threads and async coroutines."""

    def __init__(
        self,
        *,
        max_entries: int = 256,
        ttl_seconds: int = 300,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._max_entries = max(1, max_entries)
        self._ttl_seconds = max(0, ttl_seconds)
        self._clock = clock or time.monotonic
        self._lock = threading.RLock()
        self._entries: OrderedDict[str, _CacheEntry[Any]] = OrderedDict()
        self._hits = 0
        self._misses = 0

    @property
    def enabled(self) -> bool:
        return self._ttl_seconds > 0

    def configure(self, *, max_entries: int, ttl_seconds: int) -> None:
        """Update cache limits and prune stale/excess items cleanly."""
        with self._lock:
            self._max_entries = max(1, max_entries)
            self._ttl_seconds = max(0, ttl_seconds)
            if not self.enabled:
                self._entries.clear()
                return
            self._purge_expired_locked()
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def _purge_expired_locked(self) -> None:
        now = self._clock()
        expired = [k for k, entry in self._entries.items() if entry.expires_at <= now]
        for key in expired:
            del self._entries[key]

    def get(self, key: str) -> Any | None:
        """Return a fresh cached value, or None on miss/expiry/disabled."""
        if not self.enabled:
            return None
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                self._misses += 1
                return None
            if entry.expires_at <= self._clock():
                del self._entries[key]
                self._misses += 1
                return None
            self._entries.move_to_end(key)
            self._hits += 1
            return _clone_value(entry.value)

    def set(self, key: str, value: Any, *, ttl_seconds: int | None = None) -> None:
        """Store a successful response value; never store None."""
        effective_ttl = self._ttl_seconds if ttl_seconds is None else max(0, ttl_seconds)
        if effective_ttl <= 0 or value is None:
            return
        with self._lock:
            self._purge_expired_locked()
            if key in self._entries:
                del self._entries[key]
            elif len(self._entries) >= self._max_entries:
                self._entries.popitem(last=False)
            self._entries[key] = _CacheEntry(
                value=_clone_value(value),
                expires_at=self._clock() + effective_ttl,
            )

    def clear(self) -> None:
        """Invalidate all cached entries."""
        with self._lock:
            self._entries.clear()

    def stats(self) -> dict[str, int | bool]:
        """Return current cache utilization without exposing keys or values."""
        with self._lock:
            self._purge_expired_locked()
            return {
                "enabled": self.enabled,
                "entries": len(self._entries),
                "max_entries": self._max_entries,
                "ttl_seconds": self._ttl_seconds,
                "hits": self._hits,
                "misses": self._misses,
            }


analytics_cache = AnalyticsTTLCache()

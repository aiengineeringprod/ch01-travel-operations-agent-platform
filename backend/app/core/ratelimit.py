"""Fixed-window rate limiters for mutating requests (429 on excess).

* ``FixedWindowLimiter`` (default): in process. Each replica counts separately.
* ``RedisFixedWindowLimiter`` (FEATURE_SHARED_RATE_LIMIT=on): one counter per caller in Redis, shared by
  every API replica. If Redis is unreachable the request is allowed and the failure is logged, because
  a rate-limit outage must not become an API outage; the failure is visible in logs and metrics.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

logger = logging.getLogger("ratelimit")


class FixedWindowLimiter:
    def __init__(self, limit_per_minute: int, clock=time.monotonic):
        self.limit = limit_per_minute
        self._clock = clock
        self._lock = threading.Lock()
        self._windows: dict[str, tuple[int, int]] = {}

    def allow(self, key: str) -> bool:
        window = int(self._clock() // 60)
        with self._lock:
            current, count = self._windows.get(key, (window, 0))
            if current != window:
                current, count = window, 0
            count += 1
            self._windows[key] = (current, count)
            if len(self._windows) > 10_000:
                self._windows = {k: v for k, v in self._windows.items() if v[0] == window}
            return count <= self.limit


class RedisFixedWindowLimiter:
    """Shared fixed-window counter: INCR per (caller, minute) with a TTL slightly longer than the window."""

    def __init__(self, limit_per_minute: int, client: Any, *, prefix: str = "ratelimit", clock=time.time):
        self.limit = limit_per_minute
        self._client = client
        self._prefix = prefix
        self._clock = clock

    def allow(self, key: str) -> bool:
        window = int(self._clock() // 60)
        redis_key = f"{self._prefix}:{window}:{key}"
        try:
            count = int(self._client.incr(redis_key))
            if count == 1:
                self._client.expire(redis_key, 70)
        except Exception as exc:  # noqa: BLE001 - fail open, but never silently
            logger.error("shared rate limit unavailable; allowing request", extra={"fields": {"error": type(exc).__name__}})
            return True
        return count <= self.limit


def build_limiter(limit_per_minute: int, *, shared: bool, redis_url: str | None = None, client: Any | None = None):
    """Choose the limiter. ``client`` lets tests inject a fake Redis; production builds one from REDIS_URL."""
    if not shared:
        return FixedWindowLimiter(limit_per_minute)
    if client is None:
        import redis

        client = redis.Redis.from_url(redis_url or "", socket_timeout=0.5, socket_connect_timeout=0.5)
    return RedisFixedWindowLimiter(limit_per_minute, client)

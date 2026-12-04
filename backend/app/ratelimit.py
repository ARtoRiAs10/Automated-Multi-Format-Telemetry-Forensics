"""In-memory fixed-window rate limiting for air-gapped deployments.

The limiter is process-local, so the backend image runs a single uvicorn worker
(see Dockerfile). Use a Redis-backed limiter if horizontal scaling is required.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from app.config import settings


class RateLimiter:
    def __init__(self, limit: int):
        self.limit = max(1, limit)
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            bucket = self._hits[key]
            while bucket and now - bucket[0] > 60.0:
                bucket.popleft()
            if len(bucket) >= self.limit:
                return False
            bucket.append(now)
            return True


limiter = RateLimiter(settings()["rate_limit"])
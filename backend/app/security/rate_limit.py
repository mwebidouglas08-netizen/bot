
from __future__ import annotations

import time
from collections import defaultdict, deque
from fastapi import Request, HTTPException

from ..config import get_settings


class InMemoryRateLimiter:
    def __init__(self) -> None:
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.time()
        q = self.hits[key]
        cutoff = now - window_seconds
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(status_code=429, detail="Rate limit exceeded")
        q.append(now)


rate_limiter = InMemoryRateLimiter()


async def rate_limit_dependency(request: Request) -> None:
    settings = get_settings()
    client = request.client.host if request.client else "unknown"
    key = f"{client}:{request.url.path}"
    rate_limiter.check(key, settings.rate_limit_per_minute, 60)

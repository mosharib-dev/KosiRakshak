import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from app.core.config import settings

_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(max_calls: int, window_seconds: int):
    """Simple in-memory sliding-window limiter (per client IP + path). Single-process only."""

    def dep(request: Request):
        if not settings.rate_limit_enabled:
            return
        key = f"{request.client.host if request.client else 'unknown'}:{request.url.path}"
        now = time.monotonic()
        q = _hits[key]
        while q and now - q[0] > window_seconds:
            q.popleft()
        if len(q) >= max_calls:
            raise HTTPException(status_code=429, detail="Too many requests. Please try again later.")
        q.append(now)

    return dep

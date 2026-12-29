"""Simple in-memory sliding-window rate limiter middleware."""
import math
import time
from collections import defaultdict
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Sliding-window rate limiter.

    Limits each client IP to `max_requests` per `window_seconds`.
    Returns a proper HTTP 429 JSONResponse with Retry-After and X-RateLimit-* headers,
    and periodically prunes expired IP buckets to prevent unbounded memory growth.
    """

    MAX_TRACKED_IPS = 10000

    def __init__(self, app, max_requests: int = 30, window_seconds: int = 60):
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_tracked_ips = self.MAX_TRACKED_IPS
        self._requests: dict[str, list[float]] = defaultdict(list)

    def _prune_stale_entries(self, now: float) -> None:
        """Remove expired timestamps and empty IP buckets when map grows large."""
        stale_ips = []
        for ip, timestamps in self._requests.items():
            active = [t for t in timestamps if now - t < self.window_seconds]
            if active:
                self._requests[ip] = active
            else:
                stale_ips.append(ip)
        for ip in stale_ips:
            del self._requests[ip]

    async def dispatch(self, request: Request, call_next):
        client_ip = request.client.host if request.client else "unknown"
        now = time.time()

        if len(self._requests) > self.max_tracked_ips:
            self._prune_stale_entries(now)

        # Clean old entries for this IP
        active = [t for t in self._requests[client_ip] if now - t < self.window_seconds]
        if active:
            self._requests[client_ip] = active
        else:
            self._requests.pop(client_ip, None)

        if len(active) >= self.max_requests:
            oldest = active[0]
            retry_after = max(1, int(math.ceil(self.window_seconds - (now - oldest))))
            return JSONResponse(
                status_code=429,
                content={
                    "detail": (
                        f"Rate limit exceeded. Max {self.max_requests} requests "
                        f"per {self.window_seconds}s."
                    )
                },
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(self.max_requests),
                    "X-RateLimit-Remaining": "0",
                },
            )

        active.append(now)
        self._requests[client_ip] = active
        remaining = max(0, self.max_requests - len(active))

        response = await call_next(request)
        response.headers.setdefault("X-RateLimit-Limit", str(self.max_requests))
        response.headers.setdefault("X-RateLimit-Remaining", str(remaining))
        return response

"""Tests for RateLimitMiddleware and SecurityHeadersMiddleware."""
import os
import sys
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware


def _build_test_app(max_requests: int = 2, window_seconds: int = 60) -> FastAPI:
    test_app = FastAPI()
    test_app.add_middleware(SecurityHeadersMiddleware)
    test_app.add_middleware(
        RateLimitMiddleware,
        max_requests=max_requests,
        window_seconds=window_seconds,
    )

    @test_app.get("/ping")
    async def ping():
        return {"ok": True}

    return test_app


def test_rate_limit_returns_429_json_and_headers():
    client = TestClient(_build_test_app(max_requests=2, window_seconds=60))

    r1 = client.get("/ping")
    assert r1.status_code == 200
    assert r1.headers["X-RateLimit-Limit"] == "2"
    assert r1.headers["X-RateLimit-Remaining"] == "1"

    r2 = client.get("/ping")
    assert r2.status_code == 200
    assert r2.headers["X-RateLimit-Remaining"] == "0"

    r3 = client.get("/ping")
    assert r3.status_code == 429
    assert "Rate limit exceeded" in r3.json()["detail"]
    assert int(r3.headers["Retry-After"]) >= 1
    assert r3.headers["X-RateLimit-Remaining"] == "0"


def test_security_headers_are_attached():
    client = TestClient(_build_test_app(max_requests=5, window_seconds=60))
    res = client.get("/ping")
    assert res.status_code == 200
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert res.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in res.headers["Permissions-Policy"]


def test_rate_limiter_prunes_stale_ip_entries():
    mw = RateLimitMiddleware(FastAPI(), max_requests=2, window_seconds=1)
    old_ts = time.time() - 5
    mw._requests["10.0.0.1"] = [old_ts]
    mw._requests["10.0.0.2"] = [old_ts]

    mw._prune_stale_entries(time.time())
    assert len(mw._requests) == 0

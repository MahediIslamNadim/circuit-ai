"""
Monitoring — Sentry, structured logging, and metrics collection.

Import in main.py and call init_monitoring(app) during startup.
"""
import os
import time
import json
import logging
import logging.handlers
from collections import defaultdict
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response
from fastapi.routing import APIRoute


# ─── Sentry ─────────────────────────────────────────────────────────────────

def init_sentry():
    dsn = os.getenv("SENTRY_DSN", "")
    if dsn:
        import sentry_sdk
        sentry_sdk.init(
            dsn=dsn,
            traces_sample_rate=float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0.1")),
            environment=os.getenv("APP_ENV", "development"),
        )
        return True
    return False


# ─── Structured JSON Logging ────────────────────────────────────────────────

class JSONFormatter(logging.Formatter):
    """Output log records as newline-delimited JSON."""

    def format(self, record: logging.LogRecord) -> str:
        obj = {
            "ts": time.time(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "module": record.module,
            "line": record.lineno,
        }
        if record.exc_info and record.exc_info[0]:
            obj["exc"] = self.formatException(record.exc_info)
        return json.dumps(obj, default=str)


def setup_logging():
    """Configure structured JSON logging. Call once at startup."""
    logger = logging.getLogger("circuit_ai")
    logger.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())

    # Console handler (JSON)
    console = logging.StreamHandler()
    console.setFormatter(JSONFormatter())
    logger.addHandler(console)

    # Also propagate to uvicorn access log if desired
    for name in ("uvicorn", "uvicorn.access", "uvicorn.error"):
        uvi = logging.getLogger(name)
        uvi.handlers.clear()
        uvi.addHandler(console)

    return logger


# ─── Request Metrics (in-memory) ────────────────────────────────────────────

class MetricsCollector:
    """Simple in-memory metrics — endpoint call counts, latencies, error rates."""

    def __init__(self):
        self._started = time.time()
        self._counts: dict[str, int] = defaultdict(int)
        self._latencies: dict[str, list[float]] = defaultdict(list)
        self._errors: dict[str, int] = defaultdict(int)
        self._status_codes: dict[int, int] = defaultdict(int)

    def record(self, method: str, path: str, status: int, duration: float):
        endpoint = f"{method} {path}"
        self._counts[endpoint] += 1
        self._status_codes[status] += 1
        if status >= 400:
            self._errors[endpoint] += 1
        # Keep last 100 latencies per endpoint
        bucket = self._latencies[endpoint]
        bucket.append(duration)
        if len(bucket) > 100:
            bucket.pop(0)

    def snapshot(self) -> dict:
        now = time.time()
        uptime = now - self._started
        result = {
            "uptime_seconds": round(uptime, 1),
            "total_requests": sum(self._counts.values()),
            "total_errors": sum(self._errors.values()),
            "status_codes": dict(self._status_codes),
        }
        endpoints = []
        for ep, count in sorted(self._counts.items()):
            latencies = self._latencies.get(ep, [])
            avg_latency = round(sum(latencies) / len(latencies), 3) if latencies else 0
            endpoints.append({
                "endpoint": ep,
                "count": count,
                "errors": self._errors.get(ep, 0),
                "avg_latency_ms": round(avg_latency * 1000, 1),
            })
        result["endpoints"] = endpoints
        return result


metrics = MetricsCollector()


# ─── FastAPI Middleware ──────────────────────────────────────────────────────

async def metrics_middleware(request: Request, call_next):
    """Record request metrics: count, latency, status."""
    start = time.time()
    response: Response = await call_next(request)
    duration = time.time() - start
    route = request.scope.get("route")
    path = route.path if isinstance(route, APIRoute) else request.url.path
    metrics.record(request.method, path, response.status_code, duration)
    return response


# ─── Init ───────────────────────────────────────────────────────────────────

def init_monitoring(app: FastAPI):
    """Call once during app startup to wire up all monitoring."""
    sentry_ok = init_sentry()
    logger = setup_logging()
    app.middleware("http")(metrics_middleware)
    logger.info("Monitoring initialized", extra={"sentry": sentry_ok})
    return logger

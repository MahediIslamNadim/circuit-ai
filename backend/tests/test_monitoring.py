"""Tests for monitoring module: structured logging, metrics collector, endpoint."""
import pytest
from fastapi.testclient import TestClient
from app.services.monitoring import MetricsCollector, metrics


class TestMetricsCollector:
    """Unit tests for the in-memory metrics collector."""

    def test_record_counts_requests(self):
        c = MetricsCollector()
        c.record("GET", "/api/health", 200, 0.01)
        c.record("POST", "/api/v3/copilot", 200, 0.5)
        c.record("POST", "/api/v3/copilot", 500, 1.2)
        snap = c.snapshot()
        assert snap["total_requests"] == 3
        assert snap["total_errors"] == 1
        assert snap["status_codes"][200] == 2
        assert snap["status_codes"][500] == 1

    def test_avg_latency(self):
        c = MetricsCollector()
        c.record("GET", "/test", 200, 0.1)
        c.record("GET", "/test", 200, 0.3)
        snap = c.snapshot()
        ep = [e for e in snap["endpoints"] if e["endpoint"] == "GET /test"]
        assert len(ep) == 1
        assert ep[0]["avg_latency_ms"] == 200.0

    def test_snapshot_uptime(self):
        c = MetricsCollector()
        snap = c.snapshot()
        assert snap["uptime_seconds"] >= 0


class TestMetricsEndpoint:
    """Integration test for GET /api/v2/metrics."""

    def test_metrics_returns_counts(self):
        from main import app
        with TestClient(app) as client:
            client.get("/api/health")
            client.post("/api/v3/design-validate", json={"design": {"components": []}})
            res = client.get("/api/v2/metrics")
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "metrics" in data

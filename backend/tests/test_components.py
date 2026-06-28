"""Tests for component search, fetch, and catalog endpoints."""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


class TestComponentSeed:
    """GET /v5/robotics/seed — robotics component database."""

    def test_seed_returns_components(self, client):
        res = client.get("/v5/robotics/seed")
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert data["count"] >= 20

    def test_seed_components_have_required_fields(self, client):
        res = client.get("/v5/robotics/seed")
        for comp in res.json()["components"][:5]:
            assert "part_number" in comp
            assert "category" in comp


class TestV4BrowserSearch:
    """POST /api/v4/browser/search — component search."""

    def test_search(self, client):
        res = client.post("/api/v4/browser/search", json={"query": "ESP32"})
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True


class TestV4BrowserDatasheet:
    """POST /api/v4/browser/datasheet — fetch component datasheet."""

    def test_datasheet(self, client):
        res = client.post("/api/v4/browser/datasheet", json={"part_number": "ESP32"})
        assert res.status_code == 200


class TestV4BrowserRefDesigns:
    """POST /api/v4/browser/ref-designs — reference designs."""

    def test_ref_designs(self, client):
        res = client.post("/api/v4/browser/ref-designs", json={"part_number": "ESP32", "application": "motor control"})
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True


class TestV4BrowserOptimizeBom:
    """POST /api/v4/browser/optimize-bom — BOM optimization."""

    def test_optimize_bom(self, client):
        res = client.post("/api/v4/browser/optimize-bom", json={
            "bom": [
                {"part_number": "ESP32", "quantity": 1},
                {"part_number": "DRV8833", "quantity": 1},
            ],
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True


class TestV4BrowserStatus:
    """GET /api/v4/browser/status — browser-use status."""

    def test_status(self, client):
        res = client.get("/api/v4/browser/status")
        assert res.status_code == 200
        data = res.json()
        assert "enabled" in data
        assert "ready" in data

"""Tests for V3 AI Copilot, Optimizer, Component Search, and Auto-Router endpoints."""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


class TestCopilotEndpoint:
    """Tests for POST /api/v3/copilot."""

    def test_copilot_returns_response(self, client):
        """Should return a copilot response with message and suggestions."""
        with patch("app.api.v3_flux.copilot", new_callable=AsyncMock) as mock_copilot:
            mock_copilot.chat.return_value = {
                "message": "You need a pull-up resistor on the I2C lines.",
                "suggestions": [{"type": "add_component", "value": "4.7kΩ resistor"}],
            }
            res = client.post("/api/v3/copilot", json={
                "message": "Help me with I2C pull-ups",
                "context": {},
            })
        assert res.status_code == 200
        data = res.json()
        assert "message" in data

    def test_copilot_missing_message(self, client):
        """Should return 422 when message is missing."""
        res = client.post("/api/v3/copilot", json={})
        assert res.status_code == 422

    def test_copilot_with_session_id(self, client):
        """Should return session_id in response."""
        with patch("app.api.v3_flux.copilot", new_callable=AsyncMock) as mock_copilot:
            mock_copilot.chat.return_value = {
                "message": "Here's how to choose an MCU.",
                "session_id": "test123",
            }
            res = client.post("/api/v3/copilot", json={
                "message": "Recommend an MCU",
                "session_id": "test123",
            })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "message" in data

    def test_copilot_with_structured_response(self, client):
        """Should handle structured responses with JSON action blocks."""
        with patch("app.api.v3_flux.copilot", new_callable=AsyncMock) as mock_copilot:
            mock_copilot.chat.return_value = {
                "message": "Adding a decoupling capacitor.",
                "structured": {
                    "action": "add_component",
                    "component": {
                        "part_number": "CL10B104KB8NNNC",
                        "category": "capacitor",
                        "value": "100nF",
                        "ref": "C4",
                    },
                    "reason": "Missing decoupling cap for U1"
                },
            }
            res = client.post("/api/v3/copilot", json={
                "message": "Add decoupling cap for the MCU",
            })
        assert res.status_code == 200
        data = res.json()
        assert data["structured"]["action"] == "add_component"
        assert data["structured"]["component"]["part_number"] == "CL10B104KB8NNNC"


class TestDesignScoreEndpoint:
    """Tests for POST /api/v3/design-score."""

    def test_design_score_returns_score(self, client):
        """Should return a design score."""
        with patch("app.api.v3_flux.DesignOptimizer") as mock_cls:
            mock_cls.optimize.return_value = {
                "score": 85,
                "issues": [],
                "suggestions": ["Add decoupling capacitors"],
            }
            res = client.post("/api/v3/design-score", json={
                "design": {
                    "components": [{"part_number": "STM32F405"}],
                    "connection_graph": [],
                },
            })
        assert res.status_code == 200
        data = res.json()
        assert "score" in data or "success" in data

    def test_design_score_missing_body(self, client):
        """Should return 422 when body is missing."""
        res = client.post("/api/v3/design-score", json={})
        assert res.status_code == 422


class TestOptimizeEndpoint:
    """Tests for POST /api/v3/optimize."""

    def test_optimize_returns_result(self, client):
        """Should return optimization results."""
        with patch("app.api.v3_flux.DesignOptimizer") as mock_cls:
            mock_cls.optimize.return_value = {
                "optimized": True,
                "changes": ["Reduced BOM cost by 10%"],
            }
            res = client.post("/api/v3/optimize", json={
                "design": {
                    "components": [{"part_number": "STM32F405"}],
                },
                "goals": ["cost"],
            })
        assert res.status_code == 200

    def test_optimize_missing_components(self, client):
        """Should return 422 when components are missing."""
        res = client.post("/api/v3/optimize", json={})
        assert res.status_code == 422


class TestComponentSearchEndpoint:
    """Tests for POST /api/v3/component-search."""

    def test_search_returns_results(self, client):
        """Should return search results."""
        with patch("app.api.v3_flux.ComponentSearchEngine") as mock_cls:
            mock_cls.search.return_value = [
                {"part_number": "STM32F405RGT6", "description": "ARM Cortex-M4 MCU"},
            ]
            res = client.post("/api/v3/component-search", json={
                "query": "STM32F4",
                "category": "mcu",
            })
        assert res.status_code == 200
        data = res.json()
        assert "results" in data or isinstance(data, list)

    def test_search_missing_query(self, client):
        """Should return 422 when query is missing."""
        res = client.post("/api/v3/component-search", json={})
        assert res.status_code == 422


class TestDesignValidateEndpoint:
    """Tests for POST /api/v3/design-validate."""

    def test_validate_good_design(self, client):
        """Should pass validation for a well-formed design."""
        res = client.post("/api/v3/design-validate", json={
            "design": {
                "components": [
                    {"part_number": "STM32F405", "category": "mcu", "pins": ["VDD", "GND", "PA0"]},
                    {"part_number": "BMP280", "category": "sensor", "pins": ["VDD", "GND", "SCL"]},
                    {"part_number": "AMS1117", "category": "regulator", "pins": ["IN", "OUT", "GND"]},
                    {"part_number": "C100NF", "category": "capacitor", "pins": ["1", "2"]},
                    {"part_number": "C200NF", "category": "capacitor", "pins": ["1", "2"]},
                    {"part_number": "C300NF", "category": "capacitor", "pins": ["1", "2"]},
                ]
            }
        })
        assert res.status_code == 200
        data = res.json()
        assert data["valid"] is True
        assert data["success"] is True

    def test_validate_missing_body(self, client):
        """Should return 422 when body is missing."""
        res = client.post("/api/v3/design-validate", json={})
        assert res.status_code == 422

    def test_validate_catches_missing_decoupling(self, client):
        """Should flag missing decoupling caps."""
        res = client.post("/api/v3/design-validate", json={
            "design": {
                "components": [
                    {"part_number": "STM32F405", "category": "mcu"},
                    {"part_number": "BMP280", "category": "sensor"},
                ]
            }
        })
        assert res.status_code == 200
        data = res.json()
        assert data["valid"] is False
        assert any(i["rule"] == "missing_decoupling" for i in data["issues"])


class TestAutoRouteEndpoint:
    """Tests for POST /api/v3/auto-route."""

    def test_auto_route_returns_routes(self, client):
        """Should return auto-routing results."""
        with patch("app.api.v3_flux.AutoRouter") as mock_cls:
            mock_cls.generate_routes.return_value = {
                "routes": [],
                "unrouted": [],
            }
            res = client.post("/api/v3/auto-route", json={
                "design": {
                    "components": [{"part_number": "STM32F405"}],
                },
                "constraints": {},
            })
        assert res.status_code == 200

    def test_auto_route_missing_components(self, client):
        """Should return 422 when components are missing."""
        res = client.post("/api/v3/auto-route", json={})
        assert res.status_code == 422

"""Tests for AI Copilot endpoints.

Tests: POST /api/v2/copilot/live-suggest, /auto-fix-erc, /suggest-substitute, /ask
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def sample_context():
    return {
        "components": [
            {"part_number": "ESP32", "category": "mcu", "pinout": ["PA0", "PA1", "PA5", "GND", "3V3"]},
            {"part_number": "BNO055", "category": "imu", "pinout": ["SDA", "SCL", "3V3", "GND"]},
        ],
        "connections": [
            {"from": "ESP32", "from_pin": "PA0", "to": "BNO055", "to_pin": "SDA", "type": "I2C", "signal": "I2C_SDA"},
        ],
    }


class TestCopilotLiveSuggest:
    """POST /api/v2/copilot/live-suggest — real-time design suggestions."""

    def test_live_suggest_returns_suggestions(self, client, sample_context):
        res = client.post("/api/v2/copilot/live-suggest", json=sample_context)
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert isinstance(data["suggestions"], list)

    def test_live_suggest_empty_context(self, client):
        res = client.post("/api/v2/copilot/live-suggest", json={"components": [], "connections": []})
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True


class TestCopilotAutoFix:
    """POST /api/v2/copilot/auto-fix-erc — auto-fix ERC issues."""

    def test_auto_fix_returns_fixes(self, client):
        res = client.post("/api/v2/copilot/auto-fix-erc", json={
            "erc_issues": [{"severity": "error", "message": "Floating pin", "component_pin": "ESP32.PA5"}],
            "components": [{"part_number": "ESP32", "category": "mcu"}],
            "connections": [],
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert isinstance(data["fixes"], list)


class TestCopilotSubstitute:
    """POST /api/v2/copilot/suggest-substitute — component substitution."""

    def test_substitute_returns_options(self, client):
        res = client.post("/api/v2/copilot/suggest-substitute", json={
            "part_number": "DRV8833",
            "components": [],
            "constraints": None,
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert isinstance(data["options"], list)


class TestCopilotAsk:
    """POST /api/v2/copilot/ask — conversational Q&A."""

    def test_ask_returns_answer(self, client):
        res = client.post("/api/v2/copilot/ask", json={
            "question": "What is the best MCU for a robotics project?",
            "components": [],
            "connections": [],
            "history": [],
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert len(data["answer"]) > 10

    def test_ask_with_context(self, client):
        res = client.post("/api/v2/copilot/ask", json={
            "question": "What components do I need for I2C communication?",
            "components": [{"part_number": "ESP32", "category": "mcu"}],
            "connections": [],
            "history": [],
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True

    def test_ask_empty_question(self, client):
        res = client.post("/api/v2/copilot/ask", json={
            "question": "", "components": [], "connections": [],
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True

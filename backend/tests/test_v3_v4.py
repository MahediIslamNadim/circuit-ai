"""Tests for V3 conversational API and V4 browser API endpoints."""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


class TestV3Conversational:
    """POST /api/v3/copilot — conversational AI assistant."""

    def test_copilot_returns_response(self, client):
        res = client.post("/api/v3/copilot", json={
            "message": "Help me design an LED circuit",
            "history": [],
            "session_id": "test-session-1",
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True

    def test_copilot_accepts_empty_message(self, client):
        """The copilot endpoint accepts empty messages (returns generic response)."""
        res = client.post("/api/v3/copilot", json={
            "message": "", "history": [],
        })
        assert res.status_code == 200

    def test_v3_generate(self, client):
        res = client.post("/api/v3/generate", json={
            "prompt": "Motor control circuit with ESP32",
            "context": {},
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True

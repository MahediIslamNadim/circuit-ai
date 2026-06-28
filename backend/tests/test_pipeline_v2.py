"""Tests for the main circuit generation pipeline.

Tests: POST /api/v2/generate, POST /api/v2/refine, GET /api/v2/pipeline-info
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


class TestGenerateV2:
    """POST /api/v2/generate — the core AI agent pipeline."""

    def test_generate_returns_success(self, client):
        res = client.post("/api/v2/generate", json={"prompt": "A simple LED circuit with a 330 ohm resistor"})
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "components" in data
        assert "connection_graph" in data
        assert "schematic" in data
        assert "circuit_json" in data
        assert data["generation_time"] > 0

    def test_generate_motor_control(self, client):
        res = client.post("/api/v2/generate", json={
            "prompt": "Motor control board with ESP32, DRV8833 driver, and 3.3V regulator"
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        cats = [c.get("category", "") for c in data["components"]]
        assert any("mcu" in c for c in cats), f"Expected MCU in: {cats}"
        assert any("motor_driver" in c for c in cats), f"Expected motor_driver in: {cats}"

    def test_generate_empty_prompt_rejected(self, client):
        res = client.post("/api/v2/generate", json={"prompt": ""})
        assert res.status_code in (400, 422, 500)

    def test_generate_returns_erc_issues(self, client):
        res = client.post("/api/v2/generate", json={"prompt": "ESP32 with sensor and LED"})
        data = res.json()
        assert "erc_issues" in data
        assert isinstance(data["erc_issues"], list)

    def test_generate_returns_bom(self, client):
        res = client.post("/api/v2/generate", json={"prompt": "Arduino sensor circuit"})
        data = res.json()
        assert "bom" in data
        assert isinstance(data["bom"], list)

    def test_generate_returns_warnings(self, client):
        res = client.post("/api/v2/generate", json={"prompt": "Simple LED circuit"})
        data = res.json()
        assert "warnings" in data
        assert isinstance(data["warnings"], list)


class TestRefineV2:
    """POST /api/v2/refine — conversational edit of existing design."""

    def test_refine_adds_component(self, client):
        gen = client.post("/api/v2/generate", json={"prompt": "ESP32 motor driver circuit"})
        gen_data = gen.json()
        assert gen_data["success"] is True

        res = client.post("/api/v2/refine", json={
            "instruction": "Add a 100nF decoupling capacitor on the power rail",
            "components": gen_data["components"],
            "connections": gen_data["connection_graph"],
            "intent": gen_data.get("intent", {}),
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert len(data["components"]) >= len(gen_data["components"])

    def test_refine_empty_instruction_rejected(self, client):
        res = client.post("/api/v2/refine", json={"instruction": "", "components": []})
        assert res.status_code in (400, 422, 500)


class TestPipelineInfo:
    """GET /api/v2/pipeline-info — pipeline metadata."""

    def test_pipeline_info(self, client):
        res = client.get("/api/v2/pipeline-info")
        assert res.status_code == 200
        data = res.json()
        assert data["version"] == "2.0"
        assert len(data["pipeline_stages"]) > 0
        assert len(data["agents"]) > 0

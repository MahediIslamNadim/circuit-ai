"""Tests for block diagram generation endpoint."""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock
import json

# We import app after the mock is set up in fixtures
from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def sample_circuit_json():
    return {
        "title": "LED Blinker",
        "description": "A simple LED blinker circuit",
        "components": [
            {"ref": "U1", "part_name": "MCU_ST_STM32F405", "value": "STM32F405RGT6",
             "footprint": "LQFP-64", "pins": {"PA0": "GPIO", "PB6": "I2C_SCL"}},
            {"ref": "R1", "part_name": "RES_10K", "value": "10k", "footprint": "0805", "pins": {"1": "A", "2": "B"}},
            {"ref": "C1", "part_name": "CAP_100NF", "value": "100nF", "footprint": "0603", "pins": {"1": "A", "2": "B"}},
        ],
        "connections": [
            {"from_ref": "U1", "from_pin": "PA0", "to_ref": "R1", "to_pin": "1", "net_name": "LED_CTRL"},
            {"from_ref": "R1", "from_pin": "2", "to_ref": "C1", "to_pin": "1", "net_name": "LED_CTRL"},
        ],
        "power_nets": ["VCC", "GND"],
    }


@pytest.fixture
def sample_mermaid():
    return """graph TD
    subgraph Power
        VCC[VCC]
        GND[GND]
    end
    subgraph MCU
        U1[MCU_ST_STM32F405<br/>STM32F405RGT6<br/>LQFP-64]
    end
    subgraph Passives
        R1[RES_10K<br/>10k<br/>0805]
        C1[CAP_100NF<br/>100nF<br/>0603]
    end
    U1 -->|PA0 → LED_CTRL| R1
    R1 -->|LED_CTRL| C1
    VCC --> U1
    GND --> U1
    GND --> C1
"""


class TestBlockDiagramEndpoint:
    """Tests for POST /api/circuit/block-diagram."""

    @patch("app.api.block_diagram.generate_block_diagram")
    def test_block_diagram_returns_mermaid(self, mock_generate, client, sample_circuit_json, sample_mermaid):
        """Should return Mermaid diagram text."""
        mock_generate.return_value = sample_mermaid

        res = client.post("/api/circuit/block-diagram", json={
            "circuit_json": sample_circuit_json,
        })

        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "mermaid" in data
        assert data["mermaid"] == sample_mermaid

    @patch("app.api.block_diagram.generate_block_diagram")
    def test_block_diagram_with_circuit_json(self, mock_generate, client, sample_circuit_json, sample_mermaid):
        """Should accept circuit_json directly and return Mermaid."""
        mock_generate.return_value = sample_mermaid

        res = client.post("/api/circuit/block-diagram", json={
            "circuit_json": sample_circuit_json,
        })

        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "mermaid" in data

    def test_block_diagram_missing_prompt(self, client):
        """Should return 422 when both prompt and circuit_json are missing."""
        res = client.post("/api/circuit/block-diagram", json={})
        assert res.status_code == 422

    @patch("app.api.block_diagram.generate_circuit_json", new_callable=AsyncMock)
    @patch("app.api.block_diagram.generate_block_diagram", side_effect=Exception("AI error"))
    def test_block_diagram_service_error(self, mock_generate, mock_ai, client):
        """Should return 500 on service error."""
        mock_ai.return_value = AsyncMock()
        res = client.post("/api/circuit/block-diagram", json={
            "prompt": "LED blinker",
        })
        assert res.status_code == 500


class TestBlockDiagramService:
    """Tests for the block diagram service logic."""

    def test_generate_mermaid_from_circuit(self, sample_circuit_json):
        """Service should generate valid Mermaid from circuit JSON."""
        from app.services.block_diagram_service import generate_block_diagram

        result = generate_block_diagram(sample_circuit_json)
        assert isinstance(result, str)
        assert "graph" in result.lower() or "flowchart" in result.lower()
        # Should reference components
        assert "U1" in result
        assert "R1" in result

    def test_mermaid_contains_connections(self, sample_circuit_json):
        """Mermaid output should represent connections."""
        from app.services.block_diagram_service import generate_block_diagram

        result = generate_block_diagram(sample_circuit_json)
        # Should have arrow/connection syntax
        assert "-->" in result or "---" in result

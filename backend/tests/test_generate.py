"""Tests for circuit generation endpoint and SKiDL service."""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock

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
             "footprint": "LQFP-64", "pins": {"PA0": "GPIO"}},
            {"ref": "R1", "part_name": "RES_10K", "value": "10k", "footprint": "0805"},
            {"ref": "C1", "part_name": "CAP_100NF", "value": "100nF", "footprint": "0603"},
        ],
        "connections": [
            {"from_ref": "U1", "from_pin": "PA0", "to_ref": "R1", "to_pin": "1", "net_name": "LED_CTRL"},
        ],
        "power_nets": ["VCC", "GND"],
    }


@pytest.fixture
def sample_ai_response(sample_circuit_json):
    """Mock AI service response."""
    return sample_circuit_json


class TestGenerateEndpoint:
    """Tests for POST /api/circuit/generate."""

    @patch("app.api.circuit.generate_circuit_json", new_callable=AsyncMock)
    @patch("app.api.circuit.generate_skidl")
    def test_generate_returns_full_response(self, mock_skidl, mock_ai, client, sample_ai_response):
        """Should return circuit_json + skidl_code."""
        mock_ai.return_value = sample_ai_response
        mock_skidl.return_value = "# SKiDL code here"

        res = client.post("/api/circuit/generate", json={
            "prompt": "LED blinker circuit",
        })

        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "circuit_json" in data
        assert "skidl_code" in data
        assert data["circuit_json"]["title"] == "LED Blinker"

    @patch("app.api.circuit.generate_circuit_json", new_callable=AsyncMock)
    @patch("app.api.circuit.generate_skidl")
    def test_generate_with_language(self, mock_skidl, mock_ai, client, sample_ai_response):
        """Should accept language parameter."""
        mock_ai.return_value = sample_ai_response
        mock_skidl.return_value = "# SKiDL"

        res = client.post("/api/circuit/generate", json={
            "prompt": "LED circuit",
            "language": "bn",
        })

        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True

    def test_generate_missing_prompt(self, client):
        """Should return 422 when prompt is missing."""
        res = client.post("/api/circuit/generate", json={})
        assert res.status_code == 422

    def test_generate_empty_prompt(self, client):
        """Empty prompt should still be accepted (AI will handle it)."""
        # Empty string is valid JSON, FastAPI won't reject it
        res = client.post("/api/circuit/generate", json={"prompt": ""})
        # Either 200 (AI handles it) or 500 (AI error) is acceptable
        assert res.status_code in (200, 500)

    @patch("app.api.circuit.generate_circuit_json", new_callable=AsyncMock)
    def test_generate_ai_error(self, mock_ai, client):
        """Should return 500 on AI service error."""
        mock_ai.side_effect = Exception("AI service unavailable")

        res = client.post("/api/circuit/generate", json={
            "prompt": "LED circuit",
        })

        assert res.status_code == 500


class TestSKiDLService:
    """Tests for the SKiDL code generation service."""

    def test_generate_skidl_basic(self, sample_circuit_json):
        """Should generate valid SKiDL code from circuit JSON."""
        from app.services.skidl_service import generate_skidl
        from app.models.circuit import CircuitJSON

        circuit = CircuitJSON(**sample_circuit_json)
        result = generate_skidl(circuit)

        assert isinstance(result, str)
        assert "from skidl import" in result
        assert "Part(" in result
        assert "Net(" in result
        assert "generate_netlist()" in result

    def test_generate_skidl_includes_all_components(self, sample_circuit_json):
        """Should include all components in generated code."""
        from app.services.skidl_service import generate_skidl
        from app.models.circuit import CircuitJSON

        circuit = CircuitJSON(**sample_circuit_json)
        result = generate_skidl(circuit)

        assert "U1" in result
        assert "R1" in result
        assert "C1" in result

    def test_generate_skidl_includes_connections(self, sample_circuit_json):
        """Should include all connections in generated code."""
        from app.services.skidl_service import generate_skidl
        from app.models.circuit import CircuitJSON

        circuit = CircuitJSON(**sample_circuit_json)
        result = generate_skidl(circuit)

        assert "LED_CTRL" in result

    def test_generate_skidl_includes_power_nets(self, sample_circuit_json):
        """Should include power nets in generated code."""
        from app.services.skidl_service import generate_skidl
        from app.models.circuit import CircuitJSON

        circuit = CircuitJSON(**sample_circuit_json)
        result = generate_skidl(circuit)

        assert "VCC" in result
        assert "GND" in result

    def test_generate_skidl_handles_empty_pins(self):
        """Should handle connections with empty pins gracefully."""
        from app.services.skidl_service import generate_skidl
        from app.models.circuit import CircuitJSON

        circuit = CircuitJSON(
            title="Test",
            components=[
                {"ref": "R1", "part_name": "RES_10K", "footprint": "0805"},
                {"ref": "D1", "part_name": "LED_RED", "footprint": "0805"},
            ],
            connections=[
                {"from_ref": "R1", "from_pin": "", "to_ref": "D1", "to_pin": "", "net_name": "LED"},
            ],
            power_nets=["VCC", "GND"],
        )
        result = generate_skidl(circuit)
        assert isinstance(result, str)
        assert "R1" in result
        assert "D1" in result

    def test_generate_skidl_handles_no_connections(self):
        """Should handle circuit with no connections."""
        from app.services.skidl_service import generate_skidl
        from app.models.circuit import CircuitJSON

        circuit = CircuitJSON(
            title="Test",
            components=[{"ref": "R1", "part_name": "RES_10K"}],
            connections=[],
            power_nets=["VCC"],
        )
        result = generate_skidl(circuit)
        assert isinstance(result, str)
        assert "R1" in result


class TestNormalization:
    """Tests for AI response normalization."""

    def test_missing_connections_filled(self):
        """Should fill missing connections field."""
        import asyncio
        from unittest.mock import MagicMock

        async def _test():
            mock_response = MagicMock()
            mock_response.choices = [MagicMock()]
            mock_response.choices[0].message.content = '{"title":"T","components":[]}'

            mock_client = MagicMock()
            mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

            with patch("app.services.ai_service.client", mock_client):
                from app.services.ai_service import generate_circuit_json
                result = await generate_circuit_json("test")
                assert result.connections == []
                assert result.power_nets == ["VCC", "GND"]

        asyncio.run(_test())

    def test_missing_component_fields_filled(self):
        """Should fill missing component ref/part_name."""
        import asyncio
        from unittest.mock import MagicMock

        async def _test():
            mock_response = MagicMock()
            mock_response.choices = [MagicMock()]
            # Unresolvable value so the part-number resolver leaves defaults in
            # place — this test only covers the fill-missing-fields path.
            mock_response.choices[0].message.content = '{"title":"T","components":[{"value":"zzz-unknown"}]}'

            mock_client = MagicMock()
            mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

            with patch("app.services.ai_service.client", mock_client):
                from app.services.ai_service import generate_circuit_json
                result = await generate_circuit_json("test")
                assert result.components[0].ref == "U?"
                assert result.components[0].part_name == "U?"

        asyncio.run(_test())

    def test_missing_connection_pins_filled(self):
        """Should fill missing from_pin/to_pin in connections."""
        import asyncio
        from unittest.mock import MagicMock

        async def _test():
            mock_response = MagicMock()
            mock_response.choices = [MagicMock()]
            mock_response.choices[0].message.content = '{"title":"T","components":[{"ref":"R1","part_name":"RES_10K"}],"connections":[{"from_ref":"R1","to_ref":"U1","net_name":"NET1"}]}'

            mock_client = MagicMock()
            mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

            with patch("app.services.ai_service.client", mock_client):
                from app.services.ai_service import generate_circuit_json
                result = await generate_circuit_json("test")
                assert result.connections[0].from_pin == ""
                assert result.connections[0].to_pin == ""

        asyncio.run(_test())


class TestHealthEndpoint:
    """Tests for health check."""

    def test_health_returns_ok(self, client):
        """Should return status ok."""
        res = client.get("/health")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "ok"
        assert data["service"] == "circuit-ai"


class TestRootEndpoint:
    """Tests for root endpoint."""

    def test_root_returns_info(self, client):
        """Should return API info."""
        res = client.get("/")
        assert res.status_code == 200
        data = res.json()
        assert "Circuit AI" in data["message"]

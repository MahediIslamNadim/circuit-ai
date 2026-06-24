"""Tests for Gerber export service and API endpoints."""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock
from app.main import app
from app.services.gerber_service import generate_gerber, generate_drill


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def sample_circuit():
    return {
        "title": "LED Blinker",
        "description": "Simple LED with STM32",
        "components": [
            {"ref": "U1", "part_name": "MCU_ST_STM32F405", "footprint": "LQFP-64"},
            {"ref": "D1", "part_name": "LED_RED", "footprint": "0805"},
            {"ref": "R1", "part_name": "RES_10K", "footprint": "0805"},
        ],
        "connections": [
            {"from_ref": "U1", "from_pin": "PA0", "to_ref": "R1", "to_pin": "1", "net_name": "LED"},
        ],
        "power_nets": ["VCC", "GND"],
    }


@pytest.fixture
def minimal_circuit():
    return {
        "title": "Minimal",
        "components": [
            {"ref": "U1", "part_name": "MCU"},
        ],
        "connections": [],
        "power_nets": ["GND"],
    }


# ── Service: generate_gerber ────────────────────────────────────────────────


class TestGenerateGerber:
    def test_returns_dict_with_content_and_filename(self, sample_circuit):
        """Should return a dict with gerber_content and filename keys."""
        result = generate_gerber(sample_circuit)
        assert isinstance(result, dict)
        assert "gerber_content" in result
        assert "filename" in result

    def test_gerber_content_is_string(self, sample_circuit):
        """Gerber content should be a non-empty string."""
        result = generate_gerber(sample_circuit)
        assert isinstance(result["gerber_content"], str)
        assert len(result["gerber_content"]) > 0

    def test_gerber_has_header(self, sample_circuit):
        """Gerber should start with G04 comment and FSLAX format."""
        result = generate_gerber(sample_circuit)
        content = result["gerber_content"]
        assert "G04" in content
        assert "FSLAX24Y24" in content

    def test_gerber_has_footer(self, sample_circuit):
        """Gerber should end with M02 end-of-file."""
        result = generate_gerber(sample_circuit)
        content = result["gerber_content"]
        assert "M02*" in content

    def test_gerber_includes_component_outlines(self, sample_circuit):
        """Gerber should include outlines for each component."""
        result = generate_gerber(sample_circuit)
        content = result["gerber_content"]
        assert "U1 outline" in content
        assert "D1 outline" in content
        assert "R1 outline" in content

    def test_gerber_includes_pads(self, sample_circuit):
        """Gerber should include pad flashes for components."""
        result = generate_gerber(sample_circuit)
        content = result["gerber_content"]
        assert "pad" in content

    def test_gerber_includes_traces(self, sample_circuit):
        """Gerber should include traces for connections."""
        result = generate_gerber(sample_circuit)
        content = result["gerber_content"]
        assert "Traces" in content
        assert "LED" in content

    def test_filename_is_safe(self, sample_circuit):
        """Filename should be derived from title and safe."""
        result = generate_gerber(sample_circuit)
        assert result["filename"].endswith(".gbr")
        assert " " not in result["filename"]

    def test_minimal_circuit(self, minimal_circuit):
        """Should handle a circuit with one component and no connections."""
        result = generate_gerber(minimal_circuit)
        assert "gerber_content" in result
        assert "M02*" in result["gerber_content"]


# ── Service: generate_drill ─────────────────────────────────────────────────


class TestGenerateDrill:
    def test_returns_dict_with_content_and_filename(self, sample_circuit):
        """Should return a dict with drill_content and filename keys."""
        result = generate_drill(sample_circuit)
        assert isinstance(result, dict)
        assert "drill_content" in result
        assert "filename" in result

    def test_drill_content_is_string(self, sample_circuit):
        """Drill content should be a non-empty string."""
        result = generate_drill(sample_circuit)
        assert isinstance(result["drill_content"], str)
        assert len(result["drill_content"]) > 0

    def test_drill_has_header(self, sample_circuit):
        """Drill should start with M48 and METRIC."""
        result = generate_drill(sample_circuit)
        content = result["drill_content"]
        assert "M48" in content
        assert "METRIC" in content

    def test_drill_has_footer(self, sample_circuit):
        """Drill should end with M30."""
        result = generate_drill(sample_circuit)
        content = result["drill_content"]
        assert "M30" in content

    def test_drill_includes_tool_definitions(self, sample_circuit):
        """Drill should include tool definitions."""
        result = generate_drill(sample_circuit)
        content = result["drill_content"]
        assert "T1C" in content

    def test_drill_filename_is_safe(self, sample_circuit):
        """Filename should be derived from title and safe."""
        result = generate_drill(sample_circuit)
        assert result["filename"].endswith(".drl")
        assert " " not in result["filename"]

    def test_minimal_circuit(self, minimal_circuit):
        """Should handle a circuit with one component and no connections."""
        result = generate_drill(minimal_circuit)
        assert "drill_content" in result
        assert "M30" in result["drill_content"]


# ── API: POST /api/gerber/generate ──────────────────────────────────────────


class TestGerberGenerateEndpoint:
    @patch("app.api.gerber.generate_circuit_json", new_callable=AsyncMock)
    def test_generate_from_prompt(self, mock_ai, client, sample_circuit):
        """Should generate Gerber from prompt."""
        from app.models.circuit import CircuitJSON
        mock_ai.return_value = CircuitJSON(**sample_circuit)

        res = client.post("/api/gerber/generate", json={
            "prompt": "LED with STM32",
        })

        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "gerber_content" in data
        assert "drill_content" in data
        assert "gerber_filename" in data
        assert "drill_filename" in data

    def test_generate_from_circuit_json(self, client, sample_circuit):
        """Should generate Gerber from circuit JSON directly."""
        res = client.post("/api/gerber/generate", json={
            "circuit_json": sample_circuit,
        })

        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "gerber_content" in data
        assert "drill_content" in data

    def test_generate_gerber_has_header(self, client, sample_circuit):
        """Generated Gerber should have proper header."""
        res = client.post("/api/gerber/generate", json={
            "circuit_json": sample_circuit,
        })

        data = res.json()
        assert "FSLAX24Y24" in data["gerber_content"]

    def test_generate_drill_has_header(self, client, sample_circuit):
        """Generated drill should have proper header."""
        res = client.post("/api/gerber/generate", json={
            "circuit_json": sample_circuit,
        })

        data = res.json()
        assert "M48" in data["drill_content"]

    def test_missing_prompt_and_circuit(self, client):
        """Should return 422 when neither prompt nor circuit_json provided."""
        res = client.post("/api/gerber/generate", json={})
        assert res.status_code == 422


# ── API: POST /api/gerber/download ──────────────────────────────────────────


class TestGerberDownloadEndpoint:
    @patch("app.api.gerber.generate_circuit_json", new_callable=AsyncMock)
    def test_download_from_prompt(self, mock_ai, client, sample_circuit):
        """Should download ZIP from prompt."""
        from app.models.circuit import CircuitJSON
        mock_ai.return_value = CircuitJSON(**sample_circuit)

        res = client.post("/api/gerber/download", json={
            "prompt": "LED with STM32",
        })

        assert res.status_code == 200
        assert res.headers["content-type"] == "application/zip"

    def test_download_from_circuit_json(self, client, sample_circuit):
        """Should download ZIP from circuit JSON."""
        res = client.post("/api/gerber/download", json={
            "circuit_json": sample_circuit,
        })

        assert res.status_code == 200
        assert res.headers["content-type"] == "application/zip"

    def test_download_zip_contains_files(self, client, sample_circuit):
        """ZIP should contain Gerber and drill files."""
        import zipfile
        import io

        res = client.post("/api/gerber/download", json={
            "circuit_json": sample_circuit,
        })

        zf = zipfile.ZipFile(io.BytesIO(res.content))
        names = zf.namelist()
        assert any(n.endswith(".gbr") for n in names)
        assert any(n.endswith(".drl") for n in names)

    def test_missing_prompt_and_circuit(self, client):
        """Should return 422 when neither prompt nor circuit_json provided."""
        res = client.post("/api/gerber/download", json={})
        assert res.status_code == 422

"""Tests for KiCad export endpoints."""
import pytest
from fastapi.testclient import TestClient
from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def sample_circuit():
    """A valid circuit for KiCad export testing."""
    return {
        "title": "Test KiCad Circuit",
        "description": "A test circuit for KiCad export",
        "components": [
            {
                "ref": "U1",
                "part_name": "MCU_ST_STM32F405",
                "value": "STM32F405RGT6",
                "footprint": "LQFP-64",
                "manufacturer": "STMicroelectronics",
                "pins": {"PA0": "GPIO", "VDD": "Power", "GND": "Ground"},
            },
            {
                "ref": "R1",
                "part_name": "RES_10K",
                "value": "10k",
                "footprint": "0805",
                "pins": {"1": "A", "2": "B"},
            },
            {
                "ref": "C1",
                "part_name": "CAP_100NF",
                "value": "100nF",
                "footprint": "0603",
                "pins": {"1": "A", "2": "B"},
            },
        ],
        "connections": [
            {"from_ref": "U1", "from_pin": "PA0", "to_ref": "R1", "to_pin": "1", "net_name": "LED_CTRL"},
            {"from_ref": "R1", "to_pin": "2", "to_ref": "C1", "to_pin": "1", "net_name": "LED_CTRL"},
        ],
        "power_nets": ["VCC", "GND"],
    }


class TestKiCadExport:
    """Tests for POST /api/kicad/export."""

    def test_export_returns_full_response(self, client, sample_circuit):
        """Should return netlist, BOM CSV, and symbol library."""
        res = client.post("/api/kicad/export", json={"circuit_json": sample_circuit})
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "netlist_xml" in data
        assert "bom_csv" in data
        assert "symbol_library" in data
        assert data["component_count"] == 3

    def test_export_netlist_contains_components(self, client, sample_circuit):
        """Netlist XML should contain all component refs."""
        res = client.post("/api/kicad/export", json={"circuit_json": sample_circuit})
        data = res.json()
        assert 'ref="U1"' in data["netlist_xml"]
        assert 'ref="R1"' in data["netlist_xml"]
        assert 'ref="C1"' in data["netlist_xml"]

    def test_export_bom_csv_contains_parts(self, client, sample_circuit):
        """BOM CSV should contain part numbers."""
        res = client.post("/api/kicad/export", json={"circuit_json": sample_circuit})
        data = res.json()
        assert "MCU_ST_STM32F405" in data["bom_csv"]
        assert "RES_10K" in data["bom_csv"]
        assert "CAP_100NF" in data["bom_csv"]

    def test_export_netlist_endpoint(self, client, sample_circuit):
        """POST /api/kicad/netlist should return plain text XML."""
        res = client.post("/api/kicad/netlist", json={"circuit_json": sample_circuit})
        assert res.status_code == 200
        assert "<?xml" in res.text or "<export" in res.text

    def test_export_bom_csv_endpoint(self, client, sample_circuit):
        """POST /api/kicad/bom-csv should return plain text CSV."""
        res = client.post("/api/kicad/bom-csv", json={"circuit_json": sample_circuit})
        assert res.status_code == 200
        assert "MCU_ST_STM32F405" in res.text

    def test_export_empty_circuit(self, client):
        """Empty circuit should still return valid response."""
        empty = {
            "title": "Empty",
            "components": [],
            "connections": [],
            "power_nets": [],
        }
        res = client.post("/api/kicad/export", json={"circuit_json": empty})
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert data["component_count"] == 0

    def test_export_missing_required_fields(self, client):
        """Missing circuit_json should return 422."""
        res = client.post("/api/kicad/export", json={})
        assert res.status_code == 422

    def test_export_net_count(self, client, sample_circuit):
        """Should count unique nets correctly."""
        res = client.post("/api/kicad/export", json={"circuit_json": sample_circuit})
        data = res.json()
        # At least 1 net (LED_CTRL) + power nets
        assert data["net_count"] >= 1

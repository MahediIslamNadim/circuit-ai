"""Tests for circuit validation endpoint."""
import pytest
from fastapi.testclient import TestClient
from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def valid_circuit():
    return {
        "title": "LED Circuit",
        "description": "Simple LED with resistor",
        "components": [
            {"ref": "R1", "part_name": "RES_10K", "value": "10k", "footprint": "0805"},
            {"ref": "D1", "part_name": "LED_RED", "value": "LED", "footprint": "0805"},
        ],
        "connections": [
            {"from_ref": "R1", "from_pin": "1", "to_ref": "D1", "to_pin": "A", "net_name": "LED"},
        ],
        "power_nets": ["VCC", "GND"],
    }


class TestValidationEndpoint:
    """Tests for POST /api/circuit/validate."""

    def test_valid_circuit(self, client, valid_circuit):
        """Valid circuit should return valid=true."""
        res = client.post("/api/circuit/validate", json=valid_circuit)
        assert res.status_code == 200
        data = res.json()
        assert data["valid"] is True
        assert data["warnings"] == []

    def test_missing_connections_warning(self, client, valid_circuit):
        """Circuit with no connections should warn."""
        valid_circuit["connections"] = []
        res = client.post("/api/circuit/validate", json=valid_circuit)
        data = res.json()
        assert any("No connections" in w for w in data["warnings"])

    def test_missing_gnd_warning(self, client, valid_circuit):
        """Circuit without GND should warn."""
        valid_circuit["power_nets"] = ["VCC"]
        res = client.post("/api/circuit/validate", json=valid_circuit)
        data = res.json()
        assert any("GND" in w for w in data["warnings"])

    def test_duplicate_refs_warning(self, client, valid_circuit):
        """Duplicate reference designators should warn."""
        valid_circuit["components"].append(
            {"ref": "R1", "part_name": "RES_1K", "value": "1k", "footprint": "0805"}
        )
        res = client.post("/api/circuit/validate", json=valid_circuit)
        data = res.json()
        assert any("Duplicate" in w for w in data["warnings"])

    def test_unconnected_components_suggestion(self, client, valid_circuit):
        """Unconnected components should be suggested."""
        valid_circuit["components"].append(
            {"ref": "C1", "part_name": "CAP_100NF", "footprint": "0603"}
        )
        res = client.post("/api/circuit/validate", json=valid_circuit)
        data = res.json()
        assert any("Unconnected" in s for s in data["suggestions"])

    def test_i2c_pullup_suggestion(self, client, valid_circuit):
        """I2C bus without pull-ups should suggest adding them."""
        valid_circuit["connections"] = [
            {"from_ref": "U1", "from_pin": "PB6", "to_ref": "U2", "to_pin": "SCL", "net_name": "I2C_SCL"},
            {"from_ref": "U1", "from_pin": "PB7", "to_ref": "U2", "to_pin": "SDA", "net_name": "I2C_SDA"},
        ]
        valid_circuit["components"] = [
            {"ref": "U1", "part_name": "MCU_ST_STM32F405", "footprint": "LQFP-64"},
            {"ref": "U2", "part_name": "IMU_MPU6050", "footprint": "QFN-24"},
        ]
        res = client.post("/api/circuit/validate", json=valid_circuit)
        data = res.json()
        assert any("pull-up" in s.lower() for s in data["suggestions"])

    def test_decoupling_cap_suggestion(self, client, valid_circuit):
        """IC without decoupling caps should suggest adding them."""
        valid_circuit["components"] = [
            {"ref": "U1", "part_name": "MCU_ST_STM32F405", "footprint": "LQFP-64"},
        ]
        valid_circuit["connections"] = []
        res = client.post("/api/circuit/validate", json=valid_circuit)
        data = res.json()
        assert any("decoupling" in s.lower() for s in data["suggestions"])

    def test_returns_counts(self, client, valid_circuit):
        """Should return component and connection counts."""
        res = client.post("/api/circuit/validate", json=valid_circuit)
        data = res.json()
        assert data["component_count"] == 2
        assert data["connection_count"] == 1

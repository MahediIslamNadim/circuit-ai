"""Regression tests for BOM service/API hardening and Circuit Validation endpoint."""
import os
import sys
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.api import bom as bom_api
from app.api import validate as validate_api
from app.services.bom_service import _lookup_price, generate_bom


def _make_client() -> TestClient:
    app = FastAPI()
    app.include_router(bom_api.router, prefix="/api/circuit")
    app.include_router(validate_api.router, prefix="/api/circuit")
    return TestClient(app)


def test_bom_preserves_distinct_values_for_same_generic_part_and_sorts_naturally():
    circuit = {
        "title": "Resistor Divider",
        "components": [
            {"ref": "R10", "part_name": "RES_0603", "value": "10k", "footprint": "0603"},
            {"ref": "R2", "part_name": "RES_0603", "value": "10K", "footprint": "0603"},
            {"ref": "R1", "part_name": "RES_0603", "value": "4.7k", "footprint": "0603"},
        ],
        "connections": [],
        "power_nets": ["VCC", "GND"],
    }
    result = generate_bom(circuit)
    assert result["component_count"] == 3
    assert len(result["items"]) == 2
    assert result["items"][0]["ref"] == "R1"
    assert result["items"][0]["value"] == "4.7k"
    assert result["items"][1]["ref"] == "R2, R10"
    assert result["items"][1]["quantity"] == 2


def test_bom_price_lookup_is_case_insensitive_and_prefers_longest_match():
    assert _lookup_price("conn_01x04") == 0.10
    assert _lookup_price("blheli_32_4in1") == 8.00
    assert _lookup_price("ESP32-S3-WROOM-1-N16R8") == 6.00
    assert _lookup_price("") == 0.50


def test_bom_api_hides_internal_exception_details():
    client = _make_client()
    payload = {
        "circuit_json": {
            "title": "Demo",
            "components": [{"ref": "R1", "part_name": "RES_10K", "value": "10k", "footprint": "0805"}],
            "connections": [],
            "power_nets": ["GND"],
        }
    }
    with patch.object(bom_api, "generate_bom", side_effect=RuntimeError("secret_db_dsn=postgres://...")):
        res = client.post("/api/circuit/bom", json=payload)
    assert res.status_code == 500
    assert "secret_db_dsn" not in res.text
    assert res.json()["detail"] == "Failed to generate Bill of Materials"


def test_validate_detects_dangling_refs_and_self_loops():
    client = _make_client()
    circuit = {
        "title": "Broken Net",
        "components": [
            {"ref": "U1", "part_name": "MCU_ESP32_WROOM", "footprint": "QFN-32"},
        ],
        "connections": [
            {"from_ref": "U1", "from_pin": "IO2", "to_ref": "U99", "to_pin": "1", "net_name": "SIG"},
            {"from_ref": "U1", "from_pin": "IO4", "to_ref": "U1", "to_pin": "IO4", "net_name": "LOOP"},
        ],
        "power_nets": ["VCC", "GND"],
    }
    res = client.post("/api/circuit/validate", json=circuit)
    assert res.status_code == 200
    data = res.json()
    assert data["valid"] is False
    assert any("unknown components: U99" in w for w in data["warnings"])
    assert any("Self-loop connections detected: U1.IO4" in w for w in data["warnings"])


def test_validate_recognizes_lowercase_i2c_pullups_and_ground_variants():
    client = _make_client()
    circuit = {
        "title": "I2C Sensor",
        "components": [
            {"ref": "U1", "part_name": "MCU_STM32F405", "footprint": "LQFP-64"},
            {"ref": "C1", "part_name": "CAP_100NF", "value": "100nF", "footprint": "0603"},
            {"ref": "R1", "part_name": "RES_4K7", "value": "4.7k", "footprint": "0603"},
        ],
        "connections": [
            {"from_ref": "U1", "from_pin": "PB6", "to_ref": "R1", "to_pin": "1", "net_name": "I2C_SCL"},
            {"from_ref": "U1", "from_pin": "VDD", "to_ref": "C1", "to_pin": "1", "net_name": "VCC"},
        ],
        "power_nets": ["3V3", "agnd"],
    }
    res = client.post("/api/circuit/validate", json=circuit)
    assert res.status_code == 200
    data = res.json()
    assert data["valid"] is True
    assert data["warnings"] == []
    assert not any("pull-up" in s.lower() for s in data["suggestions"])

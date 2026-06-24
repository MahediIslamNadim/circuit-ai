"""Tests for BOM generation endpoint."""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch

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
            {"ref": "R1", "part_name": "RES_10K", "value": "10k", "footprint": "0805", "pins": {"1": "A", "2": "B"}},
            {"ref": "R2", "part_name": "RES_10K", "value": "10k", "footprint": "0805", "pins": {"1": "A", "2": "B"}},
            {"ref": "C1", "part_name": "CAP_100NF", "value": "100nF", "footprint": "0603", "pins": {"1": "A", "2": "B"}},
            {"ref": "C2", "part_name": "CAP_100NF", "value": "100nF", "footprint": "0603", "pins": {"1": "A", "2": "B"}},
            {"ref": "C3", "part_name": "CAP_10UF", "value": "10uF", "footprint": "0805", "pins": {"1": "A", "2": "B"}},
        ],
        "connections": [
            {"from_ref": "U1", "from_pin": "PA0", "to_ref": "R1", "to_pin": "1", "net_name": "LED_CTRL"},
        ],
        "power_nets": ["VCC", "GND"],
    }


class TestBOMEndpoint:
    """Tests for POST /api/circuit/bom."""

    @patch("app.api.bom.generate_bom")
    def test_bom_returns_items(self, mock_generate, client, sample_circuit_json):
        """Should return BOM with line items."""
        mock_generate.return_value = {
            "items": [
                {"ref": "U1", "part_name": "MCU_ST_STM32F405", "value": "STM32F405RGT6",
                 "footprint": "LQFP-64", "quantity": 1, "unit_price": 12.50,
                 "total_price": 12.50, "suppliers": ["Digikey", "Mouser"]},
            ],
            "total_estimated_cost": 12.50,
            "currency": "USD",
            "component_count": 1,
        }

        res = client.post("/api/circuit/bom", json={
            "circuit_json": sample_circuit_json,
        })

        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "items" in data
        assert len(data["items"]) > 0
        assert "total_estimated_cost" in data

    def test_bom_missing_circuit_json(self, client):
        """Should return 422 when circuit_json is missing."""
        res = client.post("/api/circuit/bom", json={})
        assert res.status_code == 422

    @patch("app.api.bom.generate_bom", side_effect=Exception("BOM error"))
    def test_bom_service_error(self, mock_generate, client, sample_circuit_json):
        """Should return 500 on service error."""
        res = client.post("/api/circuit/bom", json={
            "circuit_json": sample_circuit_json,
        })
        assert res.status_code == 500


class TestBOMService:
    """Tests for the BOM service logic."""

    def test_bom_groups_by_part_name(self, sample_circuit_json):
        """BOM should group identical components and sum quantities."""
        from app.services.bom_service import generate_bom

        result = generate_bom(sample_circuit_json)
        assert "items" in result

        # R1 and R2 are both RES_10K 10k 0805 — should be grouped
        r_items = [i for i in result["items"] if i["part_name"] == "RES_10K"]
        assert len(r_items) == 1
        assert r_items[0]["quantity"] == 2

        # C1 and C2 are both CAP_100NF — should be grouped
        c100_items = [i for i in result["items"] if i["part_name"] == "CAP_100NF"]
        assert len(c100_items) == 1
        assert c100_items[0]["quantity"] == 2

    def test_bom_has_suppliers(self, sample_circuit_json):
        """Each BOM item should have supplier suggestions."""
        from app.services.bom_service import generate_bom

        result = generate_bom(sample_circuit_json)
        for item in result["items"]:
            assert "suppliers" in item
            assert len(item["suppliers"]) > 0

    def test_bom_total_cost(self, sample_circuit_json):
        """Total cost should equal sum of item totals."""
        from app.services.bom_service import generate_bom

        result = generate_bom(sample_circuit_json)
        computed = sum(item["total_price"] for item in result["items"])
        assert abs(result["total_estimated_cost"] - computed) < 0.01

    def test_bom_has_currency(self, sample_circuit_json):
        """BOM should specify currency."""
        from app.services.bom_service import generate_bom

        result = generate_bom(sample_circuit_json)
        assert result["currency"] == "USD"

    def test_bom_component_count(self, sample_circuit_json):
        """component_count should be total quantity of all items."""
        from app.services.bom_service import generate_bom

        result = generate_bom(sample_circuit_json)
        total_qty = sum(item["quantity"] for item in result["items"])
        assert result["component_count"] == total_qty

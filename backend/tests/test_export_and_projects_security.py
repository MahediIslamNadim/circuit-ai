"""Regression tests for KiCad export, Gerber export, and Projects API access control."""
import csv
import io
import os
import sys
import types
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from app.api import projects as projects_api
except ModuleNotFoundError:
    # Allow running in minimal environments without optional auth deps (e.g. bcrypt/PyJWT)
    _stub_auth = types.ModuleType("app.services.auth_service")
    _stub_auth.get_user_from_token = lambda token: None
    sys.modules["app.services.auth_service"] = _stub_auth
    from app.api import projects as projects_api

from app.services import project_service
from app.services.gerber_service import generate_drill, generate_gerber
from app.services.kicad_export import generate_bom_csv, generate_kicad_netlist


def _sample_circuit_with_special_chars() -> dict:
    return {
        "title": "Sensor & Power <Rev 1>",
        "components": [
            {
                "ref": "U1",
                "part_name": "ESP32-WROOM",
                "value": "=CMD|' /C calc'!A0",
                "footprint": "QFN-32",
                "manufacturer": "Espressif",
                "datasheet": "https://example.com/esp32.pdf",
            },
            {
                "ref": "U2",
                "part_name": "LM1117-3.3",
                "value": "+3.3V",
                "footprint": "SOT-23",
                "manufacturer": "@ACME",
            },
            {
                "ref": "R1",
                "part_name": "RES_10K",
                "value": "-5V",
                "footprint": "0805",
            },
        ],
        "connections": [
            {"from_ref": "U1", "from_pin": "VCC", "to_ref": "U2", "to_pin": "VCC", "net_name": "VCC&3V3"},
            {"from_ref": "U1", "from_pin": "GND", "to_ref": "U2", "to_pin": "GND", "net_name": "GND<0>"},
            {"from_ref": "U2", "from_pin": "OUT", "to_ref": "R1", "to_pin": "1", "net_name": "OUT"},
        ],
        "power_nets": ["VCC", "GND"],
    }


def test_kicad_netlist_is_valid_xml_with_special_net_names():
    """Net names containing &, <, >, quotes must produce well-formed XML (no CDATA in attributes)."""
    xml_out = generate_kicad_netlist(_sample_circuit_with_special_chars())
    assert "<![CDATA[" not in xml_out
    root = ET.fromstring(xml_out)
    net_names = {net.attrib["name"] for net in root.findall("./nets/net")}
    assert "VCC&3V3" in net_names
    assert "GND<0>" in net_names


def test_kicad_netlist_deduplicates_pins_per_libpart():
    """Shared pin names like VCC/GND must appear on every libpart that uses them."""
    xml_out = generate_kicad_netlist(_sample_circuit_with_special_chars())
    root = ET.fromstring(xml_out)
    libparts = {
        lp.attrib["part"]: {p.attrib["num"] for p in lp.findall("pin")}
        for lp in root.findall("./libparts/libpart")
    }
    assert {"VCC", "GND"}.issubset(libparts["ESP32-WROOM"])
    assert {"VCC", "GND", "OUT"}.issubset(libparts["LM1117-3.3"])
    assert "1" in libparts["RES_10K"]


def test_kicad_netlist_deterministic_tstamp():
    """Repeated netlist exports must produce identical <tstamp> values."""
    circuit = _sample_circuit_with_special_chars()
    out1 = generate_kicad_netlist(circuit)
    out2 = generate_kicad_netlist(circuit)
    assert out1 == out2


def test_kicad_bom_csv_neutralizes_formula_injection_and_preserves_signed_values():
    """BOM CSV neutralizes formula cells while keeping legitimate signed electrical values and datasheets."""
    csv_out = generate_bom_csv(_sample_circuit_with_special_chars())
    rows = list(csv.DictReader(io.StringIO(csv_out)))
    by_part = {r["PartNumber"]: r for r in rows}

    assert by_part["ESP32-WROOM"]["Value"].startswith("'=")
    assert by_part["ESP32-WROOM"]["Datasheet"] == "https://example.com/esp32.pdf"
    assert by_part["LM1117-3.3"]["Manufacturer"].startswith("'@")
    assert by_part["LM1117-3.3"]["Value"] == "+3.3V"
    assert by_part["RES_10K"]["Value"] == "-5V"


def test_gerber_handles_none_title_and_none_footprint():
    """Gerber and drill generation must not crash when title or footprint is None."""
    circuit = {
        "title": None,
        "components": [{"ref": "U1", "part_name": "MCU", "footprint": None}],
        "connections": [],
    }
    gerber = generate_gerber(circuit)
    drill = generate_drill(circuit)
    assert gerber["filename_base"] == "circuit"
    assert "F.Cu" in gerber["layers"]
    assert drill["filename"] == "circuit.drl"


def test_gerber_sanitizes_malicious_title_filename():
    """Path traversal / header injection characters in title must be stripped from filename_base."""
    circuit = {
        "title": '../../../evil"\r\nX-Injected: 1',
        "components": [{"ref": "R1", "part_name": "RES", "footprint": "0805"}],
        "connections": [],
    }
    gerber = generate_gerber(circuit)
    base = gerber["filename_base"]
    assert "/" not in base
    assert "\\" not in base
    assert ".." not in base
    assert "\r" not in base and "\n" not in base and '"' not in base


def test_projects_api_blocks_idor_for_anonymous_and_other_users(tmp_path):
    """Anonymous callers and other users must not read or delete another user's project."""
    test_app = FastAPI()
    test_app.include_router(projects_api.router, prefix="/api")

    original_db = project_service.DB_PATH
    project_service.DB_PATH = str(tmp_path / "projects_sec.db")
    try:
        alice = SimpleNamespace(id="user-alice", email="alice@example.com", name="Alice", tier="free")
        bob = SimpleNamespace(id="user-bob", email="bob@example.com", name="Bob", tier="free")

        def _fake_user(token: str):
            return {"tok-alice": alice, "tok-bob": bob}.get(token)

        with patch.object(projects_api, "get_user_from_token", side_effect=_fake_user):
            client = TestClient(test_app)

            # Alice creates a private project
            create_res = client.post(
                "/api/projects",
                json={"title": "Alice Secret PCB", "prompt": "top secret"},
                headers={"Authorization": "Bearer tok-alice"},
            )
            assert create_res.status_code == 200
            alice_pid = create_res.json()["project"]["id"]

            # Anonymous caller must get 403 (no metadata leak)
            anon_get = client.get(f"/api/projects/{alice_pid}")
            assert anon_get.status_code == 403

            # Bob must get 403 on GET and DELETE
            assert client.get(
                f"/api/projects/{alice_pid}",
                headers={"Authorization": "Bearer tok-bob"},
            ).status_code == 403
            assert client.delete(
                f"/api/projects/{alice_pid}",
                headers={"Authorization": "Bearer tok-bob"},
            ).status_code == 403

            # Alice can still read and delete her own project
            alice_get = client.get(
                f"/api/projects/{alice_pid}",
                headers={"Authorization": "Bearer tok-alice"},
            )
            assert alice_get.status_code == 200
            assert alice_get.json()["project"]["prompt"] == "top secret"

            # Anonymous-created project remains accessible with limited fields to anonymous callers
            anon_create = client.post("/api/projects", json={"title": "Public Demo", "prompt": "hidden"})
            anon_pid = anon_create.json()["project"]["id"]
            anon_read = client.get(f"/api/projects/{anon_pid}")
            assert anon_read.status_code == 200
            assert anon_read.json()["project"]["title"] == "Public Demo"
            assert "prompt" not in anon_read.json()["project"]

            # Unowned legacy project (user_id="") cannot be deleted by another logged-in user
            legacy = project_service.save_project({"user_id": "", "title": "Legacy", "prompt": "old"})
            assert client.delete(
                f"/api/projects/{legacy['id']}",
                headers={"Authorization": "Bearer tok-bob"},
            ).status_code == 403
    finally:
        project_service.DB_PATH = original_db

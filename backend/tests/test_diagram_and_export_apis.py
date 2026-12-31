"""Regression tests for Mermaid block diagram sanitization and Gerber/KiCad export API hardening."""
import os
import sys
import types
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Stub optional ai_service dependency when openai is not installed in test env
if "app.services.ai_service" not in sys.modules:
    _stub_ai = types.ModuleType("app.services.ai_service")

    async def _stub_generate_circuit_json(prompt: str):
        raise RuntimeError("AI service unavailable in unit test")

    _stub_ai.generate_circuit_json = _stub_generate_circuit_json
    sys.modules["app.services.ai_service"] = _stub_ai

from app.api import gerber as gerber_api
from app.api import kicad as kicad_api
from app.services.block_diagram_service import (
    _safe_id,
    _sanitize_edge_label,
    generate_block_diagram,
)


def _sample_circuit(title: str = "STM32 Power Board") -> dict:
    return {
        "title": title,
        "description": "Test board",
        "components": [
            {
                "ref": "U1",
                "part_name": "MCU_STM32F405",
                "value": "STM32F405",
                "footprint": "LQFP-64",
                "pins": {"VCC": "Power", "GND": "Ground"},
            },
            {
                "ref": "R1",
                "part_name": "RES_10K",
                "value": "10k",
                "footprint": "0805",
                "pins": {"1": "A", "2": "B"},
            },
        ],
        "connections": [
            {
                "from_ref": "U1",
                "from_pin": "PA0",
                "to_ref": "R1",
                "to_pin": "1",
                "net_name": "LED_CTRL",
            }
        ],
        "power_nets": ["VCC", "GND"],
    }


def test_mermaid_safe_id_avoids_reserved_keywords_and_unsafe_chars():
    assert _safe_id("end") == "node_end"
    assert _safe_id("click") == "node_click"
    assert _safe_id("+3.3V") == "node_3_3V"
    assert _safe_id("") == "node_unnamed"
    assert _safe_id("U1") == "U1"


def test_block_diagram_sanitizes_mermaid_injection_and_pipes():
    malicious = {
        "title": "Test",
        "components": [
            {
                "ref": "end",
                "part_name": "MCU",
                "value": '10k"]\nclick U1 "javascript:alert(1)"',
                "footprint": "<script>alert(1)</script>",
                "pins": {},
            },
            {
                "ref": "R1",
                "part_name": "RES",
                "value": "1k",
                "footprint": "0603",
                "pins": {},
            },
        ],
        "connections": [
            {
                "from_ref": "end",
                "from_pin": "1",
                "to_ref": "R1",
                "to_pin": "1",
                "net_name": "SIG|INJ\nclick R1",
            }
        ],
        "power_nets": ["+3.3V"],
    }
    diagram = generate_block_diagram(malicious)
    assert diagram.startswith("graph TD\n")
    assert "node_end[" in diagram
    assert "\nclick " not in diagram
    assert "<script>" not in diagram
    assert _sanitize_edge_label("A|B\nC") == "A/B C"


def test_gerber_download_sanitizes_header_and_blocks_whitespace_prompt():
    app = FastAPI()
    app.include_router(gerber_api.router, prefix="/api")
    client = TestClient(app)

    # Whitespace-only prompt rejected with 422
    bad = client.post("/api/gerber/download", json={"prompt": "   "})
    assert bad.status_code == 422

    # Malicious title in Content-Disposition header is sanitized
    res = client.post(
        "/api/gerber/download",
        json={"circuit_json": _sample_circuit('../../../evil"\r\nX-Injected: 1')},
    )
    assert res.status_code == 200
    disp = res.headers["content-disposition"]
    assert "\r" not in disp and "\n" not in disp
    assert ".." not in disp and "/" not in disp
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["cache-control"] == "no-store"


def test_gerber_and_kicad_hide_internal_exception_details_on_500():
    app = FastAPI()
    app.include_router(gerber_api.router, prefix="/api")
    app.include_router(kicad_api.router, prefix="/api")
    client = TestClient(app)

    with patch.object(gerber_api, "generate_gerber", side_effect=RuntimeError("db_password=secret")):
        r = client.post("/api/gerber/generate", json={"circuit_json": _sample_circuit()})
        assert r.status_code == 500
        assert "db_password" not in r.text

    with patch.object(kicad_api, "generate_kicad_netlist", side_effect=RuntimeError("internal_trace_secret")):
        r2 = client.post("/api/kicad/netlist", json={"circuit_json": _sample_circuit()})
        assert r2.status_code == 500
        assert "internal_trace_secret" not in r2.text


def test_kicad_netlist_and_bom_csv_return_proper_media_types_and_headers():
    app = FastAPI()
    app.include_router(kicad_api.router, prefix="/api")
    client = TestClient(app)

    r_xml = client.post("/api/kicad/netlist", json={"circuit_json": _sample_circuit()})
    assert r_xml.status_code == 200
    assert "application/xml" in r_xml.headers["content-type"]
    assert r_xml.headers["x-content-type-options"] == "nosniff"
    assert r_xml.headers["cache-control"] == "no-store"

    r_csv = client.post("/api/kicad/bom-csv", json={"circuit_json": _sample_circuit()})
    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.headers["content-type"]
    assert r_csv.headers["x-content-type-options"] == "nosniff"

"""Comprehensive test suite for Circuit AI Gemini MCP Workspace & Server."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.services.mcp_workspace import (
    COMPONENT_CATALOG,
    CircuitMCPWorkspace,
    calculate_pcb_engineering,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def ws(tmp_path: Path) -> CircuitMCPWorkspace:
    return CircuitMCPWorkspace(tmp_path / "mcp_ws")


def test_project_crud_and_templates(ws: CircuitMCPWorkspace) -> None:
    blank = ws.create_project("Blank Board", description="Empty starter", target_voltage=3.3, board_layers=2, template="blank")
    iot = ws.create_project("ESP32 Sensor Node", template="esp32_iot")
    fc = ws.create_project("STM32 Drone FC", template="stm32_drone_fc", board_layers=4)

    assert blank["component_count"] == 0
    assert iot["component_count"] >= 3
    assert fc["component_count"] >= 4
    assert fc["board_layers"] == 4

    listed = ws.list_projects()
    ids = {p["id"] for p in listed}
    assert {blank["id"], iot["id"], fc["id"]}.issubset(ids)

    fetched = ws.get_project(iot["id"])
    assert fetched["name"] == "ESP32 Sensor Node"
    assert len(fetched["components"]) == iot["component_count"]

    deleted = ws.delete_project(blank["id"])
    assert deleted["deleted"] is True
    assert blank["id"] not in {p["id"] for p in ws.list_projects()}


def test_component_catalog_search(ws: CircuitMCPWorkspace) -> None:
    assert len(COMPONENT_CATALOG) >= 20
    esp_hits = ws.search_component_catalog(query="ESP32")
    assert any("ESP32" in item["part"] for item in esp_hits)

    sensors = ws.search_component_catalog(category="sensor", limit=10)
    assert len(sensors) >= 3
    assert all(item["category"] == "sensor" for item in sensors)


def test_component_add_update_replace_remove_and_undo(ws: CircuitMCPWorkspace) -> None:
    proj = ws.create_project("Full CRUD Board", template="esp32_iot")
    pid = proj["id"]

    # Add component (auto ref)
    added = ws.add_component(pid, part="BME280", category="sensor", value="BME280")
    ref = added["added"]["ref"]
    assert ref.startswith("U")

    # Wire it to U1
    conn = ws.add_connection(pid, net_name="AUX_I2C_SDA", from_ref="U1", from_pin="IO8", to_ref=ref, to_pin="SDI", net_type="signal")
    assert conn["connection"]["name"] == "AUX_I2C_SDA"

    # Update properties
    updated = ws.update_component(pid, ref=ref, value="BME280-ENV", description="Updated env sensor")
    assert updated["updated"]["value"] == "BME280-ENV"
    assert updated["updated"]["description"] == "Updated env sensor"

    # Replace part while preserving nets
    replaced = ws.replace_component(pid, ref=ref, new_part="BMP280", new_value="BMP280")
    assert replaced["new_part"] == "BMP280"
    assert replaced["preserved_connections"] >= 1
    current = ws.get_project(pid)
    assert any(n.get("name") == "AUX_I2C_SDA" for n in current["nets"])

    # Remove with cascade_nets=True
    removed = ws.remove_component(pid, ref=ref, cascade_nets=True)
    assert removed["removed_component"]["ref"] == ref
    assert removed["removed_connections_count"] >= 1
    after_remove = ws.get_project(pid)
    assert not any(c["ref"] == ref for c in after_remove["components"])
    assert not any(n.get("name") == "AUX_I2C_SDA" for n in after_remove["nets"])

    # Undo restores both component and its cascaded net
    undone = ws.undo_last_change(pid)
    assert undone["undone"] is True
    restored = ws.get_project(pid)
    assert any(c["ref"] == ref for c in restored["components"])
    assert any(n.get("name") == "AUX_I2C_SDA" for n in restored["nets"])


def test_net_add_remove_and_decoupling_cap(ws: CircuitMCPWorkspace) -> None:
    proj = ws.create_project("Net Ops Board", template="esp32_iot")
    pid = proj["id"]

    dec = ws.add_decoupling_caps(pid, ic_ref="U1", cap_value="100nF")
    cap_ref = dec["capacitor"]["ref"]
    assert cap_ref.startswith("C")
    assert len(dec["connections"]) == 2

    rem = ws.remove_connection(pid, from_ref=cap_ref)
    assert rem["removed_count"] >= 1


def test_nl_generation_and_edits(ws: CircuitMCPWorkspace) -> None:
    proj = ws.create_project("NL Test Board", template="blank")
    pid = proj["id"]

    gen = ws.generate_circuit_from_prompt(pid, "Design an ESP32 IoT temperature sensor board with USB-C and 3.3V regulator")
    assert gen["component_count"] >= 2

    edited = ws.apply_natural_language_edit(pid, "make it 4-layer")
    assert edited["board_layers"] == 4


def test_validation_bom_kicad_svg_gerber_and_pcb_math(ws: CircuitMCPWorkspace) -> None:
    proj = ws.create_project("Export Board", template="stm32_drone_fc", board_layers=4)
    pid = proj["id"]

    erc = ws.validate_circuit_erc_drc(pid)
    assert "errors" in erc and "warnings" in erc and "passed" in erc

    bom_json = ws.generate_bom(pid, output_format="json")
    assert bom_json["total_components"] >= 4
    assert bom_json["estimated_total_usd"] > 0

    bom_csv = ws.generate_bom(pid, output_format="csv")
    assert "Part" in bom_csv["csv"] and "Quantity" in bom_csv["csv"]

    kicad = ws.export_kicad_netlist(pid)
    assert "<export" in kicad["kicad_xml"] and "<components>" in kicad["kicad_xml"]

    svg_res = ws.render_schematic_svg(pid, save_to_disk=True)
    assert "<svg" in svg_res["svg"] and "</svg>" in svg_res["svg"]
    assert Path(svg_res["saved_path"]).is_file()

    gerber = ws.export_gerber_preview(pid)
    assert gerber["board_layers"] == 4
    assert len(gerber["gerber_layers"]) >= 6
    assert gerber["ready_for_jlcpcb_pcbway"] is True

    z0 = calculate_pcb_engineering(calc_type="microstrip", trace_width_mm=0.35, dielectric_height_mm=0.20)
    assert 30.0 < z0["z0_ohm"] < 120.0

    zdiff = calculate_pcb_engineering(calc_type="differential", trace_width_mm=0.20, dielectric_height_mm=0.20, trace_spacing_mm=0.15)
    assert 50.0 < zdiff["z_diff_ohm"] < 160.0

    i2c = calculate_pcb_engineering(calc_type="i2c_pullup", vdd_v=3.3, bus_capacitance_pf=100.0, i2c_mode="fast")
    assert i2c["feasible"] is True
    assert 500.0 < i2c["recommended_ohm"] < 10000.0


def test_mcp_server_ast_registers_21_tools_and_4_routes() -> None:
    server_path = REPO_ROOT / "mcp_server.py"
    source = server_path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    tool_names = []
    route_paths = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                    if dec.func.attr == "tool":
                        tool_names.append(node.name)
                    elif dec.func.attr == "custom_route" and dec.args:
                        arg0 = dec.args[0]
                        if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
                            route_paths.append(arg0.value)

    assert len(tool_names) == 21, f"Expected 21 MCP tools, got {len(tool_names)}: {tool_names}"
    assert set(route_paths) == {"/health", "/", "/preview/{token}/{project_id}.svg", "/dashboard/{token}"}

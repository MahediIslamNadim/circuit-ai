"""
Circuit AI MCP Server — Design Electronics & PCBs Directly from Gemini
----------------------------------------------------------------------
Exposes Circuit AI as a full Model Context Protocol (MCP) server via:
  1. Streamable HTTP (`/mcp/<MCP_SECRET_TOKEN>`) for Gemini Custom Connectors
     (Ubuntu / Instabox VPS or Windows + Cloudflare Tunnel)
  2. Standard I/O (`python mcp_server.py --stdio`) for local MCP clients

Includes a built-in dark-mode Web Control Panel at `/dashboard/<MCP_SECRET_TOKEN>`
with one-click Gemini Connector URL copy and live SVG schematic previews.
"""

from __future__ import annotations

import argparse
import html
import os
import platform
import secrets
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response

APP_ROOT = Path(__file__).resolve().parent
BACKEND_DIR = APP_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.mcp_workspace import (  # noqa: E402
    CircuitMCPWorkspace,
    calculate_pcb_engineering,
)

ENV_FILE = APP_ROOT / ".env.mcp"
if ENV_FILE.is_file():
    load_dotenv(ENV_FILE)
else:
    load_dotenv(APP_ROOT / ".env")

MCP_HOST = os.getenv("MCP_HOST", "0.0.0.0")
MCP_PORT = int(os.getenv("MCP_PORT", "8775"))
MCP_SECRET_TOKEN = os.getenv("MCP_SECRET_TOKEN", "").strip()
WORKSPACE_DIR = Path(
    os.getenv("CIRCUIT_MCP_WORKSPACE", str(APP_ROOT / ".circuit_mcp_workspace"))
).resolve()

workspace = CircuitMCPWorkspace(WORKSPACE_DIR)

mcp = FastMCP(
    name="circuit-ai-mcp",
    instructions=(
        "Full interactive Electronics & PCB Circuit Design Studio for Gemini. "
        "You can create projects (blank or from starter templates like esp32_iot or stm32_drone_fc), "
        "generate circuits from natural language, search real components, add/update/replace/remove "
        "components and net connections, add decoupling capacitors, undo changes, run ERC/DRC checks, "
        "calculate PCB impedance or I2C pull-ups, generate BOM (JSON/CSV), render SVG schematics, "
        "and export KiCad XML netlists & Gerber previews."
    ),
)


# ============================================================================
# 0. Health Check & Built-In Web Control Panel
# ============================================================================

@mcp.custom_route("/health", methods=["GET"])
async def health_check(_request: Request) -> JSONResponse:
    return JSONResponse(
        {
            "status": "ok",
            "service": "circuit-ai-mcp",
            "projects": len(workspace.list_projects()),
            "platform": platform.system(),
        }
    )


@mcp.custom_route("/", methods=["GET"])
async def landing_page(_request: Request) -> HTMLResponse:
    return HTMLResponse(
        """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Circuit AI MCP Server</title>
<style>body{font-family:system-ui,sans-serif;background:#0f172a;color:#e2e8f0;display:grid;place-items:center;min-height:100vh;margin:0}
.card{background:#1e293b;border:1px solid #334155;border-radius:14px;padding:28px;max-width:460px;width:90%}
h1{margin:0 0 10px;color:#38bdf8;font-size:22px}p{color:#94a3b8;line-height:1.5}</style></head>
<body><div class="card"><h1>Circuit AI MCP Studio</h1>
<p>Server is running. Open <code>/dashboard/&lt;YOUR_TOKEN&gt;</code> to copy your Gemini Custom Connector URL and view live SVG schematics.</p>
</div></body></html>"""
    )


@mcp.custom_route("/preview/{token}/{project_id}.svg", methods=["GET"])
async def preview_svg(request: Request) -> Response:
    token = request.path_params.get("token", "")
    if not MCP_SECRET_TOKEN or not secrets.compare_digest(token, MCP_SECRET_TOKEN):
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    project_id = request.path_params.get("project_id", "")
    try:
        res = workspace.render_schematic_svg(project_id, save_to_disk=True)
        return Response(content=res["svg"], media_type="image/svg+xml")
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)


@mcp.custom_route("/dashboard/{token}", methods=["GET"])
async def dashboard_page(request: Request) -> HTMLResponse:
    token = request.path_params.get("token", "")
    if not MCP_SECRET_TOKEN or not secrets.compare_digest(token, MCP_SECRET_TOKEN):
        return HTMLResponse("<h1>401 Unauthorized</h1>", status_code=401)

    scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host", request.headers.get("host", f"127.0.0.1:{MCP_PORT}"))
    connector_url = f"{scheme}://{host}/mcp/{token}"
    projects = workspace.list_projects()

    cards_html = ""
    for p in projects:
        pid = html.escape(p["id"])
        cards_html += (
            f'<div class="proj">'
            f'<div class="proj-head"><strong>{html.escape(p["name"])}</strong> '
            f'<span class="badge">{p["component_count"]} parts · {p["net_count"]} nets · {p["board_layers"]}L</span></div>'
            f'<div class="meta">ID: <code>{pid}</code> · Updated: {html.escape(str(p.get("updated_at", "")))}</div>'
            f'<img class="svg-preview" src="/preview/{html.escape(token)}/{pid}.svg" alt="Schematic Preview"/>'
            f'</div>'
        )
    if not cards_html:
        cards_html = '<p class="muted">No circuit projects yet. Ask Gemini to create one (e.g. "Create an ESP32 IoT sensor board")!</p>'

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Circuit AI MCP — Control Panel</title>
<style>
  body{{font-family:system-ui,-apple-system,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:24px}}
  .wrap{{max-width:980px;margin:0 auto}}
  .box{{background:#1e293b;border:1px solid #334155;border-radius:14px;padding:20px;margin-bottom:20px}}
  h1{{margin:0 0 8px;color:#38bdf8;font-size:24px}}
  h2{{margin:0 0 12px;font-size:18px;color:#f8fafc}}
  .url-row{{display:flex;gap:10px;align-items:center;flex-wrap:wrap}}
  input{{flex:1;min-width:260px;background:#0f172a;color:#38bdf8;border:1px solid #334155;border-radius:8px;padding:10px 12px;font-family:monospace;font-size:13px}}
  button{{background:#0284c7;color:#fff;border:none;border-radius:8px;padding:10px 16px;font-weight:600;cursor:pointer}}
  button:hover{{background:#0369a1}}
  .proj{{background:#0f172a;border:1px solid #334155;border-radius:10px;padding:14px;margin-bottom:14px}}
  .proj-head{{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}}
  .badge{{background:#1e293b;color:#34d399;border:1px solid #334155;border-radius:999px;padding:3px 10px;font-size:12px}}
  .meta,.muted{{color:#94a3b8;font-size:13px;margin:6px 0}}
  .svg-preview{{width:100%;max-height:380px;border-radius:8px;border:1px solid #334155;margin-top:8px;background:#0f172a}}
</style>
</head>
<body>
<div class="wrap">
  <div class="box">
    <h1>Circuit AI MCP Studio — Live Control Panel</h1>
    <p class="muted">Paste this URL into <strong>Gemini → Customize → Connectors → + Custom → Connect</strong>:</p>
    <div class="url-row">
      <input id="mcpUrl" readonly value="{html.escape(connector_url)}"/>
      <button onclick="navigator.clipboard.writeText(document.getElementById('mcpUrl').value);this.textContent='Copied!'">Copy Connector URL</button>
    </div>
  </div>
  <div class="box">
    <h2>Circuit Projects ({len(projects)})</h2>
    {cards_html}
  </div>
</div>
</body>
</html>"""
    return HTMLResponse(page)


# ============================================================================
# 1. Project Management Tools (Add / List / Get / Delete / Undo / NL Generate)
# ============================================================================

@mcp.tool()
def create_circuit_project(
    name: str,
    description: str = "",
    target_voltage: float = 3.3,
    board_layers: int = 2,
    template: str = "blank",
) -> Dict[str, Any]:
    """Create a new circuit design project. Templates: 'blank', 'esp32_iot', 'stm32_drone_fc'."""
    return workspace.create_project(name, description, target_voltage, board_layers, template)


@mcp.tool()
def list_circuit_projects() -> List[Dict[str, Any]]:
    """List all saved circuit projects with component counts, net counts, and IDs."""
    return workspace.list_projects()


@mcp.tool()
def get_circuit_project(project_id: str) -> Dict[str, Any]:
    """Get full details (all components, nets, voltage, layers) of a circuit project."""
    return workspace.get_project(project_id)


@mcp.tool()
def delete_circuit_project(project_id: str) -> Dict[str, Any]:
    """Permanently remove a circuit project and its cached preview."""
    return workspace.delete_project(project_id)


@mcp.tool()
def undo_last_circuit_change(project_id: str) -> Dict[str, Any]:
    """Undo the most recent add, update, replace, or remove operation on a circuit project."""
    return workspace.undo_last_change(project_id)


@mcp.tool()
def generate_circuit_from_prompt(project_id: str, prompt: str) -> Dict[str, Any]:
    """Generate a full initial circuit (components + connections) from a natural-language specification."""
    return workspace.generate_circuit_from_prompt(project_id, prompt)


# ============================================================================
# 2. Component Add / Update / Replace / Remove / Search Tools
# ============================================================================

@mcp.tool()
def search_component_catalog(query: str = "", category: str = "", limit: int = 10) -> List[Dict[str, Any]]:
    """Search real electronic components (MCUs, sensors, regulators, passives, MOSFETs) with pinouts & footprints."""
    return workspace.search_component_catalog(query, category, limit)


@mcp.tool()
def add_component(
    project_id: str,
    part: str,
    category: str = "other",
    ref: Optional[str] = None,
    value: str = "",
    footprint: str = "",
    description: str = "",
    pins: Optional[List[str]] = None,
    specs: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Add a new electronic component to a circuit project. Auto-assigns ref (U1, R1, C1) if omitted."""
    return workspace.add_component(project_id, part, category, ref, value, footprint, description, pins, specs)


@mcp.tool()
def update_component(
    project_id: str,
    ref: str,
    part: Optional[str] = None,
    category: Optional[str] = None,
    value: Optional[str] = None,
    footprint: Optional[str] = None,
    description: Optional[str] = None,
    pins: Optional[List[str]] = None,
    specs: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Update properties (part, value, footprint, description, pins, specs) of an existing component by ref."""
    return workspace.update_component(project_id, ref, part, category, value, footprint, description, pins, specs)


@mcp.tool()
def replace_component(
    project_id: str,
    ref: str,
    new_part: str,
    new_value: Optional[str] = None,
    new_footprint: Optional[str] = None,
    new_description: Optional[str] = None,
) -> Dict[str, Any]:
    """Replace an existing component's part number while keeping all its wired net connections intact."""
    return workspace.replace_component(project_id, ref, new_part, new_value, new_footprint, new_description)


@mcp.tool()
def remove_component(
    project_id: str,
    ref: str,
    cascade_nets: bool = True,
) -> Dict[str, Any]:
    """Remove a component by reference designator (e.g., 'U3'). By default also removes its dangling net connections."""
    return workspace.remove_component(project_id, ref, cascade_nets)


# ============================================================================
# 3. Net / Connection Add & Remove + Natural-Language Edit Tools
# ============================================================================

@mcp.tool()
def add_connection(
    project_id: str,
    net_name: str,
    from_ref: str,
    from_pin: str,
    to_ref: str,
    to_pin: str,
    net_type: str = "signal",
    signal: str = "",
    voltage: Optional[float] = None,
) -> Dict[str, Any]:
    """Wire a net connection between two component pins (e.g., U1:PB6_SCL -> U3:SCK on net I2C1_SCL)."""
    return workspace.add_connection(project_id, net_name, from_ref, from_pin, to_ref, to_pin, net_type, signal, voltage)


@mcp.tool()
def remove_connection(
    project_id: str,
    net_name: Optional[str] = None,
    from_ref: Optional[str] = None,
    to_ref: Optional[str] = None,
) -> Dict[str, Any]:
    """Remove one or more net connections filtered by net_name, from_ref, and/or to_ref."""
    return workspace.remove_connection(project_id, net_name, from_ref, to_ref)


@mcp.tool()
def add_decoupling_capacitor(
    project_id: str,
    ic_ref: str,
    cap_value: str = "100nF",
    footprint: str = "Capacitor_SMD:C_0603_1608Metric",
    power_net: str = "VCC_3V3",
    gnd_net: str = "GND",
    ic_power_pin: str = "VDD",
    ic_gnd_pin: str = "GND",
) -> Dict[str, Any]:
    """Add and wire a decoupling capacitor between an IC's power rail and GND in one step."""
    return workspace.add_decoupling_caps(project_id, ic_ref, cap_value, footprint, power_net, gnd_net, ic_power_pin, ic_gnd_pin)


@mcp.tool()
def apply_natural_language_edit(project_id: str, instruction: str) -> Dict[str, Any]:
    """Apply a quick natural-language edit (e.g., 'add decoupling caps', 'remove GPS', 'make it 4-layer')."""
    return workspace.apply_natural_language_edit(project_id, instruction)


# ============================================================================
# 4. Validation, PCB Math, Schematic Preview & Manufacturing Exports
# ============================================================================

@mcp.tool()
def validate_circuit_erc_drc(project_id: str) -> Dict[str, Any]:
    """Run ERC/DRC electrical validation (power/GND rails, dangling nets, unconnected parts, decoupling)."""
    return workspace.validate_circuit_erc_drc(project_id)


@mcp.tool()
def generate_bom(project_id: str, output_format: str = "json") -> Dict[str, Any]:
    """Generate a grouped Bill of Materials (output_format='json' or 'csv') with estimated USD pricing."""
    return workspace.generate_bom(project_id, output_format)


@mcp.tool()
def export_kicad_netlist(project_id: str) -> Dict[str, Any]:
    """Export the circuit as a valid KiCad XML netlist (.net.xml) ready for KiCad import."""
    return workspace.export_kicad_netlist(project_id)


@mcp.tool()
def render_schematic_svg(project_id: str, save_to_disk: bool = True) -> Dict[str, Any]:
    """Render an engineering SVG schematic diagram and update the live Web Control Panel preview."""
    return workspace.render_schematic_svg(project_id, save_to_disk)


@mcp.tool()
def export_gerber_preview(project_id: str) -> Dict[str, Any]:
    """Return PCB stackup layers, estimated board dimensions, and JLCPCB/PCBWay readiness summary."""
    return workspace.export_gerber_preview(project_id)


@mcp.tool()
def calculate_pcb_impedance_and_i2c(
    calc_type: str = "microstrip",
    trace_width_mm: float = 0.35,
    dielectric_height_mm: float = 0.20,
    trace_spacing_mm: float = 0.15,
    er: float = 4.4,
    vdd_v: float = 3.3,
    bus_capacitance_pf: float = 100.0,
    i2c_mode: str = "fast",
) -> Dict[str, Any]:
    """Calculate PCB microstrip Z0, differential pair Zdiff (USB 90 ohm / CAN 120 ohm), or I2C pull-up resistors."""
    return calculate_pcb_engineering(
        calc_type=calc_type,
        trace_width_mm=trace_width_mm,
        dielectric_height_mm=dielectric_height_mm,
        trace_spacing_mm=trace_spacing_mm,
        er=er,
        vdd_v=vdd_v,
        bus_capacitance_pf=bus_capacitance_pf,
        i2c_mode=i2c_mode,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Circuit AI MCP Server for Gemini")
    parser.add_argument("--stdio", action="store_true", help="Run over stdio instead of Streamable HTTP")
    args = parser.parse_args()

    if args.stdio:
        mcp.run(transport="stdio")
        return

    token = MCP_SECRET_TOKEN
    if not token or token == "CHANGE_ME_TO_A_STRONG_RANDOM_TOKEN":
        raise RuntimeError(
            "MCP_SECRET_TOKEN is not set! Run ./start_mcp.sh (Linux/macOS) or start_mcp.bat (Windows) "
            "to auto-generate .env.mcp with a secure token."
        )

    mcp_path = f"/mcp/{token}"
    print("")
    print("============================================================")
    print(f"  Circuit AI MCP Studio ({platform.system()}) is LIVE!")
    print("============================================================")
    print(f"  Control Panel: http://127.0.0.1:{MCP_PORT}/dashboard/{token}")
    print(f"  MCP Endpoint:  http://127.0.0.1:{MCP_PORT}{mcp_path}")
    print(f"  Workspace:     {WORKSPACE_DIR}")
    print("============================================================")
    print("")

    mcp.run(transport="http", host=MCP_HOST, port=MCP_PORT, path=mcp_path)


if __name__ == "__main__":
    main()

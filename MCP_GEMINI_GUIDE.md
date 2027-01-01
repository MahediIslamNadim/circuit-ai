# Circuit AI — Gemini MCP Circuit Designer Guide

Design, modify, validate, visualize, and export real electronics circuits & PCBs directly from **Gemini** using the **Model Context Protocol (MCP)**.

## Key Features

- **21 Production MCP Tools** covering full project CRUD, component **add / update / replace / remove** (with automatic cascade net cleanup), net **add / remove**, 1-step decoupling capacitor wiring, 30-step **undo history**, natural-language circuit generation & editing, ERC/DRC validation, grouped BOM (JSON/CSV), KiCad XML netlist export, Gerber stackup preview, live SVG schematic rendering, and PCB impedance / I2C pull-up engineering calculators.
- **Streamable HTTP + `--stdio` Support:** Works out-of-the-box with **Gemini Custom Connectors** (`/mcp/<MCP_SECRET_TOKEN>`) on Ubuntu/Instabox VPS or Windows, and also supports local `--stdio` MCP clients.
- **Built-In Dark-Mode Web Control Panel (`/dashboard/<MCP_SECRET_TOKEN>`):** One-click Gemini Connector URL copy and live auto-rendered SVG schematic previews for every circuit project.
- **Side-by-Side Ready:** Uses port `8775` by default so it runs cleanly alongside `vps-coding-mcp` (`8765`).

## Quick Start (Ubuntu / Instabox VPS or macOS)

```bash
chmod +x start_mcp.sh
./start_mcp.sh
```

The launcher automatically creates `.venv-mcp`, installs `mcp_requirements.txt`, generates a strong `MCP_SECRET_TOKEN` inside `.env.mcp`, and starts the Streamable HTTP server on port `8775`.

To keep it running 24/7 with `systemd` on Ubuntu VPS:

```bash
sed -e "s|__USER__|$USER|g" -e "s|__WORKDIR__|$PWD|g" \
  circuit-ai-mcp.service.template | sudo tee /etc/systemd/system/circuit-ai-mcp.service
sudo systemctl daemon-reload
sudo systemctl enable --now circuit-ai-mcp
```

Expose securely over HTTPS (required by Gemini Custom Connectors) via Nginx/Caddy reverse proxy or Cloudflare Tunnel pointing to `http://127.0.0.1:8775`.

## Quick Start (Windows)

Double-click `start_mcp.bat` (or run `start_mcp.bat` in Command Prompt / PowerShell). For local `--stdio` clients:

```bash
python mcp_server.py --stdio
```

## Connect to Gemini (Custom Connectors)

1. Open your Control Panel at `https://<your-domain>/dashboard/<MCP_SECRET_TOKEN>` and click **Copy Connector URL**.
2. Go to [Gemini Custom Connectors](https://gemini.google.com/customize/connectors).
3. Click **+ Custom**, paste your `/mcp/<MCP_SECRET_TOKEN>` URL, name it **Circuit AI**, and click **Connect**.

## বাংলা দ্রুত নির্দেশিকা (Quick Start in Bengali)

1. **সার্ভার চালু করুন:** Ubuntu/Instabox VPS-এ `./start_mcp.sh` (অথবা Windows-এ `start_mcp.bat`) রান করুন। এটি নিজেই `.venv-mcp` ও নিরাপদ `MCP_SECRET_TOKEN` তৈরি করে পোর্ট `8775`-এ সার্ভার চালু করবে।
2. **HTTPS দিয়ে এক্সপোজ করুন:** Cloudflare Tunnel বা Nginx/Caddy দিয়ে `http://127.0.0.1:8775`-এ HTTPS URL তৈরি করুন।
3. **Gemini-তে যুক্ত করুন:** [Gemini Custom Connectors](https://gemini.google.com/customize/connectors)-এ গিয়ে `+ Custom` ক্লিক করে `https://<your-domain>/mcp/<MCP_SECRET_TOKEN>` পেস্ট করে **Connect** করুন।

## Complete 21-Tool MCP Reference

### 1. Project Management (6 Tools)
- `create_circuit_project` — Create a new project (`blank`, `esp32_iot`, or `stm32_drone_fc` starter template).
- `list_circuit_projects` — List all saved projects with component & net counts.
- `get_circuit_project` — Inspect full components, nets, voltage, and layer stackup.
- `delete_circuit_project` — Permanently delete a project and its cached preview.
- `undo_last_circuit_change` — Roll back the last add/update/replace/remove change (up to 30 steps).
- `generate_circuit_from_prompt` — Build an initial circuit from a natural-language specification.

### 2. Component Catalog & Add / Update / Replace / Remove (5 Tools)
- `search_component_catalog` — Search 21 built-in real parts (ESP32-S3, STM32F405, ATmega328P, ICM-42688-P, MPU6050, BMP280, BME280, AMS1117-3.3, MP1584EN, TP4056, USB-C, passives, MOSFET, Schottky, crystal, CAN transceiver).
- `add_component` — Add any component with auto-assigned reference designator (`U1`, `R1`, `C1`, ...).
- `update_component` — Edit part number, value, footprint, description, pins, or specs.
- `replace_component` — Swap a component's part number while keeping all its existing net connections intact.
- `remove_component` — Delete a component by ref (with `cascade_nets=True` by default to clean dangling wires).

### 3. Net / Connection Wiring & Natural-Language Edits (4 Tools)
- `add_connection` — Wire a net between two component pins (e.g., `U1:PB6_SCL -> U3:SCK` on `I2C1_SCL`).
- `remove_connection` — Remove nets by `net_name`, `from_ref`, and/or `to_ref`.
- `add_decoupling_capacitor` — Add and wire a decoupling cap between an IC's power rail and GND in one step.
- `apply_natural_language_edit` — Quick NL edits (`add decoupling caps`, `remove GPS`, `make it 4-layer`, etc.).

### 4. Validation, Engineering Math & Exports (6 Tools)
- `validate_circuit_erc_drc` — Check power/GND rails, dangling nets, unconnected parts, and decoupling caps.
- `generate_bom` — Export grouped Bill of Materials in `json` or `csv` with estimated USD pricing.
- `export_kicad_netlist` — Export valid KiCad XML netlist (`.net.xml`) ready for KiCad import.
- `render_schematic_svg` — Generate engineering SVG schematic and refresh the live Web Control Panel preview.
- `export_gerber_preview` — Return PCB stackup layers, estimated dimensions, and JLCPCB/PCBWay readiness summary.
- `calculate_pcb_impedance_and_i2c` — Compute microstrip $Z_0$, differential pair $Z_{\text{diff}}$ (USB 90 Ω / CAN 120 Ω), or I2C pull-up resistors.

## Example Gemini Prompts

- *"Create a new `stm32_drone_fc` circuit project called QuadFC v2, add a BME280 barometer on I2C1, wire 4.7k pull-ups, and run ERC/DRC validation."*
- *"Replace `U2` with `MPU6050`, remove the unused `LED1` component cleanly, and show me the updated BOM in CSV."*
- *"Undo my last change, render the schematic SVG, and export the KiCad XML netlist."*
- *"Calculate the microstrip trace width impedance for 0.30 mm trace on 0.20 mm FR4 and recommend I2C fast-mode pull-up resistors for 3.3V."*

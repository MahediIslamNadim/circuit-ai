"""Wiring Harness Generator — auto-generates wiring diagrams from connection graph.

Color-coded wire types:
  - Power (VCC_3V3/VCC_5V/VIN): RED
  - Ground (GND): BLACK
  - SPI: BLUE
  - I2C: YELLOW
  - UART: GREEN
  - USB: CYAN
  - PWM: ORANGE
  - Analog: MAGENTA
  - Signal: GRAY

Wire gauge calculation based on current per trace.
Connector selection guide for battery, motor, I2C, SPI, UART connections.
"""

from __future__ import annotations
import math
from dataclasses import dataclass, field
from typing import Optional


# ── Wire color definitions ─────────────────────────────────────────────

WIRE_COLORS = {
    "power":    {"hex": "#ff4444", "name": "Red",     "label": "Power (VCC)"},
    "ground":   {"hex": "#222222", "name": "Black",   "label": "Ground (GND)"},
    "spi":      {"hex": "#3b82f6", "name": "Blue",    "label": "SPI Bus"},
    "i2c":      {"hex": "#ffd32a", "name": "Yellow",  "label": "I2C Bus"},
    "uart":     {"hex": "#00d2a0", "name": "Green",   "label": "UART"},
    "usb":      {"hex": "#00d2ff", "name": "Cyan",    "label": "USB"},
    "pwm":      {"hex": "#ffa502", "name": "Orange",  "label": "PWM Signal"},
    "analog":   {"hex": "#a855f7", "name": "Magenta", "label": "Analog"},
    "signal":   {"hex": "#b0bdd0", "name": "Gray",    "label": "Signal"},
}


# ── Wire gauge table (AWG mm diameter, max current) ────────────────────

WIRE_GAUGES = [
    {"awg": 30, "diameter_mm": 0.254, "max_current_a": 0.5,  "use": "Signal"},
    {"awg": 28, "diameter_mm": 0.321, "max_current_a": 0.8,  "use": "Signal/low-power"},
    {"awg": 26, "diameter_mm": 0.404, "max_current_a": 1.0,  "use": "Signal/I2C/UART"},
    {"awg": 24, "diameter_mm": 0.511, "max_current_a": 1.5,  "use": "Signal/power < 1.5A"},
    {"awg": 22, "diameter_mm": 0.644, "max_current_a": 2.0,  "use": "Power 1-2A"},
    {"awg": 20, "diameter_mm": 0.812, "max_current_a": 3.0,  "use": "Power 2-3A"},
    {"awg": 18, "diameter_mm": 1.024, "max_current_a": 5.0,  "use": "Power 3-5A"},
    {"awg": 16, "diameter_mm": 1.291, "max_current_a": 8.0,  "use": "Motor/battery"},
    {"awg": 14, "diameter_mm": 1.628, "max_current_a": 12.0, "use": "High-current motor"},
    {"awg": 12, "diameter_mm": 2.053, "max_current_a": 18.0, "use": "Battery main lead"},
]


# ── Connector catalog ──────────────────────────────────────────────────

CONNECTOR_CATALOG = [
    {"id": "xt60",      "name": "XT60",       "pins": 2, "current_a": 60,  "voltage_v": 60,  "use": "Battery/motor power"},
    {"id": "jst_ph",    "name": "JST-PH 2mm", "pins": 2, "current_a": 2.0, "voltage_v": 100, "use": "Low-current power/sensor"},
    {"id": "jst_sh",    "name": "JST-SH 1mm", "pins": 2, "current_a": 1.0, "voltage_v": 50,  "use": "Signal/I2C"},
    {"id": "dupont",    "name": "DuPont 2.54", "pins": 1, "current_a": 3.0, "voltage_v": 250, "use": "Breadboard/proto"},
    {"id": "screw",     "name": "Screw Terminal", "pins": 2, "current_a": 10, "voltage_v": 300, "use": "General/power"},
    {"id": "usb_c",     "name": "USB-C",       "pins": 16, "current_a": 5.0, "voltage_v": 20,  "use": "USB data + power"},
    {"id": "micro_usb", "name": "Micro USB",   "pins": 5, "current_a": 1.8, "voltage_v": 5,   "use": "USB data + power"},
    {"id": "jst_xh",    "name": "JST-XH 2.5", "pins": 2, "current_a": 3.0, "voltage_v": 250, "use": "Servo/battery"},
    {"id": "bullet",    "name": "Bullet 3.5mm", "pins": 1, "current_a": 30, "voltage_v": 60,  "use": "Motor phase"},
    {"id": "idc",       "name": "IDC 2.54",    "pins": 10, "current_a": 1.0, "voltage_v": 125, "use": "ribbon cable/flat"},
]


# ── Data classes ────────────────────────────────────────────────────────

@dataclass
class WireSegment:
    """A single wire in the harness."""
    from_component: str
    from_pin: str
    to_component: str
    to_pin: str
    net_name: str
    wire_type: str  # power|ground|spi|i2c|uart|pwm|analog|signal
    color_hex: str = ""
    color_name: str = ""
    gauge_awg: int = 24
    current_a: float = 0.0
    connector_from: str = ""
    connector_to: str = ""
    length_mm: float = 150.0  # default wire length estimate

    def to_dict(self) -> dict:
        return {
            "from_component": self.from_component,
            "from_pin": self.from_pin,
            "to_component": self.to_component,
            "to_pin": self.to_pin,
            "net_name": self.net_name,
            "wire_type": self.wire_type,
            "color_hex": self.color_hex,
            "color_name": self.color_name,
            "gauge_awg": self.gauge_awg,
            "current_a": self.current_a,
            "connector_from": self.connector_from,
            "connector_to": self.connector_to,
            "length_mm": self.length_mm,
        }


@dataclass
class ConnectorSuggestion:
    """Suggested connector for a connection."""
    connector_id: str
    name: str
    pins: int
    current_a: float
    voltage_v: float
    use: str
    confidence: float = 0.9

    def to_dict(self) -> dict:
        return self.__dict__


@dataclass
class WiringHarness:
    """Complete wiring harness diagram."""
    wires: list[WireSegment] = field(default_factory=list)
    connectors: list[ConnectorSuggestion] = field(default_factory=list)
    color_legend: dict = field(default_factory=dict)
    summary: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "wires": [w.to_dict() for w in self.wires],
            "connectors": [c.to_dict() for c in self.connectors],
            "color_legend": self.color_legend,
            "summary": self.summary,
            "warnings": self.warnings,
        }


# ── Wire type classification ───────────────────────────────────────────

def classify_wire_type(signal_name: str, connection_type: str = "",
                       from_component: str = "", to_component: str = "",
                       from_pin: str = "", to_pin: str = "") -> str:
    """Classify a wire into its type based on signal name, connection type, and endpoints."""
    sn = (signal_name or "").upper()
    ct = (connection_type or "").lower()
    fp = (from_pin or "").upper()
    tp = (to_pin or "").upper()

    # Power rails
    if sn in ("VCC_3V3", "VCC_5V", "VIN", "VCC", "VBAT", "VBUS", "5V", "3.3V"):
        return "power"
    if ct == "power" or "VCC" in sn or "VDD" in sn or "VIN" in sn:
        return "power"

    # Ground
    if sn == "GND" or ct == "ground" or "GND" in fp or "GND" in tp:
        return "ground"

    # SPI
    if "SPI" in sn or "MOSI" in sn or "MISO" in sn or "SCK" in sn or "NSS" in sn:
        return "spi"
    if ct == "spi" or any(k in fp for k in ("MOSI", "MISO", "SCK", "SCLK", "SS", "NSS")):
        return "spi"

    # I2C
    if "I2C" in sn or "SDA" in sn or "SCL" in sn:
        return "i2c"
    if ct == "i2c" or fp in ("SDA", "SCL") or tp in ("SDA", "SCL"):
        return "i2c"

    # UART
    if "UART" in sn or "TX" in sn or "RX" in sn or "USART" in sn:
        return "uart"
    if ct == "uart" or fp in ("TX", "RX", "TXD", "RXD") or tp in ("TX", "RX", "TXD", "RXD"):
        return "uart"

    # USB
    if "USB" in sn or "D+" in sn or "D-" in sn or "VBUS" in sn or ct == "usb":
        return "usb"

    # PWM
    if "PWM" in sn or ct == "pwm":
        return "pwm"
    if any(k in fp for k in ("PWM", "OC", "TIMER")):
        return "pwm"

    # Analog
    if "ADC" in sn or "AN" in sn or "AIN" in sn or ct == "analog":
        return "analog"
    if any(k in fp for k in ("ADC", "AIN", "AN")):
        return "analog"

    return "signal"


# ── Wire gauge selection ────────────────────────────────────────────────

def select_wire_gauge(current_a: float, wire_type: str = "signal") -> int:
    """Select appropriate AWG gauge for a given current."""
    if wire_type == "ground":
        current_a = max(current_a, 0.5)  # ground always needs at least 26AWG
    for gauge in WIRE_GAUGES:
        if gauge["max_current_a"] >= current_a * 1.25:  # 25% safety margin
            return gauge["awg"]
    return 12  # fallback for very high current


# ── Connector selection ─────────────────────────────────────────────────

def select_connector(wire_type: str, current_a: float, pins_needed: int = 2) -> Optional[ConnectorSuggestion]:
    """Select the best connector for a given wire type and current."""
    candidates = []

    for conn in CONNECTOR_CATALOG:
        if conn["current_a"] < current_a * 1.25:
            continue
        if conn["pins"] < pins_needed:
            continue
        confidence = 0.9

        if wire_type in ("power", "ground") and conn["id"] in ("xt60", "screw", "jst_xh"):
            confidence = 0.95
        elif wire_type == "i2c" and conn["id"] in ("jst_sh", "jst_ph", "dupont"):
            confidence = 0.95
        elif wire_type == "spi" and conn["id"] in ("jst_sh", "dupont"):
            confidence = 0.95
        elif wire_type == "uart" and conn["id"] in ("dupont", "jst_ph"):
            confidence = 0.95
        elif wire_type == "usb" and conn["id"] in ("usb_c", "micro_usb"):
            confidence = 0.95
        elif wire_type in ("pwm", "analog", "signal") and conn["id"] in ("dupont", "jst_ph"):
            confidence = 0.90

        candidates.append((confidence, conn))

    candidates.sort(key=lambda x: -x[0])
    if candidates:
        _, best = candidates[0]
        return ConnectorSuggestion(
            connector_id=best["id"], name=best["name"], pins=best["pins"],
            current_a=best["current_a"], voltage_v=best["voltage_v"],
            use=best["use"],
        )
    return None


# ── Main generator ─────────────────────────────────────────────────────

def generate_wiring_harness(
    components: list,
    connections: list,
    system_design: dict = None,
) -> WiringHarness:
    """Generate a complete wiring harness from components and connection graph.

    Returns WiringHarness with wire segments, connector suggestions, and summary.
    """
    harness = WiringHarness()
    harness.color_legend = {k: v for k, v in WIRE_COLORS.items()}

    seen_nets: set[str] = set()
    connector_suggestions: dict[str, ConnectorSuggestion] = {}

    for conn in connections:
        from_comp = str(conn.get("from", ""))
        to_comp = str(conn.get("to", ""))
        from_pin = str(conn.get("from_pin", ""))
        to_pin = str(conn.get("to_pin", ""))
        signal = str(conn.get("signal", ""))
        conn_type = str(conn.get("type", ""))

        # Skip power rail pseudo-nodes for wire list
        if from_comp in ("GND", "VCC_3V3", "VCC_5V", "VIN"):
            from_comp = f"[{from_comp}]"
        if to_comp in ("GND", "VCC_3V3", "VCC_5V", "VIN"):
            to_comp = f"[{to_comp}]"

        # Skip duplicate nets (same signal, different endpoints)
        wire_key = f"{from_comp}:{from_pin}:{to_comp}:{to_pin}"
        if wire_key in seen_nets:
            continue
        seen_nets.add(wire_key)

        # Classify wire type
        wire_type = classify_wire_type(signal, conn_type, from_comp, to_comp, from_pin, to_pin)

        # Get color info
        color = WIRE_COLORS.get(wire_type, WIRE_COLORS["signal"])

        # Estimate current for gauge selection
        current_a = 0.1  # default for signal wires
        if wire_type == "power":
            current_a = 1.0
        elif wire_type == "ground":
            current_a = 1.0
        elif wire_type == "i2c":
            current_a = 0.001
        elif wire_type in ("spi", "uart"):
            current_a = 0.01

        gauge = select_wire_gauge(current_a, wire_type)

        # Select connector
        connector = select_connector(wire_type, current_a)
        conn_name = connector.name if connector else ""

        if connector and wire_key not in connector_suggestions:
            connector_suggestions[wire_key] = connector

        # Build wire segment
        wire = WireSegment(
            from_component=from_comp,
            from_pin=from_pin,
            to_component=to_comp,
            to_pin=to_pin,
            net_name=signal,
            wire_type=wire_type,
            color_hex=color["hex"],
            color_name=color["name"],
            gauge_awg=gauge,
            current_a=current_a,
            connector_from=conn_name,
            connector_to=conn_name,
            length_mm=150.0,
        )
        harness.wires.append(wire)

    # Convert connector suggestions to list
    harness.connectors = list(connector_suggestions.values())

    # Build summary
    wire_count = len(harness.wires)
    type_counts = {}
    for w in harness.wires:
        type_counts[w.wire_type] = type_counts.get(w.wire_type, 0) + 1

    total_length_mm = sum(w.length_mm for w in harness.wires)

    harness.summary = {
        "total_wires": wire_count,
        "wire_types": type_counts,
        "total_length_mm": round(total_length_mm),
        "total_length_cm": round(total_length_mm / 10),
        "connectors_used": len(harness.connectors),
        "max_gauge_awg": min(w.gauge_awg for w in harness.wires) if harness.wires else 0,
        "min_gauge_awg": max(w.gauge_awg for w in harness.wires) if harness.wires else 0,
    }

    # Warnings
    high_current_wires = [w for w in harness.wires if w.current_a > 5.0]
    if high_current_wires:
        harness.warnings.append(
            f"{len(high_current_wires)} wire(s) carry >5A — use 16AWG or thicker, XT60 connectors"
        )

    return harness

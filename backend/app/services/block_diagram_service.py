"""Block diagram service - generates safe Mermaid diagrams from circuit JSON."""
import re
from app.models.circuit import CircuitJSON

_NON_ID_RE = re.compile(r"[^A-Za-z0-9_]+")
_MERMAID_RESERVED = frozenset({
    "end",
    "subgraph",
    "graph",
    "flowchart",
    "click",
    "class",
    "classdef",
    "style",
    "linkstyle",
    "direction",
})


def generate_block_diagram(circuit: CircuitJSON) -> str:
    """Generate a Mermaid block diagram from circuit JSON.

    Returns Mermaid 'graph TD' (top-down) syntax showing:
    - Subgraphs for component categories (MCU, Power, Passives, Connectors, etc.)
    - Nodes for each component with sanitized ref/value/footprint labels
    - Edges for connections between components
    """
    if isinstance(circuit, dict):
        circuit = CircuitJSON(**circuit)
    lines = ["graph TD"]

    categories = _categorize_components(circuit.components)

    for cat_name, comps in categories.items():
        safe_cat = _safe_id(cat_name)
        safe_cat_label = _sanitize_mermaid_text(cat_name)
        lines.append(f'    subgraph {safe_cat}["{safe_cat_label}"]')
        for comp in comps:
            node_id = _safe_id(comp.ref)
            label = _node_label(comp)
            lines.append(f'        {node_id}["{label}"]')
        lines.append("    end")

    if circuit.power_nets:
        lines.append('    subgraph PowerNets["Power Nets"]')
        for net in circuit.power_nets:
            net_id = _safe_id(net)
            net_label = _sanitize_mermaid_text(net)
            lines.append(f'        {net_id}["{net_label}"]')
        lines.append("    end")

    for conn in circuit.connections:
        from_id = _safe_id(conn.from_ref)
        to_id = _safe_id(conn.to_ref)
        raw_label = conn.net_name or f"{conn.from_pin}-{conn.to_pin}"
        net_label = _sanitize_edge_label(raw_label)
        lines.append(f'    {from_id} -->|"{net_label}"| {to_id}')

    for net in circuit.power_nets:
        net_id = _safe_id(net)
        net_label = _sanitize_edge_label(net)
        for comp in circuit.components:
            if _component_needs_power(comp, net):
                comp_id = _safe_id(comp.ref)
                if net.upper() == "GND":
                    lines.append(f'    {net_id} -.->|"GND"| {comp_id}')
                else:
                    lines.append(f'    {net_id} -->|"{net_label}"| {comp_id}')

    return "\n".join(lines)


def _categorize_components(components) -> dict:
    """Group components into categories for subgraph display."""
    categories = {}
    for comp in components:
        cat = _get_category(comp)
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(comp)
    return categories


def _get_category(comp) -> str:
    """Determine component category from part_name or ref."""
    name = (comp.part_name or "").upper()
    ref = (comp.ref or "").upper()

    if any(kw in name for kw in ["STM32", "MCU", "ESP", "ARDUINO", "FPGA", "CPU", "PROCESSOR"]):
        return "MCU/Processor"
    if any(kw in name for kw in ["MPU", "IMU", "ACCEL", "GYRO", "SENSOR", "TEMP", "HUMID", "PRESSURE", "GPS", "NEO"]):
        return "Sensors"
    if any(kw in name for kw in ["REG", "LDO", "BUCK", "BOOST", "POWER", "PMIC", "CHARGER", "BMS"]):
        return "Power Management"
    if any(kw in name for kw in ["RES", "POT", "RHEOSTAT"]) or ref.startswith("R"):
        return "Resistors"
    if any(kw in name for kw in ["CAP", "TANT", "ELECTROLYTIC"]) or ref.startswith("C"):
        return "Capacitors"
    if any(kw in name for kw in ["IND", "FERRITE", "CHOKE"]) or ref.startswith("L"):
        return "Inductors"
    if any(kw in name for kw in ["DIODE", "SCHOTTKY", "LED", "ZENER"]) or ref.startswith("D"):
        return "Diodes"
    if any(kw in name for kw in ["TRANSISTOR", "MOSFET", "FET", "BJT", "JFET"]) or ref.startswith("Q"):
        return "Transistors"
    if any(kw in name for kw in ["CONN", "HEADER", "JACK", "USB", "PLUG", "SOCKET"]) or ref.startswith("J"):
        return "Connectors"
    if any(kw in name for kw in ["CRYSTAL", "OSC", "XTAL"]) or ref.startswith("Y"):
        return "Crystals/Oscillators"
    return "Other"


def _safe_id(name: str) -> str:
    """Make a string safe for use as a Mermaid node ID without syntax/keyword collisions."""
    cleaned = _NON_ID_RE.sub("_", str(name or "")).strip("_")
    if not cleaned:
        return "node_unnamed"
    if cleaned[0].isdigit() or cleaned.lower() in _MERMAID_RESERVED:
        return f"node_{cleaned}"
    return cleaned


def _sanitize_mermaid_text(text: str) -> str:
    """Escape characters that could break Mermaid quoted labels or inject directives/HTML."""
    s = str(text or "").replace("\r", " ").replace("\n", " ")
    s = (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("[", "(")
        .replace("]", ")")
    )
    return " ".join(s.split())


def _sanitize_edge_label(text: str) -> str:
    """Sanitize Mermaid edge label text (also removes pipe delimiters)."""
    return _sanitize_mermaid_text(text).replace("|", "/")


def _node_label(comp) -> str:
    """Create a sanitized display label for a component node."""
    parts = [_sanitize_mermaid_text(comp.ref)]
    if comp.value:
        parts.append(_sanitize_mermaid_text(comp.value))
    if comp.footprint:
        parts.append(_sanitize_mermaid_text(comp.footprint))
    return "<br/>".join(parts)


def _component_needs_power(comp, net: str) -> bool:
    """Heuristic: does this component likely need this power net?"""
    if not comp.pins:
        return False
    for pin_name in comp.pins:
        if pin_name.upper() == net.upper():
            return True
    ref = (comp.ref or "").upper()
    if net.upper() in ("VCC", "VDD", "3V3", "5V") and ref.startswith("U"):
        return True
    if net.upper() == "GND" and (ref.startswith("C") or ref.startswith("U")):
        return True
    return False

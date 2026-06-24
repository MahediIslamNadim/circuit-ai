"""Block diagram service - generates Mermaid diagrams from circuit JSON."""
from app.models.circuit import CircuitJSON


def generate_block_diagram(circuit: CircuitJSON) -> str:
    """Generate a Mermaid block diagram from circuit JSON.

    Returns Mermaid 'graph TD' (top-down) syntax showing:
    - Subgraphs for component categories (MCU, Power, Passives, Connectors, etc.)
    - Nodes for each component with ref/value/footprint labels
    - Edges for connections between components
    """
    # Accept both dict and Pydantic model
    if isinstance(circuit, dict):
        circuit = CircuitJSON(**circuit)
    lines = ["graph TD"]

    # Group components by category
    categories = _categorize_components(circuit.components)

    # Build subgraphs per category
    for cat_name, comps in categories.items():
        safe_cat = _safe_id(cat_name)
        lines.append(f"    subgraph {safe_cat}[{cat_name}]")
        for comp in comps:
            node_id = _safe_id(comp.ref)
            label = _node_label(comp)
            lines.append(f"        {node_id}[{label}]")
        lines.append("    end")

    # Add power net nodes
    if circuit.power_nets:
        lines.append("    subgraph PowerNets[Power Nets]")
        for net in circuit.power_nets:
            net_id = _safe_id(net)
            lines.append(f"        {net_id}[{net}]")
        lines.append("    end")

    # Add connection edges
    for conn in circuit.connections:
        from_id = _safe_id(conn.from_ref)
        to_id = _safe_id(conn.to_ref)
        net_label = conn.net_name or f"{conn.from_pin}-{conn.to_pin}"
        lines.append(f"    {from_id} -->|{net_label}| {to_id}")

    # Connect power nets to components that need them
    for net in circuit.power_nets:
        net_id = _safe_id(net)
        for comp in circuit.components:
            if _component_needs_power(comp, net):
                comp_id = _safe_id(comp.ref)
                if net == "GND":
                    lines.append(f"    {net_id} -.->|GND| {comp_id}")
                else:
                    lines.append(f"    {net_id} -->|{net}| {comp_id}")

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
    """Make a string safe for use as a Mermaid node ID."""
    return name.replace(" ", "_").replace("-", "_").replace(".", "_").replace("/", "_")


def _node_label(comp) -> str:
    """Create a display label for a component node."""
    parts = [comp.ref]
    if comp.value:
        parts.append(comp.value)
    if comp.footprint:
        parts.append(comp.footprint)
    # Mermaid uses <br/> for line breaks in node labels
    return "<br/>".join(parts)


def _component_needs_power(comp, net: str) -> bool:
    """Heuristic: does this component likely need this power net?"""
    if not comp.pins:
        return False
    # If component has pins matching the net name
    for pin_name in comp.pins:
        if pin_name.upper() == net.upper():
            return True
    # ICs typically need VCC
    ref = comp.ref.upper()
    if net.upper() in ("VCC", "VDD", "3V3", "5V") and ref.startswith("U"):
        return True
    # Capacitors near ICs often need GND
    if net.upper() == "GND" and (ref.startswith("C") or ref.startswith("U")):
        return True
    return False

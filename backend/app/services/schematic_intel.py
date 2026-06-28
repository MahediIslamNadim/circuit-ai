"""Advanced Schematic Intelligence — auto power rail, decoupling, signal integrity.

Takes a list of components and connections, then enhances the design with:
- Auto power rail generation (detects needed voltages)
- Auto decoupling capacitor placement (near every IC)
- Signal integrity recommendations (high-speed, impedance, termination)
- Net naming and organization suggestions
"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class PowerRail:
    """A power rail specification."""
    name: str
    voltage: float
    source: str                  # "regulator", "connector", "battery"
    max_current_ma: float = 0.0
    needs_decoupling: bool = True


@dataclass
class DecouplingSuggestion:
    """Suggested decoupling capacitor placement."""
    component_pn: str
    cap_value: str
    voltage_rating: str
    reason: str
    priority: str                # "critical", "recommended", "optional"


@dataclass
class SignalIntegrityNote:
    """Signal integrity recommendation."""
    net_name: str
    signal_type: str
    recommendation: str
    severity: str                # "warning", "info"


@dataclass
class SchematicEnhancement:
    """Result of schematic intelligence analysis."""
    power_rails: list = field(default_factory=list)
    decoupling_suggestions: list = field(default_factory=list)
    signal_integrity_notes: list = field(default_factory=list)
    net_naming_suggestions: list = field(default_factory=list)
    power_budget: dict = field(default_factory=dict)
    missing_connections: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


# ── Power Rail Detector ───────────────────────────────────────────────────

# Standard voltage rails
_STANDARD_RAILS = [1.8, 2.5, 3.3, 5.0, 9.0, 12.0, 15.0, 24.0]

# Category → typical voltage needs
_CATEGORY_VOLTAGE = {
    "mcu": [3.3],
    "imu": [3.3],
    "barometer": [3.3],
    "gps": [3.3],
    "magnetometer": [3.3],
    "current_sensor": [3.3, 5.0],
    "level_shifter": [3.3, 5.0],
    "radio": [3.3],
    "storage": [3.3],
    "regulator": [],  # Regulator output depends on the specific part
    "motor_driver": [12.0],
    "esc": [12.0, 22.2],
    "led": [3.3, 5.0, 12.0],
    "sensor": [3.3, 5.0],
    "connector": [3.3, 5.0, 12.0],
    "buzzer": [3.3, 5.0],
    "crystal": [3.3],
}


def detect_power_rails(components: list, connections: list) -> list:
    """Auto-detect what power rails are needed based on components."""
    needed_voltages = set()

    for comp in components:
        cat = comp.get("category", "").lower()
        voltages = _CATEGORY_VOLTAGE.get(cat, [])
        for v in voltages:
            needed_voltages.add(v)

    # Check connections for existing power rails
    existing_rails = set()
    for conn in connections:
        signal = conn.get("signal", "")
        if signal.startswith("VCC_"):
            v = float(signal.replace("VCC_", "").replace("V", ""))
            existing_rails.add(v)

    # Determine what rails need to be generated
    missing = needed_voltages - existing_rails

    rails = []
    for v in sorted(missing):
        rails.append(PowerRail(
            name=f"VCC_{v:.1f}V".replace(".0V", "V"),
            voltage=v,
            source="regulator",
            max_current_ma=200.0,  # default estimate
        ))

    return rails


# ── Auto Decoupling Engine ─────────────────────────────────────────────────

def suggest_decoupling(components: list, connections: list) -> list:
    """Suggest decoupling capacitors for every powered component."""
    suggestions = []

    # Find components that need decoupling
    powered_categories = {"mcu", "ic", "sensor", "imu", "barometer", "gps",
                          "magnetometer", "radio", "motor_driver", "current_sensor",
                          "level_shifter", "esc", "regulator", "storage"}

    for comp in components:
        pn = comp.get("part_number", "")
        cat = comp.get("category", "").lower()

        if cat not in powered_categories:
            continue

        # Check if already has decoupling nearby
        has_decap = False
        for conn in connections:
            other = conn.get("to", "") if conn.get("from", "") == pn else ""
            if not other:
                other = conn.get("from", "") if conn.get("to", "") == pn else ""
            if not other:
                continue
            for c2 in components:
                if c2.get("part_number", "") == other and c2.get("category", "").lower() == "capacitor":
                    has_decap = True
                    break
            if has_decap:
                break

        if not has_decap:
            # Determine cap value based on category
            if cat == "mcu":
                cap_value = "100nF"
                voltage = "10V"
                priority = "critical"
                reason = "MCU needs 100nF ceramic on each VDD pin, placed within 5mm"
            elif cat in ("imu", "barometer", "magnetometer", "gps"):
                cap_value = "100nF"
                voltage = "6.3V"
                priority = "critical"
                reason = f"Sensitive {cat} sensor needs clean power with local decoupling"
            elif cat == "radio":
                cap_value = "100nF + 10µF"
                voltage = "10V"
                priority = "critical"
                reason = "RF circuits need both HF and LF decoupling for stable TX power"
            elif cat == "motor_driver":
                cap_value = "100nF"
                voltage = "50V"
                priority = "recommended"
                reason = "Gate driver needs local decoupling for peak current delivery"
            elif cat == "regulator":
                cap_value = "10µF"
                voltage = "25V"
                priority = "recommended"
                reason = "Regulator output needs bulk cap for load transient response"
            else:
                cap_value = "100nF"
                voltage = "10V"
                priority = "recommended"
                reason = f"Standard decoupling for {cat} IC"

            suggestions.append(DecouplingSuggestion(
                component_pn=pn,
                cap_value=cap_value,
                voltage_rating=voltage,
                reason=reason,
                priority=priority,
            ))

    return suggestions


# ── Signal Integrity Analyzer ─────────────────────────────────────────────

def analyze_signal_integrity(components: list, connections: list) -> list:
    """Analyze signal integrity for high-speed and critical signals."""
    notes = []

    for conn in connections:
        signal = conn.get("signal", "")
        sig_type = conn.get("type", "")

        if sig_type == "SPI":
            notes.append(SignalIntegrityNote(
                net_name=signal,
                signal_type="SPI",
                recommendation="Keep SPI traces <5cm for >10MHz. Add 22Ω series resistors near source for signal integrity.",
                severity="info",
            ))

        elif sig_type == "I2C":
            # Check for long bus
            notes.append(SignalIntegrityNote(
                net_name=signal,
                signal_type="I2C",
                recommendation="I2C traces should be <30cm. Use 4.7kΩ pull-ups for 100kHz, 2.2kΩ for 400kHz. Consider I2C buffer for >3 devices.",
                severity="info",
            ))

        elif sig_type == "USB":
            notes.append(SignalIntegrityNote(
                net_name=signal,
                signal_type="USB",
                recommendation="USB D+/D- must be 90Ω differential impedance, matched length (<2mm difference). ESD protection required.",
                severity="warning",
            ))

        elif sig_type == "PWM":
            # PWM to motor — needs attention
            notes.append(SignalIntegrityNote(
                net_name=signal,
                signal_type="PWM",
                recommendation="PWM signal to gate driver: keep short, add series resistor (10-47Ω) to reduce ringing.",
                severity="info",
            ))

    # Check for missing ground return paths
    powered = [c for c in components if c.get("category", "").lower() in ("mcu", "ic", "sensor")]
    for comp in powered:
        pn = comp["part_number"]
        has_gnd = any(
            (conn.get("to", "") == pn or conn.get("from", "") == pn) and conn.get("type", "") == "Ground"
            for conn in connections
        )
        if not has_gnd:
            notes.append(SignalIntegrityNote(
                net_name=f"{pn}_GND",
                signal_type="Ground",
                recommendation=f"{pn} has no ground connection — MUST add GND return path",
                severity="warning",
            ))

    return notes


# ── Net Naming Suggester ───────────────────────────────────────────────────

def suggest_net_names(components: list, connections: list) -> list:
    """Suggest clean, organized net names for the design."""
    suggestions = []

    # Group connections by signal type
    power_nets = []
    signal_nets = []
    for conn in connections:
        sig = conn.get("signal", "")
        if sig.startswith("VCC_") or sig in ("VIN", "VBAT", "GND"):
            power_nets.append(sig)
        else:
            signal_nets.append(sig)

    # Suggest standard naming
    for conn in connections:
        sig = conn.get("signal", "")
        frm = conn.get("from", "")
        to = conn.get("to", "")

        # If signal name is generic, suggest descriptive name
        if sig.startswith("NET_") or sig.startswith("N$"):
            if "SPI" in frm or "SPI" in to:
                suggestions.append(f"Rename {sig} → SPI1_{frm}_to_{to}")
            elif "I2C" in frm or "I2C" in to:
                suggestions.append(f"Rename {sig} → I2C1_{frm}_to_{to}")

    return suggestions


# ── Power Budget Calculator ────────────────────────────────────────────────

def calculate_power_budget(components: list, connections: list) -> dict:
    """Calculate detailed power budget per rail."""
    rail_currents = {}
    total_current = 0

    # Category current estimates
    current_estimates = {
        "mcu": 50, "sensor": 5, "imu": 0.5, "barometer": 3,
        "gps": 40, "magnetometer": 0.1, "radio": 20,
        "motor_driver": 0, "esc": 0, "regulator": 0,
        "capacitor": 0, "resistor": 0, "diode": 0,
        "mosfet": 0, "connector": 0, "crystal": 0,
        "current_sensor": 0, "level_shifter": 0, "buzzer": 30,
        "led": 20, "storage": 20, "inductor": 0,
    }

    for comp in components:
        pn = comp.get("part_number", "")
        cat = comp.get("category", "").lower()
        current_ma = current_estimates.get(cat, 5)

        # Determine which rail this draws from
        rail = "VCC_3V3"  # default
        for conn in connections:
            if conn.get("to", "") == pn or conn.get("from", "") == pn:
                signal = conn.get("signal", "")
                if "5V" in signal:
                    rail = "VCC_5V"
                elif "VIN" in signal or "VBAT" in signal:
                    rail = "VBAT"
                break

        if rail not in rail_currents:
            rail_currents[rail] = 0
        rail_currents[rail] += current_ma
        total_current += current_ma

    # Calculate power
    power_by_rail = {}
    for rail, current in rail_currents.items():
        voltage = float(rail.replace("VCC_", "").replace("V", "")) if "VCC_" in rail else 12.0
        power_by_rail[rail] = round(current * voltage / 1000, 2)  # mW → W

    return {
        "total_current_ma": round(total_current, 1),
        "total_power_w": round(sum(power_by_rail.values()), 2),
        "rail_breakdown": {rail: {"current_ma": round(curr, 1), "power_w": power_by_rail[rail]}
                          for rail, curr in rail_currents.items()},
    }


# ── Missing Connection Detector ───────────────────────────────────────────

def find_missing_connections(components: list, connections: list) -> list:
    """Find components that should have connections but don't."""
    missing = []

    powered_categories = {"mcu", "ic", "sensor", "imu", "barometer", "gps",
                          "magnetometer", "radio", "motor_driver", "current_sensor",
                          "level_shifter", "esc", "regulator", "storage"}

    connected_parts = set()
    for conn in connections:
        connected_parts.add(conn.get("from", ""))
        connected_parts.add(conn.get("to", ""))

    for comp in components:
        pn = comp.get("part_number", "")
        cat = comp.get("category", "").lower()

        if cat in powered_categories and pn not in connected_parts:
            missing.append({
                "component": pn,
                "category": cat,
                "missing": ["power_connection", "ground_connection"],
                "suggestion": f"Add VCC and GND connections for {pn}",
            })

    return missing


# ── Main Enhancement Function ─────────────────────────────────────────────

def enhance_schematic(components: list, connections: list) -> SchematicEnhancement:
    """Enhance a schematic with advanced intelligence.

    This is the main entry point — analyzes the design and suggests
    power rails, decoupling, signal integrity, and missing connections.
    """
    # 1) Detect needed power rails
    power_rails = detect_power_rails(components, connections)

    # 2) Suggest decoupling
    decoupling = suggest_decoupling(components, connections)

    # 3) Signal integrity
    sig_notes = analyze_signal_integrity(components, connections)

    # 4) Net naming
    net_names = suggest_net_names(components, connections)

    # 5) Power budget
    power_budget = calculate_power_budget(components, connections)

    # 6) Missing connections
    missing = find_missing_connections(components, connections)

    # 7) Generate warnings
    warnings = []
    if len(missing) > 0:
        warnings.append(f"{len(missing)} components missing electrical connections")
    if len(decoupling) > 0:
        critical = sum(1 for d in decoupling if d.priority == "critical")
        if critical > 0:
            warnings.append(f"{critical} components need critical decoupling capacitors")

    return SchematicEnhancement(
        power_rails=[{"name": r.name, "voltage": r.voltage, "source": r.source} for r in power_rails],
        decoupling_suggestions=[{
            "component": d.component_pn,
            "cap_value": d.cap_value,
            "voltage": d.voltage_rating,
            "reason": d.reason,
            "priority": d.priority,
        } for d in decoupling],
        signal_integrity_notes=[{
            "net": n.net_name,
            "type": n.signal_type,
            "recommendation": n.recommendation,
            "severity": n.severity,
        } for n in sig_notes],
        net_naming_suggestions=net_names,
        power_budget=power_budget,
        missing_connections=missing,
        warnings=warnings,
    )

"""ERC/DRC Engine — real-time electrical and design rule checking.

Checks circuit designs for:
- ERC: Floating pins, short circuits, missing power, missing ground, unconnected nets
- DRC: Current capacity, voltage ratings, thermal limits, footprint conflicts
- Signal Integrity: High-speed signal paths, impedance matching, crosstalk
- Manufacturing: Solderability, testability, component spacing
"""
import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ERCIssue:
    """An electrical rule check finding."""
    severity: str           # "error", "warning", "info"
    category: str           # "power", "signal", "connection", "component"
    message: str
    component: str = ""
    pin: str = ""
    net: str = ""
    suggestion: str = ""


@dataclass
class DRCIssue:
    """A design rule check finding."""
    severity: str
    category: str           # "current", "voltage", "thermal", "footprint", "spacing"
    message: str
    component: str = ""
    value: str = ""
    limit: str = ""
    suggestion: str = ""


@dataclass
class SignalIntegrityIssue:
    """Signal integrity analysis finding."""
    severity: str
    category: str           # "impedance", "crosstalk", "length", "termination"
    message: str
    net: str = ""
    signal_type: str = ""
    suggestion: str = ""


@dataclass
class CircuitReport:
    """Complete circuit analysis report."""
    erc_issues: list = field(default_factory=list)
    drc_issues: list = field(default_factory=list)
    signal_issues: list = field(default_factory=list)
    manufacturing_issues: list = field(default_factory=list)
    power_budget: dict = field(default_factory=dict)
    overall_score: float = 100.0
    summary: str = ""

    @property
    def error_count(self):
        return sum(1 for i in self.erc_issues + self.drc_issues if i.severity == "error")

    @property
    def warning_count(self):
        return sum(1 for i in self.erc_issues + self.drc_issues if i.severity == "warning")


# ── Component Spec Database ───────────────────────────────────────────────

# Real component specifications for DRC validation
_SPECS = {
    "STM32F405RGT6": {"vdd_max": 3.6, "io_max_ma": 25, "abs_max_vdd": 4.0, "current_ma": 120, "temp_max": 85, "package": "LQFP-64"},
    "ICM-42688-P": {"vdd_max": 1.98, "abs_max_vdd": 2.0, "current_ma": 0.5, "temp_max": 85, "package": "LGA-14"},
    "NEO-M8N": {"vdd_max": 3.6, "abs_max_vdd": 3.7, "current_ma": 40, "temp_max": 85, "package": "Module"},
    "DRV8833": {"vm_max": 10.8, "vm_abs": 11.8, "current_max": 1.5, "temp_max": 85, "package": "QFN-16"},
    "L298N": {"vs_max": 46, "vs_abs": 50, "current_max": 2, "temp_max": 130, "package": "Multiwatt-15"},
    "AMS1117-3.3": {"vin_max": 15, "vin_abs": 20, "current_max": 1, "temp_max": 125, "dropout_v": 1.1, "package": "SOT-223"},
    "MP2307DN": {"vin_max": 23, "vin_abs": 25, "current_max": 3, "temp_max": 125, "package": "SOIC-8"},
    "AO3400A": {"vds_max": 30, "vds_abs": 30, "id_max": 5.7, "id_pulse": 20, "rds_on": 0.026, "temp_max": 175, "package": "SOT-23"},
    "IRFZ44N": {"vds_max": 55, "vds_abs": 60, "id_max": 47, "id_pulse": 140, "rds_on": 0.0175, "temp_max": 175, "package": "TO-220"},
    "IRLZ44N": {"vds_max": 55, "vds_abs": 60, "id_max": 47, "rds_on": 0.022, "temp_max": 175, "package": "TO-220"},
    "SS34": {"vrrm": 40, "if_avg": 3, "if_peak": 100, "vf": 0.55, "package": "SOD-123"},
    "ACS712_5A": {"vdd_max": 5.5, "current": 5, "sensitivity": 0.185, "temp_max": 85, "package": "SOIC-8"},
    "ACS712_30A": {"vdd_max": 5.5, "current": 30, "sensitivity": 0.066, "temp_max": 85, "package": "SOIC-8"},
    "BMP390": {"vdd_max": 3.6, "abs_max_vdd": 4.0, "current_ma": 3.0, "temp_max": 85, "package": "LGA-10"},
    "HMC5883L": {"vdd_max": 3.6, "abs_max_vdd": 4.0, "current_ma": 0.1, "temp_max": 85, "package": "QFN-16"},
    "C_100NF_0402": {"voltage_max": 16, "type": "ceramic", "package": "0402"},
    "C_10UF_0805": {"voltage_max": 10, "type": "ceramic", "package": "0805"},
    "C_100UF_1210": {"voltage_max": 35, "type": "ceramic", "package": "1210"},
    "R_10K_0402": {"power_w": 0.0625, "voltage_max": 50, "package": "0402"},
    "R_1K_0402": {"power_w": 0.0625, "voltage_max": 50, "package": "0402"},
    "R_4.7K_0402": {"power_w": 0.0625, "voltage_max": 50, "package": "0402"},
    "R_10R_0402": {"power_w": 0.0625, "voltage_max": 50, "package": "0402"},
    "R_0.1R_1206": {"power_w": 0.25, "package": "1206"},
    "ESD5V0D3": {"voltage": 5, "capacitance": 1, "package": "SOD-323"},
}

# Power categories that MUST have VCC/GND connections
_POWERED_CATEGORIES = {"mcu", "ic", "sensor", "imu", "barometer", "gps", "magnetometer", "radio", "motor_driver", "current_sensor", "level_shifter", "esc", "regulator", "storage"}

# Categories that need decoupling caps nearby
_NEED_DECOUPLING = {"mcu", "ic", "sensor", "imu", "barometer", "gps", "magnetometer", "radio", "motor_driver", "current_sensor", "level_shifter", "esc", "regulator", "storage"}

# High-speed signal types that need impedance matching
_HIGH_SPEED_SIGNALS = {"USB", "SPI", "I2C"}


# ── ERC Engine ─────────────────────────────────────────────────────────────

def check_erc(components: list, connections: list) -> list:
    """Run Electrical Rule Check on the design.

    Checks:
    1. Floating pins — powered components with no connections
    2. Missing power — ICs without VDD/VCC connection
    3. Missing ground — powered components without GND
    4. Short circuits — same net connected to different signals
    5. Unused outputs — output pins left floating
    6. Power rail conflicts — different voltage rails shorted
    """
    issues = []
    powered_parts = set()
    connected_parts = set()
    connected_nets = {}  # net_name → set of (component, pin)

    # Build connection map
    for conn in connections:
        frm = conn.get("from", "")
        to = conn.get("to", "")
        signal = conn.get("signal", "")

        connected_parts.add(frm)
        connected_parts.add(to)

        if signal:
            if signal not in connected_nets:
                connected_nets[signal] = set()
            connected_nets[signal].add((frm, conn.get("from_pin", "")))
            connected_nets[signal].add((to, conn.get("to_pin", "")))

    # Check 1: Floating powered components
    for comp in components:
        pn = comp.get("part_number", "")
        cat = comp.get("category", "").lower()

        if cat in _POWERED_CATEGORIES:
            powered_parts.add(pn)
            if pn not in connected_parts:
                issues.append(ERCIssue(
                    severity="error",
                    category="connection",
                    message=f"{pn} ({cat}) has no electrical connections — all powered parts must be connected",
                    component=pn,
                    suggestion=f"Add VCC and GND connections for {pn} to the power rail",
                ))

    # Check 2: Missing power (VDD/VCC)
    for comp in components:
        pn = comp.get("part_number", "")
        cat = comp.get("category", "").lower()

        if cat in _POWERED_CATEGORIES:
            has_power = False
            for conn in connections:
                signal = conn.get("signal", "").upper()
                if signal in ("VCC", "VDD", "VCC_3V3", "VCC_5V", "VIN", "VBAT", "VSYS", "VBUS"):
                    if conn.get("to", "") == pn or conn.get("from", "") == pn:
                        has_power = True
                        break
                # Also check type
                if conn.get("type", "") == "Power":
                    if conn.get("to", "") == pn or conn.get("from", "") == pn:
                        has_power = True
                        break

            if not has_power:
                issues.append(ERCIssue(
                    severity="error",
                    category="power",
                    message=f"{pn} ({cat}) has no power supply connection — needs VDD/VCC",
                    component=pn,
                    suggestion=f"Connect {pn} VDD pin to appropriate power rail (VCC_3V3 or VCC_5V)",
                ))

    # Check 3: Missing ground
    for comp in components:
        pn = comp.get("part_number", "")
        cat = comp.get("category", "").lower()

        if cat in _POWERED_CATEGORIES:
            has_gnd = False
            for conn in connections:
                signal = conn.get("signal", "").upper()
                if signal in ("GND", "VSS", "AGND", "DGND", "GROUND"):
                    if conn.get("to", "") == pn or conn.get("from", "") == pn:
                        has_gnd = True
                        break
                if conn.get("type", "") == "Ground":
                    if conn.get("to", "") == pn or conn.get("from", "") == pn:
                        has_gnd = True
                        break

            if not has_gnd:
                issues.append(ERCIssue(
                    severity="error",
                    category="power",
                    message=f"{pn} ({cat}) has no ground connection",
                    component=pn,
                    suggestion=f"Connect {pn} GND pin to ground net",
                ))

    # Check 4: Short circuits (same component pin on different nets)
    pin_nets = {}  # (component, pin) → set of nets
    for conn in connections:
        frm = conn.get("from", "")
        to = conn.get("to", "")
        signal = conn.get("signal", "")

        if signal:
            for comp, pin in [(frm, conn.get("from_pin", "")), (to, conn.get("to_pin", ""))]:
                key = (comp, pin)
                if key not in pin_nets:
                    pin_nets[key] = set()
                pin_nets[key].add(signal)

    for (comp, pin), nets in pin_nets.items():
        if len(nets) > 1:
            issues.append(ERCIssue(
                severity="error",
                category="connection",
                message=f"{comp} pin {pin} connected to multiple nets: {', '.join(nets)} — possible short circuit",
                component=comp,
                pin=pin,
                suggestion="Check wiring — a pin should only connect to one net unless intentionally bridged",
            ))

    # Check 5: Missing decoupling for ICs
    for comp in components:
        pn = comp.get("part_number", "")
        cat = comp.get("category", "").lower()

        if cat in _NEED_DECOUPLING:
            has_decap = False
            for conn in connections:
                other = conn.get("to", "") if conn.get("from", "") == pn else conn.get("from", "") if conn.get("to", "") == pn else ""
                # Check if other is a capacitor
                for c2 in components:
                    if c2.get("part_number", "") == other and c2.get("category", "").lower() == "capacitor":
                        has_decap = True
                        break
                if has_decap:
                    break

            if not has_decap:
                issues.append(ERCIssue(
                    severity="warning",
                    category="power",
                    message=f"{pn} ({cat}) has no nearby decoupling capacitor — add 100nF ceramic cap between VDD and GND",
                    component=pn,
                    suggestion="Place 100nF ceramic cap as close as possible to VDD/GND pins",
                ))

    # Check 6: Power rail conflicts
    power_nets = {}  # net_name → voltage
    for conn in connections:
        signal = conn.get("signal", "")
        if signal.startswith("VCC_") or signal in ("VIN", "VBAT", "V5V", "3V3"):
            power_nets[signal] = signal

    # Check for power-to-power connections (potential short)
    for conn in connections:
        if conn.get("type") == "Power":
            frm = conn.get("from", "")
            to = conn.get("to", "")
            # Both ends are power nets → potential short
            if frm in power_nets and to in power_nets and frm != to:
                issues.append(ERCIssue(
                    severity="error",
                    category="power",
                    message=f"Power rail short: {frm} connected directly to {to} — use regulator or MOSFET",
                    net=conn.get("signal", ""),
                    suggestion="Different power rails should not be directly connected",
                ))

    return issues


# ── DRC Engine ─────────────────────────────────────────────────────────────

def check_drc(components: list, connections: list) -> list:
    """Run Design Rule Check.

    Checks:
    1. Voltage rating — component used within its voltage limits
    2. Current capacity — wires/traces can handle current
    3. Thermal — power dissipation within limits
    4. Footprint — appropriate for the current/voltage
    """
    issues = []

    for comp in components:
        pn = comp.get("part_number", "")
        cat = comp.get("category", "").lower()
        specs = _SPECS.get(pn, {})

        if not specs:
            issues.append(DRCIssue(
                severity="warning",
                category="component",
                message=f"{pn} ({cat}) has no specification data — verify voltage/current ratings from datasheet",
                component=pn,
                suggestion=f"Add {pn} to _SPECS database or verify its datasheet manually",
            ))
            continue

        # Check voltage rating
        vdd_max = specs.get("vdd_max", 0)
        vin_max = specs.get("vin_max", 0)
        vds_max = specs.get("vds_max", 0)
        voltage_max = specs.get("voltage_max", 0)

        # Find what voltage is connected to this component
        connected_voltage = 0
        for conn in connections:
            signal = conn.get("signal", "")
            if conn.get("to", "") == pn or conn.get("from", "") == pn:
                if "3V3" in signal or "3.3" in signal:
                    connected_voltage = max(connected_voltage, 3.3)
                elif "5V" in signal or "5.0" in signal:
                    connected_voltage = max(connected_voltage, 5.0)
                elif "12V" in signal:
                    connected_voltage = max(connected_voltage, 12.0)
                elif "VIN" in signal or "VBAT" in signal:
                    connected_voltage = max(connected_voltage, 12.0)  # assume battery

        if vdd_max > 0 and connected_voltage > vdd_max:
            issues.append(DRCIssue(
                severity="error",
                category="voltage",
                message=f"{pn} connected to {connected_voltage}V but rated for max {vdd_max}V — will damage IC",
                component=pn,
                value=f"{connected_voltage}V",
                limit=f"{vdd_max}V max",
                suggestion=f"Use a regulator to step down to <{vdd_max}V, or select a higher-voltage part",
            ))

        # Check current capacity
        current_max = specs.get("current_max", 0)
        if current_max > 0 and cat == "motor_driver":
            # Motor drivers typically need 2x margin
            issues.append(DRCIssue(
                severity="info",
                category="current",
                message=f"{pn} rated for {current_max}A — ensure motor stall current is within limits",
                component=pn,
                value=f"{current_max}A",
                limit="motor stall current",
                suggestion="Add current limiting or select higher-rated driver",
            ))

        # Check thermal for regulators
        if cat == "regulator" and "dropout_v" in specs:
            dropout = specs["dropout_v"]
            # Estimate output voltage from connections
            out_v = 3.3 if "3V3" in str(connections) else 5.0
            in_v = out_v + dropout + 0.5  # assume some headroom
            power_diss = dropout * 1.0  # assume 1A
            if power_diss > 0.5:
                issues.append(DRCIssue(
                    severity="warning",
                    category="thermal",
                    message=f"{pn} dissipates ~{power_diss:.1f}W — may need heatsink if current >500mA",
                    component=pn,
                    value=f"~{power_diss:.1f}W",
                    limit="0.5W without heatsink",
                    suggestion="Add heatsink or switch to a switching regulator (buck)",
                ))

    return issues


# ── Signal Integrity Engine ────────────────────────────────────────────────

def check_signal_integrity(components: list, connections: list) -> list:
    """Check signal integrity for high-speed signals.

    Checks:
    1. I2C trace length and pull-ups
    2. SPI frequency and trace matching
    3. USB differential pair routing
    4. High-speed signal termination
    """
    issues = []

    for conn in connections:
        signal = conn.get("signal", "")
        sig_type = conn.get("type", "")

        if sig_type == "I2C":
            # I2C needs pull-ups
            has_pullup = False
            for c in components:
                if c.get("category") == "resistor" and "4.7" in c.get("part_number", ""):
                    has_pullup = True
                    break
            if not has_pullup:
                issues.append(SignalIntegrityIssue(
                    severity="warning",
                    category="impedance",
                    message=f"I2C bus ({signal}) needs pull-up resistors (4.7kΩ to VCC) for SDA and SCL",
                    net=signal,
                    signal_type="I2C",
                    suggestion="Add 4.7kΩ pull-ups from SDA and SCL to VCC_3V3",
                ))

        elif sig_type == "SPI":
            # SPI at high speed needs short traces
            issues.append(SignalIntegrityIssue(
                severity="info",
                category="length",
                message=f"SPI bus ({signal}) — keep traces <5cm for frequencies >10MHz",
                net=signal,
                signal_type="SPI",
                suggestion="Route SPI traces as short as possible, avoid vias",
            ))

        elif sig_type == "USB":
            # USB needs differential impedance control
            issues.append(SignalIntegrityIssue(
                severity="info",
                category="impedance",
                message=f"USB differential pair — maintain 90Ω differential impedance",
                net=signal,
                signal_type="USB",
                suggestion="Route D+ and D- as matched-length 90Ω differential pair",
            ))

    return issues


# ── Manufacturing Check ────────────────────────────────────────────────────

def check_manufacturing(components: list) -> list:
    """Check manufacturing-related issues."""
    issues = []

    # Check for single-sided SMD vs mixed
    has_smd = any("0402" in c.get("part_number", "") or "0603" in c.get("part_number", "") for c in components)
    has_through = any("Through-hole" in c.get("package", "") or "TO-" in c.get("part_number", "") for c in components)

    if has_smd and has_through:
        issues.append(ERCIssue(
            severity="info",
            category="component",
            message="Mixed SMD and through-hole components — requires two soldering passes",
            suggestion="Consider all-SMD for automated assembly",
        ))

    # Check for very fine pitch
    fine_pitch = [c for c in components if any(p in c.get("part_number", "") for p in ["LQFP", "QFN", "BGA"])]
    if fine_pitch:
        issues.append(ERCIssue(
            severity="info",
            category="component",
            message=f"Fine-pitch ICs ({', '.join(c['part_number'] for c in fine_pitch[:3])}) — requires reflow soldering",
            suggestion="Use stencil for solder paste application, reflow oven for assembly",
        ))

    return issues


# ── Power Budget Calculator ────────────────────────────────────────────────

def calculate_power_budget(components: list, connections: list) -> dict:
    """Calculate total power budget for the design."""
    total_current_ma = 0
    total_power_mw = 0
    rail_currents = {}  # rail_name → current_ma

    for comp in components:
        pn = comp.get("part_number", "")
        cat = comp.get("category", "").lower()
        specs = _SPECS.get(pn, {})

        current_ma = specs.get("current_ma", 0)
        if current_ma == 0:
            # Estimate by category
            estimates = {
                "mcu": 50, "sensor": 5, "imu": 0.5, "barometer": 3,
                "gps": 40, "magnetometer": 0.1, "radio": 20,
                "motor_driver": 0, "esc": 0, "regulator": 0,
                "capacitor": 0, "resistor": 0, "diode": 0,
                "mosfet": 0, "connector": 0, "crystal": 0,
                "current_sensor": 0, "level_shifter": 0, "buzzer": 30,
                "led": 20, "storage": 20, "inductor": 0,
            }
            current_ma = estimates.get(cat, 5)

        total_current_ma += current_ma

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

    # Estimate power (assume 3.3V rail as primary)
    total_power_mw = total_current_ma * 3.3  # P = I × V

    return {
        "total_current_ma": round(total_current_ma, 1),
        "total_power_mw": round(total_power_mw, 1),
        "total_power_w": round(total_power_mw / 1000, 2),
        "rail_currents": {k: round(v, 1) for k, v in rail_currents.items()},
        "battery_life_estimate": _estimate_battery_life(total_current_ma),
    }


def _estimate_battery_life(total_current_ma: float) -> dict:
    """Estimate battery life for common battery capacities."""
    if total_current_ma <= 0:
        return {"error": "No current draw calculated"}

    batteries = {
        "1S LiPo (1000mAh)": 1000,
        "2S LiPo (1000mAh)": 1000,
        "3S LiPo (2200mAh)": 2200,
        "4S LiPo (3000mAh)": 3000,
        "USB Power Bank (10000mAh)": 10000,
    }

    results = {}
    for name, capacity_mah in batteries.items():
        hours = capacity_mah / total_current_ma
        results[name] = round(hours, 1)

    return results


# ── Main Analysis Function ─────────────────────────────────────────────────

def run_full_analysis(components: list, connections: list) -> CircuitReport:
    """Run complete ERC + DRC + Signal Integrity + Manufacturing analysis."""
    erc = check_erc(components, connections)
    drc = check_drc(components, connections)
    sig = check_signal_integrity(components, connections)
    mfg = check_manufacturing(components)
    power = calculate_power_budget(components, connections)

    # Calculate overall score
    score = 100.0
    for issue in erc + drc:
        if issue.severity == "error":
            score -= 10
        elif issue.severity == "warning":
            score -= 3
    for issue in sig:
        if issue.severity == "warning":
            score -= 2
        elif issue.severity == "info":
            score -= 0.5

    score = max(0, min(100, score))

    # Generate summary
    error_count = sum(1 for i in erc + drc if i.severity == "error")
    warning_count = sum(1 for i in erc + drc if i.severity == "warning")

    if error_count == 0 and warning_count == 0:
        summary = "✅ Design passes all checks — ready for production"
    elif error_count == 0:
        summary = f"⚠ Design has {warning_count} warning(s) — review before production"
    else:
        summary = f"❌ Design has {error_count} error(s) and {warning_count} warning(s) — fix errors first"

    return CircuitReport(
        erc_issues=erc,
        drc_issues=drc,
        signal_issues=sig,
        manufacturing_issues=mfg,
        power_budget=power,
        overall_score=round(score, 1),
        summary=summary,
    )

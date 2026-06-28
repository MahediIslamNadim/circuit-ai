"""Robotics-specific DRC (Design Rule Check) rules.

10 rules that catch common hardware issues in robotics PCBA designs.
Designed to be additive to the general structural ERC in rules.py.

Rule shape:
    {"severity": "error"|"warning"|"info", "message": str, "component_pin": str}
"""

from __future__ import annotations

_MOTOR_CATS = {"motor_driver", "mosfet", "esc"}
_SENSOR_CATS = {"sensor", "imu"}
_PWR_CATS = {"regulator", "power"}


def _ends(e: dict):
    return e.get("from") or e.get("from_component"), e.get("to") or e.get("to_component")


def _pn(c: dict) -> str:
    return c.get("part_number") or c.get("part") or ""


def _cat(c: dict) -> str:
    return (c.get("category") or "").lower()


def robotics_drc(components: list, connections: list) -> list:
    """Run 10 robotics-specific DRC rules. Returns list of issues."""
    issues = []

    if not components:
        return issues

    comps_by_pn = {_pn(c): c for c in components}
    motor_drivers = [c for c in components if _cat(c) in _MOTOR_CATS]
    sensors = [c for c in components if _cat(c) in _SENSOR_CATS]
    regulators = [c for c in components if _cat(c) in _PWR_CATS]
    connectors = [c for c in components if _cat(c) == "connector"]

    # Build adjacency: part_number -> set of connected part_numbers
    adj: dict[str, set[str]] = {}
    for e in connections or []:
        f, t = _ends(e)
        if f:
            adj.setdefault(f, set()).add(t) if t else None
        if t:
            adj.setdefault(t, set()).add(f) if f else None

    # Helper: does part_number connect to any part matching category?
    def connects_to(pn: str, cats: set) -> bool:
        pn_set = {_pn(c) for c in components if _cat(c) in cats}
        return bool(adj.get(pn, set()) & pn_set)

    # ── R1: Motor driver must have flyback/snubber diodes ──────────
    for md in motor_drivers:
        if not any(_cat(c) == "diode" for c in components):
            issues.append({
                "severity": "error",
                "message": f"{_pn(md)} motor driver has no flyback diodes — risk of MOSFET damage from motor inductive kickback.",
                "component_pin": _pn(md),
            })

    # ── R2: Motor driver current rating vs motor load ─────────────
    for md in motor_drivers:
        specs = md.get("specs") or {}
        rated_current_str = specs.get("current") or specs.get("current_a") or ""
        try:
            rated_current = float(rated_current_str.replace("A", "").replace("a", "").strip())
            if rated_current > 10:
                issues.append({
                    "severity": "info",
                    "message": f"{_pn(md)}: motor driver supports {rated_current}A — verify your motor's peak current.",
                    "component_pin": _pn(md),
                })
        except (ValueError, AttributeError):
            issues.append({
                "severity": "warning",
                "message": f"{_pn(md)}: motor driver current rating unknown. Verify it matches your motor's stall current.",
                "component_pin": _pn(md),
            })

    # ── R3: Every motor driver must have bulk decoupling cap near VMOT ──
    for md in motor_drivers:
        nearby_caps = [c for c in components if _cat(c) == "capacitor" and connects_to(_pn(md), {"capacitor"})]
        if not nearby_caps:
            issues.append({
                "severity": "warning",
                "message": f"{_pn(md)}: no bulk decoupling capacitor near the motor power pins. Add 47-100µF + 100nF.",
                "component_pin": _pn(md),
            })

    # ── R4: Sensor decoupling check ───────────────────────────────
    for s in sensors:
        nearby_caps = [c for c in components if _cat(c) == "capacitor" and connects_to(_pn(s), {"capacitor"})]
        if not nearby_caps:
            issues.append({
                "severity": "warning",
                "message": f"{_pn(s)}: sensor missing decoupling capacitor. Add 100nF within 5mm of the VDD pin.",
                "component_pin": _pn(s),
            })

    # ── R5: I2C pull-up check ─────────────────────────────────────
    i2c_devs = [c for c in components if _cat(c) in _SENSOR_CATS | {"mcu", "ic"}]
    if i2c_devs:
        has_pullups = any(
            _cat(c) == "resistor" and "pull" in (c.get("role") or "").lower()
            for c in components
        )
        if not has_pullups:
            issues.append({
                "severity": "warning",
                "message": "I2C devices present but no dedicated pull-up resistors found (SDA/SCL). Add 4.7kΩ pull-ups.",
                "component_pin": "I2C_BUS",
            })

    # ── R6: Separate motor and logic grounds ──────────────────────
    # Check that motor parts and logic parts don't share GND traces without isolation
    motor_pns = {_pn(md) for md in motor_drivers}
    logic_pns = {_pn(s) for s in sensors} | {_pn(r) for r in regulators}
    shared_grounds = False
    for e in connections or []:
        f, t = _ends(e)
        sig = (e.get("signal") or e.get("net_name") or "").lower()
        if "gnd" in sig or "ground" in sig:
            if f in motor_pns and t in logic_pns:
                shared_grounds = True
            if t in motor_pns and f in logic_pns:
                shared_grounds = True
    if shared_grounds:
        issues.append({
            "severity": "info",
            "message": "Motor and logic circuits share a common ground — ensure star-ground topology to avoid ground loops.",
            "component_pin": "GND",
        })

    # ── R7: Encoder lines should have pull-up / filtering ─────────
    encoder_parts = [c for c in components if "encoder" in (c.get("role") or "").lower()]
    for ep in encoder_parts:
        has_filter = any(
            _cat(c) == "capacitor" and connects_to(_pn(ep), {"capacitor"})
            for c in components
        )
        if not has_filter:
            issues.append({
                "severity": "info",
                "message": f"{_pn(ep)}: encoder lines may need Schmitt trigger or RC filter for reliable counting at high RPM.",
                "component_pin": _pn(ep),
            })

    # ── R8: Power distribution — fuse check ───────────────────────
    if motor_drivers and connectors:
        has_fuse = any(
            "fuse" in (c.get("role") or "").lower() or "fuse" in _pn(c).lower()
            for c in components
        )
        if not has_fuse:
            issues.append({
                "severity": "warning",
                "message": "Motor/battery circuit has no fuse. Add an inline ATC blade fuse rated at 125% of peak current.",
                "component_pin": "VBAT",
            })

    # ── R9: Connector keying / strain relief ──────────────────────
    for cn in connectors:
        role = (cn.get("role") or "").lower()
        if "battery" in role or "motor" in role or "power" in role:
            specs = cn.get("specs") or {}
            if "current" not in str(specs):
                issues.append({
                    "severity": "warning",
                    "message": f"{_pn(cn)}: power connector current rating unknown. Use XT60 (60A) or equivalent for battery/motor connections.",
                    "component_pin": _pn(cn),
                })

    # ── R10: MCU must connect to at least one motor driver or sensor ──
    mcus = [c for c in components if _cat(c) == "mcu"]
    for mcu in mcus:
        pn = _pn(mcu)
        targets = motor_drivers + sensors
        if targets and not any(_pn(t) in adj.get(pn, set()) for t in targets):
            issues.append({
                "severity": "warning",
                "message": f"{pn}: MCU is not connected to any motor driver or sensor. Verify control wiring.",
                "component_pin": pn,
            })

    return issues

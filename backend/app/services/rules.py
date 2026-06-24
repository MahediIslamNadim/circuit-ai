"""Structural electrical-rule checks.

The legacy ERC in pipeline.py is heuristic text-matching on component categories
(missing decoupling cap, no crystal, etc.). These checks are *structural*: they look
at the actual connection graph — which now reflects manual edits the user made on the
canvas (wires added/removed, parts deleted) because the frontend folds the editable
document back into `components` + `connection_graph` before saving/regenerating.

Additive and side-effect free. Returns the same issue shape the frontend renders:
    {"severity": "error"|"warning"|"info", "message": str, "component_pin": str}
"""

from __future__ import annotations

_PWR_KEYS = ("vcc", "vdd", "vdda", "3v3", "5v", "1v8", "12v", "vin", "vbat")
# Parts that legitimately sit on a single net or are added late; don't flag as floating.
_FLOAT_EXEMPT = {"capacitor", "resistor", "test_point", "mounting_hole"}


def _ends(edge: dict):
    return edge.get("from") or edge.get("from_component"), edge.get("to") or edge.get("to_component")


def structural_erc(components: list, connections: list) -> list:
    """Run structural checks over the (possibly hand-edited) netlist."""
    issues: list = []
    if not components:
        return issues

    referenced: set = set()
    has_ground = False
    has_power = False
    for e in connections or []:
        f, t = _ends(e)
        if f:
            referenced.add(f)
        if t:
            referenced.add(t)
        typ = (e.get("type") or e.get("net_type") or "").lower()
        sig = (e.get("signal") or e.get("net_name") or "").lower()
        if typ == "ground" or "gnd" in sig or "vss" in sig:
            has_ground = True
        if typ == "power" or any(k in sig for k in _PWR_KEYS):
            has_power = True

    # Floating parts: present in the BOM but on no net.
    for c in components:
        pn = c.get("part_number") or c.get("part")
        cat = (c.get("category") or "").lower()
        if pn and pn not in referenced and cat not in _FLOAT_EXEMPT:
            issues.append({
                "severity": "warning",
                "message": f"{pn} is not connected to any net (floating). Wire it or remove it.",
                "component_pin": pn,
            })

    # Every design needs a common ground.
    if not has_ground:
        issues.append({
            "severity": "error",
            "message": "No GND net found — every circuit needs a common ground reference.",
            "component_pin": "GND",
        })

    # Active parts need a supply rail.
    needs_power = any((c.get("category") or "").lower() in ("mcu", "ic", "sensor", "imu", "radio") for c in components)
    if needs_power and not has_power:
        issues.append({
            "severity": "error",
            "message": "No power rail (VCC/VDD/3V3) net found, but active parts are present.",
            "component_pin": "VCC",
        })

    return issues

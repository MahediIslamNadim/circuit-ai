"""Power rail budget, IPC-2221 PCB trace width, thermal margin, and decoupling auditor.

Zero external dependencies — safe for both FastAPI endpoints and offline CLI/CI checks.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Sequence

# IPC-2221 constants: I = k * (dT ** 0.44) * (A ** 0.725), where A is in mils^2
_IPC_K_EXTERNAL = 0.048
_IPC_K_INTERNAL = 0.024
_IPC_B = 0.44
_IPC_C = 0.725
_MIL_TO_MM = 0.0254
_COPPER_OZ_TO_MIL = 1.378
_COPPER_RESISTIVITY_OHM_MM = 1.72e-5  # Ohm * mm at ~25 C

_CAP_VALUE_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([pnuµm]?)\s*f?\s*$", re.IGNORECASE)
_CAP_MULTIPLIERS = {
    "p": 1e-12,
    "n": 1e-9,
    "u": 1e-6,
    "µ": 1e-6,
    "m": 1e-3,
    "": 1.0,
}
_POWER_NET_HINTS = ("vcc", "vdd", "3v3", "3.3v", "5v", "12v", "vbat", "vin", "vbus")


def parse_capacitance_farads(raw_value: Any) -> float | None:
    """Parse common schematic capacitor values (e.g., '100nF', '0.1uF', '10u') into Farads."""
    if raw_value is None:
        return None
    text = str(raw_value).strip()
    if not text:
        return None
    match = _CAP_VALUE_RE.match(text)
    if not match:
        return None
    magnitude = float(match.group(1))
    prefix = match.group(2).lower()
    if prefix == "µ":
        prefix = "µ"
    return magnitude * _CAP_MULTIPLIERS[prefix]


def ipc2221_trace_width_mm(
    current_amps: float,
    temp_rise_c: float = 10.0,
    copper_oz: float = 1.0,
    external_layer: bool = True,
) -> Dict[str, float]:
    """Calculate minimum IPC-2221 PCB trace width and 100mm trace voltage drop."""
    if current_amps <= 0:
        raise ValueError("current_amps must be positive")
    if temp_rise_c <= 0:
        raise ValueError("temp_rise_c must be positive")
    if copper_oz <= 0:
        raise ValueError("copper_oz must be positive")

    k = _IPC_K_EXTERNAL if external_layer else _IPC_K_INTERNAL
    area_mils2 = (current_amps / (k * (temp_rise_c ** _IPC_B))) ** (1.0 / _IPC_C)
    thickness_mils = copper_oz * _COPPER_OZ_TO_MIL
    width_mils = area_mils2 / thickness_mils
    width_mm = width_mils * _MIL_TO_MM

    # Resistance & voltage drop over a 100 mm trace at 25 C
    area_mm2 = width_mm * (thickness_mils * _MIL_TO_MM)
    resistance_100mm_ohm = (_COPPER_RESISTIVITY_OHM_MM * 100.0) / area_mm2
    voltage_drop_100mm_v = current_amps * resistance_100mm_ohm

    return {
        "width_mm": round(width_mm, 4),
        "width_mils": round(width_mils, 2),
        "area_mils2": round(area_mils2, 2),
        "resistance_100mm_ohm": round(resistance_100mm_ohm, 4),
        "voltage_drop_100mm_v": round(voltage_drop_100mm_v, 4),
    }


def estimate_thermal_margin(
    power_watts: float,
    r_theta_ja_c_per_w: float,
    ambient_c: float = 25.0,
    max_junction_c: float = 125.0,
) -> Dict[str, Any]:
    """Estimate steady-state junction temperature and thermal safety margin."""
    if power_watts < 0:
        raise ValueError("power_watts must be non-negative")
    if r_theta_ja_c_per_w <= 0:
        raise ValueError("r_theta_ja_c_per_w must be positive")

    junction_c = ambient_c + (power_watts * r_theta_ja_c_per_w)
    margin_c = max_junction_c - junction_c
    if junction_c >= max_junction_c:
        status = "critical"
    elif margin_c < 15.0:
        status = "warning"
    else:
        status = "safe"

    return {
        "junction_temp_c": round(junction_c, 2),
        "thermal_margin_c": round(margin_c, 2),
        "status": status,
    }


def analyze_power_rails(
    rails: Sequence[Dict[str, Any]],
    loads: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute per-rail current utilization, headroom, and regulator heat dissipation."""
    rail_map: Dict[str, Dict[str, Any]] = {}
    for rail in rails:
        name = str(rail.get("name", "")).strip()
        if not name:
            continue
        voltage_v = float(rail.get("voltage_v", 0.0))
        max_current_ma = float(rail.get("max_current_ma", 0.0))
        if voltage_v <= 0 or max_current_ma <= 0:
            raise ValueError(f"Rail '{name}' must have positive voltage_v and max_current_ma")
        rail_map[name] = {
            "name": name,
            "voltage_v": voltage_v,
            "max_current_ma": max_current_ma,
            "regulator_type": str(rail.get("regulator_type", "direct")).strip().lower(),
            "input_voltage_v": float(rail.get("input_voltage_v", voltage_v)),
            "efficiency": float(rail.get("efficiency", 0.88)),
            "typical_ma": 0.0,
            "peak_ma": 0.0,
            "load_count": 0,
        }

    unknown_rail_loads: List[str] = []
    for load in loads:
        rail_name = str(load.get("rail", "")).strip()
        load_name = str(load.get("name", "unnamed")).strip()
        if rail_name not in rail_map:
            unknown_rail_loads.append(f"{load_name}->{rail_name}")
            continue
        typical_ma = max(0.0, float(load.get("typical_ma", 0.0)))
        peak_ma = max(typical_ma, float(load.get("peak_ma", typical_ma)))
        duty_cycle = min(1.0, max(0.0, float(load.get("duty_cycle", 1.0))))
        entry = rail_map[rail_name]
        entry["typical_ma"] += typical_ma * duty_cycle
        entry["peak_ma"] += peak_ma
        entry["load_count"] += 1

    results: List[Dict[str, Any]] = []
    overall_ok = len(unknown_rail_loads) == 0

    for entry in rail_map.values():
        v_out = entry["voltage_v"]
        v_in = entry["input_voltage_v"]
        max_ma = entry["max_current_ma"]
        typ_ma = entry["typical_ma"]
        peak_ma = entry["peak_ma"]
        util_pct = (peak_ma / max_ma) * 100.0
        headroom_ma = max_ma - peak_ma

        reg_type = entry["regulator_type"]
        if reg_type == "ldo":
            dissipation_w = max(0.0, (v_in - v_out)) * (peak_ma / 1000.0)
        elif reg_type == "buck":
            eff = min(0.99, max(0.1, entry["efficiency"]))
            p_out_w = v_out * (peak_ma / 1000.0)
            dissipation_w = p_out_w * ((1.0 / eff) - 1.0)
        else:
            dissipation_w = 0.0

        if peak_ma > max_ma:
            status = "overload"
            overall_ok = False
        elif util_pct >= 80.0:
            status = "warning"
        else:
            status = "ok"

        results.append(
            {
                "name": entry["name"],
                "voltage_v": v_out,
                "max_current_ma": max_ma,
                "typical_ma": round(typ_ma, 2),
                "peak_ma": round(peak_ma, 2),
                "headroom_ma": round(headroom_ma, 2),
                "utilization_pct": round(util_pct, 2),
                "regulator_dissipation_w": round(dissipation_w, 4),
                "load_count": entry["load_count"],
                "status": status,
            }
        )

    return {
        "ok": overall_ok,
        "rails": results,
        "unknown_rail_loads": unknown_rail_loads,
    }


def audit_decoupling_capacitors(
    components: Sequence[Dict[str, Any]],
    nets: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Audit active ICs (U*/IC*) to verify each power rail has bypass decoupling (~100nF)."""
    comp_by_ref: Dict[str, Dict[str, Any]] = {}
    for comp in components:
        ref = str(comp.get("ref", "")).strip()
        if ref:
            comp_by_ref[ref] = comp

    findings: List[Dict[str, str]] = []
    checked_ics = 0

    for net in nets:
        net_name = str(net.get("name", "")).strip()
        if not net_name:
            continue
        lower_net = net_name.lower()
        if not any(hint in lower_net for hint in _POWER_NET_HINTS):
            continue

        connected_refs = set()
        for pin_ref in net.get("pins", []):
            ref = str(pin_ref).split(".", 1)[0].strip()
            if ref:
                connected_refs.add(ref)

        ics_on_net = sorted(
            r for r in connected_refs if r.upper().startswith(("U", "IC"))
        )
        if not ics_on_net:
            continue

        bypass_caps = []
        for r in connected_refs:
            if not r.upper().startswith("C"):
                continue
            cap_val = parse_capacitance_farads(comp_by_ref.get(r, {}).get("value"))
            if cap_val is not None and 10e-9 <= cap_val <= 1e-6:
                bypass_caps.append(r)

        checked_ics += len(ics_on_net)
        if len(bypass_caps) < len(ics_on_net):
            findings.append(
                {
                    "severity": "warning",
                    "net": net_name,
                    "message": (
                        f"Power net '{net_name}' has {len(ics_on_net)} IC(s) "
                        f"({', '.join(ics_on_net)}) but only {len(bypass_caps)} "
                        f"bypass capacitor(s) in the 10nF-1uF range."
                    ),
                }
            )

    return {
        "ok": len(findings) == 0,
        "checked_ics": checked_ics,
        "findings": findings,
    }

"""Real-Time Analyzer — live circuit analysis dashboard.

Provides real-time analysis of:
- Power budget and rail currents
- Thermal analysis and heatsink requirements
- Battery life estimation
- Cost estimation
- Design health score
- Live recommendations

This is the "single pane of glass" for circuit health.
"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class PowerRailAnalysis:
    """Analysis of a single power rail."""
    name: str
    voltage: float
    current_ma: float
    power_w: float
    load_pct: float          # percentage of rated capacity
    headroom_ma: float        # remaining capacity
    status: str               # "ok", "warning", "critical"


@dataclass
class ThermalAnalysis:
    """Thermal analysis of the design."""
    total_power_w: float
    max_component_temp_c: float
    ambient_temp_c: float = 25.0
    needs_heatsink: bool = False
    thermal_margin_c: float = 0.0
    hotspot_components: list = field(default_factory=list)


@dataclass
class BatteryLifeEstimate:
    """Battery life estimate for a specific battery."""
    battery_name: str
    capacity_mah: float
    voltage: float
    estimated_hours: float
    estimated_days: float      # at typical 8h daily usage
    status: str                # "excellent", "good", "marginal", "poor"


@dataclass
class DesignHealthScore:
    """Overall design health score."""
    overall: float             # 0-100
    erc_score: float
    drc_score: float
    power_score: float
    thermal_score: float
    cost_score: float
    complexity_score: float
    grade: str                 # "A+", "A", "B", "C", "D", "F"


@dataclass
class RealTimeReport:
    """Complete real-time analysis report."""
    power_rails: list = field(default_factory=list)
    thermal: dict = field(default_factory=dict)
    battery_life: list = field(default_factory=dict)
    cost: dict = field(default_factory=dict)
    health_score: dict = field(default_factory=dict)
    recommendations: list = field(default_factory=list)
    summary: str = ""


# ── Power Rail Analyzer ───────────────────────────────────────────────────

def analyze_power_rails(components: list, connections: list) -> list:
    """Analyze each power rail's load and headroom."""
    rails = {}

    # Current estimates per category
    current_map = {
        "mcu": 50, "sensor": 5, "imu": 0.5, "barometer": 3,
        "gps": 40, "magnetometer": 0.1, "radio": 20,
        "motor_driver": 500, "esc": 10000, "regulator": 0,
        "capacitor": 0, "resistor": 0, "diode": 0,
        "mosfet": 0, "connector": 0, "crystal": 0,
        "current_sensor": 0, "level_shifter": 0, "buzzer": 30,
        "led": 20, "storage": 20, "inductor": 0,
    }

    # Rail capacity (typical)
    rail_capacity = {
        "VCC_3V3": 500,    # 500mA LDO
        "VCC_5V": 2000,    # 2A from USB/regulator
        "VBAT": 30000,     # 30A from battery
        "VIN": 30000,
    }

    for comp in components:
        pn = comp.get("part_number", "")
        cat = comp.get("category", "").lower()
        current_ma = current_map.get(cat, 5)

        # Determine rail
        rail = "VCC_3V3"
        for conn in connections:
            if conn.get("to", "") == pn or conn.get("from", "") == pn:
                signal = conn.get("signal", "")
                if "5V" in signal:
                    rail = "VCC_5V"
                elif "VBAT" in signal or "VIN" in signal:
                    rail = "VBAT"
                break

        if rail not in rails:
            rails[rail] = {"current": 0, "components": []}
        rails[rail]["current"] += current_ma
        rails[rail]["components"].append(pn)

    # Build analysis
    results = []
    for name, data in rails.items():
        capacity = rail_capacity.get(name, 500)
        load_pct = (data["current"] / capacity) * 100
        headroom = capacity - data["current"]

        if load_pct > 90:
            status = "critical"
        elif load_pct > 70:
            status = "warning"
        else:
            status = "ok"

        results.append({
            "name": name,
            "voltage": float(name.replace("VCC_", "").replace("V", "")) if "VCC_" in name else 12.0,
            "current_ma": round(data["current"], 1),
            "power_w": round(data["current"] * (3.3 if "3V3" in name else 5.0 if "5V" in name else 12.0) / 1000, 2),
            "capacity_ma": capacity,
            "load_pct": round(load_pct, 1),
            "headroom_ma": round(headroom, 1),
            "status": status,
            "component_count": len(data["components"]),
        })

    return results


# ── Thermal Analyzer ──────────────────────────────────────────────────────

def analyze_thermal(components: list) -> dict:
    """Analyze thermal characteristics of the design."""
    total_power = 0
    max_temp = 0
    hotspots = []

    # Power dissipation estimates per category
    power_dissipation = {
        "mcu": 0.3,           # ~300mW at full speed
        "regulator": 0.5,     # LDO dropout
        "motor_driver": 1.0,  # H-bridge losses
        "esc": 5.0,           # MOSFET switching
        "mosfet": 0.2,
        "radio": 0.3,         # TX power amp
        "led": 0.06,          # 20mA × 3V
        "sensor": 0.01,
        "gps": 0.2,
        "current_sensor": 0.1,
    }

    for comp in components:
        cat = comp.get("category", "").lower()
        power = power_dissipation.get(cat, 0.01)
        total_power += power

        # Check if this is a hotspot
        if power > 0.3:
            hotspots.append({
                "component": comp.get("part_number", ""),
                "power_w": round(power, 2),
                "type": cat,
            })

    # Thermal calculations
    ambient = 25.0
    # Rough estimate: 10°C per watt without heatsink
    temp_rise = total_power * 10
    max_temp = ambient + temp_rise
    needs_heatsink = total_power > 0.5
    thermal_margin = 85 - max_temp  # 85°C typical max for commercial

    return {
        "total_power_w": round(total_power, 2),
        "max_component_temp_c": round(max_temp, 1),
        "ambient_temp_c": ambient,
        "needs_heatsink": needs_heatsink,
        "thermal_margin_c": round(thermal_margin, 1),
        "hotspot_components": hotspots,
        "thermal_status": "ok" if thermal_margin > 20 else "warning" if thermal_margin > 0 else "critical",
    }


# ── Battery Life Estimator ────────────────────────────────────────────────

def estimate_battery_life(components: list, connections: list, battery_type: str = "auto") -> list:
    """Estimate battery life for common battery configurations."""
    # Calculate total current draw
    current_map = {
        "mcu": 50, "sensor": 5, "imu": 0.5, "barometer": 3,
        "gps": 40, "magnetometer": 0.1, "radio": 20,
        "motor_driver": 500, "esc": 10000, "led": 20,
        "buzzer": 30, "storage": 20,
    }

    total_current = sum(current_map.get(c.get("category", "").lower(), 5) for c in components)

    if total_current <= 0:
        return []

    # Common battery configurations
    batteries = [
        {"name": "1S LiPo 1000mAh", "capacity": 1000, "voltage": 3.7},
        {"name": "2S LiPo 1000mAh", "capacity": 1000, "voltage": 7.4},
        {"name": "3S LiPo 2200mAh", "capacity": 2200, "voltage": 11.1},
        {"name": "4S LiPo 3000mAh", "capacity": 3000, "voltage": 14.8},
        {"name": "USB Power Bank 10000mAh", "capacity": 10000, "voltage": 5.0},
        {"name": "2×18650 3500mAh", "capacity": 3500, "voltage": 7.4},
        {"name": "9V Alkaline", "capacity": 500, "voltage": 9.0},
    ]

    results = []
    for batt in batteries:
        hours = batt["capacity"] / total_current
        days = hours / 8  # 8h daily usage

        if hours > 48:
            status = "excellent"
        elif hours > 12:
            status = "good"
        elif hours > 4:
            status = "marginal"
        else:
            status = "poor"

        results.append({
            "battery": batt["name"],
            "capacity_mah": batt["capacity"],
            "voltage": batt["voltage"],
            "estimated_hours": round(hours, 1),
            "estimated_days": round(days, 1),
            "daily_use_hours": round(hours / max(days, 0.1), 1),
            "status": status,
        })

    # Sort by estimated hours
    results.sort(key=lambda x: x["estimated_hours"], reverse=True)
    return results


# ── Cost Estimator ────────────────────────────────────────────────────────

def estimate_cost(components: list) -> dict:
    """Estimate total BOM cost with breakdown."""
    total = 0
    by_category = {}
    most_expensive = []

    for comp in components:
        price = comp.get("price", 0) or 0
        qty = comp.get("quantity", 1)
        cat = comp.get("category", "other")
        item_total = price * qty
        total += item_total

        if cat not in by_category:
            by_category[cat] = {"count": 0, "total": 0}
        by_category[cat]["count"] += qty
        by_category[cat]["total"] += item_total

        most_expensive.append({
            "part": comp.get("part_number", ""),
            "price": price,
            "qty": qty,
            "total": item_total,
        })

    most_expensive.sort(key=lambda x: x["total"], reverse=True)

    return {
        "total_bom_cost": round(total, 2),
        "currency": "USD",
        "by_category": {k: {"count": v["count"], "total": round(v["total"], 2)} for k, v in by_category.items()},
        "top_5_expensive": most_expensive[:5],
        "estimated_production_cost": round(total * 1.3, 2),  # 30% assembly overhead
    }


# ── Health Score Calculator ───────────────────────────────────────────────

def calculate_health_score(components: list, connections: list) -> dict:
    """Calculate overall design health score (0-100)."""
    from app.services.erc_drc import check_erc, check_drc

    erc_issues = check_erc(components, connections)
    drc_issues = check_drc(components, connections)

    # ERC score
    erc_errors = sum(1 for i in erc_issues if i.severity == "error")
    erc_warns = sum(1 for i in erc_issues if i.severity == "warning")
    erc_score = max(0, 100 - erc_errors * 15 - erc_warns * 5)

    # DRC score
    drc_errors = sum(1 for i in drc_issues if i.severity == "error")
    drc_warns = sum(1 for i in drc_issues if i.severity == "warning")
    drc_score = max(0, 100 - drc_errors * 15 - drc_warns * 5)

    # Power score (check for proper power architecture)
    has_3v3 = any("3V3" in c.get("signal", "") for c in connections)
    has_gnd = any(c.get("type") == "Ground" for c in connections)
    power_score = 100
    if not has_3v3 and not has_gnd:
        power_score = 30
    elif not has_gnd:
        power_score = 60
    elif not has_3v3:
        power_score = 80

    # Thermal score
    thermal = analyze_thermal(components)
    thermal_score = 100 if thermal["thermal_margin_c"] > 20 else 70 if thermal["thermal_margin_c"] > 0 else 30

    # Cost score (lower cost = higher score)
    cost = estimate_cost(components)
    if cost["total_bom_cost"] < 10:
        cost_score = 100
    elif cost["total_bom_cost"] < 30:
        cost_score = 80
    elif cost["total_bom_cost"] < 100:
        cost_score = 60
    else:
        cost_score = 40

    # Complexity score (fewer unique parts = better)
    unique = len(set(c.get("part_number", "") for c in components))
    if unique <= 10:
        complexity_score = 100
    elif unique <= 20:
        complexity_score = 80
    elif unique <= 40:
        complexity_score = 60
    else:
        complexity_score = 40

    # Overall
    overall = (erc_score * 0.3 + drc_score * 0.2 + power_score * 0.2 +
               thermal_score * 0.1 + cost_score * 0.1 + complexity_score * 0.1)

    # Grade
    if overall >= 90:
        grade = "A+"
    elif overall >= 80:
        grade = "A"
    elif overall >= 70:
        grade = "B"
    elif overall >= 60:
        grade = "C"
    elif overall >= 50:
        grade = "D"
    else:
        grade = "F"

    return {
        "overall": round(overall, 1),
        "grade": grade,
        "erc_score": round(erc_score, 1),
        "drc_score": round(drc_score, 1),
        "power_score": round(power_score, 1),
        "thermal_score": round(thermal_score, 1),
        "cost_score": round(cost_score, 1),
        "complexity_score": round(complexity_score, 1),
    }


# ── Recommendation Engine ─────────────────────────────────────────────────

def generate_recommendations(components: list, connections: list) -> list:
    """Generate prioritized recommendations for the design."""
    recommendations = []

    from app.services.erc_drc import check_erc, check_drc
    erc_issues = check_erc(components, connections)
    drc_issues = check_drc(components, connections)

    # Critical recommendations first
    for issue in erc_issues:
        if issue.severity == "error":
            recommendations.append({
                "priority": "critical",
                "category": "ERC",
                "message": issue.message,
                "action": issue.suggestion,
            })

    for issue in drc_issues:
        if issue.severity == "error":
            recommendations.append({
                "priority": "critical",
                "category": "DRC",
                "message": issue.message,
                "action": issue.suggestion,
            })

    # Warnings
    for issue in erc_issues:
        if issue.severity == "warning":
            recommendations.append({
                "priority": "high",
                "category": "ERC",
                "message": issue.message,
                "action": issue.suggestion,
            })

    # General recommendations
    thermal = analyze_thermal(components)
    if thermal["needs_heatsink"]:
        recommendations.append({
            "priority": "high",
            "category": "Thermal",
            "message": f"Total power dissipation {thermal['total_power_w']}W — heatsink recommended",
            "action": "Add thermal pad or heatsink to hot components",
        })

    # Check for TVS protection
    has_tvs = any("TVS" in c.get("part_number", "") or "ESD" in c.get("part_number", "") for c in components)
    if not has_tvs and any(c.get("category") == "connector" for c in components):
        recommendations.append({
            "priority": "medium",
            "category": "Protection",
            "message": "External connectors without ESD protection",
            "action": "Add TVS diodes on USB/data lines",
        })

    # Sort by priority
    priority_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    recommendations.sort(key=lambda x: priority_order.get(x["priority"], 99))

    return recommendations


# ── Main Real-Time Analysis ───────────────────────────────────────────────

def run_realtime_analysis(components: list, connections: list) -> dict:
    """Run complete real-time analysis.

    This is the main entry point — runs all analysis engines and
    returns a unified report.
    """
    # Power rails
    power_rails = analyze_power_rails(components, connections)

    # Thermal
    thermal = analyze_thermal(components)

    # Battery life
    battery = estimate_battery_life(components, connections)

    # Cost
    cost = estimate_cost(components)

    # Health score
    health = calculate_health_score(components, connections)

    # Recommendations
    recommendations = generate_recommendations(components, connections)

    # Summary
    critical = sum(1 for r in recommendations if r["priority"] == "critical")
    high = sum(1 for r in recommendations if r["priority"] == "high")

    if critical > 0:
        summary = f"❌ {critical} critical issue(s) found — fix before production"
    elif high > 0:
        summary = f"⚠ {high} high-priority recommendation(s) — review suggested"
    else:
        summary = f"✅ Design healthy — grade {health['grade']} ({health['overall']}/100)"

    return {
        "summary": summary,
        "health_score": health,
        "power_rails": power_rails,
        "thermal": thermal,
        "battery_life": battery[:5],  # Top 5 battery options
        "cost": cost,
        "recommendations": recommendations[:10],  # Top 10 recommendations
    }

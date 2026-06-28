"""BOM Intelligence Engine — cost optimization, availability, lifecycle.

Analyzes Bill of Materials for:
- Cost optimization: find cheaper alternatives with same specs
- Availability scoring: in-stock vs. NMO vs. discontinued
- Lifecycle status: active, EOL, NRND
- Multi-source: second-source suggestions for critical parts
- BOM health score: overall risk assessment
"""
import json
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class BOMItem:
    """A single BOM line item with intelligence data."""
    part_number: str
    quantity: int = 1
    category: str = ""
    unit_price: float = 0.0
    total_price: float = 0.0
    manufacturer: str = ""
    lifecycle_status: str = "unknown"     # active, eol, nrnd, discontinued, unknown
    availability: str = "unknown"         # in_stock, limited, nmo, discontinued
    stock_estimate: int = 0
    risk_level: str = "unknown"           # low, medium, high, critical
    alternatives: list = field(default_factory=list)
    second_source: str = ""
    notes: str = ""


@dataclass
class BOMAnalysis:
    """Complete BOM analysis."""
    items: list = field(default_factory=list)
    total_cost: float = 0.0
    component_count: int = 0
    unique_parts: int = 0
    risk_score: float = 0.0           # 0-100 (lower = better)
    cost_saving_opportunities: list = field(default_factory=list)
    critical_single_source: list = field(default_factory=list)
    eol_parts: list = field(default_factory=list)
    summary: str = ""


# ── Lifecycle Database ─────────────────────────────────────────────────────

# Known lifecycle statuses for common parts
_LIFECYCLE_DB = {
    # Active
    "STM32F405RGT6": "active",
    "STM32H743VIT6": "active",
    "ESP32-S3-WROOM-1-N16R8": "active",
    "RP2040": "active",
    "ICM-42688-P": "active",
    "BMP390": "active",
    "NEO-M8N": "active",
    "DRV8833": "active",
    "AMS1117-3.3": "active",
    "MP2307DN": "active",
    "AO3400A": "active",
    "IRFZ44N": "active",
    "IRLZ44N": "active",
    "SS34": "active",
    "ACS712_5A": "active",
    "ACS712_30A": "active",
    "HMC5883L": "active",
    "L298N": "active",
    "NRF24L01+": "active",
    "ATmega328P-AU": "active",
    # NRND (Not Recommended for New Designs)
    "NEO-M8N": "nrnd",  # u-blox recommends NEO-M9N instead
    # End of Life
    "ATmega328P-PU": "eol",  # DIP version discontinued
    # Discontinued
    "L293D": "discontinued",
}

# Known availability (simplified — in production, query distributor APIs)
_AVAILABILITY_DB = {
    "STM32F405RGT6": {"status": "in_stock", "stock": 50000},
    "STM32H743VIT6": {"status": "in_stock", "stock": 30000},
    "ESP32-S3-WROOM-1-N16R8": {"status": "in_stock", "stock": 100000},
    "RP2040": {"status": "in_stock", "stock": 200000},
    "ICM-42688-P": {"status": "in_stock", "stock": 40000},
    "BMP390": {"status": "in_stock", "stock": 60000},
    "NEO-M8N": {"status": "limited", "stock": 5000},
    "DRV8833": {"status": "in_stock", "stock": 80000},
    "AMS1117-3.3": {"status": "in_stock", "stock": 500000},
    "MP2307DN": {"status": "in_stock", "stock": 100000},
    "AO3400A": {"status": "in_stock", "stock": 300000},
    "IRFZ44N": {"status": "in_stock", "stock": 100000},
    "IRLZ44N": {"status": "in_stock", "stock": 150000},
    "SS34": {"status": "in_stock", "stock": 500000},
    "ACS712_5A": {"status": "in_stock", "stock": 30000},
    "ACS712_30A": {"status": "in_stock", "stock": 20000},
    "HMC5883L": {"status": "limited", "stock": 8000},
    "L298N": {"status": "in_stock", "stock": 50000},
    "NRF24L01+": {"status": "in_stock", "stock": 100000},
    "ATmega328P-AU": {"status": "in_stock", "stock": 200000},
}

# Second-source alternatives
_SECOND_SOURCES = {
    "STM32F405RGT6": "GD32F405RGT6 (GigaDevice — pin-compatible)",
    "ESP32-S3-WROOM-1-N16R8": "ESP32-S3-MINI-1 (smaller footprint)",
    "AMS1117-3.3": "LM1117-3.3 (TI — same specs)",
    "MP2307DN": "LM2596 (TI — wider input range, lower freq)",
    "DRV8833": "TB6612FNG (Toshiba — similar specs)",
    "AO3400A": "SI2301 (Vishay — similar Rds_on)",
    "IRFZ44N": "IRF540N (higher current, higher Rds_on)",
    "ICM-42688-P": "BMI088 (Bosch — similar 6-axis IMU)",
    "BMP390": "BMP280 (slightly lower accuracy)",
    "NEO-M8N": "NEO-M9N (newer gen, pin-compatible)",
    "HMC5883L": "QMC5883L (cheaper, same interface)",
    "NRF24L01+": "nRF52840 (Nordic — BLE + 2.4GHz)",
    "L298N": "DRV8833 (more efficient, lower current)",
    "RP2040": "ESP32-C3 (RISC-V + WiFi+BLE)",
    "SS34": "BAS316 (lower current, same voltage)",
    "ACS712_5A": "INA219 (I2C output, more precise)",
}

# Cheaper alternatives (same category, similar specs, lower cost)
_CHEAPER_ALTERNATIVES = {
    "STM32F405RGT6": [("STM32F103RCT6", "~$4 (less flash, same core)")],
    "STM32H743VIT6": [("STM32F405RGT6", "~$8 (slower, less capable)")],
    "ESP32-S3-WROOM-1-N16R8": [("ESP32-C3-MINI-1", "~$2.50 (single core, WiFi+BLE)")],
    "ICM-42688-P": [("MPU-6000", "~$2 (lower performance, older)")],
    "BMP390": [("BMP280", "~$1.50 (slightly lower accuracy)")],
    "NEO-M8N": [("L76K", "~$5 (GPS only, no GLONASS)")],
    "DRV8833": [("L298N", "~$0.80 (less efficient, higher heat)")],
    "HMC5883L": [("QMC5883L", "~$1 (same interface, cheaper)")],
    "NRF24L01+": [("SI24R1", "~$0.50 (China clone, similar)")],
    "ACS712_30A": [("ACS712_5A", "~$1 (lower current, smaller)")],
}


# ── BOM Analyzer ───────────────────────────────────────────────────────────

def analyze_bom(components: list) -> BOMAnalysis:
    """Analyze a BOM for cost, availability, and lifecycle risks."""
    analysis = BOMAnalysis()

    for comp in components:
        pn = comp.get("part_number", "")
        qty = comp.get("quantity", 1)
        price = comp.get("price", 0.0) or 0.0
        cat = comp.get("category", "other")
        mfr = comp.get("manufacturer", "")

        item = BOMItem(
            part_number=pn,
            quantity=qty,
            category=cat,
            unit_price=price,
            total_price=price * qty,
            manufacturer=mfr,
        )

        # Check lifecycle
        item.lifecycle_status = _LIFECYCLE_DB.get(pn, "unknown")
        if item.lifecycle_status == "eol":
            item.risk_level = "critical"
            analysis.eol_parts.append(pn)
        elif item.lifecycle_status == "nrnd":
            item.risk_level = "high"
        elif item.lifecycle_status == "discontinued":
            item.risk_level = "critical"
            analysis.eol_parts.append(pn)
        elif item.lifecycle_status == "active":
            item.risk_level = "low"

        # Check availability
        avail = _AVAILABILITY_DB.get(pn, {"status": "unknown", "stock": 0})
        item.availability = avail["status"]
        item.stock_estimate = avail.get("stock", 0)

        if item.availability == "limited" and item.risk_level == "unknown":
            item.risk_level = "medium"
        elif item.availability == "nmo":
            item.risk_level = "high"

        # Check second source
        item.second_source = _SECOND_SOURCES.get(pn, "")

        # Check alternatives
        if pn in _CHEAPER_ALTERNATIVES:
            item.alternatives = _CHEAPER_ALTERNATIVES[pn]

        # Single-source risk
        if not item.second_source and item.lifecycle_status != "active":
            analysis.critical_single_source.append(pn)
            if item.risk_level == "unknown":
                item.risk_level = "medium"

        analysis.items.append(item)
        analysis.total_cost += item.total_price

    analysis.component_count = sum(i.quantity for i in analysis.items)
    analysis.unique_parts = len(analysis.items)

    # Cost saving opportunities
    for item in analysis.items:
        if item.alternatives:
            for alt_pn, alt_note in item.alternatives:
                analysis.cost_saving_opportunities.append({
                    "original": item.part_number,
                    "original_price": item.unit_price,
                    "alternative": alt_pn,
                    "note": alt_note,
                    "potential_saving": f"~${item.unit_price * 0.3:.2f}/unit" if item.unit_price > 0 else "unknown",
                })

    # Calculate risk score
    risk_weights = {"low": 0, "medium": 10, "high": 25, "critical": 50, "unknown": 5}
    total_risk = sum(risk_weights.get(i.risk_level, 5) for i in analysis.items)
    max_risk = len(analysis.items) * 50 if analysis.items else 1
    analysis.risk_score = round((total_risk / max(max_risk, 1)) * 100, 1)

    # Summary
    eol_count = len(analysis.eol_parts)
    ss_count = len(analysis.critical_single_source)
    if eol_count == 0 and ss_count == 0:
        analysis.summary = f"✅ BOM healthy: {analysis.unique_parts} parts, ${analysis.total_cost:.2f} total, all active"
    else:
        parts = []
        if eol_count > 0:
            parts.append(f"{eol_count} EOL/discontinued")
        if ss_count > 0:
            parts.append(f"{ss_count} single-source")
        analysis.summary = f"⚠ BOM needs attention: {', '.join(parts)}"

    return analysis


# ── Cost Optimizer ─────────────────────────────────────────────────────────

def optimize_cost(components: list, target_reduction_pct: float = 20.0) -> dict:
    """Suggest cost-optimized BOM alternatives.

    Args:
        components: Current BOM components
        target_reduction_pct: Target cost reduction percentage

    Returns:
        Optimized BOM with savings
    """
    original_total = sum(c.get("price", 0) * c.get("quantity", 1) for c in components)
    target_saving = original_total * (target_reduction_pct / 100)

    suggestions = []
    total_potential_saving = 0.0

    for comp in components:
        pn = comp.get("part_number", "")
        price = comp.get("price", 0) or 0
        qty = comp.get("quantity", 1)

        if pn in _CHEAPER_ALTERNATIVES:
            for alt_pn, alt_note in _CHEAPER_ALTERNATIVES[pn]:
                # Estimate saving (assume alternative is ~40% cheaper)
                saving = price * 0.4 * qty
                total_potential_saving += saving
                suggestions.append({
                    "replace": pn,
                    "with": alt_pn,
                    "note": alt_note,
                    "saving_per_unit": round(price * 0.4, 2),
                    "total_saving": round(saving, 2),
                    "tradeoff": "Lower cost, may have different performance characteristics",
                })

    return {
        "original_cost": round(original_total, 2),
        "target_reduction": f"{target_reduction_pct}%",
        "target_saving": round(target_saving, 2),
        "potential_saving": round(total_potential_saving, 2),
        "savings_achievable": total_potential_saving >= target_saving,
        "suggestions": sorted(suggestions, key=lambda x: x.get("total_saving", 0), reverse=True),
    }


# ── Distributor Purchase Links ──────────────────────────────────────────────

_DISTRIBUTOR_URLS = {
    "digikey": "https://www.digikey.com/en/products/result?k={part}",
    "mouser": "https://www.mouser.com/c/?q={part}",
    "lcsc": "https://www.lcsc.com/search?q={part}",
    "octopart": "https://octopart.com/search?q={part}",
}


def distributor_links(part_number: str) -> dict[str, str]:
    """Return direct distributor purchase links for a part number."""
    return {
        name: tmpl.replace("{part}", part_number.replace(" ", "+"))
        for name, tmpl in _DISTRIBUTOR_URLS.items()
    }


def order_summary(items: list) -> dict:
    """Generate an ordering summary from BOM items."""
    total_quantity = sum(i.get("quantity", 1) for i in items)
    total_cost = sum(
        i.get("unit_price", 0) * i.get("quantity", 1) for i in items
    )
    return {
        "total_quantity": total_quantity,
        "total_cost": round(total_cost, 2),
        "unique_parts": len(items),
        "distributors": {
            "digikey": "https://www.digikey.com/shopping",
            "mouser": "https://www.mouser.com/cart",
            "lcsc": "https://www.lcsc.com/cart",
        },
    }


# ── Public API ─────────────────────────────────────────────────────────────

def bom_intelligence_report(components: list) -> dict:
    """Generate complete BOM intelligence report."""
    analysis = analyze_bom(components)
    optimization = optimize_cost(components)

    return {
        "summary": analysis.summary,
        "total_cost": round(analysis.total_cost, 2),
        "component_count": analysis.component_count,
        "unique_parts": analysis.unique_parts,
        "risk_score": analysis.risk_score,
        "risk_breakdown": {
            "low_risk": sum(1 for i in analysis.items if i.risk_level == "low"),
            "medium_risk": sum(1 for i in analysis.items if i.risk_level == "medium"),
            "high_risk": sum(1 for i in analysis.items if i.risk_level == "high"),
            "critical_risk": sum(1 for i in analysis.items if i.risk_level == "critical"),
        },
        "lifecycle": {
            "active": sum(1 for i in analysis.items if i.lifecycle_status == "active"),
            "nrnd": sum(1 for i in analysis.items if i.lifecycle_status == "nrnd"),
            "eol": sum(1 for i in analysis.items if i.lifecycle_status == "eol"),
            "discontinued": sum(1 for i in analysis.items if i.lifecycle_status == "discontinued"),
            "unknown": sum(1 for i in analysis.items if i.lifecycle_status == "unknown"),
        },
        "single_source_parts": analysis.critical_single_source,
        "eol_parts": analysis.eol_parts,
        "cost_optimization": optimization,
        "order": order_summary(analysis.items),
        "items": [
            {
                "part_number": i.part_number,
                "quantity": i.quantity,
                "unit_price": i.unit_price,
                "total_price": round(i.total_price, 2),
                "lifecycle": i.lifecycle_status,
                "availability": i.availability,
                "risk": i.risk_level,
                "has_second_source": bool(i.second_source),
                "alternatives": i.alternatives,
                "distributor_links": distributor_links(i.part_number),
            }
            for i in analysis.items
        ],
    }

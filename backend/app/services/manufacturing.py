"""Manufacturing Service — JLCPCB / PCBWay assembly export.

Generates:
  - Pick & Place (CPL) files in JLCPCB and PCBWay formats
  - Assembly BOM matched to fab-house part numbers
  - Full manufacturing ZIP bundle (Gerber + Drill + CPL + BOM + readme)
  - Fab design-rule presets
"""
import csv
import io
import json
import math
import os
import zipfile
from datetime import datetime
from typing import Optional


# ── JLCPCB part-number database (common parts) ─────────────────────────────

_JLCPCB_PARTS: dict[str, dict] = {
    "STM32F405RGT6": {"lcsc": "C89927", "package": "LQFP-64_EP", "manufacturer": "STMicroelectronics"},
    "STM32H743VIT6": {"lcsc": "C2919061", "package": "LQFP-100", "manufacturer": "STMicroelectronics"},
    "ESP32-S3-WROOM-1-N16R8": {"lcsc": "C7090570", "package": "SMD-41_18x19.2mm", "manufacturer": "Espressif"},
    "ESP32-WROOM-32": {"lcsc": "C82891", "package": "SMD-38_18x25.5mm", "manufacturer": "Espressif"},
    "RP2040": {"lcsc": "C2040", "package": "QFN-56_7x7mm", "manufacturer": "Raspberry Pi"},
    "ICM-42688-P": {"lcsc": "C2842369", "package": "QFN-14_2.5x3mm", "manufacturer": "TDK InvenSense"},
    "BMP390": {"lcsc": "C2925862", "package": "LGA-10_2x2mm", "manufacturer": "Bosch"},
    "NEO-M8N": {"lcsc": "C57691", "package": "LCC-24_12x16mm", "manufacturer": "u-blox"},
    "NEO-M9N": {"lcsc": "C2928910", "package": "LCC-24_12x16mm", "manufacturer": "u-blox"},
    "HMC5883L": {"lcsc": "C28144", "package": "LCC-16_3x3mm", "manufacturer": "Honeywell"},
    "DRV8833": {"lcsc": "C96638", "package": "QFN-16_3x3mm", "manufacturer": "Texas Instruments"},
    "AMS1117-3.3": {"lcsc": "C6186", "package": "SOT-223", "manufacturer": "AMS"},
    "AMS1117-5.0": {"lcsc": "C108867", "package": "SOT-223", "manufacturer": "AMS"},
    "MP2307DN": {"lcsc": "C17328", "package": "SOIC-8_EP", "manufacturer": "MPS"},
    "AO3400A": {"lcsc": "C15127", "package": "SOT-23", "manufacturer": "AOS"},
    "IRLZ44N": {"lcsc": "C46336", "package": "TO-220", "manufacturer": "Infineon"},
    "SS34": {"lcsc": "C35217", "package": "SMA", "manufacturer": "ON Semiconductor"},
    "ACS712_5A": {"lcsc": "C49520", "package": "SOIC-8", "manufacturer": "Allegro"},
    "ACS712_30A": {"lcsc": "C100040", "package": "SOIC-8", "manufacturer": "Allegro"},
    "NRF24L01+": {"lcsc": "C114585", "package": "QFN-20_4x4mm", "manufacturer": "Nordic"},
    "ATmega328P-AU": {"lcsc": "C14885", "package": "TQFP-32", "manufacturer": "Microchip"},
    "WS2812B": {"lcsc": "C669238", "package": "SMD-4_5x5mm", "manufacturer": "Worldsemi"},
    "LM2596": {"lcsc": "C28032", "package": "TO-263-5", "manufacturer": "Texas Instruments"},
    "LM7805": {"lcsc": "C21533", "package": "TO-252", "manufacturer": "STMicroelectronics"},
    "BMP280": {"lcsc": "C83212", "package": "LGA-8_2x2.5mm", "manufacturer": "Bosch"},
    "MPU6050": {"lcsc": "C24286", "package": "QFN-24_4x4mm", "manufacturer": "TDK InvenSense"},
    "STM32F103C8T6": {"lcsc": "C8304", "package": "LQFP-48", "manufacturer": "STMicroelectronics"},
    "ESP8266EX": {"lcsc": "C82891", "package": "QFN-32_5x5mm", "manufacturer": "Espressif"},
    "FT232RL": {"lcsc": "C28299", "package": "SSOP-28", "manufacturer": "FTDI"},
    "CP2102": {"lcsc": "C13432", "package": "QFN-28_5x5mm", "manufacturer": "Silicon Labs"},
    "74HC595": {"lcsc": "C82695", "package": "SOP-16", "manufacturer": "NXP"},
    "MFRC522": {"lcsc": "C27889", "package": "QFN-32_5x5mm", "manufacturer": "NXP"},
    "PN532": {"lcsc": "C222129", "package": "QFN-40_6x6mm", "manufacturer": "NXP"},
    "SX1278": {"lcsc": "C31598", "package": "QFN-28_5x5mm", "manufacturer": "Semtech"},
    "SX1276": {"lcsc": "C114585", "package": "QFN-28_5x5mm", "manufacturer": "Semtech"},
}


# ── Footprint → rotation / pad config ──────────────────────────────────────

_FP_ROTATION: dict[str, float] = {
    "LQFP-64": 0.0, "LQFP-48": 0.0, "LQFP-100": 0.0, "TQFP-32": 0.0,
    "QFN-32": 0.0, "QFN-28": 0.0, "QFN-24": 0.0, "QFN-20": 0.0, "QFN-14": 0.0,
    "QFN-56": 0.0, "QFN-40": 0.0, "SOT-23": 0.0, "SOT-223": 0.0,
    "SOIC-8": 0.0, "SOIC-8_EP": 0.0, "SOP-16": 0.0, "SSOP-28": 0.0,
    "SMA": 0.0, "TO-220": 0.0, "TO-252": 0.0, "TO-263-5": 0.0,
    "0603": 0.0, "0805": 0.0, "1206": 0.0,
    "SMD-4": 90.0, "SMD-38": 0.0, "SMD-41": 0.0,
    "LGA-8": 0.0, "LGA-10": 0.0, "LCC-24": 0.0, "LCC-16": 0.0,
}

# Default rotation if footprint not recognized
_DEFAULT_ROT = 0.0


# ── Passive part categories mapped to JLCPCB lead-times ───────────────────

_CATEGORY_JLCPCB: dict[str, str] = {
    "resistor": "Resistor",
    "capacitor": "Capacitor",
    "led": "Light Emitting Diode",
    "diode": "Diode",
    "mosfet": "MOSFET",
    "buzzer": "Buzzer",
    "crystal": "Crystal",
    "inductor": "Inductor",
}


# ===================================================================
#  Pick & Place (CPL) generation
# ===================================================================

def _infer_footprint(comp: dict) -> str:
    """Try to get the best possible footprint for a component."""
    fp = comp.get("footprint", comp.get("package", ""))
    if fp:
        return fp
    # Infer from category
    cat = comp.get("category", "")
    role = comp.get("role", "")
    if cat in ("mcu", "ic") or "mcu" in role.lower():
        return "LQFP-48"
    if cat == "sensor":
        return "QFN-14"
    if cat in ("resistor",) and role == "pull-up":
        return "0603"
    if cat in ("resistor", "capacitor", "diode", "led"):
        return "0603"
    if cat == "regulator":
        return "SOT-223"
    if cat == "mosfet":
        return "SOT-23"
    return "SOT-23"


def _midpoint(a: float, b: float) -> float:
    return (a + b) / 2.0


def generate_cpl(components: list, positions: dict[str, tuple[float, float, float, float]],
                 fmt: str = "jlcpcb") -> str:
    """Generate Pick & Place (CPL) file.

    Args:
        components: List of component dicts with at least 'ref' and 'part_number'.
        positions: {ref: (cx, cy, outline_w, outline_h)}
        fmt: 'jlcpcb' or 'pcbway'

    Returns:
        CPL file content as CSV string.
    """
    output = io.StringIO()

    # Find the board center for position normalization
    if positions:
        min_x = min(cx - ow / 2 for cx, cy, ow, oh in positions.values())
        min_y = min(cy - oh / 2 for cx, cy, ow, oh in positions.values())
        board_cx = min_x + (max(cx + ow / 2 for cx, cy, ow, oh in positions.values()) - min_x) / 2
        board_cy = min_y + (max(cy + oh / 2 for cx, cy, ow, oh in positions.values()) - min_y) / 2
    else:
        board_cx = 0.0
        board_cy = 0.0

    if fmt == "jlcpcb":
        writer = csv.writer(output)
        writer.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation", "Part Number", "Footprint"])
        for comp in components:
            ref = comp.get("ref", "")
            if ref not in positions:
                continue
            cx, cy, ow, oh = positions[ref]
            # JLCPCB: board origin at bottom-left, so negate Y
            writer.writerow([
                ref,
                f"{cx:.4f}",
                f"{cy:.4f}",
                "Top",
                f"{_FP_ROTATION.get(_infer_footprint(comp), _DEFAULT_ROT):.2f}",
                comp.get("part_number", ""),
                _infer_footprint(comp),
            ])
    elif fmt == "pcbway":
        writer = csv.writer(output)
        writer.writerow(["Ref", "X/mm", "Y/mm", "Layer", "Rotation/deg", "Part", "Package"])
        for comp in components:
            ref = comp.get("ref", "")
            if ref not in positions:
                continue
            cx, cy, ow, oh = positions[ref]
            writer.writerow([
                ref,
                f"{cx:.4f}",
                f"{cy:.4f}",
                "TopLayer",
                f"{_FP_ROTATION.get(_infer_footprint(comp), _DEFAULT_ROT):.2f}",
                comp.get("part_number", ""),
                _infer_footprint(comp),
            ])

    return output.getvalue()


# ===================================================================
#  Assembly BOM (JLCPCB / PCBWay format)
# ===================================================================

def _lookup_jlcpcb_part(part_number: str) -> Optional[dict]:
    """Look up JLCPCB part info. Returns None if unknown."""
    return _JLCPCB_PARTS.get(part_number)


def generate_assembly_bom(components: list, fmt: str = "jlcpcb") -> str:
    """Generate assembly BOM in fab-house format.

    Args:
        components: List of component dicts with ref, part_number, quantity, etc.
        fmt: 'jlcpcb' or 'pcbway'

    Returns:
        Assembly BOM CSV content.
    """
    output = io.StringIO()

    if fmt == "jlcpcb":
        writer = csv.writer(output)
        writer.writerow([
            "Comment", "Designator", "Footprint", "LCSC Part #", "Qty",
            "Manufacturer", "MPN", "Category",
        ])
        # Group by part_number
        by_part: dict[str, list] = {}
        for comp in components:
            pn = comp.get("part_number", comp.get("value", "Unknown"))
            by_part.setdefault(pn, []).append(comp)
        for part_number, copies in by_part.items():
            refs = [c.get("ref", "?") for c in copies]
            qty = len(copies)
            fp = _infer_footprint(copies[0])
            lcsc_info = _lookup_jlcpcb_part(part_number)
            lcsc_id = lcsc_info["lcsc"] if lcsc_info else ""
            manufacturer = lcsc_info["manufacturer"] if lcsc_info else ""
            writer.writerow([
                part_number,
                ",".join(refs),
                fp,
                lcsc_id,
                qty,
                manufacturer,
                part_number,
                _CATEGORY_JLCPCB.get(copies[0].get("category", "ic"), "IC"),
            ])
    elif fmt == "pcbway":
        writer = csv.writer(output)
        writer.writerow(["Part #", "Designator", "Package", "Quantity"])
        by_part: dict[str, list] = {}
        for comp in components:
            pn = comp.get("part_number", comp.get("value", "Unknown"))
            by_part.setdefault(pn, []).append(comp)
        for part_number, copies in by_part.items():
            refs = [c.get("ref", "?") for c in copies]
            writer.writerow([
                part_number,
                ",".join(refs),
                _infer_footprint(copies[0]),
                len(copies),
            ])

    return output.getvalue()


# ===================================================================
#  BOM Cost Estimation
# ===================================================================

_PASSIVE_COST = {
    "0603": {"resistor": 0.003, "capacitor": 0.008, "led": 0.015, "diode": 0.012},
    "0805": {"resistor": 0.005, "capacitor": 0.012, "led": 0.020, "diode": 0.015},
    "1206": {"resistor": 0.008, "capacitor": 0.015, "led": 0.025, "diode": 0.020},
}


def estimate_bom_cost(components: list) -> dict:
    """Estimate total BOM cost based on known parts and passives.

    Returns:
        {
            "total_cost": float,
            "currency": "USD",
            "breakdown": [{"part_number": str, "qty": int, "unit_price": float, "total": float}],
            "estimated_assembly_cost": float,
            "estimated_total": float,
        }
    """
    total = 0.0
    breakdown = []
    by_part: dict[str, dict] = {}
    for comp in components:
        pn = comp.get("part_number", comp.get("value", "Unknown"))
        if pn not in by_part:
            by_part[pn] = {"part_number": pn, "qty": 0, "unit_price": 0.0, "category": comp.get("category", "")}
        by_part[pn]["qty"] += 1

    for pn, info in by_part.items():
        # Known ICs
        if pn in _JLCPCB_PARTS:
            # Assign approximate prices based on part type
            if "STM32" in pn or "RP2040" in pn:
                unit = 4.50
            elif "ESP32" in pn or "ESP8266" in pn:
                unit = 3.20
            elif "ATmega" in pn or "FT" in pn or "CP" in pn:
                unit = 2.80
            elif "SX127" in pn or "NRF" in pn:
                unit = 3.50
            elif "MFRC" in pn or "PN" in pn:
                unit = 2.50
            elif "ICM" in pn or "MPU" in pn or "BMP" in pn or "HMC" in pn:
                unit = 2.00
            elif "NEO-M" in pn:
                unit = 12.00
            elif "DRV" in pn or "L2" in pn:
                unit = 1.80
            elif "AMS1117" in pn or "LM" in pn:
                unit = 0.35
            elif "MP2307" in pn or "AO3400" in pn or "IRLZ44N" in pn:
                unit = 0.50
            elif "SS34" in pn or "ACS712" in pn:
                unit = 0.80
            elif "WS2812" in pn:
                unit = 0.25
            elif "74HC" in pn:
                unit = 0.30
            else:
                unit = 1.00
        elif info["category"] in ("resistor", "capacitor", "led", "diode"):
            # Passive components: estimate by package size
            fp_guess = "0603"
            cost_table = _PASSIVE_COST.get(fp_guess, {"resistor": 0.005, "capacitor": 0.01, "led": 0.02, "diode": 0.015})
            unit = cost_table.get(info["category"], 0.01)
        else:
            unit = 0.50

        line_total = round(unit * info["qty"], 4)
        total += line_total
        breakdown.append({
            "part_number": pn,
            "qty": info["qty"],
            "unit_price": round(unit, 4),
            "total": round(line_total, 4),
        })

    # Assembly cost estimate (~$2 setup + $0.50/component for JLCPCB basic assembly)
    total_qty = sum(b["qty"] for b in breakdown)
    assembly_cost = round(2.00 + total_qty * 0.50, 2)
    grand_total = round(total + assembly_cost, 2)

    return {
        "total_cost": round(total, 2),
        "currency": "USD",
        "breakdown": breakdown,
        "estimated_assembly_cost": assembly_cost,
        "estimated_total": grand_total,
    }


# ===================================================================
#  Fab Design-Rule Presets
# ===================================================================

FAB_PRESETS = {
    "jlcpcb": {
        "name": "JLCPCB Standard",
        "min_trace": 0.15,  # mm
        "min_clearance": 0.15,
        "min_drill": 0.3,
        "min_hole_size": 0.25,
        "min_annular_ring": 0.15,
        "layers": [2, 4],
        "copper_weight": "1oz",
        "surface_finish": "HASL",
        "solder_mask": "green",
        "silkscreen": "white",
        "board_thickness_mm": 1.6,
        "notes": "JLCPCB standard 2-layer prototype service. 5pcs ~$2.",
    },
    "jlcpcb_4layer": {
        "name": "JLCPCB 4-Layer",
        "min_trace": 0.15,
        "min_clearance": 0.15,
        "min_drill": 0.3,
        "min_hole_size": 0.25,
        "min_annular_ring": 0.15,
        "layers": [4],
        "copper_weight": "1oz",
        "surface_finish": "HASL",
        "solder_mask": "green",
        "silkscreen": "white",
        "board_thickness_mm": 1.6,
        "notes": "JLCPCB 4-layer prototype. 5pcs ~$10.",
    },
    "pcbway": {
        "name": "PCBWay Standard",
        "min_trace": 0.15,
        "min_clearance": 0.15,
        "min_drill": 0.3,
        "min_hole_size": 0.25,
        "min_annular_ring": 0.15,
        "layers": [2, 4],
        "copper_weight": "1oz",
        "surface_finish": "HASL",
        "solder_mask": "green",
        "silkscreen": "white",
        "board_thickness_mm": 1.6,
        "notes": "PCBWay standard service. 10pcs ~$5.",
    },
}


# ===================================================================
#  Manufacturing ZIP bundle
# ===================================================================

def generate_manufacturing_zip(components: list, connections: list,
                                positions: dict[str, tuple[float, float, float, float]],
                                title: str = "circuit",
                                fab: str = "jlcpcb",
                                gerber_layers: Optional[dict] = None,
                                drill_content: Optional[str] = None) -> bytes:
    """Generate a complete manufacturing ZIP bundle.

    Includes:
      - Gerber layers (F.Cu, B.Cu, F.Mask, B.Mask, F.SilkS, B.SilkS, Edge.Cuts)
      - Excellon drill file
      - Pick & Place (CPL) file
      - Assembly BOM
      - BOM cost estimate
      - Fab design-rule preset
      - README.txt

    Returns:
        ZIP file bytes.
    """
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in title).strip("_") or "circuit"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cpl = generate_cpl(components, positions, fmt=fab)
    assy_bom = generate_assembly_bom(components, fmt=fab)
    cost = estimate_bom_cost(components)
    preset = FAB_PRESETS.get(fab, FAB_PRESETS["jlcpcb"])

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # Gerber layers
        if gerber_layers:
            for layer_name, content in gerber_layers.items():
                ext = layer_name.replace(".", "_")
                zf.writestr(f"{safe_name}/{ext}.gbr", content)

        # Drill
        if drill_content:
            zf.writestr(f"{safe_name}/{safe_name}.drl", drill_content)

        # CPL
        cpl_ext = "csv" if fab in ("jlcpcb", "pcbway") else "txt"
        zf.writestr(f"{safe_name}/{safe_name}_cpl.{cpl_ext}", cpl)

        # Assembly BOM
        zf.writestr(f"{safe_name}/{safe_name}_assy_bom.csv", assy_bom)

        # BOM cost estimate
        zf.writestr(f"{safe_name}/{safe_name}_bom_cost.json", json.dumps(cost, indent=2))

        # Fab preset
        zf.writestr(f"{safe_name}/{safe_name}_fab_preset.json", json.dumps(preset, indent=2))

        # README
        readme = f"""Circuit AI Manufacturing Export
==============================
Title: {title}
Date: {timestamp}
Fab house: {preset['name']}
Estimated BOM cost: ${cost['total_cost']}
Estimated assembly cost: ${cost['estimated_assembly_cost']}
Estimated total: ${cost['estimated_total']}

Files:
  *.gbr          — Gerber RS-274X layers
  *.drl          — Excellon drill file
  *_cpl.csv      — Pick & Place file for assembly
  *_assy_bom.csv — Assembly BOM matched to fab house
  *_bom_cost.json — BOM cost breakdown
  *_fab_preset.json — Design-rule preset

Design Rules (mm):
  Min trace: {preset['min_trace']}
  Min clearance: {preset['min_clearance']}
  Min drill size: {preset['min_drill']}
  Min annular ring: {preset['min_annular_ring']}
  Layers: {preset['layers']}
  Copper: {preset['copper_weight']}
  Surface finish: {preset['surface_finish']}
  Board thickness: {preset['board_thickness_mm']}mm

Notes:
  {preset['notes']}

Generated by Circuit AI — https://circuit.ai
"""
        zf.writestr(f"{safe_name}/README.txt", readme)

    return buf.getvalue()

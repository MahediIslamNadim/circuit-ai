"""Gerber export service — generates RS-274X Gerber and Excellon drill files from circuit JSON."""
from typing import Optional


# ── Footprint pad definitions (mm) ──────────────────────────────────────────

FOOTPRINT_PADS: dict[str, list[dict]] = {
    "LQFP-64": [
        {"shape": "rect", "cx": 0, "cy": 0, "w": 4.0, "h": 0.8, "count": 16, "pitch": 0.5, "side": "left"},
        {"shape": "rect", "cx": 0, "cy": 0, "w": 4.0, "h": 0.8, "count": 16, "pitch": 0.5, "side": "right"},
        {"shape": "rect", "cx": 0, "cy": 0, "w": 4.0, "h": 0.8, "count": 16, "pitch": 0.5, "side": "top"},
        {"shape": "rect", "cx": 0, "cy": 0, "w": 4.0, "h": 0.8, "count": 16, "pitch": 0.5, "side": "bottom"},
    ],
    "QFN-32": [
        {"shape": "rect", "cx": 0, "cy": 0, "w": 3.0, "h": 0.6, "count": 8, "pitch": 0.5, "side": "left"},
        {"shape": "rect", "cx": 0, "cy": 0, "w": 3.0, "h": 0.6, "count": 8, "pitch": 0.5, "side": "right"},
        {"shape": "rect", "cx": 0, "cy": 0, "w": 3.0, "h": 0.6, "count": 8, "pitch": 0.5, "side": "top"},
        {"shape": "rect", "cx": 0, "cy": 0, "w": 3.0, "h": 0.6, "count": 8, "pitch": 0.5, "side": "bottom"},
    ],
    "0805": [
        {"shape": "rect", "cx": -0.8, "cy": 0, "w": 1.0, "h": 1.3},
        {"shape": "rect", "cx": 0.8, "cy": 0, "w": 1.0, "h": 1.3},
    ],
    "0603": [
        {"shape": "rect", "cx": -0.5, "cy": 0, "w": 0.6, "h": 0.8},
        {"shape": "rect", "cx": 0.5, "cy": 0, "w": 0.6, "h": 0.8},
    ],
    "SOT-23": [
        {"shape": "rect", "cx": -0.95, "cy": 0.65, "w": 0.6, "h": 0.7},
        {"shape": "rect", "cx": -0.95, "cy": -0.65, "w": 0.6, "h": 0.7},
        {"shape": "rect", "cx": 0.95, "cy": 0, "w": 0.6, "h": 0.7},
    ],
    "SOIC-8": [
        {"shape": "rect", "cx": -2.0, "cy": 0, "w": 1.5, "h": 0.6, "count": 4, "pitch": 1.27, "side": "left"},
        {"shape": "rect", "cx": 2.0, "cy": 0, "w": 1.5, "h": 0.6, "count": 4, "pitch": 1.27, "side": "right"},
    ],
    "default": [
        {"shape": "circle", "cx": -1.0, "cy": 0, "d": 1.0},
        {"shape": "circle", "cx": 1.0, "cy": 0, "d": 1.0},
    ],
}


def _get_pads(footprint: Optional[str]) -> list[dict]:
    """Return pad definitions for a given footprint."""
    if footprint and footprint in FOOTPRINT_PADS:
        return FOOTPRINT_PADS[footprint]
    return FOOTPRINT_PADS["default"]


def _mm_to_gerber(mm: float) -> str:
    """Convert mm to Gerber 2.4 format (leading zeros suppressed, 2 integer 4 decimal)."""
    return f"{mm:.4f}".lstrip("0") if mm < 1 else f"{mm:.4f}"


def _mm_to_drill(mm: float) -> str:
    """Convert mm to Excellon 2.4 format."""
    return f"{mm:.4f}"


def generate_gerber(circuit_json: dict) -> dict:
    """Generate RS-274X Gerber file content from circuit JSON.

    Parses components and connections, draws pads, outlines, and traces.
    Returns {"gerber_content": str, "filename": str}.
    """
    title = circuit_json.get("title", "circuit")
    components = circuit_json.get("components", [])
    connections = circuit_json.get("connections", [])

    safe_name = _safe_filename(title)
    lines: list[str] = []

    # ── Header ──────────────────────────────────────────────────────────────
    lines.append(f"G04 Circuit AI Gerber Export - {title}*")
    lines.append(f"G04 Generated from circuit JSON*")
    lines.append("%FSLAX24Y24*%")
    lines.append("%MOMM*%")
    lines.append("%LPD*%")

    # ── Aperture definitions ───────────────────────────────────────────────
    aperture_num = 10
    aperture_map: dict[str, int] = {}

    # Collect unique pad sizes
    pad_sizes: list[tuple[str, float, float]] = []  # (shape, w/h or d, h)
    for comp in components:
        pads = _get_pads(comp.get("footprint"))
        for pad in pads:
            shape = pad["shape"]
            if shape == "rect":
                key = f"rect_{pad['w']}_{pad['h']}"
                if key not in aperture_map:
                    aperture_map[key] = aperture_num
                    pad_sizes.append(("rect", pad["w"], pad["h"]))
                    aperture_num += 1
            elif shape == "circle":
                d = pad.get("d", pad.get("w", 1.0))
                key = f"circle_{d}"
                if key not in aperture_map:
                    aperture_map[key] = aperture_num
                    pad_sizes.append(("circle", d, 0))
                    aperture_num += 1

    # Also add a thin aperture for traces
    trace_key = "rect_0.2_0"
    if trace_key not in aperture_map:
        aperture_map[trace_key] = aperture_num
        pad_sizes.append(("rect", 0.2, 0))
        aperture_num += 1

    # Write aperture definitions
    for shape, w, h in pad_sizes:
        ap = aperture_map[f"{shape}_{w}_{h}"] if shape == "rect" else aperture_map[f"circle_{w}"]
        if shape == "rect":
            lines.append(f"%ADD{ap}C,{w:.4f}X{h:.4f}*%")
        else:
            lines.append(f"%ADD{ap}C,{w:.4f}*%")

    # ── Component placement ────────────────────────────────────────────────
    # Place components in a grid layout
    grid_x = 0.0
    grid_y = 0.0
    row_height = 15.0
    col_width = 20.0
    max_cols = 4

    for idx, comp in enumerate(components):
        col = idx % max_cols
        row = idx // max_cols
        cx = grid_x + col * col_width
        cy = grid_y - row * row_height

        ref = comp.get("ref", f"U{idx}")
        footprint = comp.get("footprint")
        pads = _get_pads(footprint)

        # Draw component outline
        outline_w = 8.0
        outline_h = 6.0
        if footprint:
            if "LQFP" in footprint:
                outline_w, outline_h = 10.0, 10.0
            elif "QFN" in footprint:
                outline_w, outline_h = 7.0, 7.0
            elif footprint in ("0805", "0603"):
                outline_w, outline_h = 2.5, 1.5
            elif "SOT" in footprint:
                outline_w, outline_h = 3.0, 3.0
            elif "SOIC" in footprint:
                outline_w, outline_h = 5.0, 4.0

        # Outline rectangle (using a thin aperture)
        outline_ap = aperture_map.get("rect_0.2_0", 10)
        lines.append(f"D{outline_ap}*")
        ox = cx - outline_w / 2
        oy = cy - outline_h / 2
        lines.append(f"G04 {ref} outline*")
        lines.append(f"X{_mm_to_gerber(ox).replace('.','')}Y{_mm_to_gerber(oy).replace('.','')}D02*")
        lines.append(f"X{_mm_to_gerber(ox + outline_w).replace('.','')}Y{_mm_to_gerber(oy).replace('.','')}D01*")
        lines.append(f"X{_mm_to_gerber(ox + outline_w).replace('.','')}Y{_mm_to_gerber(oy + outline_h).replace('.','')}D01*")
        lines.append(f"X{_mm_to_gerber(ox).replace('.','')}Y{_mm_to_gerber(oy + outline_h).replace('.','')}D01*")
        lines.append(f"X{_mm_to_gerber(ox).replace('.','')}Y{_mm_to_gerber(oy).replace('.','')}D01*")

        # Draw pads
        for pad in pads:
            shape = pad["shape"]
            if shape == "rect":
                key = f"rect_{pad['w']}_{pad['h']}"
                ap = aperture_map[key]
                count = pad.get("count", 1)
                pitch = pad.get("pitch", 0)
                side = pad.get("side", "")

                if count > 1:
                    for i in range(count):
                        if side in ("left", "right"):
                            px = cx + pad["cx"]
                            py = cy + pad["cy"] + (i - (count - 1) / 2) * pitch
                        else:
                            px = cx + pad["cx"] + (i - (count - 1) / 2) * pitch
                            py = cy + pad["cy"]
                        lines.append(f"D{ap}*")
                        lines.append(f"G04 {ref} pad*")
                        lines.append(f"X{_mm_to_gerber(px).replace('.','')}Y{_mm_to_gerber(py).replace('.','')}D03*")
                else:
                    px = cx + pad["cx"]
                    py = cy + pad["cy"]
                    lines.append(f"D{ap}*")
                    lines.append(f"G04 {ref} pad*")
                    lines.append(f"X{_mm_to_gerber(px).replace('.','')}Y{_mm_to_gerber(py).replace('.','')}D03*")
            elif shape == "circle":
                d = pad.get("d", pad.get("w", 1.0))
                key = f"circle_{d}"
                ap = aperture_map[key]
                px = cx + pad["cx"]
                py = cy + pad["cy"]
                lines.append(f"D{ap}*")
                lines.append(f"G04 {ref} pad*")
                lines.append(f"X{_mm_to_gerber(px).replace('.','')}Y{_mm_to_gerber(py).replace('.','')}D03*")

    # ── Traces (connections) ───────────────────────────────────────────────
    trace_ap = aperture_map.get("rect_0.2_0", 10)
    lines.append(f"D{trace_ap}*")
    lines.append("G04 Traces*")

    # Build component position map
    comp_positions: dict[str, tuple[float, float]] = {}
    for idx, comp in enumerate(components):
        col = idx % max_cols
        row = idx // max_cols
        comp_positions[comp.get("ref", f"U{idx}")] = (
            grid_x + col * col_width,
            grid_y - row * row_height,
        )

    for conn in connections:
        from_ref = conn.get("from_ref", "")
        to_ref = conn.get("to_ref", "")
        from_pos = comp_positions.get(from_ref)
        to_pos = comp_positions.get(to_ref)
        if from_pos and to_pos:
            fx, fy = from_pos
            tx, ty = to_pos
            lines.append(f"G04 {conn.get('net_name', from_ref + '_' + to_ref)}*")
            lines.append(f"X{_mm_to_gerber(fx).replace('.','')}Y{_mm_to_gerber(fy).replace('.','')}D02*")
            lines.append(f"X{_mm_to_gerber(tx).replace('.','')}Y{_mm_to_gerber(ty).replace('.','')}D01*")

    # ── Footer ──────────────────────────────────────────────────────────────
    lines.append("M02*")

    gerber_content = "\n".join(lines)
    return {
        "gerber_content": gerber_content,
        "filename": f"{safe_name}.gbr",
    }


def generate_drill(circuit_json: dict) -> dict:
    """Generate Excellon drill file from circuit JSON.

    Creates drill hits at each pad location.
    Returns {"drill_content": str, "filename": str}.
    """
    title = circuit_json.get("title", "circuit")
    components = circuit_json.get("components", [])

    safe_name = _safe_filename(title)
    lines: list[str] = []

    # ── Header ──────────────────────────────────────────────────────────────
    lines.append("M48")
    lines.append("METRIC,TZ")
    lines.append("%")

    # ── Tool definitions ───────────────────────────────────────────────────
    tools: dict[int, float] = {}
    tool_num = 1

    drill_sizes: list[float] = []
    for comp in components:
        pads = _get_pads(comp.get("footprint"))
        for pad in pads:
            if pad["shape"] == "circle":
                d = pad.get("d", pad.get("w", 1.0))
                if d not in tools:
                    tools[d] = tool_num
                    drill_sizes.append(d)
                    tool_num += 1
            else:
                # Rectangular pads get a small drill hole
                d = min(pad["w"], pad["h"]) * 0.5
                if d not in tools:
                    tools[d] = tool_num
                    drill_sizes.append(d)
                    tool_num += 1

    if not tools:
        tools[0.8] = 1
        drill_sizes = [0.8]

    for size in drill_sizes:
        lines.append(f"T{tools[size]}C{size:.4f}")

    lines.append("%")
    lines.append("M72")

    # ── Drill hits ──────────────────────────────────────────────────────────
    grid_x = 0.0
    grid_y = 0.0
    row_height = 15.0
    col_width = 20.0
    max_cols = 4

    for idx, comp in enumerate(components):
        col = idx % max_cols
        row = idx // max_cols
        cx = grid_x + col * col_width
        cy = grid_y - row * row_height

        pads = _get_pads(comp.get("footprint"))
        for pad in pads:
            if pad["shape"] == "circle":
                d = pad.get("d", pad.get("w", 1.0))
            else:
                d = min(pad["w"], pad["h"]) * 0.5

            t = tools.get(d, 1)
            count = pad.get("count", 1)
            pitch = pad.get("pitch", 0)
            side = pad.get("side", "")

            if count > 1:
                for i in range(count):
                    if side in ("left", "right"):
                        px = cx + pad["cx"]
                        py = cy + pad["cy"] + (i - (count - 1) / 2) * pitch
                    else:
                        px = cx + pad["cx"] + (i - (count - 1) / 2) * pitch
                        py = cy + pad["cy"]
                    lines.append(f"T{t}")
                    lines.append(f"X{px:.4f}Y{py:.4f}")
            else:
                px = cx + pad["cx"]
                py = cy + pad["cy"]
                lines.append(f"T{t}")
                lines.append(f"X{px:.4f}Y{py:.4f}")

    # ── Footer ──────────────────────────────────────────────────────────────
    lines.append("M30")

    drill_content = "\n".join(lines)
    return {
        "drill_content": drill_content,
        "filename": f"{safe_name}.drl",
    }


def _safe_filename(name: str) -> str:
    """Convert a title to a safe filename."""
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in name)
    return safe.strip("_") or "circuit"

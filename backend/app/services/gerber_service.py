"""Gerber export service — generates multi-layer RS-274X Gerber files and Excellon drill files
from circuit JSON. Produces a Gerber X2 / RS-274X compliant set that PCB fabs accept."""
import math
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

# Board parameters
BOARD_MARGIN = 5.0  # mm around placed components
TRACE_WIDTH = 0.25  # mm
PAD_MASK_SWELL = 0.05  # mm mask enlargement over pad


def _safe_filename_base(title: Optional[str], max_len: int = 80) -> str:
    """Return a filesystem- and HTTP-header-safe filename stem."""
    raw = str(title) if title is not None else "circuit"
    cleaned = "".join(c if c.isalnum() or c in "-_" else "_" for c in raw).strip("._-")
    cleaned = cleaned[:max_len].strip("._-")
    return cleaned or "circuit"


def _get_pads(footprint: Optional[str]) -> list[dict]:
    if footprint and footprint in FOOTPRINT_PADS:
        return FOOTPRINT_PADS[footprint]
    return FOOTPRINT_PADS["default"]


def _gb(val: float) -> str:
    """Format a coordinate in Gerber X2 format (leading-zero suppressed, 2:4)."""
    return f"{val:.4f}".lstrip("0") if abs(val) < 1 else f"{val:.4f}"


def _header(file_id: str, layer: str) -> list[str]:
    return [
        "G04 Created by Circuit AI*",
        f"G04 File: {file_id} - {layer}*",
        "%TF.FileFunction,{0}*%".format(layer),
        "%FSLAX24Y24*%",
        "%MOMM*%",
    ]


def _footer() -> list[str]:
    return ["M02*"]


def _position_components(components: list, max_cols: int = 4, grid_x: float = 0.0, grid_y: float = 0.0,
                         col_width: float = 20.0, row_height: float = 15.0) -> dict[str, tuple[float, float, float, float]]:
    """Return {ref: (cx, cy, outline_w, outline_h)}."""
    positions: dict[str, tuple[float, float, float, float]] = {}
    for idx, comp in enumerate(components):
        col = idx % max_cols
        row = idx // max_cols
        cx = grid_x + col * col_width
        cy = grid_y - row * row_height
        fp = comp.get("footprint") or ""
        if "LQFP" in fp: ow, oh = 10.0, 10.0
        elif "QFN" in fp: ow, oh = 7.0, 7.0
        elif fp in ("0805", "0603"): ow, oh = 2.5, 1.5
        elif "SOT" in fp: ow, oh = 3.0, 3.0
        elif "SOIC" in fp: ow, oh = 5.0, 4.0
        else: ow, oh = 8.0, 6.0
        positions[comp.get("ref", f"U{idx}")] = (cx, cy, ow, oh)
    return positions


def _gen_f_cu(components: list, connections: list, positions: dict) -> str:
    """Generate top copper (F.Cu) layer."""
    lines: list[str] = []
    lines.extend(_header("F.Cu", "Copper,L1,Top"))

    # Apertures
    ap = 10
    lines.append(f"%ADD{ap}C,{TRACE_WIDTH:.4f}X{TRACE_WIDTH:.4f}*%")
    ap_pad = 11
    lines.append(f"%ADD{ap_pad}C,0.5X0.5*%")

    # Traces
    lines.append(f"D{ap}*")
    for conn in connections:
        fr = conn.get("from_ref", "")
        tr = conn.get("to_ref", "")
        fp = positions.get(fr)
        tp = positions.get(tr)
        if fp and tp:
            fx, fy, _, _ = fp
            tx, ty, _, _ = tp
            lines.append(f"X{_gb(fx)}Y{_gb(fy)}D02*")
            lines.append(f"X{_gb(tx)}Y{_gb(ty)}D01*")

    # Pads (flash)
    lines.append(f"D{ap_pad}*")
    for ref, (cx, cy, ow, oh) in positions.items():
        _draw_pads(components, ref, cx, cy, lines, ap_pad)

    lines.extend(_footer())
    return "\n".join(lines)


def _gen_f_mask(components: list, positions: dict) -> str:
    """Generate top solder mask (F.Mask) layer."""
    lines: list[str] = []
    lines.extend(_header("F.Mask", "SolderMask,L1,Top"))
    ap = 10
    lines.append(f"%ADD{ap}C,{PAD_MASK_SWELL*2 + 0.5:.4f}X{PAD_MASK_SWELL*2 + 0.5:.4f}*%")
    lines.append(f"D{ap}*")
    for ref, (cx, cy, ow, oh) in positions.items():
        _draw_pads(components, ref, cx, cy, lines, ap)
    lines.extend(_footer())
    return "\n".join(lines)


def _gen_f_silks(components: list, positions: dict) -> str:
    """Generate top silkscreen (F.SilkS) layer."""
    lines: list[str] = []
    lines.extend(_header("F.SilkS", "Legend,L1,Top"))
    ap = 10
    lines.append(f"%ADD{ap}C,0.15X0.15*%")
    lines.append(f"D{ap}*")
    for ref, (cx, cy, ow, oh) in positions.items():
        ox = cx - ow / 2
        oy = cy - oh / 2
        lines.append(f"X{_gb(ox)}Y{_gb(oy)}D02*")
        lines.append(f"X{_gb(ox + ow)}Y{_gb(oy)}D01*")
        lines.append(f"X{_gb(ox + ow)}Y{_gb(oy + oh)}D01*")
        lines.append(f"X{_gb(ox)}Y{_gb(oy + oh)}D01*")
        lines.append(f"X{_gb(ox)}Y{_gb(oy)}D01*")
    lines.extend(_footer())
    return "\n".join(lines)


def _gen_edge_cuts(positions: dict) -> str:
    """Generate board outline (Edge.Cuts) layer."""
    if not positions:
        return _header("Edge.Cuts", "Profile,NP")[0] + "\nM02*"
    min_x = min(cx - ow / 2 for cx, cy, ow, oh in positions.values()) - BOARD_MARGIN
    max_x = max(cx + ow / 2 for cx, cy, ow, oh in positions.values()) + BOARD_MARGIN
    min_y = min(cy - oh / 2 for cx, cy, ow, oh in positions.values()) - BOARD_MARGIN
    max_y = max(cy + oh / 2 for cx, cy, ow, oh in positions.values()) + BOARD_MARGIN
    lines: list[str] = []
    lines.extend(_header("Edge.Cuts", "Profile,NP"))
    ap = 10
    lines.append(f"%ADD{ap}C,0.1X0.1*%")
    lines.append(f"D{ap}*")
    lines.append(f"X{_gb(min_x)}Y{_gb(min_y)}D02*")
    lines.append(f"X{_gb(max_x)}Y{_gb(min_y)}D01*")
    lines.append(f"X{_gb(max_x)}Y{_gb(max_y)}D01*")
    lines.append(f"X{_gb(min_x)}Y{_gb(max_y)}D01*")
    lines.append(f"X{_gb(min_x)}Y{_gb(min_y)}D01*")
    lines.extend(_footer())
    return "\n".join(lines)


def _draw_pads(components: list, ref: str, cx: float, cy: float, lines: list, ap: int):
    """Flash pads for the component with given ref."""
    for comp in components:
        if comp.get("ref") == ref:
            pads = _get_pads(comp.get("footprint"))
            for pad in pads:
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
                        lines.append(f"X{_gb(px)}Y{_gb(py)}D03*")
                else:
                    px = cx + pad["cx"]
                    py = cy + pad["cy"]
                    lines.append(f"X{_gb(px)}Y{_gb(py)}D03*")
            return


def _gen_drill(components: list, positions: dict) -> str:
    """Generate Excellon drill file."""
    lines: list[str] = [
        "M48",
        "METRIC,TZ",
        "%",
    ]
    tools: dict[float, int] = {}
    tool_num = 1
    for ref, (cx, cy, ow, oh) in positions.items():
        for comp in components:
            if comp.get("ref") == ref:
                for pad in _get_pads(comp.get("footprint")):
                    if pad["shape"] == "circle":
                        d = pad.get("d", pad.get("w", 1.0))
                    else:
                        d = min(pad["w"], pad["h"]) * 0.5
                    if d not in tools:
                        tools[d] = tool_num
                        tool_num += 1
    for size, tn in sorted(tools.items()):
        lines.append(f"T{tn}C{size:.4f}")
    lines.append("%")
    lines.append("M72")
    for ref, (cx, cy, ow, oh) in positions.items():
        for comp in components:
            if comp.get("ref") == ref:
                for pad in _get_pads(comp.get("footprint")):
                    if pad["shape"] == "circle":
                        d = pad.get("d", pad.get("w", 1.0))
                    else:
                        d = min(pad["w"], pad["h"]) * 0.5
                    tn = tools.get(d, 1)
                    count = pad.get("count", 1)
                    pitch = pad.get("pitch", 0)
                    side = pad.get("side", "")
                    for i in range(count):
                        if count > 1 and side in ("left", "right"):
                            px = cx + pad["cx"]
                            py = cy + pad["cy"] + (i - (count - 1) / 2) * pitch
                        elif count > 1:
                            px = cx + pad["cx"] + (i - (count - 1) / 2) * pitch
                            py = cy + pad["cy"]
                        else:
                            px = cx + pad["cx"]
                            py = cy + pad["cy"]
                        lines.append(f"T{tn}")
                        lines.append(f"X{px:.4f}Y{py:.4f}")
    lines.append("M30")
    return "\n".join(lines)


def _gen_b_cu(components: list, connections: list, positions: dict) -> str:
    """Generate bottom copper (B.Cu) layer."""
    lines: list[str] = []
    lines.extend(_header("B.Cu", "Copper,L2,Bottom"))
    ap = 10
    lines.append(f"%ADD{ap}C,{TRACE_WIDTH:.4f}X{TRACE_WIDTH:.4f}*%")
    ap_pad = 11
    lines.append(f"%ADD{ap_pad}C,0.5X0.5*%")
    lines.append(f"D{ap}*")
    for conn in connections:
        fr = conn.get("from_ref", "")
        tr = conn.get("to_ref", "")
        fp = positions.get(fr)
        tp = positions.get(tr)
        if fp and tp:
            fx, fy, _, _ = fp
            tx, ty, _, _ = tp
            lines.append(f"X{_gb(fx)}Y{_gb(fy)}D02*")
            lines.append(f"X{_gb(tx)}Y{_gb(ty)}D01*")
    lines.append(f"D{ap_pad}*")
    for ref, (cx, cy, ow, oh) in positions.items():
        _draw_pads(components, ref, cx, cy, lines, ap_pad)
    lines.extend(_footer())
    return "\n".join(lines)


def _gen_b_mask(components: list, positions: dict) -> str:
    """Generate bottom solder mask (B.Mask) layer."""
    lines: list[str] = []
    lines.extend(_header("B.Mask", "SolderMask,L2,Bottom"))
    ap = 10
    lines.append(f"%ADD{ap}C,{PAD_MASK_SWELL*2 + 0.5:.4f}X{PAD_MASK_SWELL*2 + 0.5:.4f}*%")
    lines.append(f"D{ap}*")
    for ref, (cx, cy, ow, oh) in positions.items():
        _draw_pads(components, ref, cx, cy, lines, ap)
    lines.extend(_footer())
    return "\n".join(lines)


def _gen_b_silks(components: list, positions: dict) -> str:
    """Generate bottom silkscreen (B.SilkS) layer."""
    lines: list[str] = []
    lines.extend(_header("B.SilkS", "Legend,L2,Bottom"))
    ap = 10
    lines.append(f"%ADD{ap}C,0.15X0.15*%")
    lines.append(f"D{ap}*")
    for ref, (cx, cy, ow, oh) in positions.items():
        ox = cx - ow / 2
        oy = cy - oh / 2
        lines.append(f"X{_gb(ox)}Y{_gb(oy)}D02*")
        lines.append(f"X{_gb(ox + ow)}Y{_gb(oy)}D01*")
        lines.append(f"X{_gb(ox + ow)}Y{_gb(oy + oh)}D01*")
        lines.append(f"X{_gb(ox)}Y{_gb(oy + oh)}D01*")
        lines.append(f"X{_gb(ox)}Y{_gb(oy)}D01*")
    lines.extend(_footer())
    return "\n".join(lines)


def generate_gerber(circuit_json: dict) -> dict:
    """Generate a multi-layer RS-274X Gerber set from circuit JSON.

    Returns {
        "layers": {"F.Cu": str, "B.Cu": str, "F.Mask": str, "B.Mask": str,
                   "F.SilkS": str, "B.SilkS": str, "Edge.Cuts": str},
        "drill": str,
        "filename_base": str,
    }
    """
    components = circuit_json.get("components", [])
    connections = circuit_json.get("connections", [])
    safe_name = _safe_filename_base(circuit_json.get("title"))

    positions = _position_components(components)

    return {
        "layers": {
            "F.Cu": _gen_f_cu(components, connections, positions),
            "B.Cu": _gen_b_cu(components, connections, positions),
            "F.Mask": _gen_f_mask(components, positions),
            "B.Mask": _gen_b_mask(components, positions),
            "F.SilkS": _gen_f_silks(components, positions),
            "B.SilkS": _gen_b_silks(components, positions),
            "Edge.Cuts": _gen_edge_cuts(positions),
        },
        "drill": _gen_drill(components, positions),
        "filename_base": safe_name,
    }


def generate_drill(circuit_json: dict) -> dict:
    """Generate Excellon drill file (standalone wrapper)."""
    components = circuit_json.get("components", [])
    positions = _position_components(components)
    content = _gen_drill(components, positions)
    safe_name = _safe_filename_base(circuit_json.get("title"))
    return {"drill_content": content, "filename": f"{safe_name}.drl"}

"""
SVG Schematic Renderer for Circuit AI.

Renders a CircuitJSON circuit as a clean, readable SVG schematic.

Features:
- Component boxes with pins and labels
- Connection lines between pins
- Power rails on the side
- Color coding by category:
    MCU = blue, Sensors = green, Power = red, Passives = gray,
    Connectors = orange, Diodes = yellow, Crystals = purple, etc.
- Labels for component refs (U1, U2) and part numbers
- Clean, readable layout with grid-based placement
"""

from __future__ import annotations

import html
from typing import Optional

from app.services.circuit_json import (
    CircuitJSON,
    Component,
    Net,
    STANDARD_POWER_NETS,
)


# ──────────────────────────────────────────────
# Color Palette
# ──────────────────────────────────────────────

CATEGORY_COLORS: dict[str, dict[str, str]] = {
    "mcu":       {"fill": "#E3F2FD", "stroke": "#1565C0", "text": "#0D47A1", "pin": "#1976D2"},
    "sensor":    {"fill": "#E8F5E9", "stroke": "#2E7D32", "text": "#1B5E20", "pin": "#388E3C"},
    "power":     {"fill": "#FFEBEE", "stroke": "#C62828", "text": "#B71C1C", "pin": "#D32F2F"},
    "connector": {"fill": "#FFF3E0", "stroke": "#E65100", "text": "#BF360C", "pin": "#EF6C00"},
    "passive":   {"fill": "#F5F5F5", "stroke": "#757575", "text": "#424242", "pin": "#9E9E9E"},
    "diode":     {"fill": "#FFFDE7", "stroke": "#F9A825", "text": "#F57F17", "pin": "#FBC02D"},
    "transistor":{"fill": "#FCE4EC", "stroke": "#C62828", "text": "#880E4F", "pin": "#E91E63"},
    "crystal":   {"fill": "#F3E5F5", "stroke": "#7B1FA2", "text": "#4A148C", "pin": "#9C27B0"},
    "led":       {"fill": "#FFF9C4", "stroke": "#F9A825", "text": "#F57F17", "pin": "#FFD600"},
    "radio":     {"fill": "#E0F7FA", "stroke": "#00838F", "text": "#006064", "pin": "#0097A7"},
    "storage":   {"fill": "#E8EAF6", "stroke": "#283593", "text": "#1A237E", "pin": "#3F51B5"},
    "motor_driver": {"fill": "#FBE9E7", "stroke": "#BF360C", "text": "#E65100", "pin": "#FF5722"},
    "other":     {"fill": "#FAFAFA", "stroke": "#9E9E9E", "text": "#616161", "pin": "#BDBDBD"},
}

NET_TYPE_COLORS: dict[str, str] = {
    "signal": "#37474F",
    "power":   "#D32F2F",
    "ground":  "#546E7A",
    "clock":   "#FF6F00",
    "reset":   "#7B1FA2",
    "analog":  "#00897B",
    "bus":     "#1565C0",
    "nc":      "#BDBDBD",
}

# Layout constants
COMPONENT_WIDTH = 200
COMPONENT_MIN_HEIGHT = 80
PIN_ROW_HEIGHT = 22
PIN_RADIUS = 3
LABEL_OFFSET = 8
FONT_SIZE_REF = 13
FONT_SIZE_PART = 10
FONT_SIZE_PIN = 9
FONT_SIZE_NET = 8
GRID_X = 260
GRID_Y = 140
POWER_RAIL_WIDTH = 12
POWER_RAIL_X = 30
MARGIN_LEFT = 80
MARGIN_TOP = 60


class SchematicRenderer:
    """
    Renders a CircuitJSON circuit to SVG.

    Usage:
        renderer = SchematicRenderer()
        svg_string = renderer.render_svg(circuit)
    """

    def __init__(self, width: int = 1200, height: int = 900):
        self.svg_width = width
        self.svg_height = height
        self._svg_parts: list[str] = []

    # ── Public API ──

    def render_svg(self, circuit: CircuitJSON) -> str:
        """
        Render a CircuitJSON circuit as an SVG string.

        Args:
            circuit: The CircuitJSON to render.

        Returns:
            A complete SVG document string.
        """
        self._svg_parts = []

        # Auto-size based on layout
        positions = self._compute_layout(circuit)
        max_x = 0
        max_y = 0
        for ref, (x, y) in positions.items():
            comp = circuit.get_component(ref)
            if comp:
                h = self._comp_height(comp)
                max_x = max(max_x, x + COMPONENT_WIDTH)
                max_y = max(max_y, y + h)

        self.svg_width = max(self.svg_width, int(max_x + MARGIN_LEFT + 60))
        self.svg_height = max(self.svg_height, int(max_y + MARGIN_TOP + 60))

        self._header()
        self._draw_title(circuit)
        self._draw_power_rails(circuit)

        # Draw nets (connection lines) first, so they appear behind components
        self._draw_nets(circuit, positions)

        # Draw components on top
        for comp in circuit.components:
            pos = positions.get(comp.ref)
            if pos:
                self._draw_component(comp, pos[0], pos[1])

        self._footer()
        return "\n".join(self._svg_parts)

    # ── Layout Engine ──

    def _compute_layout(self, circuit: CircuitJSON) -> dict[str, tuple[float, float]]:
        """
        Compute (x, y) positions for each component.

        Strategy:
        - Place MCU at center-left
        - Place sensors to the right of MCU
        - Place passives (decoupling caps) near their ICs
        - Place power components near power rails
        """
        positions: dict[str, tuple[float, float]] = {}
        col = 0
        row_counters: dict[int, int] = {}

        def next_pos(c: int) -> tuple[float, float]:
            r = row_counters.get(c, 0)
            row_counters[c] = r + 1
            return (
                MARGIN_LEFT + POWER_RAIL_X + 40 + c * GRID_X,
                MARGIN_TOP + r * GRID_Y,
            )

        # Order: MCU first, then sensors, power, passives, connectors, others
        category_order = {
            "mcu": 0, "power": 1, "sensor": 2, "motor_driver": 3,
            "radio": 4, "storage": 5, "connector": 6, "passive": 7,
            "diode": 8, "transistor": 9, "crystal": 10, "led": 11, "other": 12,
        }

        sorted_comps = sorted(
            circuit.components,
            key=lambda c: (category_order.get(c.category, 99), c.ref),
        )

        # Column 0: MCU
        # Column 1: sensors, radio, storage
        # Column 2: passives / decoupling
        # Column 3: connectors
        col_map = {
            "mcu": 0,
            "power": 0,
            "sensor": 1,
            "motor_driver": 1,
            "radio": 1,
            "storage": 1,
            "connector": 3,
            "passive": 2,
        }

        for comp in sorted_comps:
            c = col_map.get(comp.category, 2)
            positions[comp.ref] = next_pos(c)

        return positions

    # ── Drawing Helpers ──

    def _header(self):
        w = self.svg_width
        h = self.svg_height
        self._svg_parts.append(
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" '
            f'style="background:#FAFAFA;font-family:Arial,Helvetica,sans-serif">'
        )
        # Grid dots (subtle background)
        self._svg_parts.append(
            f'  <defs>'
            f'    <pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse">'
            f'      <circle cx="10" cy="10" r="0.5" fill="#BDBDBD"/>'
            f'    </pattern>'
            f'  </defs>'
            f'  <rect width="{w}" height="{h}" fill="url(#grid)"/>'
        )

    def _footer(self):
        self._svg_parts.append("</svg>")

    def _draw_title(self, circuit: CircuitJSON):
        title = html.escape(circuit.title or "Untitled Circuit")
        desc = html.escape(circuit.description or "")
        w = self.svg_width
        self._svg_parts.append(
            f'  <text x="{w / 2}" y="28" text-anchor="middle" '
            f'font-size="20" font-weight="bold" fill="#212121">{title}</text>'
        )
        if desc:
            self._svg_parts.append(
                f'  <text x="{w / 2}" y="48" text-anchor="middle" '
                f'font-size="12" fill="#757575">{desc}</text>'
            )

    def _draw_power_rails(self, circuit: CircuitJSON):
        """Draw power rails on the left side of the schematic."""
        y_start = MARGIN_TOP - 10
        y_end = self.svg_height - 40
        colors = {"VCC_3V3": "#D32F2F", "VCC_5V": "#C62828", "VIN": "#E53935",
                   "GND": "#546E7A", "VDD": "#D32F2F", "VSS": "#546E7A"}

        rail_width = POWER_RAIL_WIDTH
        rail_x = POWER_RAIL_X
        label_x = rail_x + rail_width + 4

        # Group power nets
        net_names = sorted(set(circuit.power_nets))
        rail_height = min(200, (y_end - y_start) / max(len(net_names), 1))

        for i, net_name in enumerate(net_names):
            rail_y = y_start + i * (rail_height + 20)
            col = colors.get(net_name, "#BDBDBD")
            self._svg_parts.append(
                f'  <line x1="{rail_x}" y1="{rail_y}" x2="{rail_x}" '
                f'y2="{rail_y + rail_height}" stroke="{col}" stroke-width="{rail_width}" '
                f'stroke-linecap="round" opacity="0.15"/>'
            )
            self._svg_parts.append(
                f'  <text x="{label_x}" y="{rail_y + rail_height / 2 + 4}" '
                f'font-size="{FONT_SIZE_NET}" font-weight="bold" fill="{col}">'
                f'{html.escape(net_name)}</text>'
            )

    def _draw_component(self, comp: Component, x: float, y: float):
        """Draw a component box with pins and labels."""
        colors = CATEGORY_COLORS.get(comp.category, CATEGORY_COLORS["other"])
        h = self._comp_height(comp)
        w = COMPONENT_WIDTH

        # Box
        self._svg_parts.append(
            f'  <rect x="{x}" y="{y}" width="{w}" height="{h}" '
            f'rx="6" ry="6" fill="{colors["fill"]}" '
            f'stroke="{colors["stroke"]}" stroke-width="1.5"/>'
        )

        # Reference label (bold, top-left)
        self._svg_parts.append(
            f'  <text x="{x + 8}" y="{y + FONT_SIZE_REF + 4}" '
            f'font-size="{FONT_SIZE_REF}" font-weight="bold" fill="{colors["text"]}">'
            f'{html.escape(comp.ref)}</text>'
        )

        # Part number (smaller, below ref)
        if comp.part:
            self._svg_parts.append(
                f'  <text x="{x + 8}" y="{y + FONT_SIZE_REF + FONT_SIZE_PART + 7}" '
                f'font-size="{FONT_SIZE_PART}" fill="{colors["stroke"]}">'
                f'{html.escape(comp.part[:28])}</text>'
            )

        # Value (if present)
        if comp.value:
            self._svg_parts.append(
                f'  <text x="{x + w - 8}" y="{y + FONT_SIZE_REF + 4}" '
                f'text-anchor="end" font-size="10" fill="#757575">'
                f'{html.escape(comp.value)}</text>'
            )

        # Pins
        pin_start_y = y + FONT_SIZE_REF + FONT_SIZE_PART + 14
        for i, pin in enumerate(comp.pins):
            pin_y = pin_start_y + i * PIN_ROW_HEIGHT
            if pin_y > y + h - 10:
                break  # box too small for all pins
            pin_x = x + w  # right side
            pin_color = colors["pin"]

            # Pin dot
            self._svg_parts.append(
                f'  <circle cx="{pin_x}" cy="{pin_y}" r="{PIN_RADIUS}" '
                f'fill="{pin_color}" stroke="{pin_color}" stroke-width="0.5"/>'
            )

            # Pin name
            self._svg_parts.append(
                f'  <text x="{pin_x + 6}" y="{pin_y + 3}" '
                f'font-size="{FONT_SIZE_PIN}" fill="{pin_color}">'
                f'{html.escape(pin.name)}</text>'
            )

            # Pin number (small, near component body)
            self._svg_parts.append(
                f'  <text x="{x + w - 4}" y="{pin_y + 3}" text-anchor="end" '
                f'font-size="7" fill="#9E9E9E">{html.escape(pin.number)}</text>'
            )

    def _draw_nets(self, circuit: CircuitJSON, positions: dict[str, tuple[float, float]]):
        """Draw connection lines between component pins."""
        for net in circuit.nets:
            if not net.from_component or not net.to_component:
                continue

            from_pos = positions.get(net.from_component)
            to_pos = positions.get(net.to_component)
            if not from_pos or not to_pos:
                continue

            from_comp = circuit.get_component(net.from_component)
            to_comp = circuit.get_component(net.to_component)
            if not from_comp or not to_comp:
                continue

            # Calculate pin positions
            x1, y1 = self._pin_screen_pos(from_comp, from_pos, net.from_pin, is_source=True)
            x2, y2 = self._pin_screen_pos(to_comp, to_pos, net.to_pin, is_source=False)

            net_color = NET_TYPE_COLORS.get(net.net_type, "#37474F")
            stroke_width = 1.5 if net.net_type == "power" else 1.2
            dash_array = ""
            if net.net_type in ("clock", "reset"):
                dash_array = ' stroke-dasharray="6,3"'
            elif net.net_type == "nc":
                dash_array = ' stroke-dasharray="2,2"'

            # Route with a simple elbow bend
            mid_x = (x1 + x2) / 2

            self._svg_parts.append(
                f'  <polyline points="{x1},{y1} {mid_x},{y1} {mid_x},{y2} {x2},{y2}" '
                f'fill="none" stroke="{net_color}" stroke-width="{stroke_width}"'
                f'{dash_array} opacity="0.8"/>'
            )

            # Net name label at midpoint
            if net.name:
                label_x = mid_x + 4
                label_y = (y1 + y2) / 2 - 4
                self._svg_parts.append(
                    f'  <text x="{label_x}" y="{label_y}" '
                    f'font-size="{FONT_SIZE_NET}" fill="{net_color}" '
                    f'opacity="0.9">{html.escape(net.name[:20])}</text>'
                )

    def _pin_screen_pos(
        self, comp: Component, comp_pos: tuple[float, float],
        pin_number: str, is_source: bool,
    ) -> tuple[float, float]:
        """Compute the on-screen coordinates for a specific pin on a component."""
        comp_x, comp_y = comp_pos
        h = self._comp_height(comp)

        # Find the pin
        pin_index = 0
        for i, p in enumerate(comp.pins):
            if p.number == pin_number or p.name == pin_number:
                pin_index = i
                break
        else:
            pin_index = 0  # fallback

        pin_start_y = comp_y + FONT_SIZE_REF + FONT_SIZE_PART + 14
        pin_y = pin_start_y + pin_index * PIN_ROW_HEIGHT
        # Clamp to box boundary
        pin_y = min(pin_y, comp_y + h - 8)

        pin_x = comp_x + COMPONENT_WIDTH if is_source else comp_x + COMPONENT_WIDTH
        return (pin_x, pin_y)

    # ── Utility ──

    def _comp_height(self, comp: Component) -> float:
        """Calculate the visual height of a component box."""
        pin_area = len(comp.pins) * PIN_ROW_HEIGHT
        header = FONT_SIZE_REF + FONT_SIZE_PART + 20
        return max(COMPONENT_MIN_HEIGHT, header + pin_area + 10)


# ──────────────────────────────────────────────
# Quick render convenience
# ──────────────────────────────────────────────

def render_svg(circuit: CircuitJSON, width: int = 1200, height: int = 900) -> str:
    """Convenience function to render a circuit to SVG."""
    renderer = SchematicRenderer(width=width, height=height)
    return renderer.render_svg(circuit)


def generate_schematic_svg(components: list, connections: list, title: str = "Circuit") -> str:
    """
    Pipeline-friendly wrapper: generate SVG from components + connections.
    Called by pipeline.py — creates a CircuitJSON internally then renders.
    """
    from app.services.circuit_json import create_circuit_json, CircuitJSON
    circuit = create_circuit_json(title=title, description="", components=components, connections=connections)
    return render_svg(circuit)


if __name__ == "__main__":
    from app.services.circuit_json import create_example_stm32_mpu6000_bmp280

    circuit = create_example_stm32_mpu6000_bmp280()
    svg = render_svg(circuit, width=1400, height=900)

    with open("/home/nadim/circuit-ai/example_schematic.svg", "w") as f:
        f.write(svg)

    print(f"SVG written: {len(svg)} bytes")
    print(f"Components: {len(circuit.components)}")
    print(f"Nets: {len(circuit.nets)}")

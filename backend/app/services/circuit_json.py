"""
Circuit JSON Standard — Internal hardware language for circuits.

This module defines the CircuitJSON class, a comprehensive intermediate
representation for electronic circuits used throughout the Circuit AI
pipeline. It supports:

- Components with ref, part, category, pins, footprint, specs
- Nets with from_component, from_pin, to_component, to_pin, signal, type
- Power nets: VCC_3V3, VCC_5V, GND, VIN
- Validation: floating pins, voltage mismatches, missing power
- Serialization: to_dict() / from_dict()
- Example circuit generator: STM32 + MPU6000 + BMP280
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


# ──────────────────────────────────────────────
# Enumerations
# ──────────────────────────────────────────────

class NetType(Enum):
    """Classification of electrical nets."""
    SIGNAL = "signal"
    POWER = "power"
    GROUND = "ground"
    CLOCK = "clock"
    RESET = "reset"
    ANALOG = "analog"
    BUS = "bus"
    NC = "nc"  # no-connect


class ComponentCategory(Enum):
    """High-level grouping for schematic rendering and BOM generation."""
    MCU = "mcu"
    SENSOR = "sensor"
    POWER = "power"
    CONNECTOR = "connector"
    PASSIVE = "passive"
    DIODE = "diode"
    TRANSISTOR = "transistor"
    CRYSTAL = "crystal"
    LED = "led"
    RADIO = "radio"
    STORAGE = "storage"
    MOTOR_DRIVER = "motor_driver"
    OTHER = "other"


# ──────────────────────────────────────────────
# Data Classes
# ──────────────────────────────────────────────

@dataclass
class Pin:
    """A single pin on a component."""
    number: str
    name: str
    direction: str = "io"       # "in", "out", "io", "pwr_in", "pwr_out", "passive"
    voltage: Optional[float] = None  # expected voltage on this pin

    def to_dict(self) -> dict:
        d: dict[str, Any] = {"number": self.number, "name": self.name, "direction": self.direction}
        if self.voltage is not None:
            d["voltage"] = self.voltage
        return d

    @classmethod
    def from_dict(cls, data: dict) -> Pin:
        return cls(**{k: v for k, v in data.items() if k in Pin.__dataclass_fields__})


@dataclass
class Component:
    """
    A single component in the circuit.

    Fields:
        ref:          Unique reference designator (e.g. "U1", "R3")
        part:         Part number / name (e.g. "STM32F405RGT6")
        category:     ComponentCategory value
        pins:         List of Pin objects
        footprint:    PCB footprint string
        specs:        Arbitrary key-value metadata
        description:  Human-readable description
        value:        Nominal value (e.g. "10kΩ", "100nF")
    """
    ref: str
    part: str = ""
    category: str = "other"
    pins: list[Pin] = field(default_factory=list)
    footprint: str = ""
    specs: dict[str, Any] = field(default_factory=dict)
    description: str = ""
    value: str = ""

    def to_dict(self) -> dict:
        d: dict[str, Any] = {
            "ref": self.ref,
            "category": self.category.value if isinstance(self.category, Enum) else str(self.category),
            "pins": [p.to_dict() for p in self.pins],
            "specs": self.specs,
        }
        if self.part:
            d["part"] = self.part
        if self.footprint:
            d["footprint"] = self.footprint
        if self.description:
            d["description"] = self.description
        if self.value:
            d["value"] = self.value
        return d

    @classmethod
    def from_dict(cls, data: dict) -> Component:
        pins = [Pin.from_dict(p) for p in data.get("pins", [])]
        return cls(
            ref=data["ref"],
            part=data.get("part", ""),
            category=data.get("category", "other"),
            pins=pins,
            footprint=data.get("footprint", ""),
            specs=data.get("specs", {}),
            description=data.get("description", ""),
            value=data.get("value", ""),
        )


@dataclass
class Net:
    """
    A single electrical connection (net).

    Fields:
        name:            Net label (e.g. "SPI1_SCK", "VCC_3V3")
        from_component:  Ref of source component
        from_pin:        Pin number/name on source
        to_component:    Ref of destination component
        to_pin:          Pin number/name on destination
        signal:          Signal/function name (e.g. "SPI1_SCK")
        net_type:        NetType value
        voltage:         Nominal voltage for power nets
    """
    name: str
    from_component: str = ""
    from_pin: str = ""
    to_component: str = ""
    to_pin: str = ""
    signal: str = ""
    net_type: str = "signal"
    voltage: Optional[float] = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "name": self.name,
            "net_type": self.net_type.value if isinstance(self.net_type, Enum) else str(self.net_type),
        }
        if self.from_component:
            d["from_component"] = self.from_component
            d["from_pin"] = self.from_pin
        if self.to_component:
            d["to_component"] = self.to_component
            d["to_pin"] = self.to_pin
        if self.signal:
            d["signal"] = self.signal
        if self.voltage is not None:
            d["voltage"] = self.voltage
        return d

    @classmethod
    def from_dict(cls, data: dict) -> Net:
        return cls(**{k: v for k, v in data.items() if k in Net.__dataclass_fields__})


# Standard power net names
STANDARD_POWER_NETS = {
    "VCC_3V3": {"voltage": 3.3, "net_type": "power"},
    "VCC_5V": {"voltage": 5.0, "net_type": "power"},
    "VIN": {"voltage": 5.0, "net_type": "power"},
    "GND": {"voltage": 0.0, "net_type": "ground"},
    "VDD": {"voltage": 3.3, "net_type": "power"},
    "VDDA": {"voltage": 3.3, "net_type": "power"},
    "VSS": {"voltage": 0.0, "net_type": "ground"},
    "VSSA": {"voltage": 0.0, "net_type": "ground"},
    "VBAT": {"voltage": 3.7, "net_type": "power"},
    "VCC_1V8": {"voltage": 1.8, "net_type": "power"},
    "VCC_12V": {"voltage": 12.0, "net_type": "power"},
}


# ──────────────────────────────────────────────
# Validation Result
# ──────────────────────────────────────────────

@dataclass
class ValidationResult:
    """Holds the result of circuit validation."""
    valid: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add_error(self, msg: str):
        self.valid = False
        self.errors.append(msg)

    def add_warning(self, msg: str):
        self.warnings.append(msg)

    def to_dict(self) -> dict:
        return {
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
        }


# ──────────────────────────────────────────────
# CircuitJSON
# ──────────────────────────────────────────────

@dataclass
class CircuitJSON:
    """
    Internal hardware language for circuits — the central data structure
    exchanged between all Circuit AI services.

    Fields:
        title:       Human-readable circuit title
        description: Optional description
        components:  List of Component objects
        nets:        List of Net objects
        power_nets:  List of power net name strings
        metadata:    Arbitrary extra metadata
    """
    title: str = ""
    description: str = ""
    components: list[Component] = field(default_factory=list)
    nets: list[Net] = field(default_factory=list)
    power_nets: list[str] = field(default_factory=lambda: list(STANDARD_POWER_NETS.keys()))
    metadata: dict[str, Any] = field(default_factory=dict)

    # ── Serialization ──

    def to_dict(self) -> dict:
        """Serialize the circuit to a plain dictionary."""
        return {
            "title": self.title,
            "description": self.description,
            "components": [c.to_dict() for c in self.components],
            "nets": [n.to_dict() for n in self.nets],
            "power_nets": self.power_nets,
            "metadata": self.metadata,
        }

    def to_json(self, indent: int = 2) -> str:
        """Serialize the circuit to a JSON string."""
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: dict) -> CircuitJSON:
        """Deserialize from a plain dictionary."""
        components = [Component.from_dict(c) for c in data.get("components", [])]
        nets = [Net.from_dict(n) for n in data.get("nets", [])]
        return cls(
            title=data.get("title", ""),
            description=data.get("description", ""),
            components=components,
            nets=nets,
            power_nets=data.get("power_nets", list(STANDARD_POWER_NETS.keys())),
            metadata=data.get("metadata", {}),
        )

    def merge(self, other: Any) -> None:
        """Merge components and nets from another CircuitJSON into this one."""
        existing_refs = {c.ref for c in self.components}
        for comp in other.components:
            if comp.ref not in existing_refs:
                self.components.append(comp)
                existing_refs.add(comp.ref)
        existing_nets = {n.name for n in self.nets}
        for net in other.nets:
            if net.name not in existing_nets:
                self.nets.append(net)
                existing_nets.add(net.name)

    @classmethod
    def from_json(cls, json_str: str) -> CircuitJSON:
        """Deserialize from a JSON string."""
        return cls.from_dict(json.loads(json_str))

    # ── Lookup helpers ──

    def get_component(self, ref: str) -> Optional[Component]:
        for c in self.components:
            if c.ref == ref:
                return c
        return None

    def get_nets_for_component(self, ref: str) -> list[Net]:
        return [
            n for n in self.nets
            if n.from_component == ref or n.to_component == ref
        ]

    def get_nets_by_type(self, net_type: NetType | str) -> list[Net]:
        t = net_type.value if isinstance(net_type, NetType) else net_type
        return [n for n in self.nets if n.net_type == t]

    def get_power_nets(self) -> list[Net]:
        return self.get_nets_by_type("power") + self.get_nets_by_type("ground")

    # ── Validation ──

    def validate(self) -> ValidationResult:
        """
        Validate the circuit for common issues:

        1. Duplicate component refs
        2. Floating (unconnected) input/output pins
        3. Voltage mismatches on power nets
        4. Missing power nets
        5. Duplicate net names
        6. Nets referencing non-existent components
        """
        vr = ValidationResult()

        # 1. Duplicate refs
        refs = [c.ref for c in self.components]
        seen: dict[str, int] = {}
        for r in refs:
            seen[r] = seen.get(r, 0) + 1
        for r, count in seen.items():
            if count > 1:
                vr.add_error(f"Duplicate component ref: {r} appears {count} times")

        # 2. Floating pins — pins that are not in any net
        component_pin_set: dict[str, set[str]] = {c.ref: {p.number for p in c.pins} for c in self.components}
        connected_pins: dict[str, set[str]] = {c.ref: set() for c in self.components}
        for net in self.nets:
            if net.from_component and net.from_pin:
                connected_pins.setdefault(net.from_component, set()).add(net.from_pin)
            if net.to_component and net.to_pin:
                connected_pins.setdefault(net.to_component, set()).add(net.to_pin)
        for comp in self.components:
            for pin in comp.pins:
                pin_id = pin.number
                if pin_id not in connected_pins.get(comp.ref, set()):
                    if pin.direction in ("in", "pwr_in"):
                        vr.add_warning(
                            f"Floating input pin: {comp.ref}.{pin.name} ({pin_id})"
                        )
                    elif pin.direction == "io":
                        vr.add_warning(
                            f"Unconnected I/O pin: {comp.ref}.{pin.name} ({pin_id})"
                        )

        # 3. Voltage mismatches on power nets
        for net in self.nets:
            if net.net_type in ("power", "ground") and net.voltage is not None:
                standard = STANDARD_POWER_NETS.get(net.name)
                if standard and abs(standard["voltage"] - net.voltage) > 0.1:
                    vr.add_error(
                        f"Voltage mismatch on net '{net.name}': "
                        f"expected {standard['voltage']}V, got {net.voltage}V"
                    )

        # 4. Missing power nets — check that at least one power and one ground net exist
        has_power = any(n.net_type == "power" for n in self.nets)
        has_ground = any(n.net_type == "ground" for n in self.nets)
        if not has_power and not self.power_nets:
            vr.add_warning("No power nets defined in the circuit")
        if not has_ground and not any("GND" in pn or "VSS" in pn for pn in self.power_nets):
            vr.add_warning("No ground nets defined in the circuit")

        # 5. Duplicate net names
        net_names = [n.name for n in self.nets]
        net_seen: dict[str, int] = {}
        for n in net_names:
            net_seen[n] = net_seen.get(n, 0) + 1
        for n, count in net_seen.items():
            if count > 1:
                vr.add_warning(f"Duplicate net name: '{n}' appears {count} times")

        # 6. Nets referencing non-existent components
        ref_set = {c.ref for c in self.components}
        for net in self.nets:
            if net.from_component and net.from_component not in ref_set:
                vr.add_error(f"Net '{net.name}' references unknown component '{net.from_component}'")
            if net.to_component and net.to_component not in ref_set:
                vr.add_error(f"Net '{net.name}' references unknown component '{net.to_component}'")

        return vr


# ──────────────────────────────────────────────
# Example Circuit Generator
# ──────────────────────────────────────────────

def create_example_stm32_mpu6000_bmp280() -> CircuitJSON:
    """
    Create an example circuit: STM32F405 + MPU6000 (IMU) + BMP280 (barometer)

    This demonstrates the full CircuitJSON standard with:
    - Components with pins, specs, footprints
    - SPI and I2C bus nets
    - Power rails
    - Validation
    """
    circuit = CircuitJSON(
        title="Flight Controller Core",
        description="STM32F405-based flight controller with MPU6000 IMU and BMP280 barometer",
        metadata={
            "author": "Circuit AI",
            "version": "1.0",
            "revision": "A",
        },
    )

    # ── U1: STM32F405RGT6 MCU ──
    circuit.components.append(Component(
        ref="U1",
        part="STM32F405RGT6",
        category="mcu",
        footprint="LQFP-64",
        description="32-bit ARM Cortex-M4 MCU, 168MHz, 1MB Flash, 192KB RAM",
        specs={
            "core": "Cortex-M4",
            "speed": "168MHz",
            "flash": "1MB",
            "ram": "192KB",
            "peripherals": ["SPI1", "SPI2", "I2C1", "I2C2", "USART1", "USART2", "CAN1", "ADC1", "ADC2", "DAC", "DMA1", "DMA2"],
        },
        pins=[
            Pin("1", "VBAT", "pwr_in", 3.3),
            Pin("7", "NRST", "in", 3.3),
            Pin("10", "PA0", "io", 3.3),
            Pin("11", "PA1", "io", 3.3),
            Pin("12", "PA2", "io", 3.3),
            Pin("13", "PA3", "io", 3.3),
            Pin("14", "PA4_SPI1_NSS", "io", 3.3),
            Pin("15", "PA5_SPI1_SCK", "io", 3.3),
            Pin("16", "PA6_SPI1_MISO", "io", 3.3),
            Pin("17", "PA7_SPI1_MOSI", "io", 3.3),
            Pin("18", "PB0", "io", 3.3),
            Pin("19", "PB1", "io", 3.3),
            Pin("20", "PB2", "io", 3.3),
            Pin("29", "PB10_I2C2_SCL", "io", 3.3),
            Pin("30", "PB11_I2C2_SDA", "io", 3.3),
            Pin("42", "PA8", "io", 3.3),
            Pin("43", "PA9", "io", 3.3),
            Pin("49", "VDD_1", "pwr_in", 3.3),
            Pin("50", "VDD_2", "pwr_in", 3.3),
            Pin("60", "BOOT0", "in", 3.3),
            Pin("63", "VDDA", "pwr_in", 3.3),
            Pin("64", "VSSA", "pwr_in", 0.0),
        ],
    ))

    # ── U2: MPU6000 6-axis IMU ──
    circuit.components.append(Component(
        ref="U2",
        part="MPU-6000",
        category="sensor",
        footprint="QFN-24 (4x4mm)",
        value="MPU-6000",
        description="6-axis IMU: 3-axis gyro + 3-axis accelerometer, 16-bit ADC",
        specs={
            "gyro_range": "±2000°/s",
            "accel_range": "±16g",
            "interface": "SPI",
            "fifo": "1024 bytes",
            "voltage_min": 2.4,
            "voltage_max": 3.6,
        },
        pins=[
            Pin("1", "VDD", "pwr_in", 3.3),
            Pin("8", "SCL_SPC", "in", 3.3),
            Pin("9", "SDA_SDI", "io", 3.3),
            Pin("10", "AD0_SDO", "out", 3.3),
            Pin("11", "CS", "in", 3.3),
            Pin("13", "INT", "out", 3.3),
            Pin("18", "GND", "pwr_in", 0.0),
            Pin("24", "RESV", "nc", None),
        ],
    ))

    # ── U3: BMP280 Barometer ──
    circuit.components.append(Component(
        ref="U3",
        part="BMP280",
        category="sensor",
        footprint="LGA-8 (2x2.5mm)",
        value="BMP280",
        description="Digital barometric pressure sensor, ±1 hPa accuracy",
        specs={
            "pressure_range": "300-1100 hPa",
            "accuracy": "±1 hPa",
            "interface": "I2C",
            "temp_range": "-40 to 85°C",
            "voltage_min": 1.71,
            "voltage_max": 3.6,
        },
        pins=[
            Pin("1", "GND", "pwr_in", 0.0),
            Pin("2", "CSB", "in", 3.3),
            Pin("3", "SDI", "io", 3.3),
            Pin("4", "SCK", "in", 3.3),
            Pin("5", "SDO", "out", 3.3),
            Pin("6", "VDDIO", "pwr_in", 3.3),
            Pin("7", "GND", "pwr_in", 0.0),
            Pin("8", "VDD", "pwr_in", 3.3),
        ],
    ))

    # ── C1: Decoupling capacitor for MCU ──
    circuit.components.append(Component(
        ref="C1",
        part="CL10B104KB8NNNC",
        category="passive",
        footprint="0603",
        value="100nF",
        description="100nF decoupling capacitor for MCU VDD",
        pins=[
            Pin("1", "1", "passive"),
            Pin("2", "2", "passive"),
        ],
    ))

    # ── C2: Decoupling capacitor for IMU ──
    circuit.components.append(Component(
        ref="C2",
        part="CL10B104KB8NNNC",
        category="passive",
        footprint="0603",
        value="100nF",
        description="100nF decoupling capacitor for MPU6000 VDD",
        pins=[
            Pin("1", "1", "passive"),
            Pin("2", "2", "passive"),
        ],
    ))

    # ── C3: Decoupling capacitor for barometer ──
    circuit.components.append(Component(
        ref="C3",
        part="CL10B104KB8NNNC",
        category="passive",
        footprint="0603",
        value="100nF",
        description="100nF decoupling capacitor for BMP280 VDD",
        pins=[
            Pin("1", "1", "passive"),
            Pin("2", "2", "passive"),
        ],
    ))

    # ── Power Rails ──
    circuit.nets.append(Net(
        name="VCC_3V3", net_type="power", voltage=3.3,
    ))
    circuit.nets.append(Net(
        name="GND", net_type="ground", voltage=0.0,
    ))

    # ── SPI1 Bus (MCU ↔ MPU6000) ──
    circuit.nets.append(Net(
        name="SPI1_SCK",
        from_component="U1", from_pin="15",
        to_component="U2", to_pin="8",
        signal="SPI1_SCK", net_type="signal",
    ))
    circuit.nets.append(Net(
        name="SPI1_MOSI",
        from_component="U1", from_pin="17",
        to_component="U2", to_pin="9",
        signal="SPI1_MOSI", net_type="signal",
    ))
    circuit.nets.append(Net(
        name="SPI1_MISO",
        from_component="U1", from_pin="16",
        to_component="U2", to_pin="10",
        signal="SPI1_MISO", net_type="signal",
    ))
    circuit.nets.append(Net(
        name="SPI1_NSS_IMU",
        from_component="U1", from_pin="14",
        to_component="U2", to_pin="11",
        signal="SPI1_NSS_IMU", net_type="signal",
    ))

    # ── I2C2 Bus (MCU ↔ BMP280) ──
    circuit.nets.append(Net(
        name="I2C2_SCL",
        from_component="U1", from_pin="29",
        to_component="U3", to_pin="4",
        signal="I2C2_SCL", net_type="signal",
    ))
    circuit.nets.append(Net(
        name="I2C2_SDA",
        from_component="U1", from_pin="30",
        to_component="U3", to_pin="3",
        signal="I2C2_SDA", net_type="signal",
    ))

    # ── Power Connections ──
    for comp_ref, vdd_pins in [
        ("U1", ["49", "50", "63"]),
        ("U2", ["1"]),
        ("U3", ["6", "8"]),
        ("C1", ["1"]),
        ("C2", ["1"]),
        ("C3", ["1"]),
    ]:
        for pin in vdd_pins:
            circuit.nets.append(Net(
                name="VCC_3V3",
                from_component=comp_ref, from_pin=pin,
                net_type="power", voltage=3.3,
            ))

    for comp_ref, gnd_pins in [
        ("U1", ["64"]),
        ("U2", ["18"]),
        ("U3", ["1", "7"]),
        ("C1", ["2"]),
        ("C2", ["2"]),
        ("C3", ["2"]),
    ]:
        for pin in gnd_pins:
            circuit.nets.append(Net(
                name="GND",
                from_component=comp_ref, from_pin=pin,
                net_type="ground", voltage=0.0,
            ))

    # ── IMU Interrupt ──
    circuit.nets.append(Net(
        name="IMU_INT",
        from_component="U2", from_pin="13",
        to_component="U1", to_pin="10",
        signal="IMU_INT", net_type="signal",
    ))

    # Active power net names
    circuit.power_nets = ["VCC_3V3", "GND"]

    return circuit


# ──────────────────────────────────────────────
# Convenience exports
# ──────────────────────────────────────────────

__all__ = [
    "NetType",
    "ComponentCategory",
    "Pin",
    "Component",
    "Net",
    "CircuitJSON",
    "ValidationResult",
    "STANDARD_POWER_NETS",
    "create_example_stm32_mpu6000_bmp280",
]


# ──────────────────────────────────────────────
# Pipeline Integration Helpers
# ──────────────────────────────────────────────

def create_circuit_json(title: str, description: str, components: list, connections: list) -> CircuitJSON:
    """
    Build a CircuitJSON from pipeline output (components + connections).
    Preserves original component data (part_number, role, category) from the pipeline.
    """
    circuit = CircuitJSON(title=title, description=description)

    for comp in components:
        # Preserve the original category from the pipeline
        category = comp.get("category", "other")
        cat_map = {
            "mcu": ComponentCategory.MCU,
            "ic": ComponentCategory.MCU,
            "imu": ComponentCategory.SENSOR,
            "barometer": ComponentCategory.SENSOR,
            "gps": ComponentCategory.SENSOR,
            "magnetometer": ComponentCategory.SENSOR,
            "sensor": ComponentCategory.SENSOR,
            "current_sensor": ComponentCategory.SENSOR,
            "regulator": ComponentCategory.POWER,
            "esc": ComponentCategory.POWER,
            "motor_driver": ComponentCategory.MOTOR_DRIVER,
            "capacitor": ComponentCategory.PASSIVE,
            "resistor": ComponentCategory.PASSIVE,
            "crystal": ComponentCategory.CRYSTAL,
            "diode": ComponentCategory.DIODE,
            "led": ComponentCategory.LED,
            "mosfet": ComponentCategory.TRANSISTOR,
            "connector": ComponentCategory.CONNECTOR,
            "storage": ComponentCategory.STORAGE,
            "buzzer": ComponentCategory.OTHER,
            "radio": ComponentCategory.RADIO,
            "level_shifter": ComponentCategory.OTHER,
            "power": ComponentCategory.POWER,
            "other": ComponentCategory.OTHER,
            "passive": ComponentCategory.PASSIVE,
        }
        cat = cat_map.get(category, ComponentCategory.PASSIVE)

        # Build pins based on category
        pins = []
        role = comp.get("role", "") or comp.get("description", "") or comp.get("part_number", "")
        pn = str(comp.get("part_number", "") or comp.get("part", "") or "")

        # Add standard power pins for all components
        pins.append(Pin(number="1", name="VCC", direction="pwr_in", voltage=3.3))
        pins.append(Pin(number="2", name="GND", direction="pwr_out"))

        if cat == ComponentCategory.MCU:
            pins.extend([
                Pin(number="3", name="PA5", direction="out"),
                Pin(number="4", name="PA6", direction="in"),
                Pin(number="5", name="PA7", direction="out"),
                Pin(number="6", name="PB6", direction="io"),
                Pin(number="7", name="PB7", direction="io"),
                Pin(number="8", name="PA9", direction="out"),
                Pin(number="9", name="PA10", direction="in"),
            ])
        elif cat == ComponentCategory.SENSOR:
            pins.extend([
                Pin(number="3", name="SCL", direction="in"),
                Pin(number="4", name="SDA", direction="io"),
            ])
        elif cat == ComponentCategory.POWER:
            pins.extend([
                Pin(number="3", name="VIN", direction="pwr_in"),
                Pin(number="4", name="VOUT", direction="pwr_out"),
            ])
        elif cat == ComponentCategory.LED:
            pins.append(Pin(number="3", name="A", direction="out"))
        elif cat == ComponentCategory.CRYSTAL:
            pins.extend([
                Pin(number="3", name="XTAL_IN", direction="in"),
                Pin(number="4", name="XTAL_OUT", direction="out"),
            ])

        # Use the original ref from the pipeline, or generate one
        ref = comp.get("ref", "") or f"U{len(circuit.components) + 1}"

        circuit.components.append(Component(
            ref=ref,
            part=pn,
            category=cat,
            pins=pins,
            footprint=comp.get("footprint", "") or comp.get("package", ""),
            description=role,
        ))

    for conn in connections:
        net_type = NetType.SIGNAL
        conn_type = conn.get("type", "")
        if conn_type == "Power":
            net_type = NetType.POWER
        elif conn_type == "Ground":
            net_type = NetType.GROUND
        elif conn_type == "SPI":
            net_type = NetType.BUS
        elif conn_type == "I2C":
            net_type = NetType.BUS
        elif conn_type == "UART":
            net_type = NetType.SIGNAL

        circuit.nets.append(Net(
            name=conn.get("signal", "") or conn.get("net_name", "N/C"),
            from_component=str(conn.get("from", "") or conn.get("from_component", "")),
            from_pin=str(conn.get("from_pin", "")),
            to_component=str(conn.get("to", "") or conn.get("to_component", "")),
            to_pin=str(conn.get("to_pin", "")),
            net_type=net_type,
        ))

    return circuit


def circuit_json_to_dict(circuit: CircuitJSON) -> dict:
    """Convert CircuitJSON to a plain dict. Alias for to_dict()."""
    return circuit.to_dict()


# ──────────────────────────────────────────────
# CLI demo
# ──────────────────────────────────────────────

if __name__ == "__main__":
    circuit = create_example_stm32_mpu6000_bmp280()

    print(f"Circuit: {circuit.title}")
    print(f"Description: {circuit.description}")
    print(f"Components: {len(circuit.components)}")
    print(f"Nets: {len(circuit.nets)}")
    print(f"Power nets: {circuit.power_nets}")
    print()

    # Validate
    result = circuit.validate()
    print(f"Validation: {'PASS' if result.valid else 'FAIL'}")
    for e in result.errors:
        print(f"  ERROR: {e}")
    for w in result.warnings:
        print(f"  WARN:  {w}")

    # Serialize demo
    print()
    print("JSON output (first 500 chars):")
    j = circuit.to_json()
    print(j[:500])
    print("...")

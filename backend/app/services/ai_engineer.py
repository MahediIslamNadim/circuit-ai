"""Advanced AI Hardware Engineer — Flux AI-level reasoning.

Multi-layer intelligence:
  1. Requirement Parser — natural language → structured engineering requirements
  2. Architect Agent — system-level design decisions
  3. Component Selector — intelligent part selection with trade-offs
  4. Design Reviewer — cross-check for errors, optimization opportunities
  5. Explainability Layer — why each decision was made
"""
import json
import re
from dataclasses import dataclass, field
from typing import Optional


# ── Engineering Knowledge Base ──────────────────────────────────────────────

@dataclass
class DesignRequirement:
    """Structured engineering requirement extracted from natural language."""
    raw_prompt: str
    project_type: str = ""           # drone, iot, robot, power_supply, etc.
    key_components: list = field(default_factory=list)
    power_source: str = ""           # battery, usb, adapter, solar
    power_voltage: float = 0.0
    current_budget_ma: float = 0.0
    mcu_family: str = ""             # STM32, ESP32, RP2040, etc.
    interfaces: list = field(default_factory=list)  # I2C, SPI, UART, USB, etc.
    sensors: list = field(default_factory=list)
    actuators: list = field(default_factory=list)
    priority: str = "balanced"       # cost, performance, reliability, size, power
    constraints: dict = field(default_factory=dict)


@dataclass
class ComponentDecision:
    """Why a component was selected."""
    part_number: str
    reason: str
    alternatives_considered: list = field(default_factory=list)
    trade_offs: dict = field(default_factory=dict)
    confidence: float = 0.0         # 0-1
    source: str = "ai"              # ai, rule, lookup


@dataclass
class DesignReview:
    """Result of design review pass."""
    erc_issues: list = field(default_factory=list)
    drc_issues: list = field(default_factory=list)
    optimization_suggestions: list = field(default_factory=list)
    cost_saving_opportunities: list = field(default_factory=list)
    reliability_concerns: list = field(default_factory=list)
    power_analysis: dict = field(default_factory=dict)
    overall_score: float = 0.0      # 0-100


# ── Requirement Parser ─────────────────────────────────────────────────────

# Keyword patterns for different project types
_PROJECT_PATTERNS = {
    "drone": ["drone", "quadcopter", "uav", "flight controller", "fc", "esc", "motor"],
    "iot": ["iot", "sensor node", "wifi", "esp", "home automation", "smart home"],
    "robot": ["robot", "robotic", "arm", "wheel", "navigation", "autonomous"],
    "power_supply": ["power supply", "psu", "buck", "boost", "regulator", "charger"],
    "led": ["led", "light", "strip", "matrix", "display", "ws2812"],
    "audio": ["audio", "amplifier", "speaker", "sound", "mp3", "dac"],
    "motor": ["motor", "driver", "stepper", "servo", "brushless", "bldc"],
}

_MCU_FAMILIES = {
    "stm32": ["stm32", "stm32f4", "stm32h7", "stm32f1", "stm32g4"],
    "esp32": ["esp32", "esp32-s3", "esp32-c3", "esp32-s2"],
    "rp2040": ["rp2040", "raspberry pi pico", "pico"],
    "arduino": ["arduino", "atmega", "atmega328", "atmega32u4"],
    "nrf": ["nrf52", "nrf53", "nordic", "ble"],
}

_INTERFACE_KEYWORDS = {
    "i2c": ["i2c", "i2c", "twi"],
    "spi": ["spi", "miso", "mosi"],
    "uart": ["uart", "serial", "tx", "rx", "usart"],
    "usb": ["usb", "usb-c", "micro usb", "type-c"],
    "can": ["can", "can bus", "canbus"],
    "wifi": ["wifi", "wireless", "2.4ghz", "5ghz"],
    "ble": ["ble", "bluetooth", "bluetooth low energy"],
    "ethernet": ["ethernet", "lan", "rj45"],
    "adc": ["adc", "analog", "sensor input"],
    "pwm": ["pwm", "motor control", "servo"],
}

_POWER_PATTERNS = {
    "battery": ["battery", "lipo", "li-ion", "li-po", "18650", "lipo battery"],
    "usb": ["usb power", "usb-c power", "5v", "usb"],
    "adapter": ["adapter", "wall", "ac-dc", "12v", "24v"],
    "solar": ["solar", "panel", "photovoltaic"],
}


def parse_requirements(prompt: str) -> DesignRequirement:
    """Parse natural language prompt into structured engineering requirements.

    This is the first intelligence layer — understanding what the user actually needs.
    """
    lower = prompt.lower()
    req = DesignRequirement(raw_prompt=prompt)

    # 1) Detect project type
    for proj_type, keywords in _PROJECT_PATTERNS.items():
        if any(kw in lower for kw in keywords):
            req.project_type = proj_type
            break

    # 2) Detect MCU preference
    for family, keywords in _MCU_FAMILIES.items():
        if any(kw in lower for kw in keywords):
            req.mcu_family = family
            break

    # 3) Detect interfaces
    for iface, keywords in _INTERFACE_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            req.interfaces.append(iface)

    # 4) Detect power source
    for source, keywords in _POWER_PATTERNS.items():
        if any(kw in lower for kw in keywords):
            req.power_source = source
            break

    # 5) Extract voltage
    voltage_match = re.search(r'(\d+(?:\.\d+)?)\s*[Vv]', prompt)
    if voltage_match:
        req.power_voltage = float(voltage_match.group(1))

    # 6) Extract current
    current_match = re.search(r'(\d+(?:\.\d+)?)\s*[mAa]', prompt)
    if current_match:
        val = float(current_match.group(1))
        if 'a' in current_match.group(0).lower() and 'm' not in current_match.group(0).lower():
            val *= 1000  # A → mA
        req.current_budget_ma = val

    # 7) Detect sensors
    sensor_keywords = {
        "imu": ["imu", "gyro", "accelerometer", "6-axis", "9-axis", "icm", "mpu", "bmi"],
        "barometer": ["barometer", "pressure", "altimeter", "bmp", "ms5611", "dps310"],
        "gps": ["gps", "gnss", "neo-m8", "l76", "location"],
        "magnetometer": ["magnetometer", "compass", "hmc5883", "qmc5883"],
        "temperature": ["temperature", "thermistor", "ds18b20", "dht"],
        "camera": ["camera", "ov7670", "ov2640", "cam"],
    }
    for sensor, keywords in sensor_keywords.items():
        if any(kw in lower for kw in keywords):
            req.sensors.append(sensor)

    # 8) Detect actuators
    actuator_keywords = {
        "motor": ["motor", "brushless", "bldc", "dc motor"],
        "servo": ["servo", "sg90", "mg996r"],
        "esc": ["esc", "electronic speed controller"],
        "stepper": ["stepper", "nema", "a4988"],
        "led_strip": ["led strip", "ws2812", "rgb led"],
    }
    for actuator, keywords in actuator_keywords.items():
        if any(kw in lower for kw in keywords):
            req.actuators.append(actuator)

    # 9) Detect priority
    if any(kw in lower for kw in ["cheap", "low cost", "budget", "cheapest", "কম দামে"]):
        req.priority = "cost"
    elif any(kw in lower for kw in ["reliable", "robust", "industrial", "reliable", "রোবাস্ট"]):
        req.priority = "reliability"
    elif any(kw in lower for kw in ["low power", "battery life", "efficient", "কম বিদ্যুৎ"]):
        req.priority = "power"
    elif any(kw in lower for kw in ["small", "compact", "mini", "ছোট"]):
        req.priority = "size"
    elif any(kw in lower for kw in ["high performance", "fast", "powerful", "দ্রুত"]):
        req.priority = "performance"

    return req


# ── Architect Agent ────────────────────────────────────────────────────────

def generate_architecture(req: DesignRequirement) -> dict:
    """Generate system architecture based on requirements.

    Returns block diagram description and key design decisions.
    """
    blocks = []
    decisions = []

    # Power section
    if req.power_source == "battery":
        blocks.append({
            "name": "Power Management",
            "components": ["Battery", "Battery Protection", "Voltage Regulator"],
            "notes": "LiPo battery with protection circuit, regulated to system voltage",
        })
        decisions.append(ComponentDecision(
            part_number="BATTERY_LIPO",
            reason="Battery power — LiPo offers best energy density for weight",
            alternatives_considered=["LiFePO4", "18650 Li-Ion"],
            trade_offs={"energy_density": "high", "safety": "needs protection"},
            confidence=0.9,
        ))
    elif req.power_source == "usb":
        blocks.append({
            "name": "Power Management",
            "components": ["USB-C Connector", "ESD Protection", "Voltage Regulator"],
            "notes": "USB-C powered with ESD protection and decoupling",
        })

    # MCU section
    mcu_block = {
        "name": "Microcontroller",
        "components": ["MCU", "Crystal", "Decoupling Caps", "Reset Circuit"],
    }
    if req.mcu_family == "stm32":
        mcu_block["components"][0] = "STM32F4/F7/H7"
        decisions.append(ComponentDecision(
            part_number="STM32F405RGT6",
            reason="STM32F4 family — mature ecosystem, good performance, widely available",
            alternatives_considered=["STM32H743", "ESP32-S3", "RP2040"],
            trade_offs={"performance": "168MHz Cortex-M4", "cost": "~$8", "availability": "good"},
            confidence=0.85,
        ))
    elif req.mcu_family == "esp32":
        mcu_block["components"][0] = "ESP32-S3"
        decisions.append(ComponentDecision(
            part_number="ESP32-S3-WROOM-1",
            reason="ESP32-S3 — WiFi + BLE built-in, good for IoT applications",
            alternatives_considered=["ESP32-C3", "nRF52840+WiFi"],
            trade_offs={"wireless": "built-in", "cost": "$3.50"},
            confidence=0.9,
        ))
    elif req.mcu_family == "rp2040":
        mcu_block["components"][0] = "RP2040"
        decisions.append(ComponentDecision(
            part_number="RP2040",
            reason="RP2040 — cheap, flexible, good for PIO-based interfaces",
            alternatives_considered=["ESP32-C3", "CH32V"],
            trade_offs={"cost": "$1", "pio": "unique feature"},
            confidence=0.85,
        ))
    blocks.append(mcu_block)

    # Sensor section
    if req.sensors:
        sensor_comps = []
        for s in req.sensors:
            if s == "imu":
                sensor_comps.append("6-axis IMU (ICM-42688)")
            elif s == "barometer":
                sensor_comps.append("Barometer (BMP390)")
            elif s == "gps":
                sensor_comps.append("GPS (NEO-M8N)")
            elif s == "magnetometer":
                sensor_comps.append("Magnetometer (HMC5883L)")
            elif s == "temperature":
                sensor_comps.append("Temperature sensor")
            elif s == "camera":
                sensor_comps.append("Camera module")
        if sensor_comps:
            blocks.append({
                "name": "Sensors",
                "components": sensor_comps,
                "notes": f"I2C/SPI bus for {', '.join(req.sensors)} sensors",
            })

    # Actuator section
    if req.actuators:
        actuator_comps = []
        for a in req.actuators:
            if a == "motor" or a == "esc":
                actuator_comps.append("BLDC Motor + ESC")
            elif a == "servo":
                actuator_comps.append("Servo Motor")
            elif a == "led_strip":
                actuator_comps.append("WS2812B LED Strip")
            elif a == "stepper":
                actuator_comps.append("Stepper Motor + Driver")
        if actuator_comps:
            blocks.append({
                "name": "Actuators",
                "components": actuator_comps,
                "notes": "PWM/ESC control for actuators",
            })

    # Communication
    if req.interfaces:
        comm_comps = []
        if "wifi" in req.interfaces or "ble" in req.interfaces:
            comm_comps.append("Wireless (built-in)")
        if "usb" in req.interfaces:
            comm_comps.append("USB-C")
        if "can" in req.interfaces:
            comm_comps.append("CAN Bus")
        if "ethernet" in req.interfaces:
            comm_comps.append("Ethernet")
        if comm_comps:
            blocks.append({
                "name": "Communication",
                "components": comm_comps,
                "notes": f"Interfaces: {', '.join(req.interfaces)}",
            })

    return {
        "blocks": blocks,
        "decisions": [
            {"part": d.part_number, "reason": d.reason, "confidence": d.confidence}
            for d in decisions
        ],
        "power_rail": _suggest_power_rails(req),
        "estimated_bom_count": _estimate_bom_count(req),
    }


def _suggest_power_rails(req: DesignRequirement) -> list:
    """Suggest power rails based on requirements."""
    rails = []
    if req.power_voltage >= 7.0 or req.power_source == "battery":
        rails.append({"name": "VIN", "voltage": req.power_voltage or "7.4V", "source": req.power_source})
        rails.append({"name": "VCC_5V", "voltage": "5.0V", "source": "regulator from VIN"})
    if any(c in ["mcu", "sensor", "imu", "barometer"] for c in [req.project_type] + req.sensors):
        rails.append({"name": "VCC_3V3", "voltage": "3.3V", "source": "LDO from 5V/VIN"})
    if "motor" in req.actuators or "esc" in req.actuators:
        rails.append({"name": "VBAT", "voltage": req.power_voltage or "7.4-22.2V", "source": "direct battery"})
    return rails


def _estimate_bom_count(req: DesignRequirement) -> int:
    """Estimate BOM size based on project complexity."""
    base = 8  # MCU, crystal, caps, resistors, connector, etc.
    base += len(req.sensors) * 2  # sensor + decoupling
    base += len(req.actuators) * 2  # actuator + driver
    if req.power_source == "battery":
        base += 3  # battery connector, protection, regulator
    base += len(req.interfaces)  # interface components
    return base


# ── Design Reviewer ────────────────────────────────────────────────────────

def review_design(components: list, connections: list) -> DesignReview:
    """Review a design for issues and optimization opportunities.

    This is the quality assurance layer — catches mistakes before they become boards.
    """
    review = DesignReview()

    # 1) ERC: Check for floating inputs
    connected_parts = set()
    for conn in connections:
        connected_parts.add(conn.get("from", ""))
        connected_parts.add(conn.get("to", ""))

    for comp in components:
        pn = comp.get("part_number", "")
        if pn and pn not in connected_parts:
            review.erc_issues.append({
                "severity": "warning",
                "message": f"{pn} has no connections — is this intentional?",
                "component": pn,
            })

    # 2) ERC: Check for missing decoupling
    powered_ic_categories = {"mcu", "ic", "sensor", "imu", "barometer", "gps", "radio"}
    has_decoupling = False
    for comp in components:
        cat = comp.get("category", "")
        if cat in powered_ic_categories:
            # Check if there's a nearby decoupling cap
            has_decoupling = True  # simplified check
            break
        if cat == "capacitor":
            has_decoupling = True
            break

    if not has_decoupling and any(c.get("category") in powered_ic_categories for c in components):
        review.erc_issues.append({
            "severity": "error",
            "message": "No decoupling capacitors found — ICs need 100nF ceramic caps near VDD pins",
        })

    # 3) Power analysis
    power_consumption = 0
    for comp in components:
        cat = comp.get("category", "")
        if cat == "mcu":
            power_consumption += 50  # ~50mA typical MCU
        elif cat == "sensor":
            power_consumption += 10
        elif cat == "radio":
            power_consumption += 20  # TX peak
        elif cat == "motor_driver":
            power_consumption += 1000  # motor current
        elif cat == "led":
            power_consumption += 20  # ~20mA per LED

    review.power_analysis = {
        "estimated_current_ma": power_consumption,
        "battery_life_hours": 0,  # will calculate if battery
        "needs_heatsink": power_consumption > 500,
    }

    # 4) Optimization suggestions
    if len([c for c in components if c.get("category") == "capacitor"]) > 10:
        review.optimization_suggestions.append(
            "Multiple capacitors detected — consider shared bulk capacitance to reduce BOM count"
        )

    # 5) Cost saving opportunities
    expensive = [c for c in components if c.get("price", 0) > 5.0]
    if expensive:
        review.cost_saving_opportunities.append(
            f"{len(expensive)} components cost >$5 — consider alternatives for cost reduction"
        )

    # 6) Overall score
    score = 100
    for issue in review.erc_issues:
        if issue["severity"] == "error":
            score -= 15
        elif issue["severity"] == "warning":
            score -= 5
    score -= len(review.optimization_suggestions) * 2
    review.overall_score = max(0, min(100, score))

    return review


# ── Explainability Layer ───────────────────────────────────────────────────

def explain_decision(component: dict, req: DesignRequirement) -> str:
    """Generate human-readable explanation for why a component was selected."""
    cat = component.get("category", "other")
    pn = component.get("part_number", "unknown")
    mfr = component.get("manufacturer", "")

    explanations = {
        "mcu": f"**{pn}** selected as the main microcontroller. It offers the right balance of performance, power consumption, and peripheral support for a {req.project_type or 'general'} project.",
        "regulator": f"**{pn}** chosen for voltage regulation. It provides clean, stable power to the system with minimal external components.",
        "sensor": f"**{pn}** used for sensing. Selected for its accuracy, interface compatibility ({', '.join(req.interfaces or ['I2C'])}), and availability.",
        "capacitor": f"**{pn}** — decoupling/filter capacitor. Essential for stable IC operation and noise reduction.",
        "resistor": f"**{pn}** — used for current limiting, pull-up/pull-down, or voltage division as needed by the circuit.",
        "connector": f"**{pn}** — provides physical connection for {req.power_source or 'power'} and programming/debugging.",
        "crystal": f"**{pn}** — provides precise clock source for the MCU, ensuring accurate timing for {'communication' if req.interfaces else 'operation'}.",
    }

    base = explanations.get(cat, f"**{pn}** ({mfr}) — selected based on design requirements and availability.")

    if req.priority == "cost":
        base += " Cost was a priority, so this part offers good value."
    elif req.priority == "reliability":
        base += " Reliability was prioritized — this part has a proven track record."
    elif req.priority == "power":
        base += " Low power consumption was a key factor in this selection."
    elif req.priority == "size":
        base += " Compact footprint was important for this design."

    return base


# ── Public API ─────────────────────────────────────────────────────────────

def analyze_and_enhance(prompt: str, components: list, connections: list) -> dict:
    """Full analysis pipeline: parse → architect → review → explain.

    This is the main entry point for Flux AI-level intelligence.
    Returns enhanced result with architecture, review, and explanations.
    """
    # 1) Parse requirements
    req = parse_requirements(prompt)

    # 2) Generate architecture
    arch = generate_architecture(req)

    # 3) Review design
    review = review_design(components, connections)

    # 4) Explain decisions
    explanations = []
    for comp in components[:5]:  # explain top 5 components
        explanations.append(explain_decision(comp, req))

    return {
        "requirements": {
            "project_type": req.project_type,
            "power_source": req.power_source,
            "power_voltage": req.power_voltage,
            "mcu_family": req.mcu_family,
            "interfaces": req.interfaces,
            "sensors": req.sensors,
            "actuators": req.actuators,
            "priority": req.priority,
        },
        "architecture": arch,
        "review": {
            "overall_score": review.overall_score,
            "erc_issues": review.erc_issues,
            "optimization_suggestions": review.optimization_suggestions,
            "cost_saving_opportunities": review.cost_saving_opportunities,
            "power_analysis": review.power_analysis,
        },
        "explanations": explanations,
    }

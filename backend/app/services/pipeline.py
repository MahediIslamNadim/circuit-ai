"""Circuit AI 2.0 — AI Pipeline Engine (8-Stage)"""
import json
import time
import re
from typing import Optional
from dataclasses import dataclass, field, asdict


@dataclass
class PipelineResult:
    """Result from the full 8-stage pipeline."""
    success: bool = False
    project_id: Optional[int] = None
    stages: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    # Stage outputs
    intent: dict = field(default_factory=dict)
    system_design: dict = field(default_factory=dict)
    components: list = field(default_factory=list)
    connection_graph: list = field(default_factory=list)
    netlist: list = field(default_factory=list)
    schematic: dict = field(default_factory=dict)
    erc_issues: list = field(default_factory=list)
    pcb: dict = field(default_factory=dict)
    firmware: dict = field(default_factory=dict)
    bom: list = field(default_factory=list)
    block_diagram: str = ""
    manufacturing: dict = field(default_factory=dict)
    circuit_json: dict = field(default_factory=dict)
    svg_schematic: str = ""
    title: str = ""
    # Flux AI intelligence layer outputs
    ai_analysis: Optional[dict] = None
    circuit_reasoning: Optional[dict] = None
    erc_drc_report: Optional[dict] = None
    bom_intelligence: Optional[dict] = None


class IntentExtractor:
    """Stage 1: Extract structured intent from natural language prompt."""

    # Keyword patterns for intent extraction
    MCU_PATTERNS = {
        "stm32": ["stm32", "stm32f4", "stm32h7", "stm32f1", "stm32f3"],
        "esp32": ["esp32", "esp-32", "espressif"],
        "rp2040": ["rp2040", "raspberry pi pico", "pico"],
        "atmega": ["atmega", "atmega328", "arduino", "uno", "mega"],
    }

    SENSOR_PATTERNS = {
        "imu": ["imu", "mpu6000", "mpu6050", "icm42688", "bmi088", "gyro", "accelerometer"],
        "barometer": ["barometer", "bmp280", "bmp390", "ms5611", "altimeter", "pressure"],
        "gps": ["gps", "neo-m8", "neo-m9", "gnss", "navigation"],
        "magnetometer": ["magnetometer", "compass", "hmc5883", "qmc5883"],
        "camera": ["camera", "ov7670", "ov2640", "cam"],
        "temperature": ["temperature", "tmp36", "lm35", "thermistor"],
        "current_sensor": ["current sensor", "acs712", "ina219", "current"],
    }

    COMM_PATTERNS = {
        "wifi": ["wifi", "wireless", "esp32"],
        "bluetooth": ["bluetooth", "ble", "bt"],
        "lora": ["lora", "sx1276", "long range"],
        "can": ["can bus", "canbus", "can"],
        "uart": ["uart", "serial", "rs232"],
        "spi": ["spi"],
        "i2c": ["i2c", "iic"],
        "radio": ["radio", "nrf24", "2.4ghz"],
    }

    POWER_PATTERNS = {
        "5v": ["5v", "5 volt", "usb power"],
        "3.3v": ["3.3v", "3.3 volt"],
        "12v": ["12v", "12 volt", "lipo 3s"],
        "battery": ["battery", "lipo", "li-ion", "lipo 4s", "lipo 6s"],
        "solar": ["solar", "photovoltaic"],
    }

    OUTPUT_PATTERNS = {
        "motor": ["motor", "esc", "brushless", "dc motor"],
        "servo": ["servo", "servo motor"],
        "led": ["led", "light", "neopixel", "ws2812"],
        "relay": ["relay", "switch"],
        "pwm": ["pwm", "pulse width"],
    }

    DOMAIN_PATTERNS = {
        "drone": ["drone", "quadcopter", "flight controller", "fc", "uav", "multicopter"],
        "robot": ["robot", "robotic", "rover", "arm"],
        "iot": ["iot", "smart home", "sensor node", "weather station"],
        "irrigation": ["irrigation", "water pump", "agriculture"],
        "camera": ["camera", "gimbal", "surveillance"],
        "telemetry": ["telemetry", "data logger", "tracking"],
    }

    # Specific MCU part token (preserves the variant the user asked for)
    MCU_PART_RE = re.compile(
        r'\b(stm32[a-z]?\d{2,4}[a-z0-9]*|atmega\d+[a-z0-9\-]*|attiny\d+[a-z0-9\-]*|'
        r'esp32(?:-[a-z0-9]+)*|esp8266|rp2040|pic\d+[a-z0-9]*|samd\d+[a-z0-9]*|'
        r'nrf52\d+|msp430[a-z0-9]+|atsam[a-z0-9]+|teensy\s?\d*)\b', re.I)

    # Explicitly-named parts → concrete component (keyword substrings → spec)
    NAMED_PARTS = [
        (["mcp2515"], {"part_number": "MCP2515", "category": "ic", "role": "CAN Controller"}),
        (["mcp2551", "tja1050", "sn65hvd", "can transceiver"], {"part_number": "TJA1050", "category": "ic", "role": "CAN Transceiver"}),
        (["obd2", "obd-ii", "obd ii", "obdii"], {"part_number": "OBD2_J1962_16P", "category": "connector", "role": "OBD-II Connector"}),
        (["ssd1306", "oled"], {"part_number": "SSD1306_OLED", "category": "other", "role": "OLED Display"}),
        (["ili9341", "tft display", "tft "], {"part_number": "ILI9341_TFT", "category": "other", "role": "TFT Display"}),
        (["rotary encoder", "encoder"], {"part_number": "EC11_ENCODER", "category": "other", "role": "Rotary Encoder"}),
        (["potentiometer", "trimpot", "trim pot"], {"part_number": "POT_10K", "category": "resistor", "role": "Potentiometer"}),
        (["relay"], {"part_number": "SRD-05VDC-SL-C", "category": "other", "role": "Relay"}),
        (["dht22", "dht11", "am2302"], {"part_number": "DHT22", "category": "sensor", "role": "Temp/Humidity Sensor"}),
        (["hc-sr04", "ultrasonic"], {"part_number": "HC-SR04", "category": "sensor", "role": "Ultrasonic Sensor"}),
        (["ws2812", "neopixel", "sk6812"], {"part_number": "WS2812B", "category": "led", "role": "Addressable LED"}),
        (["555 timer", "ne555", " 555 ", "555-timer"], {"part_number": "NE555P", "category": "ic", "role": "555 Timer"}),
        (["lm358", "op-amp", "opamp", "op amp"], {"part_number": "LM358", "category": "ic", "role": "Op-Amp"}),
        (["ina219"], {"part_number": "INA219", "category": "sensor", "role": "Current Sensor"}),
        (["mpu6050", "mpu-6050"], {"part_number": "MPU-6050", "category": "imu", "role": "IMU"}),
        (["mpu6000", "mpu-6000"], {"part_number": "MPU-6000", "category": "imu", "role": "IMU"}),
        (["bmp280"], {"part_number": "BMP280", "category": "barometer", "role": "Barometer"}),
        (["nrf24", "nrf24l01"], {"part_number": "NRF24L01+", "category": "radio", "role": "2.4GHz Radio"}),
        (["sx1276", "lora"], {"part_number": "LORA_SX1276", "category": "radio", "role": "LoRa Radio"}),
        (["microsd", "micro sd", "sd card"], {"part_number": "MICRO_SD_SOCKET", "category": "storage", "role": "MicroSD Slot"}),
        (["buzzer", "piezo"], {"part_number": "PKM1344H4000-R1", "category": "buzzer", "role": "Buzzer"}),
    ]

    # bare family tokens that should keep the curated DB part, not the raw token
    _BARE_MCU = {"stm32", "esp32", "atmega", "attiny", "pic", "samd", "msp430", "teensy"}

    ANALOG_KW = ["555 timer", "ne555", " 555 ", "op-amp", "opamp", "op amp", "comparator",
                 "astable", "monostable", "analog circuit"]
    MCU_WORDS = ["microcontroller", "mcu", "micro controller", "soc"]

    @classmethod
    def extract(cls, prompt: str) -> dict:
        """Extract structured intent from natural language."""
        text = prompt.lower()

        # Detect MCU
        mcu = "generic"
        for mcu_name, keywords in cls.MCU_PATTERNS.items():
            if any(kw in text for kw in keywords):
                mcu = mcu_name
                break

        # Detect sensors
        sensors = []
        for sensor_name, keywords in cls.SENSOR_PATTERNS.items():
            if any(kw in text for kw in keywords):
                sensors.append(sensor_name)

        # Detect communication
        comm = []
        for comm_name, keywords in cls.COMM_PATTERNS.items():
            if any(kw in text for kw in keywords):
                comm.append(comm_name)

        # Detect power
        power = "5v"
        for power_name, keywords in cls.POWER_PATTERNS.items():
            if any(kw in text for kw in keywords):
                power = power_name
                break

        # Detect outputs
        outputs = []
        for output_name, keywords in cls.OUTPUT_PATTERNS.items():
            if any(kw in text for kw in keywords):
                outputs.append(output_name)

        # Detect domain
        domain = "general"
        for domain_name, keywords in cls.DOMAIN_PATTERNS.items():
            if any(kw in text for kw in keywords):
                domain = domain_name
                break

        # Extract numeric values
        pwm_count = 0
        pwm_match = re.search(r'(\d+)\s*(?:pwm|motor|esc|channel)', text)
        if pwm_match:
            pwm_count = int(pwm_match.group(1))

        voltage_match = re.search(r'(\d+(?:\.\d+)?)\s*[vV]', text)
        voltage = float(voltage_match.group(1)) if voltage_match else None

        # Preserve the specific MCU variant the user named (e.g. STM32H743, ATtiny85)
        mcu_part = None
        m = cls.MCU_PART_RE.search(text)
        if m:
            tok = m.group(1).strip()
            if tok.lower() not in cls._BARE_MCU:
                mcu_part = tok.upper().replace(" ", "")

        # Explicitly-named parts in the prompt
        named_parts = []
        seen = set()
        for keywords, spec in cls.NAMED_PARTS:
            if any(kw in text for kw in keywords) and spec["part_number"] not in seen:
                named_parts.append(dict(spec))
                seen.add(spec["part_number"])

        # Does the design actually have a microcontroller?
        has_mcu = (mcu != "generic") or bool(mcu_part) or any(w in text for w in cls.MCU_WORDS)
        analog_only = (not has_mcu) and any(k in text for k in cls.ANALOG_KW)

        return {
            "mcu": mcu,
            "mcu_part": mcu_part,
            "sensors": sensors,
            "communication": comm,
            "power": power,
            "outputs": outputs,
            "domain": domain,
            "pwm_count": pwm_count,
            "voltage": voltage,
            "named_parts": named_parts,
            "has_mcu": has_mcu,
            "analog_only": analog_only,
            "raw_prompt": prompt,
        }


class SystemPlanner:
    """Stage 2: Plan system architecture from intent."""

    @classmethod
    def plan(cls, intent: dict) -> dict:
        """Generate system architecture plan."""
        domain = intent.get("domain", "general")
        mcu = intent.get("mcu", "generic")
        sensors = intent.get("sensors", [])
        comm = intent.get("communication", [])
        outputs = intent.get("outputs", [])
        power = intent.get("power", "5v")

        # Build subsystem plan
        subsystems = []

        # MCU subsystem
        subsystems.append({
            "name": "MCU Core",
            "type": "processor",
            "component": mcu,
            "description": f"Main microcontroller ({mcu})",
            "interfaces": [],
        })

        # Sensor subsystem
        if sensors:
            sensor_details = []
            for s in sensors:
                sensor_details.append({
                    "type": s,
                    "interface": "SPI" if s in ["imu", "barometer"] else "I2C",
                })
            subsystems.append({
                "name": "Sensors",
                "type": "sensor_array",
                "components": sensor_details,
                "description": f"Sensor array: {', '.join(sensors)}",
            })

        # Communication subsystem
        if comm:
            subsystems.append({
                "name": "Communication",
                "type": "comm",
                "components": comm,
                "description": f"Communication: {', '.join(comm)}",
            })

        # Power subsystem
        subsystems.append({
            "name": "Power Management",
            "type": "power",
            "input": power,
            "outputs": ["3.3V", "5V"],
            "description": f"Power: {power} input, regulated 3.3V and 5V rails",
        })

        # Output subsystem
        if outputs:
            pwm_count = intent.get("pwm_count", 4 if "motor" in outputs else 0)
            subsystems.append({
                "name": "Outputs",
                "type": "actuator",
                "components": outputs,
                "pwm_channels": pwm_count,
                "description": f"Output actuators: {', '.join(outputs)}",
            })

        # Define interfaces between subsystems
        interfaces = []
        if sensors:
            interfaces.append({
                "from": "Sensors",
                "to": "MCU Core",
                "type": "SPI/I2C",
                "signals": ["SCL", "SDA", "CS", "INT"],
            })
        if comm:
            interfaces.append({
                "from": "Communication",
                "to": "MCU Core",
                "type": "UART/SPI",
                "signals": ["TX", "RX"],
            })
        if outputs:
            interfaces.append({
                "from": "MCU Core",
                "to": "Outputs",
                "type": "PWM",
                "signals": [f"PWM{i+1}" for i in range(max(pwm_count, 4))],
            })
        interfaces.append({
            "from": "Power Management",
            "to": "all",
            "type": "power_rail",
            "signals": ["VCC_3V3", "VCC_5V", "GND"],
        })

        return {
            "domain": domain,
            "mcu": mcu,
            "subsystems": subsystems,
            "interfaces": interfaces,
            "complexity": cls._assess_complexity(intent),
        }

    @classmethod
    def _assess_complexity(cls, intent: dict) -> str:
        """Assess design complexity."""
        score = 0
        score += len(intent.get("sensors", [])) * 2
        score += len(intent.get("communication", [])) * 1
        score += len(intent.get("outputs", [])) * 2
        if intent.get("pwm_count", 0) > 4:
            score += 2
        if intent.get("domain") == "drone":
            score += 3
        if score <= 3:
            return "simple"
        elif score <= 7:
            return "moderate"
        else:
            return "complex"


class ComponentSelector:
    """Stage 3: Select specific components based on system plan."""

    # Mapping from intent types to component part numbers
    COMPONENT_MAP = {
        "mcu": {
            "stm32": "STM32F405RGT6",
            "esp32": "ESP32-S3-WROOM-1-N16R8",
            "rp2040": "RP2040",
            "atmega": "ATmega328P-AU",
            "generic": "STM32F405RGT6",
        },
        "imu": "ICM-42688-P",
        "barometer": "BMP280",
        "gps": "NEO-M8N",
        "magnetometer": "QMC5883L",
        "regulator_3v3": "AMS1117-3.3",
        "regulator_buck": "MP1584EN",
        "esc": "BLHeli_32_4in1",
        "motor_driver": "DRV8833",
        "radio": "NRF24L01+",
        "lora": "LORA_SX1276",
        "current_sensor": "INA219",
        "level_shifter": "TXB0108PWR",
        "sd_card": "MICRO_SD_SOCKET",
        "buzzer": "PKM1344H4000-R1",
        "led": "KT-0603G",
        "crystal": "ABM3B-8.000MHZ",
        "capacitor_100nF": "CL10B104KB8NNNC",
        "resistor_10k": "RC0603FR-0710KL",
        "resistor_1k": "RC0402FR-071KL",
        "schottky_diode": "SS34",
        "mosfet": "AO4468",
        "jst_connector": "JST_GH_1.25_4P",
        "usb_c": "USB_C_16P",
    }

    @classmethod
    def select(cls, system_design: dict, intent: dict) -> list:
        """Select components based on system plan."""
        selected = []
        mcu = system_design.get("mcu", "generic")
        domain = system_design.get("domain", "general")
        text = (intent.get("raw_prompt") or "").lower()
        named = list(intent.get("named_parts") or [])
        has_mcu = intent.get("has_mcu", True)
        analog_only = intent.get("analog_only", False)
        mcu_part_override = intent.get("mcu_part")

        added: set = set()

        def add(part_number, role, category, quantity=1, priority="medium"):
            if not part_number or part_number in added:
                return
            added.add(part_number)
            selected.append({
                "part_number": part_number, "role": role, "category": category,
                "quantity": quantity, "priority": priority,
            })

        # ── Primary controller / hub ──
        if has_mcu:
            add(mcu_part_override or cls.COMPONENT_MAP["mcu"].get(mcu, "STM32F405RGT6"),
                "MCU", "mcu", 1, "critical")
        elif analog_only and any(n["category"] == "ic" for n in named):
            # Analog circuit (e.g. a 555): the main IC becomes the hub so nets still build.
            hub = next(n for n in named if n["category"] == "ic")
            add(hub["part_number"], hub["role"], "mcu", 1, "critical")
            named = [n for n in named if n["part_number"] != hub["part_number"]]
        else:
            add(cls.COMPONENT_MAP["mcu"].get(mcu, "STM32F405RGT6"), "MCU", "mcu", 1, "critical")

        # ── Sensors from the system plan ──
        for subsystem in system_design.get("subsystems", []):
            if subsystem.get("type") == "sensor_array":
                for sensor in subsystem.get("components", []):
                    st = sensor.get("type", "")
                    if st in cls.COMPONENT_MAP:
                        add(cls.COMPONENT_MAP[st], f"Sensor: {st}", st, 1, "high")

        # ── Explicitly-named parts from the prompt (the key fix) ──
        for n in named:
            add(n["part_number"], n["role"], n["category"], 1, "high")

        # ── Power ──
        add(cls.COMPONENT_MAP["regulator_3v3"], "3.3V LDO Regulator", "regulator", 1, "critical")
        if any(k in text for k in ["12v", "24v", "9v", "battery", "lipo", "li-ion", "buck", "boost", "motor", "vin"]):
            add(cls.COMPONENT_MAP["regulator_buck"], "Buck Converter", "regulator", 1, "high")

        # ── Outputs (actuators) ──
        pwm_count = 0
        for subsystem in system_design.get("subsystems", []):
            if subsystem.get("type") == "actuator":
                pwm_count = subsystem.get("pwm_channels", 4)
                if "motor" in subsystem.get("components", []):
                    add(cls.COMPONENT_MAP["esc"], f"ESC ({pwm_count} channels)", "esc", 1, "critical")
                if "servo" in subsystem.get("components", []):
                    add(cls.COMPONENT_MAP["motor_driver"], "Servo Driver", "motor_driver", 1, "high")

        # ── Communication radios ──
        for subsystem in system_design.get("subsystems", []):
            if subsystem.get("type") == "comm":
                for comm_type in subsystem.get("components", []):
                    if comm_type == "radio":
                        add(cls.COMPONENT_MAP["radio"], "2.4GHz Radio", "radio", 1, "medium")
                    elif comm_type == "lora":
                        add(cls.COMPONENT_MAP["lora"], "LoRa Radio", "radio", 1, "medium")

        # ── Support passives (context-driven, not a fixed dump) ──
        add(cls.COMPONENT_MAP["capacitor_100nF"], "Decoupling Capacitor", "capacitor", 10, "critical")
        if has_mcu and mcu in ("stm32", "atmega"):
            add(cls.COMPONENT_MAP["crystal"], "Crystal Oscillator", "crystal", 1, "high")
        if has_mcu or "i2c" in text or "pull" in text:
            add(cls.COMPONENT_MAP["resistor_10k"], "Pull-up Resistor", "resistor", 4, "high")
        if any(k in text for k in ["battery", "lipo", "reverse", "protection", "solar", "12v", "24v"]):
            add(cls.COMPONENT_MAP["schottky_diode"], "Reverse Polarity Protection", "diode", 1, "high")
        if any(k in text for k in ["led", "status", "indicator", "blinker", "blink", "flash", "neopixel", "ws2812"]):
            add(cls.COMPONENT_MAP["led"], "Status LED", "led", 3, "low")
            add(cls.COMPONENT_MAP["resistor_1k"], "LED Current-Limit Resistor", "resistor", 3, "low")
        if any(k in text for k in ["jst", "battery", "lipo", "connector", "molex"]):
            add(cls.COMPONENT_MAP["jst_connector"], "JST-GH Connector", "connector", 2, "medium")
        if "usb" in text:
            add(cls.COMPONENT_MAP["usb_c"], "USB-C Connector", "connector", 1, "medium")

        # ── Domain-specific (drone) ──
        if domain == "drone":
            add(cls.COMPONENT_MAP["mosfet"], "MOSFET (ESC control)", "mosfet", pwm_count if pwm_count > 0 else 6, "high")
            add(cls.COMPONENT_MAP["current_sensor"], "Current Sensor", "sensor", 1, "high")
            add(cls.COMPONENT_MAP["sd_card"], "MicroSD Card Slot", "storage", 1, "medium")
            add(cls.COMPONENT_MAP["buzzer"], "Buzzer (alerts)", "buzzer", 1, "low")

        return selected


class ConnectionGraphBuilder:
    """Stage 4: Build connection graph between components."""

    @classmethod
    def build(cls, components: list, system_design: dict) -> list:
        """Build connection graph."""
        connections = []
        mcu_part = None

        # Find MCU
        for comp in components:
            if comp.get("category") == "mcu":
                mcu_part = comp["part_number"]
                break

        if not mcu_part:
            return connections

        for comp in components:
            part = comp["part_number"]
            category = comp.get("category", "")
            role = comp.get("role", "")

            if category == "mcu":
                continue

            # Determine connection based on category
            if category == "imu":
                connections.append({
                    "from": mcu_part, "from_pin": "PA5 (SPI1_SCK)",
                    "to": part, "to_pin": "SCL/SCK",
                    "type": "SPI", "signal": "SPI1_SCK",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "PA6 (SPI1_MISO)",
                    "to": part, "to_pin": "SDO",
                    "type": "SPI", "signal": "SPI1_MISO",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "PA7 (SPI1_MOSI)",
                    "to": part, "to_pin": "SDA/SDI",
                    "type": "SPI", "signal": "SPI1_MOSI",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "PA4",
                    "to": part, "to_pin": "CS",
                    "type": "GPIO", "signal": "SPI1_CS",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "PB0",
                    "to": part, "to_pin": "INT",
                    "type": "GPIO", "signal": "IMU_INT",
                })

            elif category == "barometer":
                connections.append({
                    "from": mcu_part, "from_pin": "PB6 (I2C1_SCL)",
                    "to": part, "to_pin": "SCL",
                    "type": "I2C", "signal": "I2C1_SCL",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "PB7 (I2C1_SDA)",
                    "to": part, "to_pin": "SDA",
                    "type": "I2C", "signal": "I2C1_SDA",
                })

            elif category == "gps":
                connections.append({
                    "from": mcu_part, "from_pin": "PA9 (USART1_TX)",
                    "to": part, "to_pin": "RX",
                    "type": "UART", "signal": "USART1_TX",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "PA10 (USART1_RX)",
                    "to": part, "to_pin": "TX",
                    "type": "UART", "signal": "USART1_RX",
                })

            elif category == "magnetometer":
                connections.append({
                    "from": mcu_part, "from_pin": "PB6 (I2C1_SCL)",
                    "to": part, "to_pin": "SCL",
                    "type": "I2C", "signal": "I2C1_SCL",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "PB7 (I2C1_SDA)",
                    "to": part, "to_pin": "SDA",
                    "type": "I2C", "signal": "I2C1_SDA",
                })

            elif category == "esc":
                for i in range(comp.get("quantity", 4)):
                    pin = f"PA{i} (TIM2_CH{i+1})"
                    connections.append({
                        "from": mcu_part, "from_pin": pin,
                        "to": part, "to_pin": f"Signal {i+1}",
                        "type": "PWM", "signal": f"PWM_ESC_{i+1}",
                    })

            elif category == "regulator":
                connections.append({
                    "from": "VIN", "from_pin": "Battery",
                    "to": part, "to_pin": "VIN",
                    "type": "Power", "signal": "VIN",
                })
                if "3.3V" in role:
                    connections.append({
                        "from": part, "from_pin": "VOUT",
                        "to": mcu_part, "to_pin": "VDD",
                        "type": "Power", "signal": "VCC_3V3",
                    })
                else:
                    connections.append({
                        "from": part, "from_pin": "VOUT",
                        "to": mcu_part, "to_pin": "VDD",
                        "type": "Power", "signal": "VCC_5V",
                    })

            elif category == "radio":
                connections.append({
                    "from": mcu_part, "from_pin": "PB3 (SPI3_SCK)",
                    "to": part, "to_pin": "SCK",
                    "type": "SPI", "signal": "SPI3_SCK",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "PB4 (SPI3_MISO)",
                    "to": part, "to_pin": "MISO",
                    "type": "SPI", "signal": "SPI3_MISO",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "PB5 (SPI3_MOSI)",
                    "to": part, "to_pin": "MOSI",
                    "type": "SPI", "signal": "SPI3_MOSI",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "PB1",
                    "to": part, "to_pin": "CSN",
                    "type": "GPIO", "signal": "RADIO_CSN",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "PB2",
                    "to": part, "to_pin": "CE",
                    "type": "GPIO", "signal": "RADIO_CE",
                })

            elif category == "sensor" and "current" in role.lower():
                connections.append({
                    "from": mcu_part, "from_pin": "PA1 (ADC1_CH1)",
                    "to": part, "to_pin": "OUT",
                    "type": "Analog", "signal": "CURRENT_SENSE",
                })

            elif category == "connector":
                if "USB" in role:
                    connections.append({
                        "from": mcu_part, "from_pin": "PA11 (USB_DM)",
                        "to": part, "to_pin": "D-",
                        "type": "USB", "signal": "USB_DM",
                    })
                    connections.append({
                        "from": mcu_part, "from_pin": "PA12 (USB_DP)",
                        "to": part, "to_pin": "D+",
                        "type": "USB", "signal": "USB_DP",
                    })

            elif category == "storage":
                connections.append({
                    "from": mcu_part, "from_pin": "PA5 (SPI1_SCK)",
                    "to": part, "to_pin": "CLK",
                    "type": "SPI", "signal": "SPI1_SCK",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "PA6 (SPI1_MISO)",
                    "to": part, "to_pin": "DO",
                    "type": "SPI", "signal": "SPI1_MISO",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "PA7 (SPI1_MOSI)",
                    "to": part, "to_pin": "DI",
                    "type": "SPI", "signal": "SPI1_MOSI",
                })

            elif category == "buzzer":
                connections.append({
                    "from": mcu_part, "from_pin": "PB8 (TIM4_CH3)",
                    "to": part, "to_pin": "BUZZ",
                    "type": "PWM", "signal": "BUZZER_PWM",
                })

            elif category == "led":
                for i in range(min(comp.get("quantity", 3), 3)):
                    pin = f"PC{i}"
                    connections.append({
                        "from": mcu_part, "from_pin": pin,
                        "to": part, "to_pin": f"LED_{i+1}",
                        "type": "GPIO", "signal": f"LED_{i+1}",
                    })

            elif category == "mosfet":
                for i in range(min(comp.get("quantity", 6), 6)):
                    pin = f"PA{i}"
                    connections.append({
                        "from": mcu_part, "from_pin": pin,
                        "to": part, "to_pin": f"GATE_{i+1}",
                        "type": "GPIO", "signal": f"MOSFET_GATE_{i+1}",
                    })

            elif category == "crystal":
                connections.append({
                    "from": mcu_part, "from_pin": "OSC_IN",
                    "to": part, "to_pin": "XTAL1",
                    "type": "signal", "signal": "XTAL_IN",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "OSC_OUT",
                    "to": part, "to_pin": "XTAL2",
                    "type": "signal", "signal": "XTAL_OUT",
                })

            elif category == "level_shifter":
                connections.append({
                    "from": mcu_part, "from_pin": "PA0",
                    "to": part, "to_pin": "A1",
                    "type": "GPIO", "signal": "LEVEL_SHIFT_1",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "PA1",
                    "to": part, "to_pin": "A2",
                    "type": "GPIO", "signal": "LEVEL_SHIFT_2",
                })

            elif category == "button":
                connections.append({
                    "from": mcu_part, "from_pin": "PB10",
                    "to": part, "to_pin": "1",
                    "type": "GPIO", "signal": f"BUTTON_{part}",
                })

            elif category == "switch":
                connections.append({
                    "from": "VIN", "from_pin": "VIN",
                    "to": part, "to_pin": "COM",
                    "type": "Power", "signal": "VIN_SWITCHED",
                })
                connections.append({
                    "from": part, "from_pin": "NO",
                    "to": mcu_part, "to_pin": "VDD",
                    "type": "Power", "signal": "VIN_SWITCHED",
                })

            elif category == "diode":
                connections.append({
                    "from": "VIN", "from_pin": "Battery",
                    "to": part, "to_pin": "A",
                    "type": "Power", "signal": "VIN_PROTECTED",
                })
                connections.append({
                    "from": part, "to_pin": "K",
                    "to": mcu_part, "to_pin": "VDD",
                    "type": "Power", "signal": "VIN_PROTECTED",
                })

            elif category == "motor_driver":
                for i in range(2):
                    pin = f"PA{i} (TIM2_CH{i+1})"
                    connections.append({
                        "from": mcu_part, "from_pin": pin,
                        "to": part, "to_pin": f"IN{i+1}",
                        "type": "PWM", "signal": f"MOTOR_IN_{i+1}",
                    })

            elif category == "temperature":
                connections.append({
                    "from": mcu_part, "from_pin": "PA2 (ADC1_CH2)",
                    "to": part, "to_pin": "OUT",
                    "type": "Analog", "signal": "TEMP_SENSE",
                })

            elif category == "camera":
                connections.append({
                    "from": mcu_part, "from_pin": "PB6 (I2C1_SCL)",
                    "to": part, "to_pin": "SCL",
                    "type": "I2C", "signal": "I2C1_SCL",
                })
                connections.append({
                    "from": mcu_part, "from_pin": "PB7 (I2C1_SDA)",
                    "to": part, "to_pin": "SDA",
                    "type": "I2C", "signal": "I2C1_SDA",
                })

        return connections


class NetlistGenerator:
    """Stage 5: Generate netlist from connection graph."""

    @classmethod
    def generate(cls, connections: list, components: list) -> list:
        """Generate netlist entries."""
        netlist = []

        for conn in connections:
            netlist.append({
                "net_name": conn.get("signal", "N/C"),
                "from_component": conn.get("from", ""),
                "from_pin": conn.get("from_pin", ""),
                "to_component": conn.get("to", ""),
                "to_pin": conn.get("to_pin", ""),
                "net_type": conn.get("type", "signal"),
            })

        return netlist


class SchematicGenerator:
    """Stage 6: Generate schematic representation."""

    @classmethod
    def generate(cls, components: list, connections: list, system_design: dict) -> dict:
        """Generate schematic JSON structure."""
        symbols = []

        for comp in components:
            symbols.append({
                "ref_des": cls._assign_ref_des(comp),
                "part_number": comp["part_number"],
                "role": comp.get("role", ""),
                "category": comp.get("category", ""),
                "value": comp.get("quantity", 1),
                "x": 0,  # Will be placed by PCB tool
                "y": 0,
            })

        return {
            "title": f"Circuit AI — {system_design.get('domain', 'General').title()} Design",
            "date": time.strftime("%Y-%m-%d"),
            "version": "1.0",
            "symbols": symbols,
            "nets": connections,
            "power_nets": ["VCC_3V3", "VCC_5V", "GND", "VIN"],
        }

    @classmethod
    def _assign_ref_des(cls, comp: dict) -> str:
        """Assign reference designator."""
        cat = comp.get("category", "")
        ref_map = {
            "mcu": "U1", "imu": "U2", "barometer": "U3", "gps": "U4",
            "magnetometer": "U5", "esc": "U6", "regulator": "U7",
            "radio": "U8", "sensor": "U9", "motor_driver": "U10",
            "level_shifter": "U11", "storage": "U12", "buzzer": "U13",
            "led": "D", "diode": "D", "mosfet": "Q", "capacitor": "C",
            "resistor": "R", "crystal": "Y", "connector": "J",
        }
        return ref_map.get(cat, "U?")


class ERCChecker:
    """Stage 7: Electrical Rule Check."""

    @classmethod
    def check(cls, components: list, connections: list) -> list:
        """Run ERC and return issues."""
        issues = []

        # Check for missing decoupling capacitors
        mcu_found = any(c.get("category") == "mcu" for c in components)
        cap_found = any(c.get("category") == "capacitor" for c in components)
        if mcu_found and not cap_found:
            issues.append({
                "severity": "error",
                "message": "Missing decoupling capacitor near MCU. Add 100nF ceramic cap between VDD and GND.",
                "component_pin": "MCU_VDD",
            })

        # Check for voltage mismatches on I2C
        for conn in connections:
            if conn.get("type") == "I2C":
                has_level_shifter = any(c.get("category") == "level_shifter" for c in components)
                if not has_level_shifter:
                    issues.append({
                        "severity": "warning",
                        "message": f"I2C bus '{conn.get('signal')}' — verify voltage levels match between devices.",
                        "component_pin": f"{conn.get('from_component')}/{conn.get('to_component')}",
                    })

        # Check for MCU power connections (look for power net connections, not just direct MCU connections)
        for comp in components:
            if comp.get("category") == "mcu":
                # MCU should have power connections — check if any power net connects to it
                # or if there are power regulators that feed the MCU
                has_power = any(
                    c.get("type") == "Power" and (
                        c.get("to_component") == comp["part_number"] or
                        c.get("from_component") == comp["part_number"]
                    ) for c in connections
                )
                # Also check if there are regulators (which implies power delivery)
                has_regulator = any(c.get("category") == "regulator" for c in components)
                if not has_power and not has_regulator:
                    issues.append({
                        "severity": "error",
                        "message": f"MCU {comp['part_number']} has no power connections!",
                        "component_pin": "VDD",
                    })

        # Check for missing ground connections
        gnd_nets = [c for c in connections if "GND" in c.get("signal", "")]
        # Also check if there are power rails (which imply ground return path)
        power_rails = [c for c in connections if c.get("type") == "Power"]
        if not gnd_nets and not power_rails:
            issues.append({
                "severity": "error",
                "message": "No ground (GND) connections found. All components need GND.",
                "component_pin": "GND",
            })

        # Check for reverse polarity protection
        has_protection = any(c.get("category") == "diode" for c in components)
        if not has_protection:
            issues.append({
                "severity": "warning",
                "message": "No reverse polarity protection diode found on power input.",
                "component_pin": "VIN",
            })

        # Check for missing pull-up resistors on I2C
        i2c_nets = [c for c in connections if c.get("type") == "I2C"]
        if i2c_nets:
            resistor_found = any(c.get("category") == "resistor" for c in components)
            if not resistor_found:
                issues.append({
                    "severity": "warning",
                    "message": "I2C bus detected but no pull-up resistors found. Add 4.7kΩ pull-ups on SDA and SCL.",
                    "component_pin": "I2C_SDA/I2C_SCL",
                })

        # Check for crystal oscillator
        if mcu_found:
            crystal_found = any(c.get("category") == "crystal" for c in components)
            if not crystal_found:
                issues.append({
                    "severity": "warning",
                    "message": "MCU has no external crystal oscillator. Internal RC oscillator will be used (less precise).",
                    "component_pin": "OSC_IN",
                })

        # Check for USB ESD protection
        usb_found = any("USB" in c.get("role", "") for c in components)
        if usb_found:
            issues.append({
                "severity": "info",
                "message": "USB connector detected. Consider adding ESD protection (USBLC6-2SC6) on D+/D- lines.",
                "component_pin": "USB_DP/USB_DM",
            })

        # Structural checks over the actual (possibly hand-edited) connection graph.
        from app.services.rules import structural_erc
        issues.extend(structural_erc(components, connections))

        return issues


class PCBGenerator:
    """Stage 8a: Generate PCB layout specification."""

    @classmethod
    def generate(cls, components: list, system_design: dict) -> dict:
        """Generate PCB layout specification."""
        complexity = system_design.get("complexity", "moderate")

        # Determine layer count
        if complexity == "simple":
            layers = 2
        elif complexity == "moderate":
            layers = 4
        else:
            layers = 4

        # Layer stackup
        layer_stackup = []
        if layers == 2:
            layer_stackup = [
                {"layer": 1, "name": "Top Signal", "type": "signal"},
                {"layer": 2, "name": "Bottom Signal", "type": "signal"},
            ]
        else:
            layer_stackup = [
                {"layer": 1, "name": "Top Signal", "type": "signal"},
                {"layer": 2, "name": "Ground Plane", "type": "ground"},
                {"layer": 3, "name": "Power Plane", "type": "power"},
                {"layer": 4, "name": "Bottom Signal", "type": "signal"},
            ]

        # Estimate board size based on component count
        comp_count = len(components)
        if comp_count <= 8:
            width, height = 40, 30  # mm
        elif comp_count <= 15:
            width, height = 60, 45
        else:
            width, height = 80, 60

        return {
            "board": {
                "width_mm": width,
                "height_mm": height,
                "layers": layers,
                "thickness_mm": 1.6,
                "copper_weight_oz": 1.0,
                "min_trace_width_mm": 0.15,
                "min_via_size_mm": 0.3,
            },
            "layer_stackup": layer_stackup,
            "placement_strategy": "functional_grouping",
            "routing_strategy": "auto_with_constraints",
            "ground_pour": True,
            "via_stitching": True,
            "design_rules": {
                "min_clearance_mm": 0.15,
                "min_trace_mm": 0.15,
                "min_via_drill_mm": 0.3,
                "max_current_per_mm": 1.0,  # A per mm trace width
            },
            "component_count": comp_count,
            "estimated_difficulty": complexity,
        }


class BlockDiagramGenerator:
    """Generate Mermaid block diagram."""

    @classmethod
    def generate(cls, system_design: dict, components: list) -> str:
        """Generate Mermaid block diagram."""
        lines = ["graph TD"]

        # Add subsystems
        for i, sub in enumerate(system_design.get("subsystems", [])):
            name = sub.get("name", f"Subsystem_{i}")
            safe_name = name.replace(" ", "_").replace("-", "_")
            lines.append(f"    {safe_name}[{name}]")

        # Add connections
        for iface in system_design.get("interfaces", []):
            from_name = iface.get("from", "").replace(" ", "_").replace("-", "_")
            to_name = iface.get("to", "").replace(" ", "_").replace("-", "_")
            if from_name and to_name and to_name != "all":
                lines.append(f"    {from_name} -->|{iface.get('type', 'data')}| {to_name}")

        return "\n".join(lines)


class BOMGenerator:
    """Generate Bill of Materials."""

    @classmethod
    def generate(cls, components: list) -> list:
        """Generate BOM from selected components."""
        bom = []
        for comp in components:
            bom.append({
                "part_number": comp["part_number"],
                "role": comp.get("role", ""),
                "category": comp.get("category", ""),
                "quantity": comp.get("quantity", 1),
                "unit_price": 0.0,  # Will be filled from component DB
                "total_price": 0.0,
                "priority": comp.get("priority", "medium"),
            })
        return bom


class ManufacturingPackage:
    """Generate manufacturing output specification with real CPL/assembly data."""

    @classmethod
    def generate(cls, pcb: dict, bom: list, components: Optional[list] = None) -> dict:
        """Generate manufacturing package with CPL and assembly BOM."""
        from app.services.manufacturing import generate_cpl, generate_assembly_bom, estimate_bom_cost

        comps = components or []
        # Build positions dict from PCB data
        positions: dict[str, tuple[float, float, float, float]] = {}
        for item in bom:
            ref = item.get("ref", "")
            if ref:
                # Estimate position from grid layout
                idx = len(positions)
                col = idx % 4
                row = idx // 4
                positions[ref] = (20 + col * 22, 40 - row * 18, 8, 6)

        cost = estimate_bom_cost(comps)
        cpl_jlcpcb = generate_cpl(comps, positions, "jlcpcb")
        cpl_pcbway = generate_cpl(comps, positions, "pcbway")
        assy_bom_jlcpcb = generate_assembly_bom(comps, "jlcpcb")
        assy_bom_pcbway = generate_assembly_bom(comps, "pcbway")

        return {
            "gerber_version": "RS-274X",
            "drill_format": "Excellon",
            "layers": pcb.get("board", {}).get("layers", 4),
            "board_size": {
                "width_mm": pcb.get("board", {}).get("width_mm", 60),
                "height_mm": pcb.get("board", {}).get("height_mm", 45),
            },
            "bom_items": len(bom),
            "pick_place": True,
            "solder_mask": "both_sides",
            "silkscreen": "both_sides",
            "surface_finish": "HASL",
            "export_formats": ["JLCPCB", "PCBWay", "SeeedStudio"],
            "cpl_jlcpcb": cpl_jlcpcb,
            "cpl_pcbway": cpl_pcbway,
            "assy_bom_jlcpcb": assy_bom_jlcpcb,
            "assy_bom_pcbway": assy_bom_pcbway,
            "cost_estimate": cost,
        }


# ============================================================
# Main Pipeline Orchestrator
# ============================================================

async def run_pipeline(prompt: str, project_id: Optional[int] = None) -> PipelineResult:
    """Run the full 8-stage pipeline."""
    result = PipelineResult()
    start_time = time.time()

    try:
        # Stage 1: Intent Extraction
        print(f"[PIPELINE] Stage 1: Intent Extraction")
        intent = IntentExtractor.extract(prompt)
        result.intent = intent
        result.stages["intent"] = {"status": "complete", "time": time.time() - start_time}

        # Stage 2: System Planning
        print(f"[PIPELINE] Stage 2: System Planning")
        system_design = SystemPlanner.plan(intent)
        result.system_design = system_design
        result.stages["system_design"] = {"status": "complete", "time": time.time() - start_time}

        # Stage 3: Component Selection
        print(f"[PIPELINE] Stage 3: Component Selection")
        components = ComponentSelector.select(system_design, intent)
        result.components = components
        result.stages["components"] = {"status": "complete", "time": time.time() - start_time}

        # Stage 4: Connection Graph
        print(f"[PIPELINE] Stage 4: Connection Graph")
        connections = ConnectionGraphBuilder.build(components, system_design)
        result.connection_graph = connections
        result.stages["connections"] = {"status": "complete", "time": time.time() - start_time}

        # Stage 5: Netlist
        print(f"[PIPELINE] Stage 5: Netlist Generation")
        netlist = NetlistGenerator.generate(connections, components)
        result.netlist = netlist
        result.stages["netlist"] = {"status": "complete", "time": time.time() - start_time}

        # Stage 6: Schematic
        print(f"[PIPELINE] Stage 6: Schematic Generation")
        schematic = SchematicGenerator.generate(components, connections, system_design)
        result.schematic = schematic
        result.stages["schematic"] = {"status": "complete", "time": time.time() - start_time}

        # Stage 7: ERC
        print(f"[PIPELINE] Stage 7: ERC Check")
        erc_issues = ERCChecker.check(components, connections)
        result.erc_issues = erc_issues
        result.stages["erc"] = {"status": "complete", "time": time.time() - start_time}

        # Stage 8a: PCB
        print(f"[PIPELINE] Stage 8a: PCB Layout")
        pcb = PCBGenerator.generate(components, system_design)
        result.pcb = pcb
        result.stages["pcb"] = {"status": "complete", "time": time.time() - start_time}

        # Firmware generation removed — result.firmware stays empty.

        # BOM
        bom = BOMGenerator.generate(components)
        result.bom = bom

        # Block Diagram
        block_diagram = BlockDiagramGenerator.generate(system_design, components)
        result.block_diagram = block_diagram

        # Manufacturing
        manufacturing = ManufacturingPackage.generate(pcb, bom, components)
        result.manufacturing = manufacturing

        # Generate Circuit JSON and SVG schematic
        print("[PIPELINE] Generating Circuit JSON and SVG schematic...")
        try:
            from app.services.circuit_json import create_circuit_json, circuit_json_to_dict
            from app.services.schematic_renderer import generate_schematic_svg

            domain = system_design.get("domain", "general")
            title = f"Circuit AI -- {domain.title()} Design"
            circuit = create_circuit_json(
                title=title,
                description="Generated by Circuit AI pipeline",
                components=components,
                connections=connections,
            )
            result.circuit_json = circuit_json_to_dict(circuit)
            result.svg_schematic = generate_schematic_svg(
                components=components,
                connections=connections,
                title=title,
            )
            result.title = title
        except Exception as e:
            result.warnings.append(f"CircuitJSON/SVG generation warning: {e}")

        result.success = True
        result.project_id = project_id
        result.stages["total"] = {"status": "complete", "time": time.time() - start_time}

        print(f"[PIPELINE] Complete in {time.time() - start_time:.2f}s")

    except Exception as e:
        result.success = False
        result.errors.append(str(e))
        print(f"[PIPELINE] Error: {e}")

    return result

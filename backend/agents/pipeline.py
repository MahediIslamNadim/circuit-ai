"""Circuit AI 2.0 — Multi-Agent Pipeline
Orchestrates all 8 stages from prompt to manufacturing package.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db import (
    get_db, init_db as init_comp_db, seed_components, init_db as init_proj_db,
    create_project, save_design, add_bom_item,
    add_erc_issue, save_netlist, save_firmware, get_bom, get_bom_total,
    get_erc_issues, get_netlist, get_firmware, get_project, update_project
)


# ═══════════════════════════════════════════════════
# STAGE 1: Intent Extraction Agent
# ═══════════════════════════════════════════════════

class IntentAgent:
    """Extracts structured intent from natural language prompt."""

    # Keyword-based extraction (works without API key)
    MCU_KEYWORDS = {
        "stm32f405": {"pn": "STM32F405RGT6", "category": "mcu", "speed": "168MHz", "flash": "1MB"},
        "stm32f407": {"pn": "STM32F407VGT6", "category": "mcu", "speed": "168MHz", "flash": "1MB"},
        "stm32h7": {"pn": "STM32H743VIT6", "category": "mcu", "speed": "480MHz", "flash": "2MB"},
        "stm32": {"pn": "STM32F405RGT6", "category": "mcu", "speed": "168MHz", "flash": "1MB"},
        "esp32": {"pn": "ESP32-S3-WROOM-1-N16R8", "category": "mcu", "speed": "240MHz", "flash": "16MB"},
        "esp32-s3": {"pn": "ESP32-S3-WROOM-1-N16R8", "category": "mcu", "speed": "240MHz", "flash": "16MB"},
        "arduino": {"pn": "STM32F405RGT6", "category": "mcu", "speed": "168MHz", "flash": "1MB"},
    }

    SENSOR_KEYWORDS = {
        "mpu6000": {"pn": "MPU-6000", "category": "imu", "interface": "SPI"},
        "mpu6050": {"pn": "MPU-6000", "category": "imu", "interface": "I2C"},
        "icm42688": {"pn": "ICM-42688-P", "category": "imu", "interface": "SPI"},
        "imu": {"pn": "ICM-42688-P", "category": "imu", "interface": "SPI"},
        "gyro": {"pn": "ICM-42688-P", "category": "imu", "interface": "SPI"},
        "accel": {"pn": "ICM-42688-P", "category": "imu", "interface": "SPI"},
        "bmp280": {"pn": "BMP280", "category": "barometer", "interface": "I2C"},
        "ms5611": {"pn": "MS5611-01BA03", "category": "barometer", "interface": "I2C"},
        "baro": {"pn": "BMP280", "category": "barometer", "interface": "I2C"},
        "barometer": {"pn": "BMP280", "category": "barometer", "interface": "I2C"},
        "gps": {"pn": "NEO-M8N", "category": "gps", "interface": "UART"},
        "neo-m8n": {"pn": "NEO-M8N", "category": "gps", "interface": "UART"},
        "neo-m9n": {"pn": "NEO-M9N", "category": "gps", "interface": "UART"},
    }

    PROJECT_TYPES = {
        "drone": {"category": "drone_fc", "needs_esc": True, "needs_imu": True, "needs_gps": True, "needs_baro": True},
        "flight controller": {"category": "drone_fc", "needs_esc": True, "needs_imu": True, "needs_gps": True, "needs_baro": True},
        "fc": {"category": "drone_fc", "needs_esc": True, "needs_imu": True, "needs_gps": True, "needs_baro": True},
        "iot": {"category": "iot", "needs_wifi": True},
        "smart home": {"category": "iot", "needs_wifi": True},
        "robot": {"category": "robot", "needs_motors": True, "needs_imu": True},
        "sensor": {"category": "sensor_board", "needs_imu": True, "needs_baro": True},
        "power": {"category": "power_management", "needs_regulators": True},
        "led": {"category": "led_controller", "needs_pwm": True},
        "audio": {"category": "audio", "needs_dac": True},
    }

    def extract(self, prompt):
        prompt_lower = prompt.lower()

        # Detect MCU
        mcu = None
        for kw, info in self.MCU_KEYWORDS.items():
            if kw in prompt_lower:
                mcu = info
                break
        if not mcu:
            mcu = {"pn": "STM32F405RGT6", "category": "mcu", "speed": "168MHz", "flash": "1MB"}

        # Detect sensors
        sensors = []
        for kw, info in self.SENSOR_KEYWORDS.items():
            if kw in prompt_lower:
                if not any(s["pn"] == info["pn"] for s in sensors):
                    sensors.append(info)

        # Detect project type
        project_type = "generic"
        type_info = {"category": "generic"}
        for kw, info in self.PROJECT_TYPES.items():
            if kw in prompt_lower:
                project_type = kw
                type_info = info
                break

        # Detect communication needs
        comms = []
        if "wifi" in prompt_lower or "esp" in mcu["pn"].lower():
            comms.append("WiFi")
        if "bluetooth" in prompt_lower or "ble" in prompt_lower:
            comms.append("BLE")
        if "gps" in prompt_lower or any(s["category"] == "gps" for s in sensors):
            comms.append("UART-GPS")
        if "can" in prompt_lower or "canbus" in prompt_lower:
            comms.append("CAN")

        # Detect power requirements
        power = {"input": "7.4-25V (2-6S LiPo)", "outputs": ["3.3V", "5V"]}
        if "12v" in prompt_lower:
            power["input"] = "12V"
        if "5v" in prompt_lower:
            power["input"] = "5V"

        # Detect outputs
        outputs = []
        if "esc" in prompt_lower or "motor" in prompt_lower or type_info.get("needs_esc"):
            outputs.append("6x PWM (ESC)")
        if "pwm" in prompt_lower:
            outputs.append("PWM outputs")
        if "servo" in prompt_lower:
            outputs.append("Servo outputs")

        return {
            "project_type": project_type,
            "category": type_info["category"],
            "mcu": mcu,
            "sensors": sensors,
            "communication": comms,
            "power": power,
            "outputs": outputs,
            "raw_prompt": prompt,
        }


# ═══════════════════════════════════════════════════
# STAGE 2: System Planning Agent
# ═══════════════════════════════════════════════════

class SystemPlanningAgent:
    """Creates system architecture from intent."""

    def plan(self, intent):
        mcu = intent["mcu"]["pn"]
        category = intent["category"]

        # Build system blocks based on category
        blocks = {
            "mcu": {"name": mcu, "role": "Main Controller"},
            "power": {"name": "Power Management", "role": "Voltage regulation and distribution"},
            "sensors": [],
            "outputs": [],
            "communication": [],
            "support": [
                {"name": "Decoupling Capacitors", "role": "Power supply filtering"},
                {"name": "Crystal Oscillator", "role": "Clock source"},
                {"name": "Status LEDs", "role": "Visual indicators"},
                {"name": "Debug Interface", "role": "SWD/JTAG programming"},
            ]
        }

        for s in intent["sensors"]:
            blocks["sensors"].append({
                "name": s["pn"],
                "role": s["category"],
                "interface": s.get("interface", "TBD")
            })

        for o in intent["outputs"]:
            blocks["outputs"].append({"name": o, "role": "Actuator output"})

        for c in intent["communication"]:
            blocks["communication"].append({"name": c, "role": "Data link"})

        # Define interfaces
        interfaces = []
        spi_devices = [s for s in intent["sensors"] if s.get("interface") == "SPI"]
        i2c_devices = [s for s in intent["sensors"] if s.get("interface") == "I2C"]

        if spi_devices:
            interfaces.append({
                "name": "SPI1",
                "type": "SPI",
                "role": "High-speed sensor bus",
                "devices": [s["pn"] for s in spi_devices]
            })
        if i2c_devices:
            interfaces.append({
                "name": "I2C1",
                "type": "I2C",
                "role": "Low-speed sensor bus",
                "devices": [s["pn"] for s in i2c_devices]
            })
        if "UART-GPS" in intent["communication"]:
            interfaces.append({
                "name": "USART2",
                "type": "UART",
                "role": "GPS communication",
                "devices": ["NEO-M8N"]
            })
        if any("PWM" in o for o in intent["outputs"]):
            interfaces.append({
                "name": "TIM1/TIM8",
                "type": "PWM",
                "role": "Motor/ESC control",
                "devices": ["ESC1-6"]
            })

        return {
            "system_name": f"{category.upper()} System",
            "blocks": blocks,
            "interfaces": interfaces,
            "power_tree": intent["power"],
        }


# ═══════════════════════════════════════════════════
# STAGE 3: Component Selection Agent
# ═══════════════════════════════════════════════════

class ComponentSelectionAgent:
    """Selects specific components from the database."""

    def __init__(self):
        init_comp_db()
        self.conn = get_db()

    def select(self, system_plan, intent):
        components = []
        mcu_pn = intent["mcu"]["pn"]

        # Add MCU
        mcu = self.conn.execute("SELECT * FROM components WHERE part_number=?", (mcu_pn,)).fetchone()
        if mcu:
            components.append({
                "part_number": mcu["part_number"],
                "manufacturer": mcu["manufacturer"],
                "category": "mcu",
                "description": mcu["description"],
                "specs": json.loads(mcu["specs"]) if mcu["specs"] else {},
                "quantity": 1,
                "unit_price": 8.50,
            })

        # Add sensors
        for sensor in intent["sensors"]:
            s = self.conn.execute("SELECT * FROM components WHERE part_number=?", (sensor["pn"],)).fetchone()
            if s:
                components.append({
                    "part_number": s["part_number"],
                    "manufacturer": s["manufacturer"],
                    "category": s["category"],
                    "description": s["description"],
                    "specs": json.loads(s["specs"]) if s["specs"] else {},
                    "quantity": 1,
                    "unit_price": self._estimate_price(s["category"]),
                })

        # Add GPS if needed
        if "UART-GPS" in intent["communication"]:
            gps = self.conn.execute("SELECT * FROM components WHERE part_number='NEO-M8N'").fetchone()
            if gps:
                components.append({
                    "part_number": gps["part_number"],
                    "manufacturer": gps["manufacturer"],
                    "category": "gps",
                    "description": gps["description"],
                    "specs": json.loads(gps["specs"]) if gps["specs"] else {},
                    "quantity": 1,
                    "unit_price": 18.00,
                })

        # Add power regulators
        components.append({
            "part_number": "AMS1117-3.3",
            "manufacturer": "AMS",
            "category": "regulator",
            "description": "3.3V LDO Regulator, 1A",
            "specs": {"output": "3.3V", "max_current": "1A"},
            "quantity": 2,
            "unit_price": 0.15,
        })

        components.append({
            "part_number": "MP1584EN",
            "manufacturer": "MPS",
            "category": "regulator",
            "description": "Buck Converter, 3A, for 5V rail",
            "specs": {"type": "Buck", "max_current": "3A"},
            "quantity": 1,
            "unit_price": 1.20,
        })

        # Add decoupling capacitors
        components.append({
            "part_number": "CL10B104KB8NNNC",
            "manufacturer": "Samsung",
            "category": "capacitor",
            "description": "100nF MLCC, 50V, X7R (decoupling)",
            "specs": {"capacitance": "100nF", "voltage": "50V"},
            "quantity": 10,
            "unit_price": 0.01,
        })

        components.append({
            "part_number": "CL05B104KO5NNNC",
            "manufacturer": "Samsung",
            "category": "capacitor",
            "description": "10uF MLCC, 16V, X5R (bulk decoupling)",
            "specs": {"capacitance": "10uF", "voltage": "16V"},
            "quantity": 3,
            "unit_price": 0.05,
        })

        # Add crystal
        components.append({
            "part_number": "ABM3B-8.000MHZ",
            "manufacturer": "Abracon",
            "category": "crystal",
            "description": "8MHz Crystal Oscillator",
            "specs": {"frequency": "8MHz"},
            "quantity": 1,
            "unit_price": 0.30,
        })

        # Add status LEDs
        components.append({
            "part_number": "KT-0603R",
            "manufacturer": "Various",
            "category": "led",
            "description": "Red LED, 0603 (status)",
            "specs": {"color": "red"},
            "quantity": 2,
            "unit_price": 0.02,
        })

        components.append({
            "part_number": "KT-0603G",
            "manufacturer": "Various",
            "category": "led",
            "description": "Green LED, 0603 (power)",
            "specs": {"color": "green"},
            "quantity": 1,
            "unit_price": 0.02,
        })

        # Add resistors for LEDs
        components.append({
            "part_number": "RC0603FR-071KL",
            "manufacturer": "Yageo",
            "category": "resistor",
            "description": "1kΩ Resistor, 0603 (LED current limiting)",
            "specs": {"resistance": "1kΩ"},
            "quantity": 3,
            "unit_price": 0.005,
        })

        # Add ferrite bead for power filtering
        components.append({
            "part_number": "BLM18PG221SN1D",
            "manufacturer": "Murata",
            "category": "ferrite_bead",
            "description": "Ferrite Bead, 220Ω @ 100MHz",
            "specs": {"impedance": "220Ω"},
            "quantity": 2,
            "unit_price": 0.05,
        })

        # Add ESD protection
        components.append({
            "part_number": "PESD5V0S1BA",
            "manufacturer": "NXP",
            "category": "tvs_diode",
            "description": "TVS Diode, 5V ESD Protection",
            "specs": {"type": "TVS"},
            "quantity": 4,
            "unit_price": 0.10,
        })

        # Add USB connector
        components.append({
            "part_number": "USB4085-GF-A",
            "manufacturer": "GCT",
            "category": "connector",
            "description": "USB Type-C Receptacle",
            "specs": {"type": "USB-C"},
            "quantity": 1,
            "unit_price": 0.50,
        })

        # Add CAN transceiver if CAN mentioned
        if "CAN" in intent["communication"]:
            components.append({
                "part_number": "MCP2562FD",
                "manufacturer": "Microchip",
                "category": "can_transceiver",
                "description": "CAN FD Transceiver",
                "specs": {"type": "CAN FD"},
                "quantity": 1,
                "unit_price": 1.50,
            })

        # Add PWM driver for LED projects
        if intent["category"] == "led_controller":
            components.append({
                "part_number": "PCA9685",
                "manufacturer": "NXP",
                "category": "pwm_driver",
                "description": "16-channel 12-bit PWM Driver",
                "specs": {"channels": 16},
                "quantity": 1,
                "unit_price": 1.80,
            })

        # Add flash memory
        components.append({
            "part_number": "W25Q128JVSIG",
            "manufacturer": "Winbond",
            "category": "flash",
            "description": "128Mbit SPI Flash",
            "specs": {"capacity": "128Mbit"},
            "quantity": 1,
            "unit_price": 0.80,
        })

        # Add MicroSD slot
        components.append({
            "part_number": "DM3AT-SF-PEJM5",
            "manufacturer": "Hirose",
            "category": "connector",
            "description": "MicroSD Card Slot",
            "specs": {"type": "MicroSD"},
            "quantity": 1,
            "unit_price": 0.80,
        })

        self.conn.close()
        return components

    def _estimate_price(self, category):
        prices = {
            "mcu": 8.50, "imu": 5.00, "barometer": 3.50, "gps": 18.00,
            "regulator": 0.50, "esc": 25.00, "sensor": 2.00,
        }
        return prices.get(category, 1.00)


# ═══════════════════════════════════════════════════
# STAGE 4: Connection Graph Agent
# ═══════════════════════════════════════════════════

class ConnectionGraphAgent:
    """Creates connection graph between components."""

    def build(self, components, system_plan, intent):
        mcu_pn = intent["mcu"]["pn"]
        connections = []

        # Power connections
        for comp in components:
            if comp["category"] == "mcu":
                connections.append({
                    "from": "AMS1117-3.3", "from_pin": "OUT",
                    "to": comp["part_number"], "to_pin": "VDD",
                    "type": "power", "label": "3.3V"
                })
                connections.append({
                    "from": "AMS1117-3.3", "from_pin": "OUT",
                    "to": comp["part_number"], "to_pin": "VDDA",
                    "type": "power", "label": "3.3V (Analog)"
                })

        # Sensor connections
        for sensor in intent["sensors"]:
            pn = sensor["pn"]
            iface = sensor.get("interface", "SPI")

            if iface == "SPI":
                connections.extend([
                    {"from": mcu_pn, "from_pin": "PA5", "to": pn, "to_pin": "SCL", "type": "SPI", "label": "SCK"},
                    {"from": mcu_pn, "from_pin": "PA6", "to": pn, "to_pin": "SDA", "type": "SPI", "label": "MISO"},
                    {"from": mcu_pn, "from_pin": "PA7", "to": pn, "to_pin": "SDO", "type": "SPI", "label": "MOSI"},
                    {"from": mcu_pn, "from_pin": "PA4", "to": pn, "to_pin": "CS", "type": "GPIO", "label": "NSS"},
                    {"from": mcu_pn, "from_pin": "PB0", "to": pn, "to_pin": "INT", "type": "GPIO", "label": "DRDY"},
                ])
            elif iface == "I2C":
                connections.extend([
                    {"from": mcu_pn, "from_pin": "PB6", "to": pn, "to_pin": "SCK", "type": "I2C", "label": "SCL"},
                    {"from": mcu_pn, "from_pin": "PB7", "to": pn, "to_pin": "SDI", "type": "I2C", "label": "SDA"},
                ])

        # GPS connection
        if "UART-GPS" in intent["communication"]:
            connections.extend([
                {"from": mcu_pn, "from_pin": "PA2", "to": "NEO-M8N", "to_pin": "TXD", "type": "UART", "label": "GPS_TX"},
                {"from": mcu_pn, "from_pin": "PA3", "to": "NEO-M8N", "to_pin": "RXD", "type": "UART", "label": "GPS_RX"},
            ])

        # PWM/ESC connections
        if any("PWM" in o for o in intent["outputs"]):
            pwm_pins = ["PA8", "PA9", "PA10", "PA11", "PB8", "PB9"]
            for i in range(6):
                connections.append({
                    "from": mcu_pn, "from_pin": pwm_pins[i] if i < len(pwm_pins) else f"PE{i+2}",
                    "to": f"ESC{i+1}", "to_pin": "SIGNAL",
                    "type": "PWM", "label": f"PWM_CH{i+1}"
                })

        # I2C for barometer
        baro_sensors = [s for s in intent["sensors"] if s.get("interface") == "I2C"]
        for baro in baro_sensors:
            connections.extend([
                {"from": mcu_pn, "from_pin": "PB6", "to": baro["pn"], "to_pin": "SCK", "type": "I2C", "label": "SCL"},
                {"from": mcu_pn, "from_pin": "PB7", "to": baro["pn"], "to_pin": "SDI", "type": "I2C", "label": "SDA"},
            ])

        # Decoupling caps (connected to power rails)
        for comp in components:
            if comp["category"] == "capacitor":
                for target in components:
                    if target["category"] == "mcu":
                        connections.append({
                            "from": "3.3V", "from_pin": "RAIL",
                            "to": target["part_number"], "to_pin": "VDD",
                            "type": "power", "label": "Decoupling"
                        })
                        break
                break

        return connections


# ═══════════════════════════════════════════════════
# STAGE 5: Netlist Generator
# ═══════════════════════════════════════════════════

class NetlistGenerator:
    """Generates netlist from connection graph."""

    def generate(self, components, connections, project_name):
        nets = []
        for conn in connections:
            nets.append({
                "name": conn["label"],
                "from": {"component": conn["from"], "pin": conn["from_pin"]},
                "to": {"component": conn["to"], "pin": conn["to_pin"]},
                "type": conn["type"],
            })

        # Group by net type
        power_nets = [n for n in nets if n["type"] == "power"]
        signal_nets = [n for n in nets if n["type"] != "power"]

        return {
            "project": project_name,
            "version": "1.0",
            "components": [{"ref": self._make_ref(c["part_number"]), "part_number": c["part_number"],
                           "category": c["category"], "value": c.get("description", "")}
                          for c in components],
            "nets": nets,
            "power_nets": power_nets,
            "signal_nets": signal_nets,
            "net_count": len(nets),
            "component_count": len(components),
        }

    def _make_ref(self, part_number):
        prefix = {
            "mcu": "U", "imu": "U", "barometer": "U", "gps": "U",
            "regulator": "U", "capacitor": "C", "resistor": "R",
            "led": "D", "crystal": "Y", "connector": "J",
            "ferrite_bead": "FB", "tvs_diode": "D", "can_transceiver": "U",
            "pwm_driver": "U", "flash": "U", "esc": "U",
        }
        # Simple ref: prefix + index
        cat = "U"
        for k, v in prefix.items():
            if k in part_number.lower():
                cat = v
                break
        return f"{cat}?"  # Will be assigned during schematic generation


# ═══════════════════════════════════════════════════
# STAGE 6: Schematic Generator (KiCad export)
# ═══════════════════════════════════════════════════

class SchematicGenerator:
    """Generates KiCad schematic file."""

    def generate_kicad(self, netlist, project_name):
        lines = []
        lines.append(f"(kicad_sch (version 20240101) (generator circuit_ai)")
        lines.append(f"")
        lines.append(f"  (uuid \"{self._gen_uuid()}\")")
        lines.append(f"  (paper \"A3\")")
        lines.append(f"  (title_block")
        lines.append(f"    (title \"{project_name}\")")
        lines.append(f"    (date \"{self._today()}\")")
        lines.append(f"    (rev \"1.0\")")
        lines.append(f"    (company \"Circuit AI 2.0\")")
        lines.append(f"  )")
        lines.append(f"")

        # Add symbols for each component
        x, y = 100, 100
        ref_idx = {}
        for comp in netlist["components"]:
            ref = self._assign_ref(comp["category"], ref_idx)
            lines.append(f"  (symbol (lib_id \"{self._kicad_symbol(comp)}\") (at {x} {y} 0)")
            lines.append(f"    (unit 1)")
            lines.append(f"    (in_bom yes) (on_board yes)")
            lines.append(f"    (uuid \"{self._gen_uuid()}\")")
            lines.append(f"    (property \"Reference\" \"{ref}\" (at {x} {y-5} 0)")
            lines.append(f"      (effects (font (size 1.27 1.27)))")
            lines.append(f"    )")
            lines.append(f"    (property \"Value\" \"{comp['part_number']}\" (at {x} {y+5} 0)")
            lines.append(f"      (effects (font (size 1.27 1.27)))")
            lines.append(f"    )")
            lines.append(f"  )")
            x += 50
            if x > 300:
                x = 100
                y += 50

        # Add power symbols
        lines.append(f"  (symbol (lib_id \"power:+3V3\") (at 50 50 0)")
        lines.append(f"    (unit 1) (in_bom yes) (on_board yes)")
        lines.append(f"    (uuid \"{self._gen_uuid()}\")")
        lines.append(f"    (property \"Reference\" \"#PWR01\" (at 50 45 0)")
        lines.append(f"      (effects (font (size 1.27 1.27)))")
        lines.append(f"    )")
        lines.append(f"  )")

        lines.append(f"  (symbol (lib_id \"power:GND\") (at 50 300 0)")
        lines.append(f"    (unit 1) (in_bom yes) (on_board yes)")
        lines.append(f"    (uuid \"{self._gen_uuid()}\")")
        lines.append(f"    (property \"Reference\" \"#PWR02\" (at 50 305 0)")
        lines.append(f"      (effects (font (size 1.27 1.27)))")
        lines.append(f"    )")
        lines.append(f"  )")

        # Add wires for connections
        for net in netlist["nets"]:
            if net["type"] == "power":
                lines.append(f"  (wire (pts (xy 50 50) (xy 100 100))")
                lines.append(f"    (stroke (width 0) (type default))")
                lines.append(f"    (uuid \"{self._gen_uuid()}\")")
                lines.append(f"  )")

        lines.append(f")")
        return "\n".join(lines)

    def _kicad_symbol(self, comp):
        cat = comp["category"]
        mapping = {
            "mcu": "MCU_ST_STM32F4:STM32F405RGTx",
            "imu": "Sensor_Motion:ICM-42688-P",
            "barometer": "Sensor_Pressure:BMP280",
            "gps": "RF_GPS:NEO-M8N",
            "regulator": "Regulator_Linear:AMS1117-3.3",
            "capacitor": "Device:C",
            "resistor": "Device:R",
            "led": "Device:LED",
            "crystal": "Device:Crystal",
            "connector": "Connector:USB_C_Receptacle",
            "ferrite_bead": "Device:FerriteBead",
            "tvs_diode": "Device:D_TVS",
            "can_transceiver": "Interface_CAN:MCP2562FD",
            "pwm_driver": "Driver_LED:PCA9685",
            "flash": "Memory_Flash:W25Q128",
            "esc": "Driver_Motor:ESC",
        }
        return mapping.get(cat, "Device:R")

    def _assign_ref(self, category, idx):
        prefix = {"mcu": "U", "imu": "U", "barometer": "U", "gps": "U",
                  "regulator": "U", "capacitor": "C", "resistor": "R",
                  "led": "D", "crystal": "Y", "connector": "J",
                  "ferrite_bead": "FB", "tvs_diode": "D", "can_transceiver": "U",
                  "pwm_driver": "U", "flash": "U", "esc": "U"}
        p = prefix.get(category, "U")
        idx[p] = idx.get(p, 0) + 1
        return f"{p}{idx[p]}"

    def _gen_uuid(self):
        import uuid
        return str(uuid.uuid4())

    def _today(self):
        from datetime import date
        return date.today().isoformat()


# ═══════════════════════════════════════════════════
# STAGE 7: ERC Agent (Electrical Rule Checker)
# ═══════════════════════════════════════════════════

class ERCAgent:
    """Checks electrical rules and generates warnings."""

    def check(self, components, connections):
        issues = []

        # Check 1: Missing decoupling capacitors
        has_decoupling = any(c["category"] == "capacitor" and "100nF" in c.get("description", "")
                            for c in components)
        has_mcu = any(c["category"] == "mcu" for c in components)
        if has_mcu and not has_decoupling:
            issues.append({
                "severity": "error",
                "message": "Missing decoupling capacitors near MCU. Add 100nF MLCC on each VDD pin.",
                "component": "MCU", "pin": "VDD"
            })

        # Check 2: Voltage level mismatches
        for conn in connections:
            if conn["type"] == "I2C":
                # Check if level shifting needed
                has_5v_device = any("5V" in c.get("description", "") for c in components)
                has_3v3_mcu = any(c["category"] == "mcu" and "3.3" in str(c.get("specs", {}))
                                  for c in components)
                if has_5v_device and has_3v3_mcu:
                    issues.append({
                        "severity": "warning",
                        "message": f"Possible voltage mismatch on I2C bus '{conn['label']}': 5V device connected to 3.3V MCU. Consider adding level shifter (TXB0108).",
                        "component": conn["to"], "pin": conn["to_pin"]
                    })

        # Check 3: Missing pull-up resistors for I2C
        i2c_conns = [c for c in connections if c["type"] == "I2C"]
        if i2c_conns:
            has_pullup = any("pull" in c.get("description", "").lower() or
                           ("resistor" in c["category"] and "4.7k" in c.get("description", "").lower())
                           for c in components)
            if not has_pullup:
                issues.append({
                    "severity": "warning",
                    "message": "I2C bus missing pull-up resistors. Add 4.7kΩ pull-ups on SDA and SCL lines.",
                    "component": "I2C Bus", "pin": "SDA/SCL"
                })

        # Check 4: Missing crystal for MCU
        has_crystal = any(c["category"] == "crystal" for c in components)
        if has_mcu and not has_crystal:
            issues.append({
                "severity": "warning",
                "message": "No external crystal oscillator found. MCU will use internal RC oscillator (less accurate).",
                "component": "MCU", "pin": "OSC"
            })

        # Check 5: Power rail completeness
        has_3v3_reg = any("3.3V" in c.get("description", "") and c["category"] == "regulator"
                         for c in components)
        has_5v_reg = any("5V" in c.get("description", "") and c["category"] == "regulator"
                        for c in components)
        if has_mcu and not has_3v3_reg:
            issues.append({
                "severity": "error",
                "message": "Missing 3.3V voltage regulator for MCU.",
                "component": "Power", "pin": "3.3V"
            })

        # Check 6: GPS power supply
        has_gps = any(c["category"] == "gps" for c in components)
        if has_gps:
            gps_3v3 = any(c["category"] == "regulator" and "3.3V" in c.get("description", "")
                         for c in components)
            if not gps_3v3:
                issues.append({
                    "severity": "warning",
                    "message": "GPS module needs 3.3V supply. Ensure power rail is adequate.",
                    "component": "NEO-M8N", "pin": "VCC"
                })

        # Check 7: ESC/Motor power
        has_esc = any("ESC" in c.get("part_number", "") or "esc" in c.get("description", "").lower()
                     for c in components)
        if has_esc:
            issues.append({
                "severity": "info",
                "message": "ESC requires direct battery voltage (7.4-25V). Ensure adequate power path and capacitor bank.",
                "component": "ESC", "pin": "VCC"
            })

        # Check 8: Missing ground connections
        gnd_conns = [c for c in connections if "GND" in c.get("to_pin", "") or "GND" in c.get("from_pin", "")]
        if len(gnd_conns) < 2:
            issues.append({
                "severity": "warning",
                "message": "Very few ground connections detected. Ensure all components have proper ground.",
                "component": "Global", "pin": "GND"
            })

        # Check 9: USB ESD protection
        has_usb = any("USB" in c.get("description", "") for c in components)
        has_tvs = any(c["category"] == "tvs_diode" for c in components)
        if has_usb and not has_tvs:
            issues.append({
                "severity": "warning",
                "message": "USB port missing ESD protection. Add TVS diodes (PESD5V0S1BA) on D+/D- lines.",
                "component": "USB", "pin": "D+/D-"
            })

        # Check 10: SPI bus integrity
        spi_conns = [c for c in connections if c["type"] == "SPI"]
        if spi_conns:
            has_cs = any("CS" in c.get("to_pin", "") or "NSS" in c.get("to_pin", "")
                        for c in connections)
            if not has_cs:
                issues.append({
                    "severity": "error",
                    "message": "SPI bus missing chip select line.",
                    "component": "SPI", "pin": "CS"
                })

        return issues


# ═══════════════════════════════════════════════════
# STAGE 8: PCB Layout Agent
# ═══════════════════════════════════════════════════

class PCBLayoutAgent:
    """Generates PCB layout specification."""

    def generate(self, components, connections, intent):
        # Determine layer count based on complexity
        layer_count = 2 if len(components) < 10 else 4

        # Generate placement strategy
        placement = {
            "strategy": "functional_grouping",
            "groups": [
                {"name": "MCU Core", "components": [c["part_number"] for c in components if c["category"] == "mcu"],
                 "position": "center", "priority": 1},
                {"name": "Power Management", "components": [c["part_number"] for c in components if c["category"] in ("regulator", "ferrite_bead")],
                 "position": "edge_near_connector", "priority": 2},
                {"name": "Sensors", "components": [c["part_number"] for c in components if c["category"] in ("imu", "barometer", "gps")],
                 "position": "near_mcu", "priority": 3},
                {"name": "Decoupling", "components": [c["part_number"] for c in components if c["category"] == "capacitor"],
                 "position": "near_pins", "priority": 1},
                {"name": "Connectors", "components": [c["part_number"] for c in components if c["category"] == "connector"],
                 "position": "edge", "priority": 2},
                {"name": "Passives", "components": [c["part_number"] for c in components if c["category"] in ("resistor", "led", "crystal")],
                 "position": "near_related", "priority": 4},
            ]
        }

        # Layer stackup
        if layer_count == 4:
            layer_stackup = [
                {"layer": "Top", "type": "Signal", "description": "Component placement, signal routing"},
                {"layer": "Inner1", "type": "Ground", "description": "Continuous ground plane"},
                {"layer": "Inner2", "type": "Power", "description": "Power planes (3.3V, 5V)"},
                {"layer": "Bottom", "type": "Signal", "description": "Signal routing, remaining components"},
            ]
        else:
            layer_stackup = [
                {"layer": "Top", "type": "Signal", "description": "Components and routing"},
                {"layer": "Bottom", "type": "Signal", "description": "Routing and ground pour"},
            ]

        # Design rules
        design_rules = {
            "min_trace_width": "0.2mm (8mil)",
            "min_via_size": "0.3mm drill, 0.6mm pad",
            "min_clearance": "0.15mm (6mil)",
            "copper_weight": "1oz (35um)",
            "board_thickness": "1.6mm",
            "surface_finish": "HASL or ENIG",
            "solder_mask": "Matte Black",
        }

        # Routing strategy
        routing = {
            "priority": ["power", "SPI", "I2C", "UART", "GPIO"],
            "differential_pairs": [],
            "length_matching": ["SPI SCK to all devices"],
            "keep_out_zones": ["Crystal oscillator area", "GPS antenna keepout"],
        }

        return {
            "layer_count": layer_count,
            "layer_stackup": layer_stackup,
            "placement": placement,
            "design_rules": design_rules,
            "routing": routing,
            "estimated_board_size": self._estimate_size(components),
        }

    def _estimate_size(self, components):
        count = len(components)
        if count < 10:
            return {"width": "30mm", "height": "30mm", "area": "900mm²"}
        elif count < 20:
            return {"width": "50mm", "height": "40mm", "area": "2000mm²"}
        else:
            return {"width": "70mm", "height": "50mm", "area": "3500mm²"}


# ═══════════════════════════════════════════════════
# STAGE 9: Firmware Generator
# ═══════════════════════════════════════════════════

class FirmwareGenerator:
    """Generates firmware skeleton code."""

    def generate(self, components, connections, intent, framework="stm32cube"):
        mcu = intent["mcu"]["pn"]
        category = intent["category"]

        if "stm32" in mcu.lower():
            return self._generate_stm32(components, connections, intent, framework)
        elif "esp32" in mcu.lower():
            return self._generate_esp32(components, connections, intent)
        else:
            return self._generate_arduino(components, connections, intent)

    def _generate_stm32(self, components, connections, intent, framework):
        mcu = intent["mcu"]["pn"]
        sensors = intent["sensors"]

        if framework == "stm32cube":
            code = f"""/* Circuit AI 2.0 — STM32Cube Firmware
 * MCU: {mcu}
 * Generated: Auto-generated skeleton
 */

#include "main.h"
#include "cmsis_os.h"
#include <string.h>
#include <stdio.h>

/* Private variables */
SPI_HandleTypeDef hspi1;
I2C_HandleTypeDef hi2c1;
UART_HandleTypeDef huart2;
TIM_HandleTypeDef htim1;
TIM_HandleTypeDef htim8;

/* Function prototypes */
void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_SPI1_Init(void);
static void MX_I2C1_Init(void);
static void MX_USART2_Init(void);
static void MX_TIM1_Init(void);
static void MX_TIM8_Init(void);

/**
 * @brief  The application entry point.
 */
int main(void) {{
    HAL_Init();
    SystemClock_Config();
    MX_GPIO_Init();
    MX_SPI1_Init();
    MX_I2C1_Init();
    MX_USART2_Init();
    MX_TIM1_Init();
    MX_TIM8_Init();

    /* Initialize peripherals */
    /* TODO: Add sensor initialization here */

    /* Infinite loop */
    while (1) {{
        /* TODO: Add main loop code */
        /* 1. Read IMU data via SPI */
        /* 2. Read Barometer via I2C */
        /* 3. Read GPS via UART */
        /* 4. Process sensor fusion */
        /* 5. Control outputs (PWM) */
        osDelay(10);
    }}
}}

/* SPI1 Init — IMU Interface */
static void MX_SPI1_Init(void) {{
    hspi1.Instance = SPI1;
    hspi1.Init.Mode = SPI_MODE_MASTER;
    hspi1.Init.Direction = SPI_DIRECTION_2LINES;
    hspi1.Init.DataSize = SPI_DATASIZE_8BIT;
    hspi1.Init.CLKPolarity = SPI_POLARITY_LOW;
    hspi1.Init.CLKPhase = SPI_PHASE_1EDGE;
    hspi1.Init.NSS = SPI_NSS_SOFT;
    hspi1.Init.BaudRatePrescaler = SPI_BAUDRATEPRESCALER_16;
    hspi1.Init.FirstBit = SPI_FIRSTBIT_MSB;
    if (HAL_SPI_Init(&hspi1) != HAL_OK) {{
        Error_Handler();
    }}
}}

/* I2C1 Init — Barometer Interface */
static void MX_I2C1_Init(void) {{
    hi2c1.Instance = I2C1;
    hi2c1.Init.ClockSpeed = 400000;
    hi2c1.Init.DutyCycle = I2C_DUTYCYCLE_2;
    hi2c1.Init.OwnAddress1 = 0;
    hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    if (HAL_I2C_Init(&hi2c1) != HAL_OK) {{
        Error_Handler();
    }}
}}

/* USART2 Init — GPS Interface */
static void MX_USART2_Init(void) {{
    huart2.Instance = USART2;
    huart2.Init.BaudRate = 9600;
    huart2.Init.WordLength = UART_WORDLENGTH_8B;
    huart2.Init.StopBits = UART_STOPBITS_1;
    huart2.Init.Parity = UART_PARITY_NONE;
    huart2.Init.Mode = UART_MODE_TX_RX;
    if (HAL_UART_Init(&huart2) != HAL_OK) {{
        Error_Handler();
    }}
}}

/* TIM1 Init — PWM for ESC/Motors */
static void MX_TIM1_Init(void) {{
    htim1.Instance = TIM1;
    htim1.Init.Prescaler = 84 - 1;
    htim1.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim1.Init.Period = 20000 - 1;
    htim1.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    if (HAL_TIM_PWM_Init(&htim1) != HAL_OK) {{
        Error_Handler();
    }}
}}

/* TIM8 Init — Additional PWM */
static void MX_TIM8_Init(void) {{
    htim8.Instance = TIM8;
    htim8.Init.Prescaler = 84 - 1;
    htim8.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim8.Init.Period = 20000 - 1;
    htim8.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    if (HAL_TIM_PWM_Init(&htim8) != HAL_OK) {{
        Error_Handler();
    }}
}}

/* GPIO Init */
static void MX_GPIO_Init(void) {{
    GPIO_InitTypeDef GPIO_InitStruct = {{0}};
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();

    /* Status LED */
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0, GPIO_PIN_RESET);
    GPIO_InitStruct.Pin = GPIO_PIN_0;
    GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
    GPIO_InitStruct.Pull = GPIO_NOPULL;
    GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(GPIOB, &GPIO_InitStruct);
}}

void Error_Handler(void) {{
    __disable_irq();
    while (1) {{
        /* Error: toggle LED rapidly */
    }}
}}

#ifdef USE_FULL_ASSERT
void assert_failed(uint8_t *file, uint32_t line) {{
    /* User can add reporting here */
}}
#endif
"""
        else:
            # Arduino-style
            code = f"""/* Circuit AI 2.0 — Arduino Firmware
 * MCU: {mcu}
 * Generated: Auto-generated skeleton
 */

#include <Wire.h>
#include <SPI.h>

// Pin Definitions
#define LED_PIN       13
#define IMU_CS_PIN    10
#define BARO_ADDR     0x76
#define GPS_BAUD      9600

// PWM Pins for ESC
const int escPins[] = {{3, 5, 6, 9, 10, 11}};
const int numESCs = 6;

void setup() {{
    Serial.begin(115200);
    Serial1.begin(GPS_BAUD);

    Wire.begin();
    SPI.begin();

    // Initialize IMU
    pinMode(IMU_CS_PIN, OUTPUT);
    digitalWrite(IMU_CS_PIN, HIGH);

    // Initialize ESC pins
    for (int i = 0; i < numESCs; i++) {{
        pinMode(escPins[i], OUTPUT);
        analogWrite(escPins[i], 0);
    }}

    // Initialize LED
    pinMode(LED_PIN, OUTPUT);

    Serial.println("Circuit AI — System Ready");
}}

void loop() {{
    // 1. Read sensors
    // readIMU();
    // readBarometer();
    // readGPS();

    // 2. Process data
    // processSensorFusion();

    // 3. Control outputs
    // updateESC();

    // 4. Status
    digitalWrite(LED_PIN, !digitalRead(LED_PIN));

    delay(10);
}}

// TODO: Implement sensor reading functions
// void readIMU() {{ /* SPI read from IMU */ }}
// void readBarometer() {{ /* I2C read from BMP280 */ }}
// void readGPS() {{ /* UART parse NMEA */ }}
"""
        return {"framework": framework, "target_mcu": mcu, "code": code, "language": "c"}

    def _generate_esp32(self, components, connections, intent):
        code = f"""/* Circuit AI 2.0 — ESP-IDF Firmware
 * MCU: ESP32-S3
 * Generated: Auto-generated skeleton
 */

#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "driver/i2c.h"
#include "driver/uart.h"
#include "esp_wifi.h"
#include "esp_log.h"

#define TAG "CircuitAI"

// Pin Definitions
#define IMU_CS_PIN    GPIO_NUM_5
#define IMU_SCK_PIN   GPIO_NUM_18
#define IMU_MISO_PIN  GPIO_NUM_19
#define IMU_MOSI_PIN  GPIO_NUM_23
#define I2C_SCL_PIN   GPIO_NUM_22
#define I2C_SDA_PIN   GPIO_NUM_21
#define UART_TX_PIN   GPIO_NUM_17
#define UART_RX_PIN   GPIO_NUM_16
#define LED_PIN       GPIO_NUM_2

// PWM Channels
#define PWM_TIMER     LEDC_TIMER_0
#define PWM_MODE      LEDC_HIGH_SPEED_MODE
#define PWM_FREQ      5000
#define PWM_RES       LEDC_TIMER_13_BIT

static void spi_init(void) {{
    spi_bus_config_t buscfg = {{
        .mosi_io_num = IMU_MOSI_PIN,
        .miso_io_num = IMU_MISO_PIN,
        .sclk_io_num = IMU_SCK_PIN,
        .quadwp_io_num = -1,
        .quadhd_io_num = -1,
    }};
    spi_bus_initialize(SPI2_HOST, &buscfg, SPI_DMA_CH_AUTO);
}}

static void i2c_init(void) {{
    i2c_config_t conf = {{
        .mode = I2C_MODE_MASTER,
        .sda_io_num = I2C_SDA_PIN,
        .scl_io_num = I2C_SCL_PIN,
        .sda_pullup_en = GPIO_PULLUP_ENABLE,
        .scl_pullup_en = GPIO_PULLUP_ENABLE,
        .master.clk_speed = 400000,
    }};
    i2c_param_config(I2C_NUM_0, &conf);
    i2c_driver_install(I2C_NUM_0, conf.mode, 0, 0, 0);
}}

static void uart_init(void) {{
    uart_config_t uart_config = {{
        .baud_rate = 9600,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
    }};
    uart_param_config(UART_NUM_1, &uart_config);
    uart_set_pin(UART_NUM_1, UART_TX_PIN, UART_RX_PIN, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE);
    uart_driver_install(UART_NUM_1, 1024, 0, 0, NULL, 0);
}}

static void pwm_init(void) {{
    ledc_timer_config_t timer_conf = {{
        .speed_mode = PWM_MODE,
        .timer_num = PWM_TIMER,
        .duty_resolution = PWM_RES,
        .freq_hz = PWM_FREQ,
    }};
    ledc_timer_config(&timer_conf);
}}

void app_main(void) {{
    ESP_LOGI(TAG, "Circuit AI — System Init");

    // Initialize peripherals
    spi_init();
    i2c_init();
    uart_init();
    pwm_init();

    // Status LED
    gpio_set_direction(LED_PIN, GPIO_MODE_OUTPUT);

    while (1) {{
        // TODO: Read sensors
        // TODO: Process data
        // TODO: Control outputs

        gpio_set_level(LED_PIN, !gpio_get_level(LED_PIN));
        vTaskDelay(pdMS_TO_TICKS(100));
    }}
}}
"""
        return {"framework": "esp-idf", "target_mcu": "ESP32-S3", "code": code, "language": "c"}

    def _generate_arduino(self, components, connections, intent):
        return self._generate_stm32(components, connections, intent, "arduino")


# ═══════════════════════════════════════════════════
# STAGE 10: Manufacturing Export Agent
# ═══════════════════════════════════════════════════

class ManufacturingAgent:
    """Generates manufacturing package."""

    def generate(self, components, bom, project_name):
        # Generate BOM CSV
        bom_csv = "Part Number,Manufacturer,Description,Quantity,Unit Price,Total Price,Category\n"
        total = 0.0
        for item in bom:
            total += item.get("total_price", 0)
            bom_csv += f"{item['part_number']},{item.get('manufacturer','')},{item.get('description','')},{item['quantity']},{item.get('unit_price',0):.2f},{item.get('total_price',0):.2f},{item.get('category','')}\n"
        bom_csv += f"\nTOTAL,,,,,,{total:.2f},\n"

        # Generate placement file
        placement = []
        for i, comp in enumerate(components):
            placement.append({
                "ref": f"U{i+1}",
                "part_number": comp["part_number"],
                "x": 25.4 + (i % 6) * 10,
                "y": 25.4 + (i // 6) * 10,
                "rotation": 0,
                "side": "top",
            })

        # Generate Gerber notes
        gerber_notes = f"""
Gerber Generation Notes for: {project_name}
=============================================
Layer Count: 2 or 4
Board Thickness: 1.6mm
Copper Weight: 1oz (35um)
Surface Finish: ENIG (recommended for fine-pitch)
Solder Mask: Matte Black
Silkscreen: White

Design Rules:
- Min trace width: 0.2mm (8mil)
- Min via: 0.3mm drill, 0.6mm pad
- Min clearance: 0.15mm (6mil)

Manufacturer Compatibility:
- JLCPCB: ✅ Compatible
- PCBWay: ✅ Compatible
- Seeed Studio: ✅ Compatible
"""

        return {
            "bom_csv": bom_csv,
            "placement": placement,
            "gerber_notes": gerber_notes,
            "total_cost": total,
            "component_count": len(components),
            "manufacturers": ["JLCPCB", "PCBWay", "Seeed Studio"],
        }


# ═══════════════════════════════════════════════════
# ORCHESTRATOR: Full Pipeline
# ═══════════════════════════════════════════════════

class CircuitAIPipeline:
    """Orchestrates the full 8-stage pipeline."""

    def __init__(self):
        init_comp_db()
        init_proj_db()
        self.intent_agent = IntentAgent()
        self.planning_agent = SystemPlanningAgent()
        self.selection_agent = ComponentSelectionAgent()
        self.connection_agent = ConnectionGraphAgent()
        self.netlist_generator = NetlistGenerator()
        self.schematic_generator = SchematicGenerator()
        self.erc_agent = ERCAgent()
        self.pcb_agent = PCBLayoutAgent()
        self.firmware_generator = FirmwareGenerator()
        self.manufacturing_agent = ManufacturingAgent()

    def run(self, prompt, project_name=None):
        """Run the full pipeline from prompt to manufacturing package."""
        results = {"stages": []}

        # Stage 1: Intent Extraction
        print("[Stage 1] Extracting intent...")
        intent = self.intent_agent.extract(prompt)
        results["stages"].append({"stage": 1, "name": "Intent Extraction", "output": intent})

        # Stage 2: System Planning
        print("[Stage 2] Planning system architecture...")
        system_plan = self.planning_agent.plan(intent)
        results["stages"].append({"stage": 2, "name": "System Planning", "output": system_plan})

        # Stage 3: Component Selection
        print("[Stage 3] Selecting components...")
        components = self.selection_agent.select(system_plan, intent)
        results["stages"].append({"stage": 3, "name": "Component Selection",
                                  "output": {"component_count": len(components), "components": components}})

        # Stage 4: Connection Graph
        print("[Stage 4] Building connection graph...")
        connections = self.connection_agent.build(components, system_plan, intent)
        results["stages"].append({"stage": 4, "name": "Connection Graph",
                                  "output": {"connection_count": len(connections), "connections": connections}})

        # Stage 5: Netlist
        print("[Stage 5] Generating netlist...")
        netlist = self.netlist_generator.generate(components, connections, project_name or "CircuitAI_Project")
        results["stages"].append({"stage": 5, "name": "Netlist", "output": netlist})

        # Stage 6: Schematic
        print("[Stage 6] Generating schematic...")
        kicad_sch = self.schematic_generator.generate_kicad(netlist, project_name or "CircuitAI_Project")
        results["stages"].append({"stage": 6, "name": "Schematic", "output": {"kicad_file": "generated", "size": len(kicad_sch)}})

        # Stage 7: ERC
        print("[Stage 7] Running ERC...")
        erc_issues = self.erc_agent.check(components, connections)
        results["stages"].append({"stage": 7, "name": "ERC", "output": {"issue_count": len(erc_issues), "issues": erc_issues}})

        # Stage 8: PCB Layout
        print("[Stage 8] Generating PCB layout...")
        pcb_layout = self.pcb_agent.generate(components, connections, intent)
        results["stages"].append({"stage": 8, "name": "PCB Layout", "output": pcb_layout})

        # Firmware Generation
        print("[Firmware] Generating firmware...")
        firmware = self.firmware_generator.generate(components, connections, intent)
        results["stages"].append({"stage": 9, "name": "Firmware", "output": {"framework": firmware["framework"], "size": len(firmware["code"])}})

        # Manufacturing Package
        print("[Manufacturing] Generating manufacturing package...")
        bom_items = [{"part_number": c["part_number"], "manufacturer": c.get("manufacturer", ""),
                      "description": c.get("description", ""), "quantity": c["quantity"],
                      "unit_price": c.get("unit_price", 0), "total_price": c["quantity"] * c.get("unit_price", 0),
                      "category": c["category"]} for c in components]
        mfg_package = self.manufacturing_agent.generate(components, bom_items, project_name or "CircuitAI_Project")
        results["stages"].append({"stage": 10, "name": "Manufacturing", "output": mfg_package})

        # Save to database
        pid = create_project(
            name=project_name or f"Circuit_{intent['category']}",
            prompt=prompt,
            category=intent["category"],
            mcu=intent["mcu"]["pn"]
        )

        # Save all stages
        for stage in results["stages"]:
            save_design(pid, stage["name"], stage["output"])

        # Save BOM
        for item in bom_items:
            add_bom_item(pid, item["part_number"], item["description"], item["quantity"],
                        item["unit_price"], item["category"], item.get("manufacturer", ""))

        # Save ERC
        for issue in erc_issues:
            add_erc_issue(pid, issue["severity"], issue["message"],
                         issue.get("component"), issue.get("pin"))

        # Save netlist
        save_netlist(pid, netlist, kicad_sch)

        # Save firmware
        save_firmware(pid, firmware["framework"], firmware["target_mcu"], firmware["code"])

        results["project_id"] = pid
        results["intent"] = intent
        results["components"] = components
        results["connections"] = connections
        results["netlist"] = netlist
        results["kicad_sch"] = kicad_sch
        results["erc_issues"] = erc_issues
        results["pcb_layout"] = pcb_layout
        results["firmware"] = firmware
        results["manufacturing"] = mfg_package

        return results


if __name__ == "__main__":
    pipeline = CircuitAIPipeline()
    results = pipeline.run("Build an STM32 based drone flight controller with MPU6000, Barometer, GPS and 6 PWM outputs")
    print(f"\nPipeline complete! Project ID: {results['project_id']}")
    print(f"Components: {len(results['components'])}")
    print(f"Connections: {len(results['connections'])}")
    print(f"ERC Issues: {len(results['erc_issues'])}")
    print(f"Total BOM Cost: ${results['manufacturing']['total_cost']:.2f}")

"""Persistent Circuit AI MCP Workspace & Full Add/Edit/Remove Engineering Engine.

Powers the Circuit AI MCP Server so Gemini (via Custom Connectors / Streamable HTTP
or stdio MCP) can create, inspect, add/update/replace/remove components & nets,
undo changes, validate ERC/DRC, calculate BOMs, render SVG schematics, and export
KiCad netlists & Gerber previews.
"""

from __future__ import annotations

import copy
import csv
import html
import io
import json
import math
import os
import re
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# ============================================================================
# Built-in Real-World Component Catalog & Starter Templates
# ============================================================================

COMPONENT_CATALOG: List[Dict[str, Any]] = [
    {
        "part": "ESP32-S3-WROOM-1",
        "category": "mcu",
        "footprint": "Module:ESP32-S3-WROOM-1",
        "value": "ESP32-S3",
        "voltage": 3.3,
        "unit_price_usd": 3.20,
        "description": "Dual-core Xtensa LX7 Wi-Fi + BLE 5.0 MCU module",
        "pins": ["3V3", "GND", "EN", "IO4", "IO5", "IO6", "IO7", "IO8", "IO9", "IO10", "IO11", "IO12", "IO13", "TXD0", "RXD0", "USB_D-", "USB_D+"],
    },
    {
        "part": "STM32F405RGT6",
        "category": "mcu",
        "footprint": "Package_QFP:LQFP-64_10x10mm_P0.5mm",
        "value": "STM32F405",
        "voltage": 3.3,
        "unit_price_usd": 5.40,
        "description": "ARM Cortex-M4 168MHz 1MB Flash Flight Controller MCU",
        "pins": ["VDD", "VSS", "NRST", "PA4_CS", "PA5_SCK", "PA6_MISO", "PA7_MOSI", "PB6_SCL", "PB7_SDA", "PA9_TX", "PA10_RX", "PA11_DM", "PA12_DP", "PB0_PWM1", "PB1_PWM2", "PB4_PWM3", "PB5_PWM4"],
    },
    {
        "part": "ATmega328P-AU",
        "category": "mcu",
        "footprint": "Package_QFP:TQFP-32_7x7mm_P0.8mm",
        "value": "ATmega328P",
        "voltage": 5.0,
        "unit_price_usd": 2.10,
        "description": "8-bit AVR MCU (Arduino UNO/Nano compatible)",
        "pins": ["VCC", "GND", "RESET", "XTAL1", "XTAL2", "PD0_RX", "PD1_TX", "PC4_SDA", "PC5_SCL", "PB2_SS", "PB3_MOSI", "PB4_MISO", "PB5_SCK"],
    },
    {
        "part": "ICM-42688-P",
        "category": "sensor",
        "footprint": "Package_LGA:LGA-14_2.5x3mm_P0.5mm",
        "value": "6-Axis IMU",
        "voltage": 3.3,
        "unit_price_usd": 3.60,
        "description": "High-precision 6-axis MEMS Gyroscope + Accelerometer (SPI/I2C)",
        "pins": ["VDD", "VDDIO", "GND", "CS", "SCLK", "SDI", "SDO", "INT1"],
    },
    {
        "part": "MPU6050",
        "category": "sensor",
        "footprint": "Sensor_Motion:InvenSense_QFN-24_4x4mm_P0.5mm",
        "value": "MPU6050",
        "voltage": 3.3,
        "unit_price_usd": 1.85,
        "description": "6-axis I2C Gyro + Accelerometer IMU",
        "pins": ["VDD", "VLOGIC", "GND", "SCL", "SDA", "INT", "AD0"],
    },
    {
        "part": "BMP280",
        "category": "sensor",
        "footprint": "Package_LGA:Bosch_LGA-8_2x2.5mm_P0.65mm",
        "value": "BMP280",
        "voltage": 3.3,
        "unit_price_usd": 1.40,
        "description": "Digital Barometric Pressure & Altitude Sensor (I2C/SPI)",
        "pins": ["VDD", "VDDIO", "GND", "SCK", "SDI", "SDO", "CSB"],
    },
    {
        "part": "BME280",
        "category": "sensor",
        "footprint": "Package_LGA:Bosch_LGA-8_2.5x2.5mm_P0.65mm",
        "value": "BME280",
        "voltage": 3.3,
        "unit_price_usd": 2.40,
        "description": "Temperature, Humidity & Pressure I2C/SPI Sensor",
        "pins": ["VDD", "VDDIO", "GND", "SCK", "SDI", "SDO", "CSB"],
    },
    {
        "part": "AMS1117-3.3",
        "category": "power",
        "footprint": "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
        "value": "3.3V 1A LDO",
        "voltage": 3.3,
        "unit_price_usd": 0.25,
        "description": "3.3V 1A Low-Dropout Linear Voltage Regulator",
        "pins": ["VIN", "VOUT", "GND"],
    },
    {
        "part": "MP1584EN",
        "category": "power",
        "footprint": "Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm",
        "value": "3A Buck",
        "voltage": 5.0,
        "unit_price_usd": 0.95,
        "description": "28V 3A Step-Down DC-DC Buck Converter",
        "pins": ["VIN", "SW", "GND", "FB", "EN", "BST"],
    },
    {
        "part": "TP4056",
        "category": "power",
        "footprint": "Package_SO:SOP-8-1EP_3.9x4.9mm_P1.27mm",
        "value": "1A Li-Ion Charger",
        "voltage": 5.0,
        "unit_price_usd": 0.30,
        "description": "1A Standalone Linear Li-Ion Battery Charger",
        "pins": ["VCC", "GND", "BAT", "PROG", "CHRG", "STDBY"],
    },
    {
        "part": "USB4105-GF-A",
        "category": "connector",
        "footprint": "Connector_USB:USB_C_Receptacle_GCT_USB4105",
        "value": "USB-C 16P",
        "voltage": 5.0,
        "unit_price_usd": 0.55,
        "description": "USB Type-C 2.0 16-pin Receptacle",
        "pins": ["VBUS", "GND", "D+", "D-", "CC1", "CC2"],
    },
    {
        "part": "CL10B104KB8NNNC",
        "category": "passive",
        "footprint": "Capacitor_SMD:C_0603_1608Metric",
        "value": "100nF",
        "voltage": 50.0,
        "unit_price_usd": 0.02,
        "description": "100nF 50V X7R 0603 Ceramic Decoupling Capacitor",
        "pins": ["1", "2"],
    },
    {
        "part": "CL21A106KAYNNNE",
        "category": "passive",
        "footprint": "Capacitor_SMD:C_0805_2012Metric",
        "value": "10uF",
        "voltage": 25.0,
        "unit_price_usd": 0.05,
        "description": "10uF 25V X5R 0805 Bulk Decoupling Capacitor",
        "pins": ["1", "2"],
    },
    {
        "part": "RC0603FR-0710KL",
        "category": "passive",
        "footprint": "Resistor_SMD:R_0603_1608Metric",
        "value": "10k",
        "voltage": 50.0,
        "unit_price_usd": 0.01,
        "description": "10k Ohm 1% 0603 Thick Film Resistor",
        "pins": ["1", "2"],
    },
    {
        "part": "RC0603FR-074K7L",
        "category": "passive",
        "footprint": "Resistor_SMD:R_0603_1608Metric",
        "value": "4.7k",
        "voltage": 50.0,
        "unit_price_usd": 0.01,
        "description": "4.7k Ohm 1% 0603 I2C Pull-Up Resistor",
        "pins": ["1", "2"],
    },
    {
        "part": "RC0603FR-075K1L",
        "category": "passive",
        "footprint": "Resistor_SMD:R_0603_1608Metric",
        "value": "5.1k",
        "voltage": 50.0,
        "unit_price_usd": 0.01,
        "description": "5.1k Ohm 1% 0603 USB-C CC Pull-Down Resistor",
        "pins": ["1", "2"],
    },
    {
        "part": "AO3400A",
        "category": "transistor",
        "footprint": "Package_TO_SOT_SMD:SOT-23",
        "value": "30V 5.7A NMOS",
        "voltage": 30.0,
        "unit_price_usd": 0.12,
        "description": "30V 5.7A Logic-Level N-Channel MOSFET",
        "pins": ["G", "D", "S"],
    },
    {
        "part": "SS34",
        "category": "diode",
        "footprint": "Diode_SMD:D_SMA",
        "value": "40V 3A Schottky",
        "voltage": 40.0,
        "unit_price_usd": 0.08,
        "description": "40V 3A Schottky Barrier Rectifier Diode",
        "pins": ["A", "K"],
    },
    {
        "part": "KT-0603G",
        "category": "led",
        "footprint": "LED_SMD:LED_0603_1608Metric",
        "value": "Green LED",
        "voltage": 3.3,
        "unit_price_usd": 0.03,
        "description": "0603 Green Indicator LED",
        "pins": ["A", "K"],
    },
    {
        "part": "ABM3B-8.000MHZ",
        "category": "crystal",
        "footprint": "Crystal:Crystal_SMD_5032-2Pin_5.0x3.2mm",
        "value": "8MHz",
        "voltage": 3.3,
        "unit_price_usd": 0.45,
        "description": "8MHz 18pF Quartz Crystal Oscillator",
        "pins": ["1", "2"],
    },
    {
        "part": "SN65HVD230",
        "category": "radio",
        "footprint": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
        "value": "3.3V CAN Transceiver",
        "voltage": 3.3,
        "unit_price_usd": 1.35,
        "description": "3.3V CAN Bus Transceiver",
        "pins": ["D", "GND", "VCC", "R", "VREF", "CANL", "CANH", "RS"],
    },
]

_REF_PREFIX_MAP = {
    "mcu": "U",
    "ic": "U",
    "sensor": "U",
    "imu": "U",
    "barometer": "U",
    "gps": "U",
    "power": "U",
    "regulator": "U",
    "radio": "U",
    "motor_driver": "U",
    "storage": "U",
    "connector": "J",
    "resistor": "R",
    "capacitor": "C",
    "inductor": "L",
    "diode": "D",
    "led": "LED",
    "transistor": "Q",
    "mosfet": "Q",
    "crystal": "Y",
    "buzzer": "BZ",
    "passive": "R",
    "other": "X",
}

_EST_PRICES = {c["part"].upper(): c["unit_price_usd"] for c in COMPONENT_CATALOG}


def _infer_prefix(category: str, value: str = "", part: str = "") -> str:
    cat = (category or "other").strip().lower()
    if cat == "passive":
        val_l = (value + " " + part).lower()
        if any(tok in val_l for tok in ("uf", "nf", "pf", "cap", "cl10", "cl21")):
            return "C"
        if any(tok in val_l for tok in ("uh", "nh", "mh", "ind")):
            return "L"
        return "R"
    return _REF_PREFIX_MAP.get(cat, "X")


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", (name or "circuit").strip().lower()).strip("-")
    return slug[:36] or "circuit"


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _build_template_data(template: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], float, int]:
    """Return (components, nets, target_voltage, board_layers) for a starter template."""
    tpl = (template or "blank").strip().lower()
    if tpl == "esp32_iot":
        components = [
            {"ref": "J1", "part": "USB4105-GF-A", "category": "connector", "value": "USB-C", "footprint": "Connector_USB:USB_C_Receptacle_GCT_USB4105", "description": "USB-C 5V Power & Data", "pins": ["VBUS", "GND", "D+", "D-", "CC1", "CC2"], "specs": {"voltage": 5.0}},
            {"ref": "R1", "part": "RC0603FR-075K1L", "category": "resistor", "value": "5.1k", "footprint": "Resistor_SMD:R_0603_1608Metric", "description": "USB-C CC1 Pull-down", "pins": ["1", "2"], "specs": {}},
            {"ref": "R2", "part": "RC0603FR-075K1L", "category": "resistor", "value": "5.1k", "footprint": "Resistor_SMD:R_0603_1608Metric", "description": "USB-C CC2 Pull-down", "pins": ["1", "2"], "specs": {}},
            {"ref": "U1", "part": "AMS1117-3.3", "category": "power", "value": "3.3V LDO", "footprint": "Package_TO_SOT_SMD:SOT-223-3_TabPin2", "description": "5V to 3.3V Regulator", "pins": ["VIN", "VOUT", "GND"], "specs": {"voltage": 3.3}},
            {"ref": "U2", "part": "ESP32-S3-WROOM-1", "category": "mcu", "value": "ESP32-S3", "footprint": "Module:ESP32-S3-WROOM-1", "description": "Wi-Fi/BLE MCU", "pins": ["3V3", "GND", "EN", "IO8", "IO9", "USB_D-", "USB_D+"], "specs": {"voltage": 3.3}},
            {"ref": "U3", "part": "BME280", "category": "sensor", "value": "BME280", "footprint": "Package_LGA:Bosch_LGA-8_2.5x2.5mm_P0.65mm", "description": "Temp/Humidity/Pressure Sensor", "pins": ["VDD", "GND", "SCK", "SDI"], "specs": {"voltage": 3.3}},
            {"ref": "C1", "part": "CL10B104KB8NNNC", "category": "capacitor", "value": "100nF", "footprint": "Capacitor_SMD:C_0603_1608Metric", "description": "ESP32 Decoupling Cap", "pins": ["1", "2"], "specs": {}},
            {"ref": "C2", "part": "CL21A106KAYNNNE", "category": "capacitor", "value": "10uF", "footprint": "Capacitor_SMD:C_0805_2012Metric", "description": "3V3 Bulk Cap", "pins": ["1", "2"], "specs": {}},
            {"ref": "R3", "part": "RC0603FR-074K7L", "category": "resistor", "value": "4.7k", "footprint": "Resistor_SMD:R_0603_1608Metric", "description": "I2C SDA Pull-up", "pins": ["1", "2"], "specs": {}},
            {"ref": "R4", "part": "RC0603FR-074K7L", "category": "resistor", "value": "4.7k", "footprint": "Resistor_SMD:R_0603_1608Metric", "description": "I2C SCL Pull-up", "pins": ["1", "2"], "specs": {}},
        ]
        nets = [
            {"name": "VBUS_5V", "from_ref": "J1", "from_pin": "VBUS", "to_ref": "U1", "to_pin": "VIN", "signal": "VBUS_5V", "net_type": "power", "voltage": 5.0},
            {"name": "VCC_3V3", "from_ref": "U1", "from_pin": "VOUT", "to_ref": "U2", "to_pin": "3V3", "signal": "VCC_3V3", "net_type": "power", "voltage": 3.3},
            {"name": "VCC_3V3", "from_ref": "U1", "from_pin": "VOUT", "to_ref": "U3", "to_pin": "VDD", "signal": "VCC_3V3", "net_type": "power", "voltage": 3.3},
            {"name": "VCC_3V3", "from_ref": "U1", "from_pin": "VOUT", "to_ref": "C1", "to_pin": "1", "signal": "VCC_3V3", "net_type": "power", "voltage": 3.3},
            {"name": "VCC_3V3", "from_ref": "U1", "from_pin": "VOUT", "to_ref": "C2", "to_pin": "1", "signal": "VCC_3V3", "net_type": "power", "voltage": 3.3},
            {"name": "GND", "from_ref": "J1", "from_pin": "GND", "to_ref": "U1", "to_pin": "GND", "signal": "GND", "net_type": "ground", "voltage": 0.0},
            {"name": "GND", "from_ref": "U1", "from_pin": "GND", "to_ref": "U2", "to_pin": "GND", "signal": "GND", "net_type": "ground", "voltage": 0.0},
            {"name": "GND", "from_ref": "U1", "from_pin": "GND", "to_ref": "U3", "to_pin": "GND", "signal": "GND", "net_type": "ground", "voltage": 0.0},
            {"name": "GND", "from_ref": "C1", "from_pin": "2", "to_ref": "U2", "to_pin": "GND", "signal": "GND", "net_type": "ground", "voltage": 0.0},
            {"name": "GND", "from_ref": "C2", "from_pin": "2", "to_ref": "U1", "to_pin": "GND", "signal": "GND", "net_type": "ground", "voltage": 0.0},
            {"name": "USB_CC1", "from_ref": "J1", "from_pin": "CC1", "to_ref": "R1", "to_pin": "1", "signal": "USB_CC1", "net_type": "signal", "voltage": None},
            {"name": "GND", "from_ref": "R1", "from_pin": "2", "to_ref": "J1", "to_pin": "GND", "signal": "GND", "net_type": "ground", "voltage": 0.0},
            {"name": "USB_CC2", "from_ref": "J1", "from_pin": "CC2", "to_ref": "R2", "to_pin": "1", "signal": "USB_CC2", "net_type": "signal", "voltage": None},
            {"name": "GND", "from_ref": "R2", "from_pin": "2", "to_ref": "J1", "to_pin": "GND", "signal": "GND", "net_type": "ground", "voltage": 0.0},
            {"name": "I2C_SDA", "from_ref": "U2", "from_pin": "IO8", "to_ref": "U3", "to_pin": "SDI", "signal": "I2C_SDA", "net_type": "bus", "voltage": 3.3},
            {"name": "I2C_SCL", "from_ref": "U2", "from_pin": "IO9", "to_ref": "U3", "to_pin": "SCK", "signal": "I2C_SCL", "net_type": "bus", "voltage": 3.3},
            {"name": "I2C_SDA", "from_ref": "R3", "from_pin": "2", "to_ref": "U2", "to_pin": "IO8", "signal": "I2C_SDA", "net_type": "bus", "voltage": 3.3},
            {"name": "VCC_3V3", "from_ref": "R3", "from_pin": "1", "to_ref": "U1", "to_pin": "VOUT", "signal": "VCC_3V3", "net_type": "power", "voltage": 3.3},
            {"name": "I2C_SCL", "from_ref": "R4", "from_pin": "2", "to_ref": "U2", "to_pin": "IO9", "signal": "I2C_SCL", "net_type": "bus", "voltage": 3.3},
            {"name": "VCC_3V3", "from_ref": "R4", "from_pin": "1", "to_ref": "U1", "to_pin": "VOUT", "signal": "VCC_3V3", "net_type": "power", "voltage": 3.3},
        ]
        return components, nets, 3.3, 2

    if tpl == "stm32_drone_fc":
        components = [
            {"ref": "U1", "part": "STM32F405RGT6", "category": "mcu", "value": "STM32F405", "footprint": "Package_QFP:LQFP-64_10x10mm_P0.5mm", "description": "Flight Controller MCU", "pins": ["VDD", "VSS", "PA4_CS", "PA5_SCK", "PA6_MISO", "PA7_MOSI", "PB6_SCL", "PB7_SDA"], "specs": {"voltage": 3.3}},
            {"ref": "U2", "part": "ICM-42688-P", "category": "sensor", "value": "6-Axis IMU", "footprint": "Package_LGA:LGA-14_2.5x3mm_P0.5mm", "description": "SPI Flight Gyro/Accel", "pins": ["VDD", "GND", "CS", "SCLK", "SDI", "SDO"], "specs": {"voltage": 3.3}},
            {"ref": "U3", "part": "BMP280", "category": "sensor", "value": "BMP280", "footprint": "Package_LGA:Bosch_LGA-8_2x2.5mm_P0.65mm", "description": "I2C Barometer", "pins": ["VDD", "GND", "SCK", "SDI"], "specs": {"voltage": 3.3}},
            {"ref": "U4", "part": "MP1584EN", "category": "power", "value": "5V Buck", "footprint": "Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm", "description": "LiPo to 5V Buck", "pins": ["VIN", "SW", "GND", "FB"], "specs": {"voltage": 5.0}},
            {"ref": "U5", "part": "AMS1117-3.3", "category": "power", "value": "3.3V LDO", "footprint": "Package_TO_SOT_SMD:SOT-223-3_TabPin2", "description": "5V to 3.3V Clean Rail", "pins": ["VIN", "VOUT", "GND"], "specs": {"voltage": 3.3}},
            {"ref": "C1", "part": "CL10B104KB8NNNC", "category": "capacitor", "value": "100nF", "footprint": "Capacitor_SMD:C_0603_1608Metric", "description": "MCU Decoupling", "pins": ["1", "2"], "specs": {}},
            {"ref": "C2", "part": "CL10B104KB8NNNC", "category": "capacitor", "value": "100nF", "footprint": "Capacitor_SMD:C_0603_1608Metric", "description": "IMU Decoupling", "pins": ["1", "2"], "specs": {}},
        ]
        nets = [
            {"name": "VCC_5V", "from_ref": "U4", "from_pin": "SW", "to_ref": "U5", "to_pin": "VIN", "signal": "VCC_5V", "net_type": "power", "voltage": 5.0},
            {"name": "VCC_3V3", "from_ref": "U5", "from_pin": "VOUT", "to_ref": "U1", "to_pin": "VDD", "signal": "VCC_3V3", "net_type": "power", "voltage": 3.3},
            {"name": "VCC_3V3", "from_ref": "U5", "from_pin": "VOUT", "to_ref": "U2", "to_pin": "VDD", "signal": "VCC_3V3", "net_type": "power", "voltage": 3.3},
            {"name": "VCC_3V3", "from_ref": "U5", "from_pin": "VOUT", "to_ref": "U3", "to_pin": "VDD", "signal": "VCC_3V3", "net_type": "power", "voltage": 3.3},
            {"name": "VCC_3V3", "from_ref": "U5", "from_pin": "VOUT", "to_ref": "C1", "to_pin": "1", "signal": "VCC_3V3", "net_type": "power", "voltage": 3.3},
            {"name": "VCC_3V3", "from_ref": "U5", "from_pin": "VOUT", "to_ref": "C2", "to_pin": "1", "signal": "VCC_3V3", "net_type": "power", "voltage": 3.3},
            {"name": "GND", "from_ref": "U4", "from_pin": "GND", "to_ref": "U5", "to_pin": "GND", "signal": "GND", "net_type": "ground", "voltage": 0.0},
            {"name": "GND", "from_ref": "U5", "from_pin": "GND", "to_ref": "U1", "to_pin": "VSS", "signal": "GND", "net_type": "ground", "voltage": 0.0},
            {"name": "GND", "from_ref": "U5", "from_pin": "GND", "to_ref": "U2", "to_pin": "GND", "signal": "GND", "net_type": "ground", "voltage": 0.0},
            {"name": "GND", "from_ref": "U5", "from_pin": "GND", "to_ref": "U3", "to_pin": "GND", "signal": "GND", "net_type": "ground", "voltage": 0.0},
            {"name": "GND", "from_ref": "C1", "from_pin": "2", "to_ref": "U1", "to_pin": "VSS", "signal": "GND", "net_type": "ground", "voltage": 0.0},
            {"name": "GND", "from_ref": "C2", "from_pin": "2", "to_ref": "U2", "to_pin": "GND", "signal": "GND", "net_type": "ground", "voltage": 0.0},
            {"name": "SPI1_CS", "from_ref": "U1", "from_pin": "PA4_CS", "to_ref": "U2", "to_pin": "CS", "signal": "SPI1_CS", "net_type": "bus", "voltage": 3.3},
            {"name": "SPI1_SCK", "from_ref": "U1", "from_pin": "PA5_SCK", "to_ref": "U2", "to_pin": "SCLK", "signal": "SPI1_SCK", "net_type": "clock", "voltage": 3.3},
            {"name": "SPI1_MISO", "from_ref": "U1", "from_pin": "PA6_MISO", "to_ref": "U2", "to_pin": "SDO", "signal": "SPI1_MISO", "net_type": "bus", "voltage": 3.3},
            {"name": "SPI1_MOSI", "from_ref": "U1", "from_pin": "PA7_MOSI", "to_ref": "U2", "to_pin": "SDI", "signal": "SPI1_MOSI", "net_type": "bus", "voltage": 3.3},
            {"name": "I2C1_SCL", "from_ref": "U1", "from_pin": "PB6_SCL", "to_ref": "U3", "to_pin": "SCK", "signal": "I2C1_SCL", "net_type": "bus", "voltage": 3.3},
            {"name": "I2C1_SDA", "from_ref": "U1", "from_pin": "PB7_SDA", "to_ref": "U3", "to_pin": "SDI", "signal": "I2C1_SDA", "net_type": "bus", "voltage": 3.3},
        ]
        return components, nets, 3.3, 4

    return [], [], 3.3, 2


# ============================================================================
# Thread-Safe Persistent Circuit Workspace
# ============================================================================

class CircuitMCPWorkspace:
    """Manages persistent Circuit AI projects with full CRUD, undo, ERC/DRC, BOM, KiCad & SVG."""

    MAX_HISTORY = 30

    def __init__(self, storage_dir: str | Path) -> None:
        self.storage_dir = Path(storage_dir).resolve()
        self.projects_dir = self.storage_dir / "projects"
        self.previews_dir = self.storage_dir / "previews"
        self.exports_dir = self.storage_dir / "exports"
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self.previews_dir.mkdir(parents=True, exist_ok=True)
        self.exports_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _project_path(self, project_id: str) -> Path:
        safe_id = re.sub(r"[^a-zA-Z0-9_\-]", "", (project_id or "").strip())
        if not safe_id:
            raise ValueError("Invalid project_id")
        return self.projects_dir / f"{safe_id}.json"

    def _load(self, project_id: str) -> Dict[str, Any]:
        path = self._project_path(project_id)
        if not path.is_file():
            raise KeyError(f"Project not found: {project_id}")
        return json.loads(path.read_text(encoding="utf-8"))

    def _save(self, project: Dict[str, Any]) -> None:
        path = self._project_path(project["id"])
        project["updated_at"] = _now_iso()
        tmp_fd, tmp_name = tempfile.mkstemp(dir=str(self.projects_dir), suffix=".tmp")
        try:
            with os.fdopen(tmp_fd, "w", encoding="utf-8") as fh:
                json.dump(project, fh, indent=2, ensure_ascii=False)
            os.replace(tmp_name, path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    def _push_history(self, project: Dict[str, Any], action: str) -> None:
        history = project.setdefault("history", [])
        history.append(
            {
                "action": action,
                "timestamp": _now_iso(),
                "components": copy.deepcopy(project.get("components", [])),
                "nets": copy.deepcopy(project.get("nets", [])),
                "board_layers": project.get("board_layers", 2),
                "target_voltage": project.get("target_voltage", 3.3),
            }
        )
        if len(history) > self.MAX_HISTORY:
            del history[:-self.MAX_HISTORY]

    def _next_ref(self, project: Dict[str, Any], prefix: str) -> str:
        existing = {str(c.get("ref", "")).upper() for c in project.get("components", [])}
        idx = 1
        while f"{prefix.upper()}{idx}" in existing:
            idx += 1
        return f"{prefix.upper()}{idx}"

    # ── Project CRUD ──────────────────────────────────────────────────────

    def create_project(
        self,
        name: str,
        description: str = "",
        target_voltage: float = 3.3,
        board_layers: int = 2,
        template: str = "blank",
    ) -> Dict[str, Any]:
        with self._lock:
            comps, nets, tpl_v, tpl_layers = _build_template_data(template)
            project_id = f"{_slugify(name)}-{uuid.uuid4().hex[:6]}"
            project = {
                "id": project_id,
                "name": name.strip() or "Untitled Circuit",
                "description": description.strip(),
                "target_voltage": float(tpl_v if template != "blank" else target_voltage),
                "board_layers": max(1, min(8, int(tpl_layers if template != "blank" else board_layers))),
                "template": template,
                "components": comps,
                "nets": nets,
                "history": [],
                "created_at": _now_iso(),
                "updated_at": _now_iso(),
            }
            self._save(project)
            return self._summarize(project)

    def _summarize(self, project: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": project["id"],
            "name": project["name"],
            "description": project.get("description", ""),
            "target_voltage": project.get("target_voltage", 3.3),
            "board_layers": project.get("board_layers", 2),
            "component_count": len(project.get("components", [])),
            "net_count": len(project.get("nets", [])),
            "undo_steps_available": len(project.get("history", [])),
            "created_at": project.get("created_at"),
            "updated_at": project.get("updated_at"),
        }

    def list_projects(self) -> List[Dict[str, Any]]:
        with self._lock:
            items: List[Dict[str, Any]] = []
            for p in sorted(self.projects_dir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                    items.append(self._summarize(data))
                except Exception:
                    continue
            return items

    def get_project(self, project_id: str) -> Dict[str, Any]:
        with self._lock:
            project = self._load(project_id)
            out = dict(project)
            out["undo_steps_available"] = len(project.get("history", []))
            out.pop("history", None)
            return out

    def delete_project(self, project_id: str) -> Dict[str, Any]:
        with self._lock:
            path = self._project_path(project_id)
            if not path.is_file():
                raise KeyError(f"Project not found: {project_id}")
            path.unlink()
            svg_path = self.previews_dir / f"{project_id}.svg"
            if svg_path.is_file():
                svg_path.unlink()
            return {"deleted": True, "project_id": project_id}

    def undo_last_change(self, project_id: str) -> Dict[str, Any]:
        with self._lock:
            project = self._load(project_id)
            history = project.get("history", [])
            if not history:
                return {"undone": False, "message": "No previous state to undo."}
            snap = history.pop()
            project["components"] = snap["components"]
            project["nets"] = snap["nets"]
            project["board_layers"] = snap.get("board_layers", project["board_layers"])
            project["target_voltage"] = snap.get("target_voltage", project["target_voltage"])
            self._save(project)
            return {
                "undone": True,
                "reverted_action": snap.get("action", "edit"),
                "component_count": len(project["components"]),
                "net_count": len(project["nets"]),
                "undo_steps_remaining": len(history),
            }

    # ── Component CRUD (Add / Update / Replace / Remove / Search) ─────────

    def search_component_catalog(
        self, query: str = "", category: str = "", limit: int = 10
    ) -> List[Dict[str, Any]]:
        q = (query or "").strip().lower()
        cat = (category or "").strip().lower()
        matches: List[Dict[str, Any]] = []
        for item in COMPONENT_CATALOG:
            if cat and item["category"].lower() != cat:
                continue
            if q:
                hay = f"{item['part']} {item['category']} {item['value']} {item['description']}".lower()
                if q not in hay:
                    continue
            matches.append(dict(item))
            if len(matches) >= max(1, min(limit, 50)):
                break
        return matches

    def add_component(
        self,
        project_id: str,
        part: str,
        category: str = "other",
        ref: Optional[str] = None,
        value: str = "",
        footprint: str = "",
        description: str = "",
        pins: Optional[List[str]] = None,
        specs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            project = self._load(project_id)
            part_clean = (part or "").strip()
            if not part_clean:
                raise ValueError("Component 'part' name is required")

            # Auto-enrich from catalog if part matches
            cat_match = next(
                (c for c in COMPONENT_CATALOG if c["part"].upper() == part_clean.upper()),
                None,
            )
            resolved_cat = (category or (cat_match["category"] if cat_match else "other")).strip().lower()
            resolved_val = value or (cat_match["value"] if cat_match else part_clean)
            resolved_fp = footprint or (cat_match["footprint"] if cat_match else "")
            resolved_desc = description or (cat_match["description"] if cat_match else "")
            resolved_pins = list(pins) if pins else (list(cat_match["pins"]) if cat_match else ["1", "2"])
            resolved_specs = dict(specs or {})
            if cat_match and "voltage" not in resolved_specs:
                resolved_specs["voltage"] = cat_match["voltage"]

            if ref and ref.strip():
                ref_clean = ref.strip().upper()
                if any(c["ref"].upper() == ref_clean for c in project["components"]):
                    raise ValueError(f"Component reference '{ref_clean}' already exists in project")
            else:
                ref_clean = self._next_ref(project, _infer_prefix(resolved_cat, resolved_val, part_clean))

            self._push_history(project, f"add_component:{ref_clean}")
            comp = {
                "ref": ref_clean,
                "part": part_clean,
                "category": resolved_cat,
                "value": resolved_val,
                "footprint": resolved_fp,
                "description": resolved_desc,
                "pins": resolved_pins,
                "specs": resolved_specs,
            }
            project["components"].append(comp)
            self._save(project)
            return {"added": comp, "component_count": len(project["components"])}

    def update_component(
        self,
        project_id: str,
        ref: str,
        part: Optional[str] = None,
        category: Optional[str] = None,
        value: Optional[str] = None,
        footprint: Optional[str] = None,
        description: Optional[str] = None,
        pins: Optional[List[str]] = None,
        specs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            project = self._load(project_id)
            ref_u = (ref or "").strip().upper()
            comp = next((c for c in project["components"] if c["ref"].upper() == ref_u), None)
            if not comp:
                raise KeyError(f"Component '{ref_u}' not found")

            self._push_history(project, f"update_component:{ref_u}")
            if part is not None:
                comp["part"] = part.strip()
            if category is not None:
                comp["category"] = category.strip().lower()
            if value is not None:
                comp["value"] = value.strip()
            if footprint is not None:
                comp["footprint"] = footprint.strip()
            if description is not None:
                comp["description"] = description.strip()
            if pins is not None:
                comp["pins"] = list(pins)
            if specs is not None:
                comp.setdefault("specs", {}).update(specs)

            self._save(project)
            return {"updated": comp}

    def replace_component(
        self,
        project_id: str,
        ref: str,
        new_part: str,
        new_value: Optional[str] = None,
        new_footprint: Optional[str] = None,
        new_description: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            project = self._load(project_id)
            ref_u = (ref or "").strip().upper()
            comp = next((c for c in project["components"] if c["ref"].upper() == ref_u), None)
            if not comp:
                raise KeyError(f"Component '{ref_u}' not found")

            old_part = comp["part"]
            self._push_history(project, f"replace_component:{ref_u}:{old_part}->{new_part}")
            comp["part"] = new_part.strip()
            if new_value is not None:
                comp["value"] = new_value.strip()
            if new_footprint is not None:
                comp["footprint"] = new_footprint.strip()
            if new_description is not None:
                comp["description"] = new_description.strip()

            preserved_nets = sum(
                1 for n in project["nets"] if n["from_ref"].upper() == ref_u or n["to_ref"].upper() == ref_u
            )
            self._save(project)
            return {
                "ref": ref_u,
                "old_part": old_part,
                "new_part": comp["part"],
                "preserved_connections": preserved_nets,
            }

    def remove_component(
        self,
        project_id: str,
        ref: str,
        cascade_nets: bool = True,
    ) -> Dict[str, Any]:
        with self._lock:
            project = self._load(project_id)
            ref_u = (ref or "").strip().upper()
            idx = next((i for i, c in enumerate(project["components"]) if c["ref"].upper() == ref_u), None)
            if idx is None:
                raise KeyError(f"Component '{ref_u}' not found")

            self._push_history(project, f"remove_component:{ref_u}")
            removed_comp = project["components"].pop(idx)
            removed_nets: List[Dict[str, Any]] = []
            if cascade_nets:
                kept: List[Dict[str, Any]] = []
                for n in project["nets"]:
                    if n["from_ref"].upper() == ref_u or n["to_ref"].upper() == ref_u:
                        removed_nets.append(n)
                    else:
                        kept.append(n)
                project["nets"] = kept

            self._save(project)
            return {
                "removed_component": removed_comp,
                "removed_connections_count": len(removed_nets),
                "removed_connections": removed_nets,
                "remaining_components": len(project["components"]),
                "remaining_connections": len(project["nets"]),
            }

    # ── Net / Connection CRUD (Add / Remove / Decoupling) ─────────────────

    def add_connection(
        self,
        project_id: str,
        net_name: str,
        from_ref: str,
        from_pin: str,
        to_ref: str,
        to_pin: str,
        net_type: str = "signal",
        signal: str = "",
        voltage: Optional[float] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            project = self._load(project_id)
            f_ref = (from_ref or "").strip().upper()
            t_ref = (to_ref or "").strip().upper()
            if f_ref == t_ref and (from_pin or "").strip() == (to_pin or "").strip():
                raise ValueError("Self-loop connection on the same component pin is not allowed")

            refs = {c["ref"].upper() for c in project["components"]}
            if f_ref not in refs:
                raise KeyError(f"Source component '{f_ref}' does not exist")
            if t_ref not in refs:
                raise KeyError(f"Target component '{t_ref}' does not exist")

            net_clean = (net_name or signal or "NET").strip()
            for existing in project["nets"]:
                if (
                    existing["from_ref"].upper() == f_ref
                    and existing["from_pin"] == from_pin
                    and existing["to_ref"].upper() == t_ref
                    and existing["to_pin"] == to_pin
                ):
                    return {"added": False, "reason": "Connection already exists", "connection": existing}

            self._push_history(project, f"add_connection:{net_clean}")
            conn = {
                "name": net_clean,
                "from_ref": f_ref,
                "from_pin": str(from_pin).strip(),
                "to_ref": t_ref,
                "to_pin": str(to_pin).strip(),
                "signal": (signal or net_clean).strip(),
                "net_type": (net_type or "signal").strip().lower(),
                "voltage": voltage,
            }
            project["nets"].append(conn)
            self._save(project)
            return {"added": True, "connection": conn, "net_count": len(project["nets"])}

    def remove_connection(
        self,
        project_id: str,
        net_name: Optional[str] = None,
        from_ref: Optional[str] = None,
        to_ref: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            project = self._load(project_id)
            if not any([net_name, from_ref, to_ref]):
                raise ValueError("Specify at least one of net_name, from_ref, or to_ref to remove")

            nn = (net_name or "").strip().upper()
            fr = (from_ref or "").strip().upper()
            tr = (to_ref or "").strip().upper()

            removed: List[Dict[str, Any]] = []
            kept: List[Dict[str, Any]] = []
            for n in project["nets"]:
                match = True
                if nn and n["name"].upper() != nn:
                    match = False
                if fr and n["from_ref"].upper() != fr:
                    match = False
                if tr and n["to_ref"].upper() != tr:
                    match = False
                if match:
                    removed.append(n)
                else:
                    kept.append(n)

            if removed:
                self._push_history(project, f"remove_connection:{nn or fr or tr}")
                project["nets"] = kept
                self._save(project)

            return {
                "removed_count": len(removed),
                "removed_connections": removed,
                "remaining_connections": len(project["nets"]),
            }

    def add_decoupling_caps(
        self,
        project_id: str,
        ic_ref: str,
        cap_value: str = "100nF",
        footprint: str = "Capacitor_SMD:C_0603_1608Metric",
        power_net: str = "VCC_3V3",
        gnd_net: str = "GND",
        ic_power_pin: str = "VDD",
        ic_gnd_pin: str = "GND",
    ) -> Dict[str, Any]:
        with self._lock:
            project = self._load(project_id)
            ic_u = (ic_ref or "").strip().upper()
            if not any(c["ref"].upper() == ic_u for c in project["components"]):
                raise KeyError(f"IC '{ic_u}' not found")

            part_num = "CL10B104KB8NNNC" if "100n" in cap_value.lower() else "CL21A106KAYNNNE"
            added = self.add_component(
                project_id=project_id,
                part=part_num,
                category="capacitor",
                value=cap_value,
                footprint=footprint,
                description=f"Decoupling capacitor for {ic_u}",
                pins=["1", "2"],
            )
            cap_ref = added["added"]["ref"]
            c1 = self.add_connection(project_id, power_net, ic_u, ic_power_pin, cap_ref, "1", net_type="power")
            c2 = self.add_connection(project_id, gnd_net, cap_ref, "2", ic_u, ic_gnd_pin, net_type="ground", voltage=0.0)
            return {"capacitor": added["added"], "connections": [c1["connection"], c2["connection"]]}

    # ── Natural-Language Pipeline & DesignEditor Integration ──────────────

    def generate_circuit_from_prompt(self, project_id: str, prompt: str) -> Dict[str, Any]:
        """Use Circuit AI's deterministic pipeline to populate a project from natural language."""
        with self._lock:
            project = self._load(project_id)
            from app.services.pipeline import (
                ComponentSelector,
                ConnectionGraphBuilder,
                IntentExtractor,
                SystemPlanner,
            )

            intent = IntentExtractor.extract(prompt)
            plan = SystemPlanner.plan(intent)
            selected = ComponentSelector.select(plan, intent)
            raw_conns = ConnectionGraphBuilder.build(selected, plan)

            self._push_history(project, "generate_circuit_from_prompt")
            project["components"] = []
            project["nets"] = []

            pn_to_ref: Dict[str, str] = {}
            for item in selected:
                pn = str(item.get("part_number") or item.get("part") or "PART")
                cat = str(item.get("category") or "other").lower()
                role = str(item.get("role") or "")
                ref = self._next_ref(project, _infer_prefix(cat, role, pn))
                pn_to_ref[pn] = ref
                project["components"].append(
                    {
                        "ref": ref,
                        "part": pn,
                        "category": cat,
                        "value": pn,
                        "footprint": str(item.get("footprint") or ""),
                        "description": role,
                        "pins": ["1", "2"],
                        "specs": {"priority": item.get("priority", "high")},
                    }
                )

            for cn in raw_conns:
                f_pn = str(cn.get("from") or cn.get("from_component") or "")
                t_pn = str(cn.get("to") or cn.get("to_component") or "")
                if f_pn in pn_to_ref and t_pn in pn_to_ref and pn_to_ref[f_pn] != pn_to_ref[t_pn]:
                    sig = str(cn.get("signal") or cn.get("net_name") or cn.get("type") or "NET")
                    project["nets"].append(
                        {
                            "name": sig,
                            "from_ref": pn_to_ref[f_pn],
                            "from_pin": str(cn.get("from_pin") or "1"),
                            "to_ref": pn_to_ref[t_pn],
                            "to_pin": str(cn.get("to_pin") or "1"),
                            "signal": sig,
                            "net_type": str(cn.get("type") or "signal").lower(),
                            "voltage": None,
                        }
                    )

            self._save(project)
            return {
                "project_id": project_id,
                "prompt": prompt,
                "component_count": len(project["components"]),
                "net_count": len(project["nets"]),
                "components": project["components"],
            }

    def apply_natural_language_edit(self, project_id: str, instruction: str) -> Dict[str, Any]:
        """Apply a natural-language edit ('add buzzer', 'remove GPS', 'make it 4-layer')."""
        with self._lock:
            project = self._load(project_id)
            from app.services.design_editor import DesignEditor

            legacy_comps = [
                {
                    "ref": c["ref"],
                    "part_number": c["part"],
                    "category": c["category"],
                    "role": c.get("description", ""),
                    "quantity": 1,
                }
                for c in project["components"]
            ]
            intent = {"_layers": project.get("board_layers", 2)}
            new_comps, new_intent, summary, handled = DesignEditor.apply(instruction, legacy_comps, intent)
            if not handled:
                return {"applied": False, "summary": summary}

            self._push_history(project, f"nl_edit:{instruction[:40]}")
            project["board_layers"] = int(new_intent.get("_layers", project["board_layers"]))

            # Reconcile removed / modified / added components while preserving existing refs
            old_by_ref = {c["ref"].upper(): c for c in project["components"]}
            updated_list: List[Dict[str, Any]] = []
            kept_refs = set()
            for nc in new_comps:
                ref = str(nc.get("ref") or "").upper()
                if ref and ref in old_by_ref:
                    entry = dict(old_by_ref[ref])
                    entry["part"] = nc.get("part_number", entry["part"])
                    updated_list.append(entry)
                    kept_refs.add(ref)
                else:
                    pn = str(nc.get("part_number") or "PART")
                    cat = str(nc.get("category") or "other").lower()
                    new_ref = self._next_ref({"components": updated_list + project["components"]}, _infer_prefix(cat, "", pn))
                    updated_list.append(
                        {
                            "ref": new_ref,
                            "part": pn,
                            "category": cat,
                            "value": pn,
                            "footprint": "",
                            "description": str(nc.get("role") or ""),
                            "pins": ["1", "2"],
                            "specs": {},
                        }
                    )
                    kept_refs.add(new_ref)

            project["components"] = updated_list
            project["nets"] = [
                n for n in project["nets"] if n["from_ref"].upper() in kept_refs and n["to_ref"].upper() in kept_refs
            ]
            self._save(project)
            return {
                "applied": True,
                "summary": summary,
                "board_layers": project["board_layers"],
                "component_count": len(project["components"]),
                "net_count": len(project["nets"]),
            }

    # ── ERC / DRC Validation, BOM, KiCad, Gerber & SVG Rendering ──────────

    def validate_circuit_erc_drc(self, project_id: str) -> Dict[str, Any]:
        with self._lock:
            project = self._load(project_id)
            comps = project["components"]
            nets = project["nets"]
            refs = {c["ref"].upper() for c in comps}

            errors: List[Dict[str, str]] = []
            warnings: List[Dict[str, str]] = []

            if not comps:
                errors.append({"code": "EMPTY_CIRCUIT", "message": "Circuit has no components."})

            # Check power & ground nets
            net_names_u = {n["name"].upper() for n in nets}
            has_gnd = any("GND" in n or n == "VSS" for n in net_names_u) or any(
                n.get("net_type") == "ground" for n in nets
            )
            has_pwr = any(n.get("net_type") == "power" for n in nets) or any(
                k in name for name in net_names_u for k in ("VCC", "VDD", "3V3", "5V", "VBUS")
            )
            if comps and not has_gnd:
                errors.append({"code": "MISSING_GND", "message": "No GND / ground reference net found."})
            if comps and not has_pwr:
                errors.append({"code": "MISSING_POWER", "message": "No power rail net (VCC/VDD/3V3/5V) found."})

            # Dangling endpoints & connected ref tracking
            connected_refs = set()
            for n in nets:
                fr = n["from_ref"].upper()
                tr = n["to_ref"].upper()
                if fr not in refs or tr not in refs:
                    errors.append(
                        {
                            "code": "DANGLING_NET",
                            "message": f"Net '{n['name']}' references missing component ({fr} -> {tr}).",
                        }
                    )
                else:
                    connected_refs.add(fr)
                    connected_refs.add(tr)

            for c in comps:
                if c["ref"].upper() not in connected_refs:
                    warnings.append(
                        {
                            "code": "UNCONNECTED_COMPONENT",
                            "message": f"Component {c['ref']} ({c['part']}) has no connected nets.",
                        }
                    )

            # Check decoupling caps for active ICs/MCUs
            ic_cats = {"mcu", "ic", "sensor", "radio"}
            has_cap = any(c["category"] == "capacitor" or c["ref"].upper().startswith("C") for c in comps)
            if any(c["category"] in ic_cats for c in comps) and not has_cap:
                warnings.append(
                    {
                        "code": "MISSING_DECOUPLING",
                        "message": "Active IC/MCU present without decoupling capacitors (recommended: 100nF per IC).",
                    }
                )

            score = max(0, 100 - len(errors) * 25 - len(warnings) * 8)
            return {
                "project_id": project_id,
                "passed": len(errors) == 0,
                "score": score,
                "error_count": len(errors),
                "warning_count": len(warnings),
                "errors": errors,
                "warnings": warnings,
            }

    def generate_bom(self, project_id: str, output_format: str = "json") -> Dict[str, Any]:
        with self._lock:
            project = self._load(project_id)
            grouped: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
            for c in project["components"]:
                key = (c["part"], c.get("value", ""), c.get("footprint", ""))
                unit_price = _EST_PRICES.get(c["part"].upper(), 0.50)
                if key not in grouped:
                    grouped[key] = {
                        "part": c["part"],
                        "value": c.get("value", ""),
                        "footprint": c.get("footprint", ""),
                        "category": c.get("category", "other"),
                        "description": c.get("description", ""),
                        "quantity": 0,
                        "references": [],
                        "unit_price_usd": unit_price,
                        "extended_price_usd": 0.0,
                    }
                row = grouped[key]
                row["quantity"] += 1
                row["references"].append(c["ref"])
                row["extended_price_usd"] = round(row["quantity"] * row["unit_price_usd"], 2)

            items = sorted(grouped.values(), key=lambda r: r["references"][0])
            total_cost = round(sum(r["extended_price_usd"] for r in items), 2)

            if output_format.lower() == "csv":
                buf = io.StringIO()
                writer = csv.writer(buf)
                writer.writerow(["References", "Quantity", "Part", "Value", "Footprint", "Unit Price (USD)", "Total (USD)", "Description"])
                for r in items:
                    writer.writerow([
                        " ".join(r["references"]),
                        r["quantity"],
                        r["part"],
                        r["value"],
                        r["footprint"],
                        f"{r['unit_price_usd']:.2f}",
                        f"{r['extended_price_usd']:.2f}",
                        r["description"],
                    ])
                csv_text = buf.getvalue()
                out_path = self.exports_dir / f"{project_id}_bom.csv"
                out_path.write_text(csv_text, encoding="utf-8")
                return {
                    "project_id": project_id,
                    "format": "csv",
                    "total_unique_parts": len(items),
                    "total_components": len(project["components"]),
                    "estimated_total_usd": total_cost,
                    "saved_path": str(out_path),
                    "csv": csv_text,
                }

            return {
                "project_id": project_id,
                "format": "json",
                "total_unique_parts": len(items),
                "total_components": len(project["components"]),
                "estimated_total_usd": total_cost,
                "items": items,
            }

    def export_kicad_netlist(self, project_id: str) -> Dict[str, Any]:
        with self._lock:
            project = self._load(project_id)
            comps_xml: List[str] = []
            for c in project["components"]:
                comps_xml.append(
                    f'    <comp ref="{html.escape(c["ref"])}">\n'
                    f'      <value>{html.escape(c.get("value") or c["part"])}</value>\n'
                    f'      <footprint>{html.escape(c.get("footprint") or "Package_SMD:Generic")}</footprint>\n'
                    f'      <datasheet>~</datasheet>\n'
                    f'      <libsource lib="CircuitAI" part="{html.escape(c["part"])}"/>\n'
                    f'    </comp>'
                )

            net_map: Dict[str, List[Tuple[str, str]]] = {}
            for n in project["nets"]:
                nodes = net_map.setdefault(n["name"], [])
                pair_a = (n["from_ref"], n["from_pin"])
                pair_b = (n["to_ref"], n["to_pin"])
                if pair_a not in nodes:
                    nodes.append(pair_a)
                if pair_b not in nodes:
                    nodes.append(pair_b)

            nets_xml: List[str] = []
            for code, (net_name, nodes) in enumerate(sorted(net_map.items()), start=1):
                node_lines = "\n".join(
                    f'      <node ref="{html.escape(ref)}" pin="{html.escape(pin)}"/>'
                    for ref, pin in nodes
                )
                nets_xml.append(
                    f'    <net code="{code}" name="{html.escape(net_name)}">\n{node_lines}\n    </net>'
                )

            xml_text = (
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<export version="E">\n'
                '  <design>\n'
                f'    <source>{html.escape(project["name"])}</source>\n'
                f'    <date>{_now_iso()}</date>\n'
                '    <tool>Circuit AI MCP Studio</tool>\n'
                '  </design>\n'
                '  <components>\n'
                + "\n".join(comps_xml)
                + '\n  </components>\n'
                '  <nets>\n'
                + "\n".join(nets_xml)
                + '\n  </nets>\n'
                '</export>\n'
            )
            out_path = self.exports_dir / f"{project_id}.net.xml"
            out_path.write_text(xml_text, encoding="utf-8")
            return {
                "project_id": project_id,
                "saved_path": str(out_path),
                "component_count": len(project["components"]),
                "unique_net_count": len(net_map),
                "kicad_xml": xml_text,
            }

    def render_schematic_svg(self, project_id: str, save_to_disk: bool = True) -> Dict[str, Any]:
        """Render a crisp dark-mode engineering SVG schematic preview for the circuit."""
        with self._lock:
            project = self._load(project_id)
            comps = project["components"]
            nets = project["nets"]

            cols = max(1, min(4, math.ceil(math.sqrt(max(1, len(comps))))))
            rows = max(1, math.ceil(len(comps) / cols))
            cell_w, cell_h = 240, 150
            margin_x, margin_y = 60, 80
            width = max(720, margin_x * 2 + cols * cell_w)
            height = max(420, margin_y * 2 + rows * cell_h)

            cat_colors = {
                "mcu": "#38bdf8",
                "power": "#f59e0b",
                "sensor": "#34d399",
                "connector": "#a78bfa",
                "resistor": "#94a3b8",
                "capacitor": "#60a5fa",
                "passive": "#94a3b8",
                "transistor": "#f472b6",
                "diode": "#fb7185",
                "led": "#4ade80",
            }

            positions: Dict[str, Tuple[int, int]] = {}
            boxes_svg: List[str] = []
            for idx, c in enumerate(comps):
                col = idx % cols
                row = idx // cols
                x = margin_x + col * cell_w + 30
                y = margin_y + row * cell_h + 25
                bw, bh = 165, 86
                positions[c["ref"].upper()] = (x + bw // 2, y + bh // 2)
                stroke = cat_colors.get(c.get("category", "other"), "#cbd5e1")
                boxes_svg.append(
                    f'<g>'
                    f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="10" fill="#1e293b" stroke="{stroke}" stroke-width="2"/>'
                    f'<text x="{x + 12}" y="{y + 24}" fill="{stroke}" font-size="14" font-weight="700" font-family="monospace">{html.escape(c["ref"])}</text>'
                    f'<text x="{x + 12}" y="{y + 46}" fill="#f8fafc" font-size="12" font-family="sans-serif">{html.escape(c["part"][:20])}</text>'
                    f'<text x="{x + 12}" y="{y + 66}" fill="#94a3b8" font-size="11" font-family="monospace">{html.escape((c.get("value") or c.get("category", ""))[:22])}</text>'
                    f'</g>'
                )

            wires_svg: List[str] = []
            for i, n in enumerate(nets):
                p1 = positions.get(n["from_ref"].upper())
                p2 = positions.get(n["to_ref"].upper())
                if not p1 or not p2:
                    continue
                x1, y1 = p1
                x2, y2 = p2
                mid_x = (x1 + x2) // 2 + ((i % 5) - 2) * 8
                wire_color = "#ef4444" if n.get("net_type") == "power" else ("#64748b" if n.get("net_type") == "ground" else "#22d3ee")
                wires_svg.append(
                    f'<path d="M {x1} {y1} L {mid_x} {y1} L {mid_x} {y2} L {x2} {y2}" '
                    f'fill="none" stroke="{wire_color}" stroke-width="1.6" stroke-opacity="0.72"/>'
                )

            svg = (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
                f'<rect width="100%" height="100%" fill="#0f172a"/>'
                f'<text x="28" y="38" fill="#f8fafc" font-size="20" font-weight="700" font-family="sans-serif">'
                f'{html.escape(project["name"])} — {len(comps)} Components / {len(nets)} Nets ({project["board_layers"]}-Layer)'
                f'</text>'
                + "".join(wires_svg)
                + "".join(boxes_svg)
                + "</svg>"
            )

            saved_path = None
            if save_to_disk:
                svg_file = self.previews_dir / f"{project_id}.svg"
                svg_file.write_text(svg, encoding="utf-8")
                saved_path = str(svg_file)

            return {
                "project_id": project_id,
                "saved_path": saved_path,
                "width": width,
                "height": height,
                "svg": svg,
            }

    def export_gerber_preview(self, project_id: str) -> Dict[str, Any]:
        with self._lock:
            project = self._load(project_id)
            comps = project["components"]
            board_w_mm = max(40.0, round(25.0 + len(comps) * 5.5, 1))
            board_h_mm = max(30.0, round(20.0 + len(comps) * 4.0, 1))
            layers = ["F.Cu", "B.Cu", "F.Mask", "B.Mask", "F.SilkS", "B.SilkS", "Edge.Cuts", "Drill.xln"]
            if project.get("board_layers", 2) >= 4:
                layers.insert(1, "In1.Cu (GND)")
                layers.insert(2, "In2.Cu (PWR)")
            return {
                "project_id": project_id,
                "board_layers": project.get("board_layers", 2),
                "estimated_dimensions_mm": {"width": board_w_mm, "height": board_h_mm},
                "component_count": len(comps),
                "net_count": len(project["nets"]),
                "gerber_layers": layers,
                "ready_for_jlcpcb_pcbway": len(comps) > 0,
            }


def calculate_pcb_engineering(
    calc_type: str,
    trace_width_mm: float = 0.35,
    dielectric_height_mm: float = 0.20,
    trace_spacing_mm: float = 0.15,
    er: float = 4.4,
    vdd_v: float = 3.3,
    bus_capacitance_pf: float = 100.0,
    i2c_mode: str = "fast",
) -> Dict[str, Any]:
    """Quick PCB impedance & I2C pull-up calculator for Gemini circuit design sessions."""
    ct = (calc_type or "microstrip").strip().lower()
    if ct == "i2c_pullup":
        specs = {"standard": (1000.0, 3.0), "fast": (300.0, 3.0), "fast_plus": (120.0, 20.0)}
        tr_ns, iol_ma = specs.get(i2c_mode, (300.0, 3.0))
        r_min = (vdd_v - 0.4) / (iol_ma / 1000.0)
        r_max = (tr_ns * 1e-9) / (0.8473 * bus_capacitance_pf * 1e-12)
        return {
            "calc_type": "i2c_pullup",
            "mode": i2c_mode,
            "r_min_ohm": round(r_min, 1),
            "r_max_ohm": round(r_max, 1),
            "recommended_ohm": round(math.sqrt(max(1.0, r_min * r_max)), 0),
            "feasible": r_min <= r_max,
        }

    # Hammerstad microstrip Z0
    ratio = trace_width_mm / dielectric_height_mm
    if ratio <= 1.0:
        e_eff = (er + 1.0) / 2.0 + ((er - 1.0) / 2.0) * (1.0 / math.sqrt(1.0 + 12.0 / ratio) + 0.04 * (1.0 - ratio) ** 2)
        z0 = (60.0 / math.sqrt(e_eff)) * math.log(8.0 / ratio + 0.25 * ratio)
    else:
        e_eff = (er + 1.0) / 2.0 + ((er - 1.0) / 2.0) / math.sqrt(1.0 + 12.0 / ratio)
        z0 = (120.0 * math.pi) / (math.sqrt(e_eff) * (ratio + 1.393 + 0.667 * math.log(ratio + 1.444)))

    if ct == "differential":
        coupling = 0.48 * math.exp(-0.96 * (trace_spacing_mm / dielectric_height_mm))
        z_diff = 2.0 * z0 * (1.0 - coupling)
        return {
            "calc_type": "differential",
            "z_single_ohm": round(z0, 2),
            "z_diff_ohm": round(z_diff, 2),
            "effective_er": round(e_eff, 3),
        }

    return {
        "calc_type": "microstrip",
        "z0_ohm": round(z0, 2),
        "effective_er": round(e_eff, 3),
    }

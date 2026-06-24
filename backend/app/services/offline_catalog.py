"""Offline component datasheet catalog.

Gives the component fetcher real engineering data — specs, pinouts, footprints and
datasheet links — *without any network or API key*. Before this, an offline lookup of
anything outside the 30-part seed table returned an empty record whose description read
"no offline datasheet available". Now:

  * The 39 seeded parts (app.services.component_engine.COMPONENTS) are merged in and given
    real pinouts (PINOUTS below).
  * A library of additional common parts (EXTRA) is added — sensors, regulators, drivers,
    radios, logic, connectors, etc.
  * Passive values ("10k", "100nF", "16MHz", "red led", "1N4148"…) are synthesised on the
    fly into proper 2/3-pin parts.

`lookup(part_number)` returns a fully-populated record (found=True) or None. The fetcher
falls back to this whenever the AI provider is unavailable, so offline mode is first-class.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache

# ── pin helpers ───────────────────────────────────────────────────────────────

_POWER = re.compile(r"^(VCC|VDD|VDDA|VBAT|VIN|VBUS|3V3|5V|V\+|AVDD|VREF|VS)$", re.I)
_GROUND = re.compile(r"(GND|VSS|VSSA|AGND|DGND|EP|PAD)", re.I)


def _typ(name: str) -> str:
    if _GROUND.search(name):
        return "power"
    if _POWER.match(name):
        return "power"
    return "io"


def P(*names: str) -> list:
    """Build a numbered pinout from ordered pin names."""
    return [{"pin": str(i + 1), "name": n, "type": _typ(n)} for i, n in enumerate(names)]


def passive(a: str = "1", b: str = "2") -> list:
    return [{"pin": "1", "name": a, "type": "passive"}, {"pin": "2", "name": b, "type": "passive"}]


# ── named pinouts for known parts (keyed by UPPER part number) ────────────────

PINOUTS: dict[str, list] = {
    # MCUs (representative / commonly-used pins)
    "STM32F405RGT6": P("VBAT", "VDD", "VDDA", "VSSA", "VSS", "NRST", "BOOT0",
                       "PA4 (SPI1_NSS)", "PA5 (SPI1_SCK)", "PA6 (SPI1_MISO)", "PA7 (SPI1_MOSI)",
                       "PB6 (I2C1_SCL)", "PB7 (I2C1_SDA)", "PA9 (USART1_TX)", "PA10 (USART1_RX)",
                       "PA11 (USB_DM)", "PA12 (USB_DP)", "PA13 (SWDIO)", "PA14 (SWCLK)",
                       "PH0 (OSC_IN)", "PH1 (OSC_OUT)"),
    "STM32H743VIT6": P("VBAT", "VDD", "VDDA", "VSSA", "VSS", "NRST", "BOOT0",
                       "PA5 (SPI1_SCK)", "PA6 (SPI1_MISO)", "PA7 (SPI1_MOSI)", "PB6 (I2C1_SCL)",
                       "PB7 (I2C1_SDA)", "PA9 (USART1_TX)", "PA10 (USART1_RX)", "PA11 (USB_DM)",
                       "PA12 (USB_DP)", "PA13 (SWDIO)", "PA14 (SWCLK)", "PH0 (OSC_IN)", "PH1 (OSC_OUT)"),
    "ESP32-S3-WROOM-1-N16R8": P("GND", "3V3", "EN", "IO0", "IO1", "IO2", "IO3", "IO4", "IO5",
                                "IO6", "IO7", "TXD0", "RXD0", "IO19 (USB_D-)", "IO20 (USB_D+)", "GND"),
    "RP2040": P("VDDIO", "VDDCORE", "GND", "USB_DM", "USB_DP", "QSPI_SCLK", "QSPI_SS",
                "GPIO0", "GPIO1", "GPIO2", "GPIO3", "GPIO4", "GPIO5", "SWDIO", "SWCLK", "RUN"),
    "ATMEGA328P-AU": P("VCC", "GND", "AVCC", "AREF", "PB6 (XTAL1)", "PB7 (XTAL2)", "PC6 (RESET)",
                       "PD0 (RXD)", "PD1 (TXD)", "PB3 (MOSI)", "PB4 (MISO)", "PB5 (SCK)",
                       "PC4 (SDA)", "PC5 (SCL)", "PC0 (ADC0)"),
    # IMU / motion
    "MPU-6000": P("VDD", "GND", "VLOGIC", "SCL/SCLK", "SDA/SDI", "AD0/SDO", "nCS", "INT", "CLKIN", "FSYNC"),
    "ICM-42688-P": P("VDD", "VDDIO", "GND", "SCLK/SCL", "SDI/SDA", "SDO/AD0", "nCS", "INT1", "INT2", "FSYNC"),
    "BMI088": P("VDD", "VDDIO", "GND", "SCL/SCK", "SDA/SDI", "SDO", "CSB1 (Accel)", "CSB2 (Gyro)", "INT_A", "INT_G"),
    # Barometer / altimeter / env
    "BMP280": P("VDDIO", "GND", "CSB", "SDI/SDA", "SCK/SCL", "SDO", "VDD"),
    "MS5611-01BA03": P("VDD", "GND", "PS (Protocol Sel)", "SCLK/SCL", "SDI/SDA", "SDO/CSB", "CSB"),
    # GPS
    "NEO-M8N": P("VCC", "GND", "TXD", "RXD", "SDA", "SCL", "TIMEPULSE", "RESET_N", "VCC_RF", "V_BCKP"),
    "NEO-M9N": P("VCC", "GND", "TXD", "RXD", "SDA", "SCL", "TIMEPULSE", "RESET_N", "SAFEBOOT_N", "V_BCKP"),
    # Magnetometer
    "HMC5883L": P("VDD", "GND", "SCL", "SDA", "DRDY", "SETP", "SETC", "C1"),
    "QMC5883L": P("VDD", "GND", "SCL", "SDA", "DRDY", "SETP", "SETC", "C1"),
    # Regulators
    "AMS1117-3.3": P("GND/ADJ", "VOUT", "VIN"),
    "MP1584EN": P("BST", "VIN", "SW", "GND", "FB", "EN", "COMP", "SS"),
    "MP2307DN": P("BST", "VIN", "SW", "GND", "FB", "EN", "COMP", "SS"),
    # Motor / ESC
    "DRV8833": P("VINT", "GND", "VM", "AISEN", "AOUT1", "AOUT2", "BOUT2", "BOUT1", "BISEN",
                 "AIN1", "AIN2", "BIN1", "BIN2", "nSLEEP", "nFAULT"),
    # Radio
    "NRF24L01+": P("GND", "VCC", "CE", "CSN", "SCK", "MOSI", "MISO", "IRQ"),
    "LORA_SX1276": P("VCC", "GND", "MOSI", "MISO", "SCK", "NSS", "RESET", "DIO0", "DIO1", "DIO2", "ANT"),
    # Current sense
    "ACS712-30A": P("IP+", "IP+", "IP-", "IP-", "GND", "FILTER", "VIOUT", "VCC"),
    "INA219": P("VS", "GND", "SCL", "SDA", "A0", "A1", "VIN+", "VIN-"),
    # MOSFET / transistor
    "IRLZ44N": [{"pin": "1", "name": "G (Gate)", "type": "input"}, {"pin": "2", "name": "D (Drain)", "type": "io"}, {"pin": "3", "name": "S (Source)", "type": "io"}],
    "AO4468": P("S", "S", "S", "G", "D", "D", "D", "D"),
    # Level shifter
    "TXB0108PWR": P("VCCA", "GND", "A1", "A2", "A3", "A4", "OE", "B1", "B2", "B3", "B4", "VCCB"),
    # Crystal / passives / connectors
    "ABM3B-8.000MHZ": passive("XIN", "XOUT"),
    "CL10B104KB8NNNC": passive(), "CL05B104KO5NNNC": passive(),
    "RC0603FR-0710KL": passive(), "RC0402FR-071KL": passive(),
    "1N5819": [{"pin": "1", "name": "A (Anode)", "type": "passive"}, {"pin": "2", "name": "K (Cathode)", "type": "passive"}],
    "SS34": [{"pin": "1", "name": "A (Anode)", "type": "passive"}, {"pin": "2", "name": "K (Cathode)", "type": "passive"}],
    "KT-0603G": [{"pin": "1", "name": "A (Anode)", "type": "passive"}, {"pin": "2", "name": "K (Cathode)", "type": "passive"}],
    "PKM1344H4000-R1": passive("+", "-"),
    "JST_GH_1.25_4P": P("1", "2", "3", "4"),
    "USB_C_16P": P("VBUS", "GND", "D+", "D-", "CC1", "CC2", "SBU1", "SBU2", "SHIELD"),
    "MICRO_SD_SOCKET": P("DAT2", "CD/DAT3 (CS)", "CMD (MOSI)", "VDD", "CLK (SCK)", "VSS", "DAT0 (MISO)", "DAT1"),
}

# ── additional common parts not in the seed table ─────────────────────────────

EXTRA: list = [
    {"part_number": "BME280", "manufacturer": "Bosch", "category": "sensor", "package": "LGA8",
     "footprint": "LGA-8", "voltage_min": 1.71, "voltage_max": 3.6, "current_max": 0.7,
     "datasheet_url": "https://www.bosch-sensortec.com/products/environmental-sensors/humidity-sensors-bme280/",
     "description": "Combined humidity, pressure and temperature sensor (I2C/SPI)",
     "specs": {"humidity": "0-100%RH", "pressure": "300-1100 hPa", "interface": "I2C/SPI"}, "price": 3.5, "stock": 40000,
     "pinout": P("VDD", "GND", "CSB", "SDI/SDA", "SCK/SCL", "SDO", "VDDIO")},
    {"part_number": "SHT31-DIS", "manufacturer": "Sensirion", "category": "sensor", "package": "DFN8",
     "footprint": "DFN-8", "voltage_min": 2.4, "voltage_max": 5.5, "current_max": 1.5,
     "datasheet_url": "https://sensirion.com/products/catalog/SHT31-DIS-B",
     "description": "High-accuracy digital humidity & temperature sensor (I2C)",
     "specs": {"humidity": "±2%RH", "temp": "±0.3°C", "interface": "I2C"}, "price": 3.0, "stock": 20000,
     "pinout": P("SDA", "ADDR", "ALERT", "SCL", "VSS", "nRESET", "R", "VDD")},
    {"part_number": "DS18B20", "manufacturer": "Maxim/Analog", "category": "sensor", "package": "TO-92",
     "footprint": "TO-92", "voltage_min": 3.0, "voltage_max": 5.5, "current_max": 1.5,
     "datasheet_url": "https://www.analog.com/en/products/ds18b20.html",
     "description": "1-Wire digital thermometer, -55 to +125°C",
     "specs": {"interface": "1-Wire", "accuracy": "±0.5°C"}, "price": 1.5, "stock": 30000,
     "pinout": P("GND", "DQ (Data)", "VDD")},
    {"part_number": "DHT22", "manufacturer": "Aosong", "category": "sensor", "package": "Module",
     "footprint": "4-pin", "voltage_min": 3.3, "voltage_max": 6.0, "current_max": 1.5,
     "datasheet_url": "https://www.adafruit.com/product/385",
     "description": "Digital temperature & humidity sensor (single-wire)",
     "specs": {"humidity": "0-100%RH", "interface": "1-wire"}, "price": 4.0, "stock": 15000,
     "pinout": P("VDD", "DATA", "NC", "GND")},
    {"part_number": "DS3231", "manufacturer": "Maxim/Analog", "category": "ic", "package": "SO-16",
     "footprint": "SOIC-16", "voltage_min": 2.3, "voltage_max": 5.5, "current_max": 0.2,
     "datasheet_url": "https://www.analog.com/en/products/ds3231.html",
     "description": "Extremely accurate I2C real-time clock with TCXO",
     "specs": {"interface": "I2C", "accuracy": "±2ppm"}, "price": 4.0, "stock": 25000,
     "pinout": P("32kHz", "VCC", "INT/SQW", "RST", "GND", "VBAT", "SDA", "SCL")},
    {"part_number": "SSD1306", "manufacturer": "Solomon Systech", "category": "ic", "package": "Module",
     "footprint": "OLED-Module", "voltage_min": 3.0, "voltage_max": 5.0, "current_max": 20.0,
     "datasheet_url": "https://www.solomon-systech.com/product/ssd1306/",
     "description": "128x64 OLED display driver (I2C/SPI)",
     "specs": {"resolution": "128x64", "interface": "I2C/SPI"}, "price": 3.0, "stock": 30000,
     "pinout": P("GND", "VCC", "SCL/D0", "SDA/D1", "RES", "DC", "CS")},
    {"part_number": "W25Q128JVSIQ", "manufacturer": "Winbond", "category": "storage", "package": "SOIC-8",
     "footprint": "SOIC-8", "voltage_min": 2.7, "voltage_max": 3.6, "current_max": 25.0,
     "datasheet_url": "https://www.winbond.com/hq/product/code-storage-flash-memory/serial-nor-flash/",
     "description": "128Mbit (16MB) SPI/QSPI serial NOR flash",
     "specs": {"capacity": "128Mbit", "interface": "SPI/QSPI"}, "price": 1.2, "stock": 40000,
     "pinout": P("CS", "DO/IO1", "WP/IO2", "GND", "DI/IO0", "CLK", "HOLD/IO3", "VCC")},
    {"part_number": "NE555P", "manufacturer": "Texas Instruments", "category": "ic", "package": "PDIP-8",
     "footprint": "DIP-8", "voltage_min": 4.5, "voltage_max": 16.0, "current_max": 200.0,
     "datasheet_url": "https://www.ti.com/product/NE555",
     "description": "Precision timer (astable/monostable)",
     "specs": {"type": "timer"}, "price": 0.5, "stock": 100000,
     "pinout": P("GND", "TRIG", "OUT", "RESET", "CTRL", "THRES", "DISCH", "VCC")},
    {"part_number": "LM358", "manufacturer": "Texas Instruments", "category": "ic", "package": "SOIC-8",
     "footprint": "SOIC-8", "voltage_min": 3.0, "voltage_max": 32.0, "current_max": 50.0,
     "datasheet_url": "https://www.ti.com/product/LM358",
     "description": "Dual operational amplifier",
     "specs": {"channels": 2, "type": "op-amp"}, "price": 0.4, "stock": 80000,
     "pinout": P("OUT1", "IN1-", "IN1+", "GND", "IN2+", "IN2-", "OUT2", "VCC")},
    {"part_number": "TP4056", "manufacturer": "TPower", "category": "regulator", "package": "SOP-8",
     "footprint": "SOP-8", "voltage_min": 4.0, "voltage_max": 8.0, "current_max": 1000.0,
     "datasheet_url": "http://www.tej.com.cn/", "description": "1A Li-ion linear battery charger",
     "specs": {"current": "1A", "chemistry": "Li-ion"}, "price": 0.5, "stock": 60000,
     "pinout": P("TEMP", "PROG", "GND", "VCC", "BAT", "STDBY", "CHRG", "CE")},
    {"part_number": "DRV8825", "manufacturer": "Texas Instruments", "category": "motor_driver", "package": "HTSSOP-28",
     "footprint": "HTSSOP-28", "voltage_min": 8.2, "voltage_max": 45.0, "current_max": 2500.0,
     "datasheet_url": "https://www.ti.com/product/DRV8825",
     "description": "Stepper motor driver, up to 2.5A/coil, 1/32 microstep",
     "specs": {"current": "2.5A", "microstep": "1/32"}, "price": 1.8, "stock": 20000,
     "pinout": P("EN", "M0", "M1", "M2", "RESET", "SLEEP", "STEP", "DIR", "VMOT", "GND",
                 "A1", "A2", "B1", "B2", "FAULT", "VDD")},
    {"part_number": "A4988", "manufacturer": "Allegro", "category": "motor_driver", "package": "QFN-28",
     "footprint": "QFN-28", "voltage_min": 8.0, "voltage_max": 35.0, "current_max": 2000.0,
     "datasheet_url": "https://www.allegromicro.com/en/products/motor-drivers/brush-dc-motor-drivers/a4988",
     "description": "Stepper motor driver, up to 2A/coil, 1/16 microstep",
     "specs": {"current": "2A", "microstep": "1/16"}, "price": 1.5, "stock": 25000,
     "pinout": P("EN", "MS1", "MS2", "MS3", "RESET", "SLEEP", "STEP", "DIR", "VMOT", "GND",
                 "1A", "1B", "2A", "2B", "VDD")},
    {"part_number": "TB6612FNG", "manufacturer": "Toshiba", "category": "motor_driver", "package": "SSOP-24",
     "footprint": "SSOP-24", "voltage_min": 2.7, "voltage_max": 13.5, "current_max": 1200.0,
     "datasheet_url": "https://toshiba.semicon-storage.com/", "description": "Dual DC motor driver, 1.2A/ch",
     "specs": {"current": "1.2A", "channels": 2}, "price": 1.6, "stock": 18000,
     "pinout": P("VM", "VCC", "GND", "AO1", "AO2", "BO2", "BO1", "PWMA", "AIN2", "AIN1",
                 "STBY", "BIN1", "BIN2", "PWMB")},
    {"part_number": "L298N", "manufacturer": "STMicroelectronics", "category": "motor_driver", "package": "Multiwatt-15",
     "footprint": "Multiwatt-15", "voltage_min": 4.5, "voltage_max": 46.0, "current_max": 2000.0,
     "datasheet_url": "https://www.st.com/en/motor-drivers/l298.html",
     "description": "Dual full-bridge motor driver, 2A/ch", "specs": {"current": "2A", "channels": 2}, "price": 1.5, "stock": 20000,
     "pinout": P("OUT1", "OUT2", "VS", "IN1", "IN2", "ENA", "GND", "VSS", "IN3", "IN4", "ENB", "OUT3", "OUT4")},
    {"part_number": "MCP2515", "manufacturer": "Microchip", "category": "ic", "package": "SOIC-18",
     "footprint": "SOIC-18", "voltage_min": 2.7, "voltage_max": 5.5, "current_max": 10.0,
     "datasheet_url": "https://www.microchip.com/en-us/product/MCP2515",
     "description": "Stand-alone CAN controller with SPI interface", "specs": {"interface": "SPI/CAN"}, "price": 1.4, "stock": 22000,
     "pinout": P("TXCAN", "RXCAN", "CLKOUT", "TX0RTS", "TX1RTS", "TX2RTS", "OSC2", "OSC1", "VSS",
                 "RX1BF", "RX0BF", "INT", "SCK", "SI", "SO", "CS", "RESET", "VDD")},
    {"part_number": "74HC595", "manufacturer": "Nexperia", "category": "ic", "package": "SOIC-16",
     "footprint": "SOIC-16", "voltage_min": 2.0, "voltage_max": 6.0, "current_max": 35.0,
     "datasheet_url": "https://www.nexperia.com/products/74HC595", "description": "8-bit serial-in, parallel-out shift register",
     "specs": {"bits": 8, "interface": "serial"}, "price": 0.3, "stock": 90000,
     "pinout": P("Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "GND", "Q7S", "MR", "SHCP", "STCP", "OE", "DS", "Q0", "VCC")},
    {"part_number": "PCF8574", "manufacturer": "Texas Instruments", "category": "ic", "package": "SOIC-16",
     "footprint": "SOIC-16", "voltage_min": 2.5, "voltage_max": 6.0, "current_max": 25.0,
     "datasheet_url": "https://www.ti.com/product/PCF8574", "description": "8-bit I/O expander (I2C)",
     "specs": {"bits": 8, "interface": "I2C"}, "price": 0.6, "stock": 40000,
     "pinout": P("A0", "A1", "A2", "P0", "P1", "P2", "P3", "VSS", "P4", "P5", "P6", "P7", "INT", "SCL", "SDA", "VDD")},
    {"part_number": "CH340G", "manufacturer": "WCH", "category": "ic", "package": "SOIC-16",
     "footprint": "SOIC-16", "voltage_min": 3.3, "voltage_max": 5.0, "current_max": 30.0,
     "datasheet_url": "https://www.wch-ic.com/products/CH340.html", "description": "USB-to-serial (UART) bridge",
     "specs": {"interface": "USB-UART"}, "price": 0.5, "stock": 50000,
     "pinout": P("GND", "TXD", "RXD", "V3", "UD+", "UD-", "NC", "NC", "NC", "NC", "TNOW",
                 "RTS", "VCC", "DTR", "RST", "XO")},
    {"part_number": "LM7805", "manufacturer": "STMicroelectronics", "category": "regulator", "package": "TO-220",
     "footprint": "TO-220", "voltage_min": 7.0, "voltage_max": 35.0, "current_max": 1500.0,
     "datasheet_url": "https://www.st.com/en/power-management/l7805.html", "description": "5V 1.5A linear voltage regulator",
     "specs": {"vout": "5V", "current": "1.5A"}, "price": 0.4, "stock": 60000,
     "pinout": P("VIN", "GND", "VOUT")},
    {"part_number": "AMS1117-5.0", "manufacturer": "Advanced Monolithic", "category": "regulator", "package": "SOT-223",
     "footprint": "SOT-223", "voltage_min": 6.5, "voltage_max": 12.0, "current_max": 1000.0,
     "datasheet_url": "http://www.advanced-monolithic.com/", "description": "5V 1A LDO regulator",
     "specs": {"vout": "5V", "current": "1A"}, "price": 0.3, "stock": 70000,
     "pinout": P("GND", "VOUT", "VIN")},
    {"part_number": "HC-05", "manufacturer": "Generic", "category": "radio", "package": "Module",
     "footprint": "Module", "voltage_min": 3.6, "voltage_max": 6.0, "current_max": 40.0,
     "datasheet_url": "https://components101.com/wireless/hc-05-bluetooth-module", "description": "Bluetooth SPP serial module",
     "specs": {"bluetooth": "2.0", "interface": "UART"}, "price": 3.0, "stock": 20000,
     "pinout": P("EN/KEY", "VCC", "GND", "TXD", "RXD", "STATE")},
    {"part_number": "WS2812B", "manufacturer": "Worldsemi", "category": "led", "package": "5050",
     "footprint": "LED-5050", "voltage_min": 3.5, "voltage_max": 5.3, "current_max": 60.0,
     "datasheet_url": "https://www.worldsemi.com/", "description": "Addressable RGB LED with integrated driver",
     "specs": {"interface": "1-wire", "colors": "RGB"}, "price": 0.1, "stock": 200000,
     "pinout": P("VDD", "DOUT", "GND", "DIN")},
    {"part_number": "2N2222", "manufacturer": "Generic", "category": "mosfet", "package": "TO-92",
     "footprint": "TO-92", "voltage_min": 0.0, "voltage_max": 40.0, "current_max": 800.0,
     "datasheet_url": "https://www.onsemi.com/products/discrete-power-modules/general-purpose-transistors/p2n2222a",
     "description": "NPN general-purpose BJT", "specs": {"type": "NPN BJT"}, "price": 0.1, "stock": 100000,
     "pinout": [{"pin": "1", "name": "E (Emitter)", "type": "io"}, {"pin": "2", "name": "B (Base)", "type": "input"}, {"pin": "3", "name": "C (Collector)", "type": "io"}]},
    {"part_number": "USB_MICRO_B", "manufacturer": "Generic", "category": "connector", "package": "Micro-USB",
     "footprint": "USB-Micro-B", "voltage_min": 0.0, "voltage_max": 5.0, "current_max": 1800.0,
     "datasheet_url": "", "description": "Micro USB-B receptacle (5-pin)", "specs": {"type": "USB 2.0"}, "price": 0.2, "stock": 80000,
     "pinout": P("VBUS", "D-", "D+", "ID", "GND")},
    {"part_number": "CONN_01X02", "manufacturer": "Generic", "category": "connector", "package": "Header-1x02",
     "footprint": "PinHeader-1x02-2.54mm", "voltage_min": 0.0, "voltage_max": 0.0, "current_max": 0.0,
     "datasheet_url": "", "description": "2-pin 2.54mm pin header", "specs": {"pitch": "2.54mm"}, "price": 0.05, "stock": 500000,
     "pinout": P("1", "2")},
]


# ── synthesis for passive values typed as free text ───────────────────────────

def _synthesize(key: str):
    s = key.strip()
    low = s.lower().replace(" ", "")
    # Resistor: 10k, 4.7k, 100r, 0r, 1m, 220, 1k2
    if re.fullmatch(r"\d+(\.\d+)?[kmr]?\d*Ω?", low) and re.search(r"[kmr]|^\d{2,4}$", low):
        if re.fullmatch(r"\d{1,4}", low) and int(low) > 9999:
            pass  # too big to be a plain resistor; fall through
        return _passive_record(s, "resistor", f"{s} resistor", footprint="R_0603")
    if re.fullmatch(r"\d+(\.\d+)?[kmr]\d*", low):
        return _passive_record(s, "resistor", f"{s} resistor", footprint="R_0603")
    # Capacitor: 100nf, 0.1uf, 10uf, 22pf
    if re.fullmatch(r"\d+(\.\d+)?(pf|nf|uf|µf|f)", low):
        return _passive_record(s, "capacitor", f"{s} capacitor", footprint="C_0603")
    # Inductor
    if re.fullmatch(r"\d+(\.\d+)?(nh|uh|µh|mh)", low):
        return _passive_record(s, "inductor", f"{s} inductor", footprint="L_0603")
    # Crystal: 16mhz, 8mhz, 32.768khz
    m = re.fullmatch(r"(\d+(\.\d+)?)(mhz|khz)", low)
    if m:
        return _passive_record(s, "crystal", f"{s} crystal oscillator", footprint="Crystal_SMD",
                               pinout=passive("XIN", "XOUT"))
    # LED colour
    if "led" in low:
        col = next((c for c in ("red", "green", "blue", "yellow", "white", "orange") if c in low), "")
        return _passive_record(s, "led", f"{col or ''} LED".strip(), footprint="LED_0603",
                               pinout=[{"pin": "1", "name": "A (Anode)", "type": "passive"},
                                       {"pin": "2", "name": "K (Cathode)", "type": "passive"}])
    # Generic small-signal diodes
    if re.fullmatch(r"1n\d{3,4}[a-z]?", low) or "diode" in low:
        return _passive_record(s, "diode", f"{s} diode", footprint="D_SOD-123",
                               pinout=[{"pin": "1", "name": "A (Anode)", "type": "passive"},
                                       {"pin": "2", "name": "K (Cathode)", "type": "passive"}])
    return None


def _passive_record(pn: str, category: str, description: str, footprint: str = "", pinout=None) -> dict:
    return _normalize({
        "part_number": pn, "manufacturer": "Generic", "category": category,
        "package": footprint, "footprint": footprint, "voltage_min": None, "voltage_max": None,
        "current_max": None, "datasheet_url": "", "description": description,
        "specs": {"value": pn}, "pinout": pinout or passive(), "price": 0.02, "stock": 1000000,
    })


# ── catalog assembly + lookup ─────────────────────────────────────────────────

@lru_cache(maxsize=1)
def _catalog() -> dict:
    cat: dict[str, dict] = {}
    try:
        from app.services.component_engine import COMPONENTS
        for comp in COMPONENTS:
            rec = dict(comp)
            sp = rec.get("specs")
            if isinstance(sp, str):
                try:
                    rec["specs"] = json.loads(sp)
                except (json.JSONDecodeError, TypeError):
                    rec["specs"] = {}
            cat[rec["part_number"].upper()] = rec
    except Exception:
        pass
    for e in EXTRA:
        cat[e["part_number"].upper()] = e
    return cat


def _default_pinout(category: str | None, package: str | None) -> list:
    cat = (category or "").lower()
    if cat in ("resistor", "capacitor", "inductor", "crystal", "buzzer", "ferrite"):
        return passive()
    if cat in ("led", "diode"):
        return [{"pin": "1", "name": "A (Anode)", "type": "passive"}, {"pin": "2", "name": "K (Cathode)", "type": "passive"}]
    if cat in ("mosfet",):
        return [{"pin": "1", "name": "G", "type": "input"}, {"pin": "2", "name": "D", "type": "io"}, {"pin": "3", "name": "S", "type": "io"}]
    if cat in ("sensor", "imu", "barometer", "magnetometer", "current_sensor", "temperature"):
        return P("VDD", "GND", "SCL", "SDA", "INT")
    # numbered pins from the package count, capped for readability
    n = 0
    m = re.search(r"(\d{1,3})\s*$", package or "")
    if m:
        n = min(int(m.group(1)), 48)
    if n >= 2:
        return [{"pin": str(i + 1), "name": str(i + 1), "type": "io"} for i in range(n)]
    return P("VCC", "GND")


def _normalize(rec: dict) -> dict:
    pn = rec.get("part_number", "")
    pinout = rec.get("pinout") or PINOUTS.get(pn.upper()) or _default_pinout(rec.get("category"), rec.get("package"))
    specs = rec.get("specs") or {}
    if isinstance(specs, str):
        try:
            specs = json.loads(specs)
        except (json.JSONDecodeError, TypeError):
            specs = {}
    return {
        "found": True, "part_number": pn, "manufacturer": rec.get("manufacturer", ""),
        "category": rec.get("category", "other"), "package": rec.get("package", ""),
        "footprint": rec.get("footprint", rec.get("package", "")),
        "voltage_min": rec.get("voltage_min"), "voltage_max": rec.get("voltage_max"),
        "current_max": rec.get("current_max"),
        "datasheet_url": rec.get("datasheet_url", ""), "description": rec.get("description", ""),
        "specs": specs, "pinout": pinout, "alternatives": rec.get("alternatives", []),
        "price": float(rec.get("price") or 0.0), "stock": int(rec.get("stock") or 0),
        "source": "offline",
    }


def pinout_for(part_number: str, category: str | None = None, package: str | None = None) -> list:
    """Best pinout for a part (used to enrich DB-cached rows that lack one)."""
    up = (part_number or "").upper()
    if up in PINOUTS:
        return PINOUTS[up]
    rec = _catalog().get(up)
    if rec and rec.get("pinout"):
        return rec["pinout"]
    return _default_pinout(category, package)


def lookup(part_number: str):
    """Return a fully-populated offline record (found=True) or None."""
    key = (part_number or "").strip()
    if not key:
        return None
    up = key.upper()
    rec = _catalog().get(up)
    if rec:
        return _normalize(rec)
    # alias / friendly-term resolution via the existing lookup table
    try:
        from app.services.ai_service import COMPONENT_LOOKUP
        canon = COMPONENT_LOOKUP.get(key.lower().replace(" ", ""))
        if canon:
            r = _catalog().get(canon.upper())
            if r:
                return _normalize(r)
    except Exception:
        pass
    # passive / value synthesis
    return _synthesize(key)

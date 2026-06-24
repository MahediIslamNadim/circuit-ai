"""Circuit AI 2.0 — Component Intelligence Engine"""
import json
from typing import Optional
from db import get_db, DB_PATH

# ============================================================
# Component Database — 30+ components for Drone/IoT/Robotics
# ============================================================

COMPONENTS = [
    # MCUs
    {
        "part_number": "STM32F405RGT6", "manufacturer": "STMicroelectronics",
        "category": "mcu", "package": "LQFP64", "voltage_min": 1.8, "voltage_max": 3.6,
        "current_max": 150.0, "footprint": "LQFP-64",
        "datasheet_url": "https://www.st.com/en/microcontrollers-microprocessors/stm32f405rg.html",
        "description": "32-bit ARM Cortex-M4 MCU, 168MHz, 1MB Flash, 192KB RAM",
        "specs": json.dumps({"core": "Cortex-M4", "speed": "168MHz", "flash": "1MB", "ram": "192KB", "peripherals": "SPI,I2C,UART,CAN,DMA,ADC,DAC"}),
        "price": 12.50, "stock": 5000
    },
    {
        "part_number": "STM32H743VIT6", "manufacturer": "STMicroelectronics",
        "category": "mcu", "package": "LQFP100", "voltage_min": 1.62, "voltage_max": 3.6,
        "current_max": 200.0, "footprint": "LQFP-100",
        "datasheet_url": "https://www.st.com/en/microcontrollers-microprocessors/stm32h743vi.html",
        "description": "High-performance Cortex-M7 MCU, 480MHz, 2MB Flash, 1MB RAM",
        "specs": json.dumps({"core": "Cortex-M7", "speed": "480MHz", "flash": "2MB", "ram": "1MB", "peripherals": "SPI,I2C,UART,CAN,USB,Ethernet,DMA,ADC,DAC"}),
        "price": 18.00, "stock": 3000
    },
    {
        "part_number": "ESP32-S3-WROOM-1-N16R8", "manufacturer": "Espressif",
        "category": "mcu", "package": "Module", "voltage_min": 3.0, "voltage_max": 3.6,
        "current_max": 500.0, "footprint": "Module-25mm",
        "datasheet_url": "https://www.espressif.com/en/products/socs/esp32-s3",
        "description": "Dual-core Xtensa LX7 MCU, 240MHz, WiFi+BLE, 16MB Flash, 8MB PSRAM",
        "specs": json.dumps({"core": "Xtensa LX7", "speed": "240MHz", "wifi": "802.11 b/g/n", "bluetooth": "BLE 5.0", "flash": "16MB", "psram": "8MB", "peripherals": "SPI,I2C,UART,ADC,DAC,TOUCH"}),
        "price": 4.50, "stock": 10000
    },
    {
        "part_number": "RP2040", "manufacturer": "Raspberry Pi",
        "category": "mcu", "package": "QFN56", "voltage_min": 1.8, "voltage_max": 5.5,
        "current_max": 100.0, "footprint": "QFN-56",
        "datasheet_url": "https://www.raspberrypi.com/products/rp2040/",
        "description": "Dual-core ARM Cortex-M0+, 133MHz, 264KB RAM, programmable I/O",
        "specs": json.dumps({"core": "Cortex-M0+", "speed": "133MHz", "ram": "264KB", "gpio": 30, "peripherals": "SPI,I2C,UART,ADC,PIO"}),
        "price": 1.00, "stock": 50000
    },
    {
        "part_number": "ATmega328P-AU", "manufacturer": "Microchip",
        "category": "mcu", "package": "TQFP32", "voltage_min": 1.8, "voltage_max": 5.5,
        "current_max": 200.0, "footprint": "TQFP-32",
        "datasheet_url": "https://www.microchip.com/en-us/product/ATmega328P",
        "description": "8-bit AVR MCU, 20MHz, 32KB Flash, 2KB RAM",
        "specs": json.dumps({"core": "AVR", "speed": "20MHz", "flash": "32KB", "ram": "2KB", "gpio": 23, "peripherals": "SPI,I2C,UART,ADC"}),
        "price": 2.50, "stock": 100000
    },
    # IMU Sensors
    {
        "part_number": "MPU-6000", "manufacturer": "TDK InvenSense",
        "category": "imu", "package": "QFN24", "voltage_min": 2.4, "voltage_max": 3.6,
        "current_max": 5.0, "footprint": "QFN-24 (4x4mm)",
        "datasheet_url": "https://invensense.tdk.com/products/motion-tracking/6-axis/mpu-6000/",
        "description": "6-axis IMU: 3-axis gyro + 3-axis accelerometer, 16-bit ADC",
        "specs": json.dumps({"gyro_range": "±2000°/s", "accel_range": "±16g", "interface": "SPI/I2C", "fifo": "1024 bytes"}),
        "price": 3.00, "stock": 20000
    },
    {
        "part_number": "ICM-42688-P", "manufacturer": "TDK InvenSense",
        "category": "imu", "package": "QFN14", "voltage_min": 1.71, "voltage_max": 3.6,
        "current_max": 1.0, "footprint": "QFN-14 (2.5x3mm)",
        "datasheet_url": "https://invensense.tdk.com/products/motion-tracking/6-axis/icm-42688-p/",
        "description": "High-performance 6-axis IMU with 16-bitgyro and 20-bit accel",
        "specs": json.dumps({"gyro_range": "±2000°/s", "accel_range": "±2000g", "interface": "SPI/I2C", "fifo": "2048 bytes", "low_noise": True}),
        "price": 6.50, "stock": 10000
    },
    {
        "part_number": "BMI088", "manufacturer": "Bosch",
        "category": "imu", "package": "LGA10", "voltage_min": 2.4, "voltage_max": 5.2,
        "current_max": 7.0, "footprint": "LGA-10 (3x4.5mm)",
        "datasheet_url": "https://www.bosch-sensortec.com/products/motion-sensors/imus/bmi088/",
        "description": "High-g IMU: 16-bit gyro ±2000°/s + 24-bit accel ±24g",
        "specs": json.dumps({"gyro_range": "±2000°/s", "accel_range": "±24g", "interface": "SPI/I2C", "temp_sensor": True}),
        "price": 8.00, "stock": 5000
    },
    # Barometer / Altimeter
    {
        "part_number": "BMP280", "manufacturer": "Bosch",
        "category": "barometer", "package": "LGA8", "voltage_min": 1.71, "voltage_max": 3.6,
        "current_max": 2.7, "footprint": "LGA-8 (2x2.5mm)",
        "datasheet_url": "https://www.bosch-sensortec.com/products/environmental-sensors/pressure-sensors/bmp280/",
        "description": "Digital barometric pressure sensor, ±1 hPa accuracy",
        "specs": json.dumps({"pressure_range": "300-1100 hPa", "accuracy": "±1 hPa", "interface": "SPI/I2C", "temp_range": "-40 to 85°C"}),
        "price": 2.50, "stock": 50000
    },
    {
        "part_number": "MS5611-01BA03", "manufacturer": "TE Connectivity",
        "category": "barometer", "package": "MS5611", "voltage_min": 1.8, "voltage_max": 3.6,
        "current_max": 20.0, "footprint": "MS5611 (5x3mm)",
        "datasheet_url": "https://www.te.com/usa-en/product-MS5611-01BA03.html",
        "description": "High-resolution altimeter sensor, 0.012 hPa resolution",
        "specs": json.dumps({"pressure_range": "10-1200 mbar", "resolution": "0.012 mbar", "interface": "SPI/I2C", "adc_bits": 24}),
        "price": 5.00, "stock": 10000
    },
    # GPS
    {
        "part_number": "NEO-M8N", "manufacturer": "u-blox",
        "category": "gps", "package": "Module", "voltage_min": 2.7, "voltage_max": 3.6,
        "current_max": 67.0, "footprint": "Module 16x12mm",
        "datasheet_url": "https://www.u-blox.com/en/product/neo-m8-series",
        "description": "GNSS receiver supporting GPS, GLONASS, Galileo, BeiDou",
        "specs": json.dumps({"constellations": "GPS,GLONASS,Galileo,BeiDou", "accuracy": "2.5m CEP", "update_rate": "up to 10Hz", "interface": "UART,SPI,I2C", "ttff": "26s cold start"}),
        "price": 15.00, "stock": 10000
    },
    {
        "part_number": "NEO-M9N", "manufacturer": "u-blox",
        "category": "gps", "package": "Module", "voltage_min": 2.7, "voltage_max": 3.6,
        "current_max": 67.0, "footprint": "Module 12.2x16mm",
        "datasheet_url": "https://www.u-blox.com/en/product/neo-m9-series",
        "description": "9th gen GNSS module, multi-band, better accuracy",
        "specs": json.dumps({"constellations": "GPS,GLONASS,Galileo,BeiDou,NavIC", "accuracy": "1.5m CEP", "update_rate": "up to 25Hz", "interface": "UART,SPI,I2C"}),
        "price": 22.00, "stock": 5000
    },
    # Magnetometer
    {
        "part_number": "HMC5883L", "manufacturer": "Honeywell",
        "category": "magnetometer", "package": "QFN16", "voltage_min": 2.16, "voltage_max": 3.6,
        "current_max": 100.0, "footprint": "QFN-16 (3x3mm)",
        "datasheet_url": "https://aerospace.honeywell.com/en/~/media/aerospace/files/datasheets/hmc5883l.pdf",
        "description": "3-axis digital magnetometer, 1-2 degree heading accuracy",
        "specs": json.dumps({"range": "±8 Gauss", "resolution": "0.73 mG", "interface": "I2C", "data_rate": "160Hz"}),
        "price": 3.50, "stock": 10000
    },
    {
        "part_number": "QMC5883L", "manufacturer": "QST",
        "category": "magnetometer", "package": "QFN16", "voltage_min": 2.16, "voltage_max": 3.6,
        "current_max": 100.0, "footprint": "QFN-16 (3x3mm)",
        "datasheet_url": "https://www.qstcorp.com/en/datasheet/QMC5883L.pdf",
        "description": "Low-cost 3-axis magnetometer, alternative to HMC5883L",
        "specs": json.dumps({"range": "±8 Gauss", "resolution": "0.73 mG", "interface": "I2C", "data_rate": "200Hz"}),
        "price": 1.50, "stock": 50000
    },
    # Power Regulators
    {
        "part_number": "AMS1117-3.3", "manufacturer": "Advanced Monolithic Systems",
        "category": "regulator", "package": "SOT223", "voltage_min": 4.75, "voltage_max": 12.0,
        "current_max": 1000.0, "footprint": "SOT-223",
        "datasheet_url": "https://www.advanced-monolithic.com/pdf/ds1117.pdf",
        "description": "LDO voltage regulator, 3.3V output, 1A max current",
        "specs": json.dumps({"output_voltage": "3.3V", "max_current": "1A", "dropout": "1.15V", "type": "LDO"}),
        "price": 0.15, "stock": 500000
    },
    {
        "part_number": "MP1584EN", "manufacturer": "Monolithic Power Systems",
        "category": "regulator", "package": "SOT23-8", "voltage_min": 4.5, "voltage_max": 28.0,
        "current_max": 3000.0, "footprint": "SOIC-8",
        "datasheet_url": "https://www.monolithicpower.com/en/mp1584.html",
        "description": "Step-down DC-DC converter, 3A output, adjustable",
        "specs": json.dumps({"input_range": "4.5-28V", "max_current": "3A", "switching_freq": "1.5MHz", "type": "Buck", "efficiency": "up to 92%"}),
        "price": 0.80, "stock": 100000
    },
    {
        "part_number": "MP2307DN", "manufacturer": "Monolithic Power Systems",
        "category": "regulator", "package": "SOP8", "voltage_min": 4.5, "voltage_max": 30.0,
        "current_max": 2000.0, "footprint": "SOIC-8",
        "datasheet_url": "https://www.monolithicpower.com/en/mp2307.html",
        "description": "3.3V buck converter, 2A output, compact",
        "specs": json.dumps({"output_voltage": "3.3V", "max_current": "2A", "input_range": "4.5-30V", "type": "Buck"}),
        "price": 0.50, "stock": 100000
    },
    # ESC / Motor Driver
    {
        "part_number": "BLHeli_32_4in1", "manufacturer": "Various",
        "category": "esc", "package": "Module", "voltage_min": 7.4, "voltage_max": 22.2,
        "current_max": 30.0, "footprint": "Module 25x25mm",
        "datasheet_url": "https://blheli.org/",
        "description": "4-in-1 BLHeli_32 ESC, 30A per channel for drone motors",
        "specs": json.dumps({"channels": 4, "per_current": "30A", "protocol": "DShot", "bec": "5V/1A"}),
        "price": 25.00, "stock": 5000
    },
    {
        "part_number": "DRV8833", "manufacturer": "Texas Instruments",
        "category": "motor_driver", "package": "VSSOP10", "voltage_min": 2.7, "voltage_max": 10.8,
        "current_max": 1200.0, "footprint": "MSOP-10",
        "datasheet_url": "https://www.ti.com/product/DRV8833",
        "description": "Dual H-bridge motor driver, 1.5A per channel",
        "specs": json.dumps({"channels": 2, "per_current": "1.5A", "type": "H-Bridge", "interface": "PWM"}),
        "price": 2.00, "stock": 100000
    },
    # Radio / Communication
    {
        "part_number": "NRF24L01+", "manufacturer": "Nordic Semiconductor",
        "category": "radio", "package": "QFN20", "voltage_min": 1.9, "voltage_max": 3.6,
        "current_max": 15.0, "footprint": "QFN-20 (4x4mm)",
        "datasheet_url": "https://www.nordicsemi.com/products/nrf24l01p",
        "description": "2.4GHz wireless transceiver, low power",
        "specs": json.dumps({"frequency": "2.4GHz", "data_rate": "2Mbps", "range": "100m+", "interface": "SPI", "channels": 125}),
        "price": 1.00, "stock": 100000
    },
    {
        "part_number": "LORA_SX1276", "manufacturer": "Semtech",
        "category": "radio", "package": "Module", "voltage_min": 1.8, "voltage_max": 3.7,
        "current_max": 120.0, "footprint": "Module 16x16mm",
        "datasheet_url": "https://www.semtech.com/products/wireless-rf/lora-core/sx1276",
        "description": "LoRa long-range radio transceiver, 868/915MHz",
        "specs": json.dumps({"frequency": "868/915MHz", "range": "15km+", "data_rate": "0.3-37.5kbps", "interface": "SPI", "power": "100mW"}),
        "price": 6.00, "stock": 20000
    },
    # Current Sensor
    {
        "part_number": "ACS712-30A", "manufacturer": "Allegro MicroSystems",
        "category": "sensor", "package": "SOIC8", "voltage_min": 4.5, "voltage_max": 5.5,
        "current_max": 30.0, "footprint": "SOIC-8",
        "datasheet_url": "https://www.allegromicro.com/en/products/sense/current-sensor-ics/acs712",
        "description": "Hall effect current sensor, 30A capacity, analog output",
        "specs": json.dumps({"range": "±30A", "sensitivity": "66mV/A", "interface": "Analog", "bandwidth": "80kHz"}),
        "price": 1.50, "stock": 50000
    },
    {
        "part_number": "INA219", "manufacturer": "Texas Instruments",
        "category": "sensor", "package": "SOT23-16", "voltage_min": 3.0, "voltage_max": 5.5,
        "current_max": 1000.0, "footprint": "MSOP-10",
        "datasheet_url": "https://www.ti.com/product/INA219",
        "description": "Current/power monitor, I2C interface, up to 26V",
        "specs": json.dumps({"voltage_range": "0-26V", "current_range": "±3.2A", "resolution": "12-bit", "interface": "I2C"}),
        "price": 1.50, "stock": 50000
    },
    # MOSFETs
    {
        "part_number": "IRLZ44N", "manufacturer": "Infineon",
        "category": "mosfet", "package": "TO220", "voltage_min": 0.0, "voltage_max": 55.0,
        "current_max": 47.0, "footprint": "TO-220",
        "datasheet_url": "https://www.infineon.com/product/power/mosfet/n-channel/irlz44n",
        "description": "Logic-level N-channel MOSFET, 55V, 47A",
        "specs": json.dumps({"vds": "55V", "id": "47A", "rds_on": "22mΩ", "gate_threshold": "2V", "type": "N-Channel"}),
        "price": 0.50, "stock": 100000
    },
    {
        "part_number": "AO4468", "manufacturer": "Alpha & Omega",
        "category": "mosfet", "package": "SOIC8", "voltage_min": 0.0, "voltage_max": 30.0,
        "current_max": 11.0, "footprint": "SOIC-8",
        "datasheet_url": "https://www.aosmd.com/pdffile/AO4468.pdf",
        "description": "N-channel MOSFET, 30V, 11A, for ESC/motor control",
        "specs": json.dumps({"vds": "30V", "id": "11A", "rds_on": "9.2mΩ", "type": "N-Channel"}),
        "price": 0.30, "stock": 100000
    },
    # Connectors
    {
        "part_number": "JST_GH_1.25_4P", "manufacturer": "JST",
        "category": "connector", "package": "SMD", "voltage_min": 0.0, "voltage_max": 100.0,
        "current_max": 1.0, "footprint": "SMD 1.25mm pitch",
        "datasheet_url": "https://www.jst-mfg.com/product/index.php?series=369",
        "description": "JST-GH 4-pin connector, 1.25mm pitch, for drone wiring",
        "specs": json.dumps({"pins": 4, "pitch": "1.25mm", "current_per_pin": "1A", "type": "Wire-to-Board"}),
        "price": 0.20, "stock": 100000
    },
    {
        "part_number": "USB_C_16P", "manufacturer": "Various",
        "category": "connector", "package": "SMD", "voltage_min": 0.0, "voltage_max": 20.0,
        "current_max": 5.0, "footprint": "SMD USB-C",
        "datasheet_url": "https://www.usb.org/documents",
        "description": "USB Type-C connector, 16-pin, for power and data",
        "specs": json.dumps({"pins": 16, "power": "100W PD", "data": "USB 2.0", "type": "Receptacle"}),
        "price": 0.50, "stock": 100000
    },
    # Crystal
    {
        "part_number": "ABM3B-8.000MHZ", "manufacturer": "Abracon",
        "category": "crystal", "package": "SMD", "voltage_min": 0.0, "voltage_max": 0.0,
        "current_max": 0.0, "footprint": "5x3.2mm SMD",
        "datasheet_url": "https://abracon.com/Resonators/ABM3B.pdf",
        "description": "8MHz crystal oscillator for MCU clock",
        "specs": json.dumps({"frequency": "8MHz", "tolerance": "±10ppm", "load_cap": "20pF", "esr": "100Ω"}),
        "price": 0.30, "stock": 100000
    },
    # Capacitors (common)
    {
        "part_number": "CL10B104KB8NNNC", "manufacturer": "Samsung",
        "category": "capacitor", "package": "0603", "voltage_min": 0.0, "voltage_max": 50.0,
        "current_max": 0.0, "footprint": "0603",
        "datasheet_url": "https://www.samsungsem.com",
        "description": "100nF ceramic capacitor, 50V, 0603 package",
        "specs": json.dumps({"capacitance": "100nF", "voltage": "50V", "dielectric": "X7R", "package": "0603"}),
        "price": 0.01, "stock": 1000000
    },
    {
        "part_number": "CL05B104KO5NNNC", "manufacturer": "Samsung",
        "category": "capacitor", "package": "0402", "voltage_min": 0.0, "voltage_max": 16.0,
        "current_max": 0.0, "footprint": "0402",
        "datasheet_url": "https://www.samsungsem.com",
        "description": "100nF ceramic capacitor, 16V, 0402 package",
        "specs": json.dumps({"capacitance": "100nF", "voltage": "16V", "dielectric": "X5R", "package": "0402"}),
        "price": 0.01, "stock": 1000000
    },
    # Resistors (common)
    {
        "part_number": "RC0603FR-0710KL", "manufacturer": "Yageo",
        "category": "resistor", "package": "0603", "voltage_min": 0.0, "voltage_max": 75.0,
        "current_max": 0.0, "footprint": "0603",
        "datasheet_url": "https://www.yageo.com",
        "description": "10kΩ resistor, 1% tolerance, 0603 package",
        "specs": json.dumps({"resistance": "10kΩ", "tolerance": "1%", "power": "0.1W", "package": "0603"}),
        "price": 0.01, "stock": 1000000
    },
    {
        "part_number": "RC0402FR-071KL", "manufacturer": "Yageo",
        "category": "resistor", "package": "0402", "voltage_min": 0.0, "voltage_max": 50.0,
        "current_max": 0.0, "footprint": "0402",
        "datasheet_url": "https://www.yageo.com",
        "description": "1kΩ resistor, 1% tolerance, 0402 package",
        "specs": json.dumps({"resistance": "1kΩ", "tolerance": "1%", "power": "0.0625W", "package": "0402"}),
        "price": 0.01, "stock": 1000000
    },
    # Diodes
    {
        "part_number": "1N5819", "manufacturer": "Various",
        "category": "diode", "package": "DO214AC", "voltage_min": 0.0, "voltage_max": 40.0,
        "current_max": 1.0, "footprint": "SMA",
        "datasheet_url": "",
        "description": "Schottky diode, 40V, 1A, for reverse polarity protection",
        "specs": json.dumps({"type": "Schottky", "vrrm": "40V", "if": "1A", "vf": "0.55V"}),
        "price": 0.05, "stock": 100000
    },
    {
        "part_number": "SS34", "manufacturer": "Various",
        "category": "diode", "package": "DO214AC", "voltage_min": 0.0, "voltage_max": 40.0,
        "current_max": 3.0, "footprint": "SMA",
        "datasheet_url": "",
        "description": "Schottky diode, 40V, 3A, for power rectification",
        "specs": json.dumps({"type": "Schottky", "vrrm": "40V", "if": "3A", "vf": "0.55V"}),
        "price": 0.05, "stock": 100000
    },
    # LEDs
    {
        "part_number": "KT-0603G", "manufacturer": "Various",
        "category": "led", "package": "0603", "voltage_min": 0.0, "voltage_max": 3.2,
        "current_max": 0.02, "footprint": "0603",
        "datasheet_url": "",
        "description": "Green LED, 0603 package, for status indication",
        "specs": json.dumps({"color": "Green", "vforward": "3.0V", "if": "20mA", "package": "0603"}),
        "price": 0.02, "stock": 1000000
    },
    # Voltage Level Shifter
    {
        "part_number": "TXB0108PWR", "manufacturer": "Texas Instruments",
        "category": "level_shifter", "package": "TSSOP20", "voltage_min": 1.2, "voltage_max": 3.6,
        "current_max": 0.0, "footprint": "TSSOP-20",
        "datasheet_url": "https://www.ti.com/product/TXB0108",
        "description": "8-channel bidirectional voltage level translator",
        "specs": json.dumps({"channels": 8, "voltage_a": "1.2-3.6V", "voltage_b": "1.65-5.5V", "direction": "Bidirectional", "speed": "60Mbps"}),
        "price": 1.50, "stock": 50000
    },
    # SD Card
    {
        "part_number": "MICRO_SD_SOCKET", "manufacturer": "Various",
        "category": "storage", "package": "SMD", "voltage_min": 2.7, "voltage_max": 3.6,
        "current_max": 0.2, "footprint": "MicroSD SMD",
        "datasheet_url": "",
        "description": "Micro SD card socket, push-push type",
        "specs": json.dumps({"type": "MicroSD", "interface": "SPI/SDIO", "capacity": "up to 32GB"}),
        "price": 0.80, "stock": 50000
    },
    # Buzzer
    {
        "part_number": "PKM1344H4000-R1", "manufacturer": "Murata",
        "category": "buzzer", "package": "SMD", "voltage_min": 1.5, "voltage_max": 20.0,
        "current_max": 0.03, "footprint": "SMD 10x10mm",
        "datasheet_url": "https://www.murata.com",
        "description": "Piezoelectric buzzer, 4kHz, for alerts",
        "specs": json.dumps({"frequency": "4kHz", "sound_level": "85dB", "type": "Active"}),
        "price": 0.50, "stock": 50000
    },
]


def seed_components():
    """Seed the component database with initial components."""
    db = get_db()
    try:
        for comp in COMPONENTS:
            try:
                db.execute("""
                    INSERT OR IGNORE INTO components 
                    (part_number, manufacturer, category, package, voltage_min, voltage_max,
                     current_max, footprint, datasheet_url, description, specs, price, stock)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    comp["part_number"], comp["manufacturer"], comp["category"],
                    comp["package"], comp["voltage_min"], comp["voltage_max"],
                    comp["current_max"], comp["footprint"], comp["datasheet_url"],
                    comp["description"], comp["specs"], comp["price"], comp["stock"]
                ))
            except Exception as e:
                print(f"[COMP] Skip {comp['part_number']}: {e}")
        db.commit()
        print(f"[COMP] Seeded {len(COMPONENTS)} components")
    finally:
        pass  # Don't close — it's a singleton


def search_components(
    query: str = "",
    category: Optional[str] = None,
    limit: int = 20
) -> list[dict]:
    """Search components by name, category, or description."""
    db = get_db()
    try:
        conditions = []
        params = []
        if query:
            conditions.append("(part_number LIKE ? OR description LIKE ? OR manufacturer LIKE ?)")
            q = f"%{query}%"
            params.extend([q, q, q])
        if category:
            conditions.append("category = ?")
            params.append(category)

        where = " AND ".join(conditions) if conditions else "1=1"
        sql = f"SELECT * FROM components WHERE {where} LIMIT ?"
        params.append(limit)

        cursor = db.execute(sql, params)
        rows = cursor.fetchall()
        return [dict(r) for r in rows]
    finally:
        pass


def get_component(part_number: str) -> Optional[dict]:
    """Get a single component by part number."""
    db = get_db()
    try:
        cursor = db.execute("SELECT * FROM components WHERE part_number = ?", (part_number,))
        row = cursor.fetchone()
        return dict(row) if row else None
    finally:
        pass


def get_components_by_category(category: str) -> list[dict]:
    """Get all components in a category."""
    db = get_db()
    try:
        cursor = db.execute("SELECT * FROM components WHERE category = ?", (category,))
        rows = cursor.fetchall()
        return [dict(r) for r in rows]
    finally:
        pass

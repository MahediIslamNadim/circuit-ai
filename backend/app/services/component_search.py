"""Component search engine — local database fallback for browser-use service."""

from typing import List, Dict, Any

CATALOG = {
    "mcu": [
        {"part": "STM32F405RGT6", "desc": "ARM Cortex-M4, 168MHz, 1MB Flash", "price": 8.50, "package": "LQFP-64", "category": "mcu"},
        {"part": "STM32H743VIT6", "desc": "ARM Cortex-M7, 480MHz, 2MB Flash", "price": 15.00, "package": "LQFP-100", "category": "mcu"},
        {"part": "ESP32-S3-WROOM-1-N16R8", "desc": "WiFi/BLE, Dual-core 240MHz", "price": 3.50, "package": "Module", "category": "mcu"},
        {"part": "RP2040", "desc": "Dual-core ARM M0+, 133MHz", "price": 1.00, "package": "QFN-56", "category": "mcu"},
        {"part": "ATmega328P-AU", "desc": "8-bit AVR, 20MHz, 32KB Flash", "price": 2.00, "package": "TQFP-32", "category": "mcu"},
        {"part": "nRF52840", "desc": "BLE 5.0, ARM M4F, 64MHz", "price": 5.00, "package": "QFN-73", "category": "mcu"},
    ],
    "sensor": [
        {"part": "ICM-42688-P", "desc": "6-axis IMU, 32kHz ODR", "price": 4.50, "package": "LGA-14", "category": "sensor"},
        {"part": "MPU-6000", "desc": "6-axis IMU, 8kHz ODR", "price": 2.00, "package": "QFN-24", "category": "sensor"},
        {"part": "BMI088", "desc": "High-g IMU, 6.4kHz", "price": 6.00, "package": "LGA-16", "category": "sensor"},
        {"part": "BMP280", "desc": "Barometer, ±1hPa accuracy", "price": 1.50, "package": "LGA-8", "category": "sensor"},
        {"part": "MS5611-01BA03", "desc": "High-res barometer, 0.012hPa", "price": 5.00, "package": "MSOP-8", "category": "sensor"},
    ],
    "regulator": [
        {"part": "AMS1117-3.3", "desc": "LDO, 3.3V, 1A", "price": 0.10, "package": "SOT-223", "category": "regulator"},
        {"part": "MP2307DN", "desc": "Buck, 3A, 4.75-23V in", "price": 0.50, "package": "SOIC-8", "category": "regulator"},
        {"part": "MP1584EN", "desc": "Buck, 3A, 4.5-28V in", "price": 0.30, "package": "SOIC-8", "category": "regulator"},
    ],
    "connector": [
        {"part": "USB_C_16P", "desc": "USB-C 2.1, 16-pin SMD", "price": 0.15, "package": "SMD", "category": "connector"},
        {"part": "JST_GH_1.25_4P", "desc": "JST-GH 1.25mm, 4-pin", "price": 0.10, "package": "SMD", "category": "connector"},
        {"part": "JST_PH_2.0_2P", "desc": "JST-PH 2.0mm, 2-pin", "price": 0.05, "package": "SMD", "category": "connector"},
    ],
    "radio": [
        {"part": "NRF24L01+", "desc": "2.4GHz, 2Mbps, SPI", "price": 1.00, "package": "Module", "category": "radio"},
        {"part": "LORA_SX1276", "desc": "LoRa, 868/915MHz", "price": 3.00, "package": "Module", "category": "radio"},
        {"part": "ESP32-C3-MINI-1", "desc": "WiFi 4 + BLE 5.0, RISC-V", "price": 2.50, "package": "Module", "category": "radio"},
    ],
    "motor_driver": [
        {"part": "DRV8833", "desc": "Dual H-bridge, 1.8A, 2.7-10.8V", "price": 1.20, "package": "QFN-16", "category": "motor_driver"},
        {"part": "TB6612FNG", "desc": "Dual H-bridge, 1.2A, 2.5-13.5V", "price": 1.50, "package": "SSOP-24", "category": "motor_driver"},
        {"part": "L298N", "desc": "Dual full-bridge, 2A, 4.5-46V", "price": 0.80, "package": "Multiwatt-15", "category": "motor_driver"},
    ],
    "gps": [
        {"part": "NEO-M8N", "desc": "GNSS, GPS/GLONASS/Galileo, 1.5m", "price": 12.00, "package": "Module", "category": "gps"},
        {"part": "L76K", "desc": "GPS L1, 2.5m accuracy, low power", "price": 5.00, "package": "Module", "category": "gps"},
    ],
    "storage": [
        {"part": "W25Q128JVSIQ", "desc": "128Mbit SPI Flash, 133MHz", "price": 0.80, "package": "SOIC-8", "category": "storage"},
        {"part": "SD_CARD_MICRO", "desc": "MicroSD card slot, SPI/SDIO", "price": 0.50, "package": "SMD", "category": "storage"},
    ],
    "crystal": [
        {"part": "HC49_8MHZ", "desc": "8MHz crystal, 20ppm, 18pF", "price": 0.10, "package": "HC49", "category": "crystal"},
        {"part": "ABM3B_16MHZ", "desc": "16MHz crystal, 10ppm, 18pF", "price": 0.15, "package": "SMD 5032", "category": "crystal"},
    ],
    "capacitor": [
        {"part": "C_100NF_0402", "desc": "100nF ceramic, 16V, X7R, 0402", "price": 0.01, "package": "0402", "category": "capacitor"},
        {"part": "C_10UF_0603", "desc": "10uF ceramic, 10V, X5R, 0603", "price": 0.05, "package": "0603", "category": "capacitor"},
    ],
    "resistor": [
        {"part": "R_10K_0402", "desc": "10kΩ, 1%, 0.0625W, 0402", "price": 0.005, "package": "0402", "category": "resistor"},
        {"part": "R_1K_0402", "desc": "1kΩ, 1%, 0.0625W, 0402", "price": 0.005, "package": "0402", "category": "resistor"},
    ],
    "diode": [
        {"part": "1N4148WS", "desc": "Signal diode, 75V, 150mA", "price": 0.02, "package": "SOD-323", "category": "diode"},
        {"part": "SS34", "desc": "Schottky, 40V, 3A", "price": 0.10, "package": "SOD-123", "category": "diode"},
    ],
    "led": [
        {"part": "LED_RED_0603", "desc": "Red LED, 2V, 20mA, 0603", "price": 0.02, "package": "0603", "category": "led"},
        {"part": "LED_RGB_WS2812B", "desc": "RGB LED, 5V, 5050 package", "price": 0.10, "package": "5050", "category": "led"},
    ],
    "mosfet": [
        {"part": "AO3400A", "desc": "N-ch MOSFET, 30V, 5.7A", "price": 0.08, "package": "SOT-23", "category": "mosfet"},
        {"part": "IRLZ44N", "desc": "N-ch MOSFET, 55V, 47A", "price": 0.50, "package": "TO-220", "category": "mosfet"},
    ],
    "current_sensor": [
        {"part": "ACS712_5A", "desc": "Hall-effect current sensor, 5A", "price": 1.50, "package": "SOIC-8", "category": "current_sensor"},
        {"part": "INA219", "desc": "I2C current/power monitor, ±3.2A", "price": 1.00, "package": "SOT-23-8", "category": "current_sensor"},
    ],
    "level_shifter": [
        {"part": "TXB0104", "desc": "4-bit bidirectional, 1.2-3.6V", "price": 0.30, "package": "TSSOP-14", "category": "level_shifter"},
        {"part": "BSS138_MODULE", "desc": "4-channel I2C level shifter module", "price": 0.50, "package": "Module", "category": "level_shifter"},
    ],
    "buzzer": [
        {"part": "BUZZER_5V", "desc": "Active buzzer, 5V, 2.7kHz", "price": 0.20, "package": "Through-hole", "category": "buzzer"},
    ],
    "esc": [
        {"part": "BLHeli_30A", "desc": "30A ESC, BLHeli_32, DShot", "price": 8.00, "package": "SMD", "category": "esc"},
        {"part": "BLHeli_45A", "desc": "45A ESC, BLHeli_32, DShot1200", "price": 15.00, "package": "SMD", "category": "esc"},
    ],
    "barometer": [
        {"part": "BMP390", "desc": "High-accuracy barometer, ±0.5hPa", "price": 3.00, "package": "LGA-10", "category": "barometer"},
        {"part": "DPS310", "desc": "Digital pressure sensor, ±0.006hPa", "price": 4.00, "package": "LGA-8", "category": "barometer"},
    ],
    "imu": [
        {"part": "ICM-46288", "desc": "9-axis IMU, I2C/SPI, 4kHz", "price": 6.00, "package": "QFN-24", "category": "imu"},
        {"part": "BNO055", "desc": "9-DOF IMU with sensor fusion", "price": 10.00, "package": "LGA-28", "category": "imu"},
    ],
    "magnetometer": [
        {"part": "HMC5883L", "desc": "3-axis magnetometer, I2C, 1-2° accuracy", "price": 2.00, "package": "QFN-16", "category": "magnetometer"},
        {"part": "QMC5883L", "desc": "3-axis magnetometer, I2C, low cost", "price": 1.00, "package": "LGA-16", "category": "magnetometer"},
    ],
    "power": [
        {"part": "TPS54360", "desc": "Buck converter, 3.5-60V, 3.5A", "price": 2.50, "package": "SOIC-8", "category": "power"},
        {"part": "LM7805", "desc": "Linear regulator, 5V, 1.5A", "price": 0.30, "package": "TO-252", "category": "power"},
    ],
}


class ComponentSearchEngine:
    """Local component search engine."""

    @classmethod
    def search(cls, query: str, category: str = None) -> List[Dict[str, Any]]:
        """Search components with intelligent matching."""
        results = []
        query_lower = query.lower().strip()
        if not query_lower:
            return []
        categories = [category] if category else CATALOG.keys()

        for cat in categories:
            if cat not in CATALOG:
                continue
            for comp in CATALOG[cat]:
                score = 0
                part_lower = comp["part"].lower()
                desc_lower = comp["desc"].lower()

                if query_lower == part_lower:
                    score = 100
                elif query_lower in part_lower:
                    score = 80
                elif query_lower in desc_lower:
                    score = 60
                else:
                    keywords = query_lower.split()
                    for kw in keywords:
                        if kw in part_lower:
                            score += 30
                        if kw in desc_lower:
                            score += 15

                if score > 0:
                    results.append({**comp, "relevance_score": score})

        results.sort(key=lambda x: x["relevance_score"], reverse=True)
        return results[:10]

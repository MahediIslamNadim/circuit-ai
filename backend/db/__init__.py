"""Circuit AI 2.0 — Unified Database (Thread-safe singleton, WAL mode)"""
import sqlite3
import json
import os
import threading
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "circuit_ai.db")

_conn = None
_lock = threading.Lock()


def get_db():
    global _conn
    if _conn is None:
        with _lock:
            if _conn is None:
                os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
                _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
                _conn.row_factory = sqlite3.Row
                _conn.execute("PRAGMA journal_mode=WAL")
                _conn.execute("PRAGMA foreign_keys=ON")
                _conn.execute("PRAGMA busy_timeout=10000")
    return _conn


def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS components (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            part_number TEXT UNIQUE NOT NULL,
            manufacturer TEXT,
            category TEXT,
            package TEXT,
            voltage_min REAL, voltage_max REAL, current_max REAL,
            footprint TEXT, datasheet_url TEXT,
            description TEXT, specs TEXT, aliases TEXT,
            price REAL DEFAULT 0.0, stock INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            prompt TEXT NOT NULL,
            description TEXT,
            status TEXT DEFAULT 'draft',
            category TEXT, mcu TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS designs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            version INTEGER DEFAULT 1,
            netlist TEXT,
            schematic_json TEXT,
            pcb_json TEXT,
            block_diagram TEXT,
            system_architecture TEXT,
            connection_graph TEXT,
            circuit_json TEXT,
            svg_schematic TEXT,
            kicad_json TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS bom (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            component_id INTEGER,
            part_number TEXT NOT NULL,
            quantity INTEGER DEFAULT 1,
            unit_price REAL DEFAULT 0.0,
            total_price REAL DEFAULT 0.0,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY (component_id) REFERENCES components(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS erc_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            severity TEXT NOT NULL,
            message TEXT NOT NULL,
            component_pin TEXT,
            resolved INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS firmware (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            platform TEXT NOT NULL,
            code TEXT NOT NULL,
            filename TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_components_category ON components(category);
        CREATE INDEX IF NOT EXISTS idx_components_part ON components(part_number);
        CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(status);
        CREATE INDEX IF NOT EXISTS idx_projects_category ON projects(category);
        CREATE INDEX IF NOT EXISTS idx_bom_project ON bom(project_id);
        CREATE INDEX IF NOT EXISTS idx_erc_project ON erc_results(project_id);
        CREATE INDEX IF NOT EXISTS idx_designs_project ON designs(project_id);
        
        -- Project templates
        CREATE TABLE IF NOT EXISTS project_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            name_bn TEXT,
            category TEXT NOT NULL,
            description TEXT,
            description_bn TEXT,
            keywords TEXT,
            recommended_components TEXT,
            typical_connections TEXT,
            complexity TEXT DEFAULT 'medium',
            estimated_time_sec INTEGER DEFAULT 30,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.commit()
    
    # Seed templates
    init_project_templates()


# ─── Project Templates ───
COMPONENTS_TEMPLATES = [
    {
        "name": "Drone Flight Controller", "name_bn": "ড্রোন ফ্লাইট কন্ট্রোলার", "category": "drone",
        "description": "Multi-rotor drone flight controller with IMU, GPS, barometer, ESCs",
        "description_bn": "মাল্টি-রোটর ড্রোনের জন্য ফ্লাইট কন্ট্রোলার — IMU, GPS, ব্যারোমিটার, ESC সহ",
        "keywords": "drone,flight controller,quadcopter,ড্রোন,উড়ন্ত,ফ্লাইট",
        "recommended_components": json.dumps(["STM32F405RGT6", "ICM-42688-P", "BMP280", "NEO-M8N", "AMS1117-3.3", "CL10B104KB8NNNC", "ABM3B-8.000MHZ", "BLHeli_32_4in1", "JST_GH_1.25_4P", "USB_C_16P", "NRF24L01+", "KT-0603G"]),
        "typical_connections": json.dumps(["SPI", "I2C", "UART", "PWM", "Power", "Ground"]),
        "complexity": "high", "estimated_time_sec": 45
    },
    {
        "name": "IoT Weather Station", "name_bn": "আইওটি আবহাওয়া স্টেশন", "category": "iot",
        "description": "ESP32-based weather station with temperature, humidity, pressure, OLED display",
        "description_bn": "ESP32 ভিত্তিক আবহাওয়া স্টেশন — তাপমাত্রা, আর্দ্রতা, চাপ, OLED ডিসপ্লে সহ",
        "keywords": "iot,weather,temperature,humidity,sensor,আইওটি,সেন্সর,আবহাওয়া",
        "recommended_components": json.dumps(["ESP32-S3-WROOM-1-N16R8", "BMP280", "INA219", "CL10B104KB8NNNC", "RC0603FR-0710KL", "USB_C_16P", "JST_GH_1.25_4P", "KT-0603G"]),
        "typical_connections": json.dumps(["I2C", "SPI", "Power", "Ground", "WiFi"]),
        "complexity": "medium", "estimated_time_sec": 30
    },
    {
        "name": "Robot Arm Controller", "name_bn": "রোবট আর্ম কন্ট্রোলার", "category": "robot",
        "description": "4-DOF robot arm with STM32, servo motors, gripper, limit switches",
        "description_bn": "4-DOF রোবট আর্ম — STM32, সার্ভো মোটর, গ্রিপার, লিমিট সুইচ সহ",
        "keywords": "robot,arm,servo,gripper,রোবট,আর্ম,সার্ভো",
        "recommended_components": json.dumps(["STM32F405RGT6", "DRV8833", "AMS1117-3.3", "CL10B104KB8NNNC", "RC0603FR-0710KL", "Conn_01x02", "KT-0603G"]),
        "typical_connections": json.dumps(["PWM", "GPIO", "Power", "Ground", "I2C"]),
        "complexity": "high", "estimated_time_sec": 40
    },
    {
        "name": "LED Matrix Display", "name_bn": "LED ম্যাট্রিক্স ডিসপ্লে", "category": "display",
        "description": "ESP32 16x16 WS2812B LED matrix with WiFi control",
        "description_bn": "ESP32 দিয়ে 16x16 WS2812B LED ম্যাট্রিক্স — WiFi কন্ট্রোল সহ",
        "keywords": "led,matrix,display,neopixel,ws2812,লাইট,ডিসপ্লে",
        "recommended_components": json.dumps(["ESP32-S3-WROOM-1-N16R8", "CL10B104KB8NNNC", "RC0603FR-0710KL", "USB_C_16P", "Conn_01x02"]),
        "typical_connections": json.dumps(["Power", "Ground", "GPIO", "Data"]),
        "complexity": "medium", "estimated_time_sec": 25
    },
    {
        "name": "Power Supply Unit", "name_bn": "পাওয়ার সাপ্লাই ইউনিট", "category": "power",
        "description": "Adjustable power supply 1.25-30V, 3A with display",
        "description_bn": "অ্যাডজাস্টেবল পাওয়ার সাপ্লাই 1.25-30V, 3A — ডিসপ্লে সহ",
        "keywords": "power,supply,battery,charger,পাওয়ার,ব্যাটারি,চার্জ",
        "recommended_components": json.dumps(["MP1584EN", "AMS1117-3.3", "CL10B104KB8NNNC", "CL05B104KO5NNNC", "RC0603FR-0710KL", "Conn_01x02", "USB_C_16P"]),
        "typical_connections": json.dumps(["Power", "Ground", "I2C", "Protection"]),
        "complexity": "medium", "estimated_time_sec": 35
    },
    {
        "name": "WiFi Smart Switch", "name_bn": "ওয়াইফাই স্মার্ট সুইচ", "category": "wifi",
        "description": "ESP32 WiFi-controlled relay switch for home automation",
        "description_bn": "ESP32 ওয়াইফাই-কন্ট্রোলড রিলে সুইচ — হোম অটোমেশনের জন্য",
        "keywords": "wifi,switch,relay,home automation,ওয়াইফাই,সুইচ,রিলে",
        "recommended_components": json.dumps(["ESP32-S3-WROOM-1-N16R8", "AMS1117-3.3", "CL10B104KB8NNNC", "IRLZ44N", "1N5819", "USB_C_16P", "Conn_01x02"]),
        "typical_connections": json.dumps(["Power", "Ground", "GPIO", "WiFi"]),
        "complexity": "easy", "estimated_time_sec": 20
    },
]


def init_project_templates():
    """Initialize project templates table."""
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS project_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            name_bn TEXT,
            category TEXT NOT NULL,
            description TEXT,
            description_bn TEXT,
            keywords TEXT,
            recommended_components TEXT,
            typical_connections TEXT,
            complexity TEXT DEFAULT 'medium',
            estimated_time_sec INTEGER DEFAULT 30,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    for tmpl in COMPONENTS_TEMPLATES:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO project_templates 
                (name, name_bn, category, description, description_bn, keywords, 
                 recommended_components, typical_connections, complexity, estimated_time_sec)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                tmpl["name"], tmpl["name_bn"], tmpl["category"],
                tmpl["description"], tmpl["description_bn"], tmpl["keywords"],
                tmpl["recommended_components"], tmpl["typical_connections"],
                tmpl["complexity"], tmpl["estimated_time_sec"]
            ))
        except Exception:
            pass
    conn.commit()


# ─── Seed Components ───
COMPONENTS = [
    {"part_number":"STM32F405RGT6","manufacturer":"STMicroelectronics","category":"mcu","package":"LQFP64","voltage_min":1.8,"voltage_max":3.6,"current_max":150.0,"footprint":"LQFP-64","datasheet_url":"https://www.st.com/en/microcontrollers-microprocessors/stm32f405rg.html","description":"32-bit ARM Cortex-M4 MCU, 168MHz, 1MB Flash, 192KB RAM","specs":'{"core":"Cortex-M4","speed":"168MHz","flash":"1MB","ram":"192KB"}',"price":12.50,"stock":5000},
    {"part_number":"STM32H743VIT6","manufacturer":"STMicroelectronics","category":"mcu","package":"LQFP100","voltage_min":1.62,"voltage_max":3.6,"current_max":200.0,"footprint":"LQFP-100","datasheet_url":"https://www.st.com/en/microcontrollers-microprocessors/stm32h743vi.html","description":"High-performance Cortex-M7 MCU, 480MHz, 2MB Flash, 1MB RAM","specs":'{"core":"Cortex-M7","speed":"480MHz","flash":"2MB","ram":"1MB"}',"price":18.00,"stock":3000},
    {"part_number":"ESP32-S3-WROOM-1-N16R8","manufacturer":"Espressif","category":"mcu","package":"Module","voltage_min":3.0,"voltage_max":3.6,"current_max":500.0,"footprint":"Module-25mm","datasheet_url":"https://www.espressif.com/en/products/socs/esp32-s3","description":"Dual-core Xtensa LX7, 240MHz, WiFi+BLE, 16MB Flash, 8MB PSRAM","specs":'{"core":"Xtensa LX7","speed":"240MHz","wifi":"802.11 b/g/n","bluetooth":"BLE 5.0","flash":"16MB","psram":"8MB"}',"price":4.50,"stock":10000},
    {"part_number":"RP2040","manufacturer":"Raspberry Pi","category":"mcu","package":"QFN56","voltage_min":1.8,"voltage_max":5.5,"current_max":100.0,"footprint":"QFN-56","datasheet_url":"https://www.raspberrypi.com/products/rp2040/","description":"Dual-core ARM Cortex-M0+, 133MHz, 264KB RAM","specs":'{"core":"Cortex-M0+","speed":"133MHz","ram":"264KB","gpio":30}',"price":1.00,"stock":50000},
    {"part_number":"MPU-6000","manufacturer":"TDK InvenSense","category":"imu","package":"QFN24","voltage_min":2.4,"voltage_max":3.6,"current_max":5.0,"footprint":"QFN-24","datasheet_url":"https://invensense.tdk.com/products/motion-tracking/6-axis/mpu-6000/","description":"6-axis IMU: 3-axis gyro + 3-axis accelerometer","specs":'{"gyro_range":"±2000°/s","accel_range":"±16g","interface":"SPI/I2C"}',"price":3.00,"stock":20000},
    {"part_number":"ICM-42688-P","manufacturer":"TDK InvenSense","category":"imu","package":"QFN14","voltage_min":1.71,"voltage_max":3.6,"current_max":1.0,"footprint":"QFN-14","datasheet_url":"https://invensense.tdk.com/products/motion-tracking/6-axis/icm-42688-p/","description":"High-performance 6-axis IMU with 20-bit accel","specs":'{"gyro_range":"±2000°/s","accel_range":"±2000g","interface":"SPI/I2C","low_noise":true}',"price":6.50,"stock":10000},
    {"part_number":"BMP280","manufacturer":"Bosch","category":"barometer","package":"LGA8","voltage_min":1.71,"voltage_max":3.6,"current_max":2.7,"footprint":"LGA-8","datasheet_url":"https://www.bosch-sensortec.com/products/environmental-sensors/pressure-sensors/bmp280/","description":"Digital barometric pressure sensor, ±1 hPa accuracy","specs":'{"pressure_range":"300-1100 hPa","accuracy":"±1 hPa","interface":"SPI/I2C"}',"price":2.50,"stock":50000},
    {"part_number":"MS5611-01BA03","manufacturer":"TE Connectivity","category":"barometer","package":"MS5611","voltage_min":1.8,"voltage_max":3.6,"current_max":20.0,"footprint":"MS5611","datasheet_url":"https://www.te.com/usa-en/product-MS5611-01BA03.html","description":"High-resolution altimeter, 0.012 hPa resolution","specs":'{"pressure_range":"10-1200 mbar","resolution":"0.012 mbar","interface":"SPI/I2C","adc_bits":24}',"price":5.00,"stock":10000},
    {"part_number":"NEO-M8N","manufacturer":"u-blox","category":"gps","package":"Module","voltage_min":2.7,"voltage_max":3.6,"current_max":67.0,"footprint":"Module 16x12mm","datasheet_url":"https://www.u-blox.com/en/product/neo-m8-series","description":"GNSS receiver: GPS, GLONASS, Galileo, BeiDou","specs":'{"constellations":"GPS,GLONASS,Galileo,BeiDou","accuracy":"2.5m CEP","update_rate":"up to 10Hz"}',"price":15.00,"stock":10000},
    {"part_number":"QMC5883L","manufacturer":"QST","category":"magnetometer","package":"QFN16","voltage_min":2.16,"voltage_max":3.6,"current_max":100.0,"footprint":"QFN-16","datasheet_url":"https://www.qstcorp.com/en/datasheet/QMC5883L.pdf","description":"Low-cost 3-axis magnetometer","specs":'{"range":"±8 Gauss","resolution":"0.73 mG","interface":"I2C"}',"price":1.50,"stock":50000},
    {"part_number":"AMS1117-3.3","manufacturer":"Advanced Monolithic Systems","category":"regulator","package":"SOT223","voltage_min":4.75,"voltage_max":12.0,"current_max":1000.0,"footprint":"SOT-223","datasheet_url":"https://www.advanced-monolithic.com/pdf/ds1117.pdf","description":"LDO voltage regulator, 3.3V output, 1A max","specs":'{"output_voltage":"3.3V","max_current":"1A","dropout":"1.15V","type":"LDO"}',"price":0.15,"stock":500000},
    {"part_number":"MP1584EN","manufacturer":"Monolithic Power Systems","category":"regulator","package":"SOT23-8","voltage_min":4.5,"voltage_max":28.0,"current_max":3000.0,"footprint":"SOIC-8","datasheet_url":"https://www.monolithicpower.com/en/mp1584.html","description":"Step-down DC-DC converter, 3A output","specs":'{"input_range":"4.5-28V","max_current":"3A","switching_freq":"1.5MHz","type":"Buck","efficiency":"up to 92%"}',"price":0.80,"stock":100000},
    {"part_number":"CL10B104KB8NNNC","manufacturer":"Samsung","category":"capacitor","package":"0603","voltage_min":0.0,"voltage_max":50.0,"current_max":0.0,"footprint":"0603","datasheet_url":"https://www.samsungsem.com","description":"100nF ceramic capacitor, 50V, 0603","specs":'{"capacitance":"100nF","voltage":"50V","dielectric":"X7R","package":"0603"}',"price":0.01,"stock":1000000},
    {"part_number":"RC0603FR-0710KL","manufacturer":"Yageo","category":"resistor","package":"0603","voltage_min":0.0,"voltage_max":75.0,"current_max":0.0,"footprint":"0603","datasheet_url":"https://www.yageo.com","description":"10kΩ resistor, 1% tolerance, 0603","specs":'{"resistance":"10kΩ","tolerance":"1%","power":"0.1W","package":"0603"}',"price":0.01,"stock":1000000},
    {"part_number":"SS34","manufacturer":"Various","category":"diode","package":"DO214AC","voltage_min":0.0,"voltage_max":40.0,"current_max":3.0,"footprint":"SMA","datasheet_url":"","description":"Schottky diode, 40V, 3A, for power rectification","specs":'{"type":"Schottky","vrrm":"40V","if":"3A","vf":"0.55V"}',"price":0.05,"stock":100000},
    {"part_number":"ABM3B-8.000MHZ","manufacturer":"Abracon","category":"crystal","package":"SMD","voltage_min":0.0,"voltage_max":0.0,"current_max":0.0,"footprint":"5x3.2mm SMD","datasheet_url":"https://abracon.com/Resonators/ABM3B.pdf","description":"8MHz crystal oscillator for MCU clock","specs":'{"frequency":"8MHz","tolerance":"±10ppm","load_cap":"20pF","esr":"100Ω"}',"price":0.30,"stock":100000},
    {"part_number":"JST_GH_1.25_4P","manufacturer":"JST","category":"connector","package":"SMD","voltage_min":0.0,"voltage_max":100.0,"current_max":1.0,"footprint":"SMD 1.25mm pitch","datasheet_url":"https://www.jst-mfg.com/product/index.php?series=369","description":"JST-GH 4-pin connector, 1.25mm pitch","specs":'{"pins":4,"pitch":"1.25mm","current_per_pin":"1A"}',"price":0.20,"stock":100000},
    {"part_number":"USB_C_16P","manufacturer":"Various","category":"connector","package":"SMD","voltage_min":0.0,"voltage_max":20.0,"current_max":5.0,"footprint":"SMD USB-C","datasheet_url":"https://www.usb.org/documents","description":"USB Type-C connector, 16-pin","specs":'{"pins":16,"power":"100W PD","data":"USB 2.0"}',"price":0.50,"stock":100000},
    {"part_number":"KT-0603G","manufacturer":"Various","category":"led","package":"0603","voltage_min":0.0,"voltage_max":3.2,"current_max":0.02,"footprint":"0603","datasheet_url":"","description":"Green LED, 0603 package, for status indication","specs":'{"color":"Green","vforward":"3.0V","if":"20mA","package":"0603"}',"price":0.02,"stock":1000000},
    {"part_number":"BLHeli_32_4in1","manufacturer":"Various","category":"esc","package":"Module","voltage_min":7.4,"voltage_max":22.2,"current_max":30.0,"footprint":"Module 25x25mm","datasheet_url":"https://blheli.org/","description":"4-in-1 BLHeli_32 ESC, 30A per channel","specs":'{"channels":4,"per_current":"30A","protocol":"DShot","bec":"5V/1A"}',"price":25.00,"stock":5000},
    {"part_number":"DRV8833","manufacturer":"Texas Instruments","category":"motor_driver","package":"VSSOP10","voltage_min":2.7,"voltage_max":10.8,"current_max":1200.0,"footprint":"MSOP-10","datasheet_url":"https://www.ti.com/product/DRV8833","description":"Dual H-bridge motor driver, 1.5A per channel","specs":'{"channels":2,"per_current":"1.5A","type":"H-Bridge","interface":"PWM"}',"price":2.00,"stock":100000},
    {"part_number":"INA219","manufacturer":"Texas Instruments","category":"sensor","package":"SOT23-16","voltage_min":3.0,"voltage_max":5.5,"current_max":1000.0,"footprint":"MSOP-10","datasheet_url":"https://www.ti.com/product/INA219","description":"Current/power monitor, I2C, up to 26V","specs":'{"voltage_range":"0-26V","current_range":"±3.2A","resolution":"12-bit","interface":"I2C"}',"price":1.50,"stock":50000},
    {"part_number":"IRLZ44N","manufacturer":"Infineon","category":"mosfet","package":"TO220","voltage_min":0.0,"voltage_max":55.0,"current_max":47.0,"footprint":"TO-220","datasheet_url":"https://www.infineon.com/product/power/mosfet/n-channel/irlz44n","description":"Logic-level N-channel MOSFET, 55V, 47A","specs":'{"vds":"55V","id":"47A","rds_on":"22mΩ","type":"N-Channel"}',"price":0.50,"stock":100000},
    {"part_number":"NRF24L01+","manufacturer":"Nordic Semiconductor","category":"radio","package":"QFN20","voltage_min":1.9,"voltage_max":3.6,"current_max":15.0,"footprint":"QFN-20","datasheet_url":"https://www.nordicsemi.com/products/nrf24l01p","description":"2.4GHz wireless transceiver, low power","specs":'{"frequency":"2.4GHz","data_rate":"2Mbps","range":"100m+","interface":"SPI"}',"price":1.00,"stock":100000},
    {"part_number":"LORA_SX1276","manufacturer":"Semtech","category":"radio","package":"Module","voltage_min":1.8,"voltage_max":3.7,"current_max":120.0,"footprint":"Module 16x16mm","datasheet_url":"https://www.semtech.com/products/wireless-rf/lora-core/sx1276","description":"LoRa long-range radio transceiver, 868/915MHz","specs":'{"frequency":"868/915MHz","range":"15km+","data_rate":"0.3-37.5kbps","interface":"SPI"}',"price":6.00,"stock":20000},
    {"part_number":"BMI088","manufacturer":"Bosch","category":"imu","package":"LGA10","voltage_min":2.4,"voltage_max":5.2,"current_max":7.0,"footprint":"LGA-10","datasheet_url":"https://www.bosch-sensortec.com/products/motion-sensors/imus/bmi088/","description":"High-g IMU: 16-bit gyro + 24-bit accel","specs":'{"gyro_range":"±2000°/s","accel_range":"±24g","interface":"SPI/I2C"}',"price":8.00,"stock":5000},
    {"part_number":"NEO-M9N","manufacturer":"u-blox","category":"gps","package":"Module","voltage_min":2.7,"voltage_max":3.6,"current_max":67.0,"footprint":"Module 12.2x16mm","datasheet_url":"https://www.u-blox.com/en/product/neo-m9-series","description":"9th gen GNSS module, multi-band, better accuracy","specs":'{"constellations":"GPS,GLONASS,Galileo,BeiDou,NavIC","accuracy":"1.5m CEP","update_rate":"up to 25Hz"}',"price":22.00,"stock":5000},
    {"part_number":"HMC5883L","manufacturer":"Honeywell","category":"magnetometer","package":"QFN16","voltage_min":2.16,"voltage_max":3.6,"current_max":100.0,"footprint":"QFN-16","datasheet_url":"https://aerospace.honeywell.com/en/~/media/aerospace/files/datasheets/hmc5883l.pdf","description":"3-axis digital magnetometer, 1-2 degree heading accuracy","specs":'{"range":"±8 Gauss","resolution":"0.73 mG","interface":"I2C"}',"price":3.50,"stock":10000},
    {"part_number":"MP2307DN","manufacturer":"Monolithic Power Systems","category":"regulator","package":"SOP8","voltage_min":4.5,"voltage_max":30.0,"current_max":2000.0,"footprint":"SOIC-8","datasheet_url":"https://www.monolithicpower.com/en/mp2307.html","description":"3.3V buck converter, 2A output, compact","specs":'{"output_voltage":"3.3V","max_current":"2A","input_range":"4.5-30V","type":"Buck"}',"price":0.50,"stock":100000},
    {"part_number":"CL05B104KO5NNNC","manufacturer":"Samsung","category":"capacitor","package":"0402","voltage_min":0.0,"voltage_max":16.0,"current_max":0.0,"footprint":"0402","datasheet_url":"https://www.samsungsem.com","description":"100nF ceramic capacitor, 16V, 0402","specs":'{"capacitance":"100nF","voltage":"16V","dielectric":"X5R","package":"0402"}',"price":0.01,"stock":1000000},
    {"part_number":"RC0402FR-071KL","manufacturer":"Yageo","category":"resistor","package":"0402","voltage_min":0.0,"voltage_max":50.0,"current_max":0.0,"footprint":"0402","datasheet_url":"https://www.yageo.com","description":"1kΩ resistor, 1% tolerance, 0402","specs":'{"resistance":"1kΩ","tolerance":"1%","power":"0.0625W","package":"0402"}',"price":0.01,"stock":1000000},
    {"part_number":"1N5819","manufacturer":"Various","category":"diode","package":"DO214AC","voltage_min":0.0,"voltage_max":40.0,"current_max":1.0,"footprint":"SMA","datasheet_url":"","description":"Schottky diode, 40V, 1A, for reverse polarity protection","specs":'{"type":"Schottky","vrrm":"40V","if":"1A","vf":"0.55V"}',"price":0.05,"stock":100000},
    {"part_number":"AO4468","manufacturer":"Alpha & Omega","category":"mosfet","package":"TOIC8","voltage_min":0.0,"voltage_max":30.0,"current_max":11.0,"footprint":"SOIC-8","datasheet_url":"https://www.aosmd.com/pdffile/AO4468.pdf","description":"N-channel MOSFET, 30V, 11A, for ESC/motor control","specs":'{"vds":"30V","id":"11A","rds_on":"9.2mΩ","type":"N-Channel"}',"price":0.30,"stock":100000},
    {"part_number":"NE555P","manufacturer":"Texas Instruments","category":"ic","package":"DIP8","voltage_min":4.5,"voltage_max":15.0,"current_max":0.2,"footprint":"DIP-8","datasheet_url":"https://www.ti.com/product/NE555","description":"555 timer IC, astable/monostable multivibrator","specs":'{"type":"Timer","frequency":"up to 500kHz","output_current":"200mA"}',"price":0.15,"stock":500000},
    {"part_number":"Conn_01x02","manufacturer":"Generic","category":"connector","package":"ThroughHole","voltage_min":0.0,"voltage_max":250.0,"current_max":3.0,"footprint":"Pin Header 2.54mm","datasheet_url":"","description":"Generic 2-pin connector, 2.54mm pitch","specs":'{"pins":2,"pitch":"2.54mm","type":"Pin Header"}',"price":0.05,"stock":1000000},
]


def seed_components():
    conn = get_db()
    for comp in COMPONENTS:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO components
                (part_number, manufacturer, category, package, voltage_min, voltage_max,
                 current_max, footprint, datasheet_url, description, specs, price, stock)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                comp["part_number"], comp["manufacturer"], comp["category"],
                comp["package"], comp["voltage_min"], comp["voltage_max"],
                comp["current_max"], comp["footprint"], comp["datasheet_url"],
                comp["description"], comp["specs"], comp["price"], comp["stock"]
            ))
        except Exception:
            pass
    conn.commit()


# ─── Project CRUD ───
def create_project(name, prompt, description=None, category=None, mcu=None):
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO projects (name, prompt, description, category, mcu, status) VALUES (?,?,?,?,?,?)",
        (name, prompt, description, category, mcu, "generated")
    )
    conn.commit()
    return cur.lastrowid

def get_project(project_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    return dict(row) if row else None

def list_projects(limit=20, offset=0):
    conn = get_db()
    rows = conn.execute("SELECT * FROM projects ORDER BY created_at DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()
    return [dict(r) for r in rows]

_PROJECT_COLUMNS = frozenset({"name", "prompt", "description", "status", "category", "mcu"})

def update_project(project_id, **kwargs):
    conn = get_db()
    if not kwargs:
        return
    safe_keys = [k for k in kwargs if k in _PROJECT_COLUMNS]
    if not safe_keys:
        return
    sets = ", ".join(f"{k}=?" for k in safe_keys)
    vals = [kwargs[k] for k in safe_keys] + [project_id]
    conn.execute(f"UPDATE projects SET {sets}, updated_at=CURRENT_TIMESTAMP WHERE id=?", vals)
    conn.commit()


# ─── Design CRUD ───
def save_design(project_id, netlist=None, schematic_json=None, pcb_json=None,
                block_diagram=None, system_architecture=None, connection_graph=None,
                circuit_json=None, svg_schematic=None, kicad_json=None):
    conn = get_db()
    conn.execute(
        "INSERT INTO designs (project_id, netlist, schematic_json, pcb_json, block_diagram, system_architecture, connection_graph, circuit_json, svg_schematic, kicad_json) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (project_id, netlist, schematic_json, pcb_json, block_diagram, system_architecture, connection_graph, circuit_json, svg_schematic, kicad_json)
    )
    conn.commit()

def get_designs(project_id):
    conn = get_db()
    rows = conn.execute("SELECT * FROM designs WHERE project_id=? ORDER BY created_at DESC", (project_id,)).fetchall()
    return [dict(r) for r in rows]

def get_netlist(project_id):
    conn = get_db()
    row = conn.execute("SELECT netlist FROM designs WHERE project_id=? ORDER BY created_at DESC LIMIT 1", (project_id,)).fetchone()
    return row["netlist"] if row else None


# ─── BOM ───
def add_bom_item(project_id, part_number, quantity=1, unit_price=0.0, notes=None):
    conn = get_db()
    total = quantity * unit_price
    conn.execute(
        "INSERT INTO bom (project_id, part_number, quantity, unit_price, total_price, notes) VALUES (?,?,?,?,?,?)",
        (project_id, part_number, quantity, unit_price, total, notes)
    )
    conn.commit()

def get_bom(project_id):
    conn = get_db()
    rows = conn.execute("SELECT * FROM bom WHERE project_id=?", (project_id,)).fetchall()
    return [dict(r) for r in rows]

def get_bom_total(project_id):
    conn = get_db()
    row = conn.execute("SELECT COALESCE(SUM(total_price), 0) as total FROM bom WHERE project_id=?", (project_id,)).fetchone()
    return row["total"] if row else 0.0


# ─── ERC ───
def add_erc_issue(project_id, severity, message, component_pin=None):
    conn = get_db()
    conn.execute("INSERT INTO erc_results (project_id, severity, message, component_pin) VALUES (?,?,?,?)",
                 (project_id, severity, message, component_pin))
    conn.commit()

def get_erc_issues(project_id):
    conn = get_db()
    rows = conn.execute("SELECT * FROM erc_results WHERE project_id=? AND resolved=0", (project_id,)).fetchall()
    return [dict(r) for r in rows]


# ─── Firmware ───
def save_firmware(project_id, platform, code, filename=None):
    conn = get_db()
    conn.execute("INSERT INTO firmware (project_id, platform, code, filename) VALUES (?,?,?,?)",
                 (project_id, platform, code, filename))
    conn.commit()

def get_firmware(project_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM firmware WHERE project_id=? ORDER BY created_at DESC LIMIT 1", (project_id,)).fetchone()
    return dict(row) if row else None


def delete_project(project_id):
    """Delete a project and all its related data."""
    conn = get_db()
    conn.execute("DELETE FROM designs WHERE project_id = ?", (project_id,))
    conn.execute("DELETE FROM bom WHERE project_id = ?", (project_id,))
    conn.execute("DELETE FROM erc_results WHERE project_id = ?", (project_id,))
    conn.execute("DELETE FROM firmware WHERE project_id = ?", (project_id,))
    conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    conn.commit()


# ─── Backward compatibility ───
init_comp_db = init_db

"""BOM service - generates Bill of Materials from circuit JSON."""
import re
from collections import defaultdict
from app.models.circuit import CircuitJSON


# Comprehensive pricing table (USD) — keyed by part_number or generic key
PRICE_TABLE = {
    # MCUs
    "MCU_ST_STM32F405": 12.50,
    "MCU_ESP32_WROOM": 4.50,
    "MCU_ATMEGA328P": 2.20,
    "MCU_RP2040": 1.10,
    "STM32F405RGT6": 12.50,
    "STM32H743VIT6": 18.00,
    "STM32F103C8T6": 2.50,
    "ESP32-S3-WROOM-1-N16R8": 6.00,
    "ESP32-C3-MINI-1-N4": 3.00,
    "ATMEGA328P-AU": 2.20,
    "ESP8266": 2.00,
    # IMUs
    "IMU_MPU6050": 3.80,
    "IMU_MPU9250": 8.50,
    "MPU-6000": 3.80,
    "BMI088": 5.50,
    "ICM-42688-P": 6.00,
    # GPS
    "GPS_NEO6M": 15.00,
    "GPS_NEO8M": 22.00,
    "NEO-M8N": 22.00,
    "NEO-M9N": 28.00,
    # Barometers
    "BMP280": 3.50,
    "MS5611-01BA03": 5.00,
    # Magnetometers
    "HMC5883L": 2.50,
    "QMC5883L": 1.50,
    # Regulators
    "REG_LDO_3V3": 0.35,
    "REG_BUCK_5V": 1.20,
    "AMS1117-3.3": 0.20,
    "MP1584EN": 0.80,
    "MP2307DN": 0.50,
    "LM7805": 0.30,
    "LM317": 0.35,
    "LM1117-3.3": 0.20,
    "AP2112K-3.3": 0.15,
    "TPS5430": 1.50,
    # Resistors
    "RES_10K": 0.02,
    "RES_1K": 0.02,
    "RES_100R": 0.02,
    "RES_4K7": 0.02,
    "RES_0402": 0.01,
    "RES_0603": 0.01,
    "RC0402FR-071KL": 0.01,
    "RC0402FR-0710KL": 0.01,
    "RC0402FR-07100RL": 0.01,
    "RC0402FR-074K7L": 0.01,
    "RC0603FR-071KL": 0.01,
    "RC0603FR-0710KL": 0.01,
    "RC0603FR-07100RL": 0.01,
    "RC0603FR-074K7L": 0.01,
    # Capacitors
    "CAP_100NF": 0.03,
    "CAP_10UF": 0.08,
    "CAP_1UF": 0.05,
    "CAP_22PF": 0.04,
    "CAP_0402": 0.02,
    "CAP_0603": 0.02,
    "CL05B104KO5NNNC": 0.02,
    "CL10B104KB8NNNC": 0.02,
    "CL05B105KO5NNNC": 0.03,
    "CL10B105KO5NNNC": 0.03,
    "CL05B224KO5NNNC": 0.02,
    "CL05B106KP5NNNC": 0.05,
    "CL10B106KP8NNNC": 0.05,
    "C0402C220J5G7": 0.02,
    "UWT1C100MCL1GB": 0.10,
    "UWT1C101MCL1GB": 0.15,
    # Crystals
    "CRYSTAL_16MHZ": 0.25,
    "ABM3B-8.000MHZ": 0.30,
    "ABM3B-16.000MHZ": 0.30,
    "ABM3B-25.000MHZ": 0.30,
    "HC49-16MHZ": 0.15,
    # Diodes
    "1N5819": 0.05,
    "SS34": 0.05,
    "1N4007": 0.05,
    "1N4148": 0.03,
    "BAS316": 0.05,
    # LEDs
    "LED_RED": 0.05,
    "LED_BLUE": 0.06,
    "LED_GREEN": 0.05,
    "KT-0603G": 0.03,
    "KT-0603R": 0.03,
    "KT-0603B": 0.04,
    "KT-0805R": 0.03,
    "WS2812B": 0.15,
    # Connectors
    "CONN_HEADER_1X40": 0.50,
    "CONN_USB_C": 0.40,
    "CONN_JST_PH2": 0.15,
    "Conn_01x02": 0.10,
    "Conn_01x04": 0.10,
    "Conn_01x06": 0.12,
    "Conn_01x08": 0.15,
    "Conn_01x10": 0.18,
    "Conn_01x20": 0.25,
    "JST_GH_1.25_4P": 0.20,
    "JST_PH_2.0_2P": 0.12,
    "JST_PH_2.0_3P": 0.14,
    "USB_C_16P": 0.40,
    # MOSFETs
    "IRLZ44N": 0.50,
    "IRFZ44N": 0.50,
    "IRF540N": 0.55,
    "AO4468": 0.10,
    "SI2301CDS": 0.10,
    "AO3400A": 0.10,
    # Motor drivers
    "DRV8833": 1.50,
    "L298N": 2.00,
    "L293D": 1.50,
    # Level shifters
    "TXB0108PWR": 0.50,
    "TXB0104PWR": 0.50,
    "74LVC245": 0.40,
    # Sensors
    "DS18B20": 1.00,
    "INA219": 1.50,
    "MAX31855": 2.00,
    "DHT22": 2.00,
    "HC-SR04": 1.50,
    "PIR-SR501": 1.00,
    # ICs
    "NE555": 0.15,
    "NE555P": 0.15,
    "SSD1306": 2.00,
    "SN74HC595": 0.25,
    "SN74HC165": 0.25,
    "MCP23017": 1.20,
    "PCF8574": 0.80,
    "AT24C256": 0.60,
    "DS3231": 1.50,
    "TP4056": 0.30,
    "CH340C": 0.50,
    # Others
    "2N2222": 0.10,
    "PKM1344H4000-R1": 0.50,
    "BLHeli_32_4in1": 8.00,
    "MICRO_SD_SOCKET": 0.50,
    "BLM18PG221SN1D": 0.05,
    "LQM21PN2R0MC0D": 0.15,
    "0ZCJ0050FF2E": 0.15,
    "PTS645SM43SMTR92": 0.10,
}

# Precomputed uppercase lookup (longest-first for deterministic partial matching)
_PRICE_TABLE_UPPER = {k.upper(): v for k, v in PRICE_TABLE.items()}
_PRICE_KEYS_BY_LENGTH = sorted(_PRICE_TABLE_UPPER.items(), key=lambda kv: len(kv[0]), reverse=True)

_REF_SORT_RE = re.compile(r"^([A-Za-z_]+)(\d+)(.*)$")

# Default price for unknown parts
DEFAULT_PRICE = 0.50

# Supplier suggestions per category
SUPPLIER_MAP = {
    "MCU/Processor": ["Digikey", "Mouser", "LCSC"],
    "Sensors": ["Digikey", "Mouser", "Adafruit"],
    "Power Management": ["Digikey", "Mouser", "TI Store"],
    "Resistors": ["LCSC", "Digikey", "Mouser"],
    "Capacitors": ["LCSC", "Digikey", "Mouser"],
    "Inductors": ["Digikey", "Mouser", "Coilcraft"],
    "Diodes": ["Digikey", "Mouser", "LCSC"],
    "Transistors": ["Digikey", "Mouser", "LCSC"],
    "Connectors": ["Digikey", "Mouser", "LCSC"],
    "Crystals/Oscillators": ["Digikey", "Mouser", "LCSC"],
    "Other": ["Digikey", "Mouser", "LCSC"],
}


def _natural_ref_key(ref: str) -> tuple:
    """Natural sort key so R2 sorts before R10."""
    text = (ref or "").strip()
    match = _REF_SORT_RE.match(text)
    if match:
        return (match.group(1).upper(), int(match.group(2)), match.group(3).upper())
    return (text.upper(), 0, "")


def generate_bom(circuit: CircuitJSON) -> dict:
    """Generate a Bill of Materials from circuit JSON.

    Returns a dict with:
    - items: list of BOM line items (grouped by part_name + footprint + normalized value)
    - total_estimated_cost: sum of all item totals
    - currency: "USD"
    - component_count: total quantity of all components
    """
    if isinstance(circuit, dict):
        circuit = CircuitJSON(**circuit)

    # Group components by (part_name, footprint, normalized value) so distinct values
    # sharing a generic part name (e.g. RES_0603 10k vs 4.7k) are never merged.
    groups = defaultdict(list)
    for comp in circuit.components:
        part_name = (comp.part_name or "UNKNOWN").strip() or "UNKNOWN"
        footprint = (comp.footprint or "N/A").strip() or "N/A"
        norm_value = (comp.value or "").strip().lower()
        key = (part_name, footprint, norm_value)
        groups[key].append(comp)

    items = []
    for (part_name, footprint, _norm_value), comps in groups.items():
        sorted_comps = sorted(comps, key=lambda c: _natural_ref_key(c.ref))
        quantity = len(sorted_comps)
        unit_price = _lookup_price(part_name)
        total_price = round(unit_price * quantity, 2)
        category = _get_category(part_name, sorted_comps[0].ref)
        suppliers = SUPPLIER_MAP.get(category, ["Digikey", "Mouser", "LCSC"])

        items.append({
            "ref": ", ".join((c.ref or "").strip() for c in sorted_comps),
            "part_name": part_name,
            "value": sorted_comps[0].value,
            "footprint": footprint,
            "quantity": quantity,
            "unit_price": unit_price,
            "total_price": total_price,
            "suppliers": suppliers,
        })

    # Natural sort by first designator for consistent output
    items.sort(key=lambda x: _natural_ref_key(x["ref"].split(",")[0]))

    total_cost = round(sum(item["total_price"] for item in items), 2)
    total_qty = sum(item["quantity"] for item in items)

    return {
        "items": items,
        "total_estimated_cost": total_cost,
        "currency": "USD",
        "component_count": total_qty,
    }


def _lookup_price(part_name: str) -> float:
    """Case-insensitive exact lookup, then longest-key partial match, else default."""
    upper = (part_name or "").strip().upper()
    if not upper:
        return DEFAULT_PRICE
    if upper in _PRICE_TABLE_UPPER:
        return _PRICE_TABLE_UPPER[upper]
    for key, price in _PRICE_KEYS_BY_LENGTH:
        if key in upper or upper.startswith(key):
            return price
    return DEFAULT_PRICE


def _get_category(part_name: str, ref: str) -> str:
    """Determine component category for supplier lookup."""
    name = (part_name or "").upper()
    ref_upper = (ref or "").strip().upper()

    if any(kw in name for kw in ["STM32", "MCU", "ESP", "ARDUINO", "FPGA", "CPU", "PROCESSOR"]):
        return "MCU/Processor"
    if any(kw in name for kw in ["MPU", "IMU", "ACCEL", "GYRO", "SENSOR", "TEMP", "HUMID", "PRESSURE", "GPS", "NEO", "DHT", "HC-SR", "PIR", "BMP", "MS5611", "HMC", "QMC", "BMI", "ICM"]):
        return "Sensors"
    if any(kw in name for kw in ["REG", "LDO", "BUCK", "BOOST", "POWER", "PMIC", "CHARGER", "BMS", "AMS1117", "LM78", "LM317", "AP2112", "TPS54"]):
        return "Power Management"
    if any(kw in name for kw in ["RES", "POT", "RHEOSTAT"]) or ref_upper.startswith("R"):
        return "Resistors"
    if any(kw in name for kw in ["CAP", "TANT", "ELECTROLYTIC", "CL05", "CL10", "C0402C", "UWT"]) or ref_upper.startswith("C"):
        return "Capacitors"
    if any(kw in name for kw in ["IND", "FERRITE", "CHOKE", "LQM", "BLM"]) or ref_upper.startswith("L"):
        return "Inductors"
    if any(kw in name for kw in ["DIODE", "SCHOTTKY", "1N4", "1N5", "SS34", "BAS316"]) or ref_upper.startswith("D"):
        return "Diodes"
    if any(kw in name for kw in ["LED", "WS2812", "KT-"]):
        return "Diodes"
    if any(kw in name for kw in ["TRANSISTOR", "MOSFET", "FET", "BJT", "JFET", "IRF", "IRL", "SI23", "AO34", "AO44", "2N2222"]) or ref_upper.startswith("Q"):
        return "Transistors"
    if any(kw in name for kw in ["CONN", "HEADER", "JACK", "USB", "PLUG", "SOCKET", "JST", "HDR"]) or ref_upper.startswith("J"):
        return "Connectors"
    if any(kw in name for kw in ["CRYSTAL", "OSC", "XTAL", "ABM3B", "HC49"]) or ref_upper.startswith("Y"):
        return "Crystals/Oscillators"
    return "Other"

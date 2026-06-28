"""AI service - converts natural language prompt to circuit JSON via OpenRouter"""
import os
import re
import json
import asyncio
from openai import AsyncOpenAI
from dotenv import load_dotenv
from app.models.circuit import CircuitJSON

load_dotenv()

SYSTEM_PROMPT = """You are an expert electronics engineer. Output a complete JSON circuit design.

## Rules
1. EXACTNESS: Match user's parts exactly. "555 timer"→NE555P, "STM32"→STM32F405RGT6, "Arduino"→ATmega328P-AU, "ESP32"→ESP32-S3-WROOM-1-N16R8, "Pico"→RP2040.
2. NO MCU for analog-only circuits (555 timer, op-amp, etc.). No MCU if user says "no microcontroller".
3. ESSENTIAL PASSIVES ONLY: 100nF decoupling on every IC VCC, 330Ω resistor on every LED, 10kΩ pull-up on RESET, 22pF caps on crystals.
4. NO ORPHAN PINS: Every component pin must connect. Both ends of R/C/D must connect.
5. REAL PIN NAMES: NE555P: 1=GND,2=TRIG,3=OUT,4=RESET,5=CTRL,6=THR,7=DIS,8=VCC. AMS1117: 1=GND,2=OUT,3=IN. LEDs: A=anode,K=cathode.

## Common Patterns
555 Astable LED: U1=NE555P, R1=1k, R2=10k, C1=10µF, C2=100nF, D1=LED, R3=330Ω. VCC→pin8, GND→pin1, R1:VCC↔pin7, R2:pin7↔pins2+6, C1:pins2+6→GND, pin3→R3→LED→GND.
ATmega328P LED: U1=ATmega328P-AU, Y1=8MHz, C_dec=100nF, C2=C3=22pF, R1=10k, D1=LED, R2=330Ω. PB5→R2→LED→GND.
Regulator: U1=AMS1117-3.3, C_in=10µF, C_out=10µF, C_dec=100nF. VIN→pin3, pin2→VCC_3V3, pin1→GND.

## Output Format — JSON ONLY, no markdown
{"title":"...","description":"...","components":[{"ref":"U1","part_name":"NE555P","value":"NE555P","footprint":"DIP-8","pins":{"1":"GND","2":"TRIG","3":"OUT","4":"RESET","5":"CTRL","6":"THR","7":"DIS","8":"VCC"}}],"connections":[{"from_ref":"U1","from_pin":"3","to_ref":"R3","to_pin":"1","net_name":"LED_DRIVE"}],"power_nets":["VCC","GND"]}

Output ONLY raw JSON. No explanation. Every component must have ≥1 connection."""

# Use a placeholder key when none is configured so the client can still be
# constructed at import time (newer openai SDK raises on an empty key). Real
# calls fail and are handled by callers; offline paths skip the client entirely.
client = AsyncOpenAI(
    api_key=os.getenv("OPENAI_API_KEY") or "sk-no-key-configured",
    base_url=os.getenv("OPENAI_BASE_URL", "https://openrouter.ai/api/v1"),
    # Fail fast: a slow/unreachable model must not hang the whole pipeline.
    # Without these, the SDK defaults to a 600s timeout + 2 retries, so a flaky
    # network makes generation feel frozen. Overridable via env.
    timeout=float(os.getenv("LLM_TIMEOUT", "30")),
    max_retries=int(os.getenv("LLM_MAX_RETRIES", "1")),
)

MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/auto")

# ─── Component Lookup Tables ───

COMPONENT_LOOKUP = {
    # Timers
    "ne555": "NE555P", "555": "NE555P", "timer": "NE555P", "timer ic": "NE555P",
    "lm555": "NE555P", "tl555": "NE555P",
    # Resistors
    "resistor": "RC0603FR-0710KL", "resistor:r": "RC0603FR-0710KL",
    "resistor:10k": "RC0603FR-0710KL", "10k": "RC0603FR-0710KL",
    "resistor:1k": "RC0402FR-071KL", "1k": "RC0402FR-071KL",
    "resistor:330": "RC0603FR-07330RL", "330": "RC0603FR-07330RL",
    "resistor:220": "RC0603FR-07220RL", "220": "RC0603FR-07220RL",
    "resistor:4.7k": "RC0603FR-074K7L", "4.7k": "RC0603FR-074K7L",
    "resistor:470": "RC0603FR-07470RL", "470": "RC0603FR-07470RL",
    "resistor:100k": "RC0603FR-07100KL", "100k": "RC0603FR-07100KL",
    "resistor:22": "RC0603FR-0722RL", "22": "RC0603FR-0722RL",
    # Capacitors
    "capacitor": "CL10B104KB8NNNC", "cap": "CL10B104KB8NNNC",
    "100nf": "CL10B104KB8NNNC", "0.1uf": "CL10B104KB8NNNC",
    "10uf": "CL31B106KOJNNNE", "10µf": "CL31B106KOJNNNE",
    "100uf": "CL31A107KPQNNNE", "100µf": "CL31A107KPQNNNE",
    "1uf": "CL21B105KPFNNNE", "1µf": "CL21B105KPFNNNE",
    "22pf": "CL10C220JB8NNNC", "22 pf": "CL10C220JB8NNNC",
    # LEDs
    "led": "KT-0603G", "led:red": "KT-0603R", "led:green": "KT-0603G",
    "led:blue": "KT-0603B", "red led": "KT-0603R", "green led": "KT-0603G",
    "blue led": "KT-0603B",
    # Diodes
    "diode": "1N5819", "schottky": "1N5819", "schottky diode": "1N5819",
    # Transistors / MOSFETs
    "mosfet": "IRLZ44N", "n-channel mosfet": "IRLZ44N",
    "transistor": "IRLZ44N", "bjt": "IRLZ44N",
    # Voltage Regulators
    "regulator": "AMS1117-3.3", "ldo": "AMS1117-3.3", "3.3v regulator": "AMS1117-3.3",
    "ams1117": "AMS1117-3.3", "voltage regulator": "AMS1117-3.3",
    "buck": "MP1584EN", "buck converter": "MP1584EN", "step-down": "MP1584EN",
    # Connectors
    "connector": "JST_GH_1.25_4P", "usb-c": "USB_C_16P", "usb c": "USB_C_16P",
    "header": "JST_GH_1.25_4P", "pin header": "Conn_01x02",
    # Crystals
    "crystal": "ABM3B-8.000MHZ", "oscillator": "ABM3B-8.000MHZ", "8mhz": "ABM3B-8.000MHZ",
    # MCUs
    "mcu": "STM32F405RGT6", "microcontroller": "STM32F405RGT6",
    "arduino": "STM32F405RGT6", "atmega328": "STM32F405RGT6",
    # Sensors
    "temp sensor": "BMP280", "temperature sensor": "BMP280",
    "imu": "ICM-42688-P", "gyro": "ICM-42688-P", "accelerometer": "ICM-42688-P",
    "gps": "NEO-M8N",
    # Motor drivers
    "motor driver": "DRV8833", "h-bridge": "DRV8833", "drv8833": "DRV8833",
    "servo": "SG90_SERVO", "servo motor": "SG90_SERVO",
    # Op-amps
    "op-amp": "LM358", "opamp": "LM358", "op amp": "LM358", "lm358": "LM358",
    # Relays
    "relay": "SRD-05VDC-SL-C",
    # Motors
    "motor": "DC_MOTOR", "dc motor": "DC_MOTOR", "brushless": "BLDC_MOTOR",
}

PART_ROLES = {
    "NE555P": "555 Timer IC",
    "STM32F405RGT6": "ARM Cortex-M4 MCU",
    "STM32H743VIT6": "ARM Cortex-M7 MCU",
    "ESP32-S3-WROOM-1-N16R8": "WiFi/BLE MCU",
    "RP2040": "Dual-core MCU",
    "ATmega328P-AU": "8-bit AVR MCU",
    "ATtiny85": "8-bit AVR MCU",
    "PIC16F18346": "8-bit PIC MCU",
    "ICM-42688-P": "6-axis IMU",
    "MPU-6000": "6-axis IMU",
    "BMI088": "High-g IMU",
    "BMP280": "Barometric Pressure Sensor",
    "MS5611-01BA03": "High-res Altimeter",
    "NEO-M8N": "GNSS GPS Module",
    "NEO-M9N": "GNSS GPS Module",
    "QMC5883L": "3-axis Magnetometer",
    "HMC5883L": "3-axis Magnetometer",
    "AMS1117-3.3": "3.3V LDO Regulator",
    "MP1584EN": "Buck Converter",
    "MP2307DN": "3.3V Buck Converter",
    "CL10B104KB8NNNC": "100nF Decoupling Capacitor",
    "CL05B104KO5NNNC": "100nF Decoupling Capacitor",
    "RC0603FR-0710KL": "10kΩ Resistor",
    "RC0402FR-071KL": "1kΩ Resistor",
    "SS34": "Schottky Diode",
    "1N5819": "Schottky Diode",
    "ABM3B-8.000MHZ": "8MHz Crystal Oscillator",
    "JST_GH_1.25_4P": "JST-GH 4-pin Connector",
    "USB_C_16P": "USB-C Connector",
    "KT-0603G": "Green LED",
    "KT-0603R": "Red LED",
    "KT-0603B": "Blue LED",
    "BLHeli_32_4in1": "4-in-1 ESC",
    "DRV8833": "Dual H-bridge Motor Driver",
    "INA219": "Current/Power Monitor",
    "IRLZ44N": "N-channel MOSFET",
    "AO4468": "N-channel MOSFET",
    "NRF24L01+": "2.4GHz Radio Transceiver",
    "LORA_SX1276": "LoRa Radio Transceiver",
    "MICRO_SD_SOCKET": "MicroSD Card Socket",
    "PKM1344H4000-R1": "Piezoelectric Buzzer",
    "TXB0108PWR": "8-ch Level Translator",
    "Conn_01x02": "2-pin Connector",
    "LM358": "Dual Op-Amp",
    "SRD-05VDC-SL-C": "5V Relay",
    "SG90_SERVO": "RC Servo Motor",
    "DC_MOTOR": "DC Motor",
    "BLDC_MOTOR": "Brushless DC Motor",
}

# Category keywords for inference
CATEGORY_KEYWORDS = [
    ("ic", ["ne555", "555 timer", "timer ic", "timer ics", "lm358", "op-amp", "opamp"]),
    ("mcu", ["mcu", "microcontroller", "processor", "stm32", "esp32", "atmega", "rp2040", "arduino", "attiny", "pic16", "teensy"]),
    ("sensor", ["sensor", "imu", "gyro", "accelerometer", "barometer", "bmp", "mpu", "temperature", "humidity", "ina219", "acs712"]),
    ("regulator", ["regulator", "ldo", "buck", "boost", "power ic", "ams1117", "mp1584", "mp2307"]),
    ("connector", ["connector", "usb", "jst", "header", "conn", "pin"]),
    ("crystal", ["crystal", "oscillator", "xtal", "mhz crystal"]),
    ("capacitor", ["capacitor", "cap", "100nf", "10uf", "100uf", " µf", " nf", " pf", "decoupling"]),
    ("resistor", ["resistor", "res", "ohm", "kω", "ω", "kohm"]),
    ("led", ["led", "light emitting", "diode led"]),
    ("diode", ["diode", "schottky", "ss34", "1n5819", "tvs", "esd"]),
    ("motor_driver", ["motor", "esc", "servo", "driver", "drv8833", "blheli", "h-bridge"]),
    ("mosfet", ["mosfet", "fet", "irlz", "ao4", "transistor n"]),
    ("radio", ["radio", "nrf24", "lora", "sx1276", "wireless", "transceiver"]),
    ("storage", ["sd card", "microsd", "storage", "memory card"]),
    ("buzzer", ["buzzer", "buzz", "piezo", "alarm"]),
    ("level_shifter", ["level shifter", "txb0108", "level translator"]),
    ("relay", ["relay", "srd-05vdc"]),
]


# ─── Prompt Enrichment ───
# Enriches raw user prompts with domain context so the LLM gets clearer intent.
_PROMPT_ENRICHMENT = {
    "drone": "[Domain: Drone/Flight Controller. Include: MCU, IMU, barometer, GPS, radio, 4x ESC/motor drivers, power regulator, battery connector]",
    "robot": "[Domain: Robotics. Include: MCU, motor drivers, sensors, power regulation, communication]",
    "iot": "[Domain: IoT. Include: MCU with wireless (WiFi/BLE), sensors, power management, low-power design]",
    "led": "[Domain: LED circuit. Include: current-limiting resistors for EVERY LED, driver if many LEDs]",
    "audio": "[Domain: Audio. Include: op-amps/amps, coupling capacitors, power filtering]",
    "power": "[Domain: Power supply. Include: regulator, input/output capacitors, protection diode]",
    "telemetry": "[Domain: Telemetry/Tracking. Include: MCU, GPS, radio/wireless, power management]",
    "irrigation": "[Domain: Irrigation/Agriculture. Include: MCU, water pump relay, moisture sensor, power]",
}

# Voltage hints — if the user mentions a voltage, remind the LLM to use appropriate regulators
_VOLTAGE_RE = re.compile(r'(\d+(?:\.\d+)?)\s*[vV]\b')


def enrich_prompt(prompt: str) -> str:
    """Enrich a raw user prompt with domain hints and voltage context.

    The LLM gets a clearer signal about what domain we're in, which reduces
    hallucinated components and improves connection completeness.
    """
    text = prompt.lower().strip()
    if not text:
        return prompt

    hints: list[str] = []

    # Domain hint
    for domain, hint in _PROMPT_ENRICHMENT.items():
        if domain in text:
            hints.append(hint)
            break  # Only add the first matching domain

    # Voltage hint
    voltage_match = _VOLTAGE_RE.search(text)
    if voltage_match:
        v = float(voltage_match.group(1))
        if v >= 9:
            hints.append(f"[Power: {v}V input → use buck converter to 5V/3.3V, not linear regulator]")
        elif v >= 4.5:
            hints.append(f"[Power: {v}V → use AMS1117-3.3 or similar LDO for 3.3V rail]")
        elif v <= 3.5:
            hints.append(f"[Power: {v}V → battery-powered, consider low-dropout regulator]")

    # Component count hint for complex requests
    component_mentions = sum(1 for kw in ["sensor", "motor", "led", "display", "gps", "imu", "camera", "servo", "relay", "buzzer"] if kw in text)
    if component_mentions >= 3:
        hints.append(f"[Complexity: {component_mentions} component types mentioned — ensure ALL have decoupling caps and proper power connections]")

    if hints:
        return prompt + "\n\n" + "\n".join(hints)
    return prompt


async def call_llm_with_retry(
    messages: list[dict],
    max_retries: int = 2,
    timeout: float = 45.0,
    **kwargs,
) -> str:
    """Call the LLM with exponential backoff retry logic.

    Kwargs override defaults sent to `client.chat.completions.create`.
    Returns the raw response content string.
    Raises RuntimeError if all retries are exhausted.
    """
    opts = {
        "model": MODEL,
        "messages": messages,
        "temperature": 0.2,
        **kwargs,
    }
    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            response = await asyncio.wait_for(
                client.chat.completions.create(**opts),
                timeout=timeout,
            )
            return response.choices[0].message.content
        except asyncio.TimeoutError as e:
            last_error = e
            if attempt < max_retries:
                wait = 2 ** attempt
                print(f"[AI_SERVICE] LLM timeout (attempt {attempt+1}/{max_retries+1}), retrying in {wait}s...")
                await asyncio.sleep(wait)
        except Exception as e:
            last_error = e
            if attempt < max_retries:
                wait = 2 ** attempt
                print(f"[AI_SERVICE] LLM error: {e} (attempt {attempt+1}/{max_retries+1}), retrying in {wait}s...")
                await asyncio.sleep(wait)

    raise RuntimeError(f"LLM failed after {max_retries+1} attempts: {last_error}")


async def generate_circuit_json(prompt: str) -> CircuitJSON:
    """Send prompt to LLM via OpenRouter and get structured circuit JSON back."""
    # Enrich the prompt with domain/voltage/complexity hints
    enriched = enrich_prompt(prompt)
    print(f"[AI_SERVICE] Prompt enriched: {len(prompt)} → {len(enriched)} chars")

    raw = await call_llm_with_retry(
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": enriched},
        ],
        max_retries=2,
    )

    data = json.loads(raw)

    # Normalize: ensure required fields exist
    if "components" not in data:
        data["components"] = []
    if "connections" not in data:
        data["connections"] = []
    if "power_nets" not in data:
        data["power_nets"] = ["VCC", "GND"]
    if "title" not in data:
        data["title"] = "Untitled Circuit"
    if "description" not in data:
        data["description"] = prompt

    # Normalize connections: fill missing fields
    for conn in data.get("connections", []):
        for field in ["from_pin", "to_pin", "from_ref", "to_ref"]:
            if field not in conn:
                conn[field] = ""

    # Resolve part numbers
    def _resolve_part_number(comp: dict) -> str:
        for field in ("part", "part_name", "value", "role", "description"):
            val = (comp.get(field, "") or "").strip()
            if not val:
                continue
            key = val.lower().replace(" ", "")
            if key in COMPONENT_LOOKUP:
                return COMPONENT_LOOKUP[key]
            for lk, pn in COMPONENT_LOOKUP.items():
                if lk in val.lower() or val.lower() in lk:
                    return pn
        return ""

    def _infer_category(comp: dict) -> str:
        combined = (
            (comp.get("role", "") or "") + " " +
            (comp.get("part_name", "") or "") + " " +
            (comp.get("part", "") or "") + " " +
            (comp.get("description", "") or "")
        ).lower()
        # Also check the resolved part number against known part numbers
        resolved = str(comp.get("part", "") or comp.get("part_name", "")).strip().upper()
        for pn, desc in PART_ROLES.items():
            if pn.upper() == resolved or pn.upper() in resolved:
                # Infer from the description
                desc_lower = desc.lower()
                if "led" in desc_lower or "light" in desc_lower:
                    return "led"
                if "timer" in desc_lower or "ic" in desc_lower:
                    return "ic"
                if "capacitor" in desc_lower or "cap" in desc_lower:
                    return "capacitor"
                if "resistor" in desc_lower or "res" in desc_lower:
                    return "resistor"
                if "crystal" in desc_lower or "oscillator" in desc_lower:
                    return "crystal"
                if "regulator" in desc_lower or "ldo" in desc_lower or "buck" in desc_lower:
                    return "regulator"
                if "connector" in desc_lower or "header" in desc_lower:
                    return "connector"
                if "diode" in desc_lower or "schottky" in desc_lower:
                    return "diode"
                if "imu" in desc_lower or "gyro" in desc_lower or "accelerometer" in desc_lower or "sensor" in desc_lower:
                    return "sensor"
                if "gps" in desc_lower or "gnss" in desc_lower:
                    return "gps"
                if "magnetometer" in desc_lower or "compass" in desc_lower:
                    return "magnetometer"
                if "motor" in desc_lower or "esc" in desc_lower or "driver" in desc_lower:
                    return "motor_driver"
                if "mosfet" in desc_lower or "fet" in desc_lower:
                    return "mosfet"
                if "radio" in desc_lower or "transceiver" in desc_lower or "lora" in desc_lower or "nrf" in desc_lower:
                    return "radio"
                if "buzzer" in desc_lower or "piezo" in desc_lower:
                    return "buzzer"
                if "microsd" in desc_lower or "storage" in desc_lower:
                    return "storage"
                if "level" in desc_lower and "shift" in desc_lower:
                    return "level_shifter"
                break
        for cat, keywords in CATEGORY_KEYWORDS:
            if any(kw in combined for kw in keywords):
                return cat
        return "other"

    def _get_role(comp: dict, resolved_part: str) -> str:
        """Get descriptive role for a component."""
        # If the LLM provided a meaningful role (not just the part number), use it
        role = comp.get("role", "") or comp.get("description", "") or ""
        role_clean = role.strip()
        part_clean = (resolved_part or comp.get("part_name", "") or comp.get("part", "")).strip()
        # If role is same as part number, look up better description
        if role_clean.upper() == part_clean.upper() or not role_clean:
            for pn, desc in PART_ROLES.items():
                if pn.upper() in resolved_part.upper() or resolved_part.upper() in pn.upper():
                    return desc
        return role_clean or part_clean

    # Normalize + deduplicate components
    seen_parts: dict[str, int] = {}
    unique_components: list = []

    for comp in data.get("components", []):
        if "ref" not in comp:
            comp["ref"] = "U?"
        if "part_name" not in comp:
            comp["part_name"] = comp.get("part", comp.get("ref", "Unknown"))
        if "part" not in comp:
            comp["part"] = comp.get("part_name", comp.get("ref", "Unknown"))

        # Resolve real part number
        real_part = _resolve_part_number(comp)
        if real_part:
            comp["part"] = real_part
            comp["part_name"] = real_part

        part_key = str(comp.get("part", "") or comp.get("part_name", "")).strip().upper()

        # Set category
        if "category" not in comp or not comp["category"]:
            comp["category"] = _infer_category(comp)

        # Set role/description
        if "description" not in comp or not comp["description"] or comp["description"] == comp.get("part", ""):
            comp["description"] = _get_role(comp, part_key)

        # Deduplicate by part_number
        if part_key and part_key in seen_parts:
            idx = seen_parts[part_key]
            unique_components[idx]["quantity"] = int(unique_components[idx].get("quantity", 1)) + 1
            continue

        if "quantity" not in comp:
            comp["quantity"] = 1

        if part_key:
            seen_parts[part_key] = len(unique_components)
        unique_components.append(comp)

    data["components"] = unique_components

    return CircuitJSON(**data)

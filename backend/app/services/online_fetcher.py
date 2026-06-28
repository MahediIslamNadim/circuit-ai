"""Online Component Fetcher — Real distributor data from Octopart/LCSC.

Fetches live component data from online sources when local cache + AI both fail.
Falls back to alternative suggestion when the part is discontinued or unavailable.

Resolution order:
  1. Octopart API (free tier, no key needed for basic search)
  2. LCSC / JLCEDA (for generic passives & common parts)
  3. Alternative suggestion engine (same category/specs from local DB)
"""
import os
import json
import re
import asyncio
import aiohttp
from typing import Optional

# ---------------------------------------------------------------------------
# Octopart (free tier — API key optional for read-only search)
# ---------------------------------------------------------------------------
_OCTOPART_API_KEY = os.getenv("OCTOPART_API_KEY", "")


async def _search_octopart(part_number: str) -> Optional[dict]:
    """Search Octopart for a part number. Returns normalized record or None."""
    if not _OCTOPART_API_KEY:
        return await _scrape_octopart(part_number)
    try:
        payload = {
            "query": part_number,
            "limit": 3,
            "include": ["specs", "datasheets", "descriptions"],
        }
        params = {"apikey": _OCTOPART_API_KEY}
        async with aiohttp.ClientSession() as sess:
            async with sess.post(
                "https://octopart.com/api/v4/parts/search",
                params=params,
                json=payload,
                headers={"User-Agent": "CircuitAI/1.0"},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                hits = data.get("results", [])
                if not hits:
                    return None
                item = hits[0]
                return _normalize_octopart(item)
    except Exception:
        return None


def _normalize_octopart(item: dict) -> dict:
    """Normalize an Octopart item into our component record shape."""
    specs = item.get("specs") or {}
    desc_list = item.get("descriptions") or []
    description = desc_list[0].get("value", "") if desc_list else ""
    datasheet = ""
    for ds in item.get("datasheets") or []:
        if ds.get("url"):
            datasheet = ds["url"]
            break

    voltage_min = _extract_voltage_min(specs)
    voltage_max = _extract_voltage_max(specs)
    current_max = _extract_current(specs)
    temp_min, temp_max = _extract_temp_range(specs)

    return {
        "found": True,
        "part_number": item.get("mpn", ""),
        "manufacturer": item.get("manufacturer", {}).get("name", ""),
        "category": _categorize(specs, description),
        "package": specs.get("case_package", {}).get("value", ""),
        "footprint": specs.get("case_package", {}).get("value", ""),
        "voltage_min": voltage_min,
        "voltage_max": voltage_max,
        "current_max": current_max,
        "temp_min": temp_min,
        "temp_max": temp_max,
        "pins": _extract_pin_count(specs),
        "datasheet_url": datasheet,
        "description": description,
        "specs": specs,
        "pinout": [],
        "alternatives": _extract_alternatives(item),
        "price": _extract_price(item),
        "stock": _extract_stock(item),
        "source": "online",
    }


async def _scrape_octopart(part_number: str) -> Optional[dict]:
    """Fallback: scrape Octopart search page (no API key needed)."""
    try:
        url = f"https://octopart.com/search?q={part_number}"
        headers = {"User-Agent": "Mozilla/5.0"}
        async with aiohttp.ClientSession() as sess:
            async with sess.get(
                url, headers=headers, timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                if resp.status != 200:
                    return None
                html = await resp.text()
                # Try to extract JSON-LD or meta data
                m = re.search(r'"mpn"\s*:\s*"([^"]+)"', html)
                if not m:
                    return None
                manufacturer = ""
                mm = re.search(r'"manufacturer"\s*:\s*"([^"]+)"', html)
                if mm:
                    manufacturer = mm.group(1)
                return {
                    "found": True,
                    "part_number": m.group(1),
                    "manufacturer": manufacturer,
                    "category": "other",
                    "package": "",
                    "footprint": "",
                    "voltage_min": None,
                    "voltage_max": None,
                    "current_max": None,
                    "temp_min": None,
                    "temp_max": None,
                    "pins": None,
                    "datasheet_url": "",
                    "description": f"{part_number} — found via Octopart search",
                    "specs": {},
                    "pinout": [],
                    "alternatives": [],
                    "price": 0.0,
                    "stock": 0,
                    "source": "online",
                }
    except Exception:
        return None


# ---------------------------------------------------------------------------
# LCSC (JLCEDA) — free, no key, for generic passives & common parts
# ---------------------------------------------------------------------------
async def _search_lcsc(part_number: str) -> Optional[dict]:
    """Search LCSC for component data. No API key needed."""
    try:
        url = f"https://www.lcsc.com/api/search/global_search?keyword={part_number}"
        headers = {"User-Agent": "Mozilla/5.0"}
        async with aiohttp.ClientSession() as sess:
            async with sess.get(
                url, headers=headers, timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                results = data.get("result", [])
                if not results:
                    return None
                item = results[0]
                return {
                    "found": True,
                    "part_number": item.get("number", part_number),
                    "manufacturer": item.get("brand", {}).get("name", ""),
                    "category": _lcsc_category(item.get("category", "")),
                    "package": item.get("package", ""),
                    "footprint": item.get("package", ""),
                    "voltage_min": None,
                    "voltage_max": _lcsc_num(item.get("voltage")),
                    "current_max": _lcsc_num(item.get("current")),
                    "temp_min": None,
                    "temp_max": None,
                    "pins": None,
                    "datasheet_url": item.get("datasheet", ""),
                    "description": item.get("description", ""),
                    "specs": item.get("attributes", {}),
                    "pinout": [],
                    "alternatives": [],
                    "price": _lcsc_num(item.get("price")),
                    "stock": int(item.get("stock", 0)),
                    "source": "online",
                }
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Alternative Suggestion Engine — find pin/spec-compatible replacements
# ---------------------------------------------------------------------------
def find_alternatives(
    part_number: str,
    category: Optional[str] = None,
    voltage_max: Optional[float] = None,
    current_max: Optional[float] = None,
    package: Optional[str] = None,
    limit: int = 5,
) -> list[dict]:
    """Find alternative components from local DB matching similar specs."""
    from db import get_db

    conn = get_db()
    conditions = ["part_number != ?"]
    params: list = [part_number]

    if category:
        conditions.append("category = ?")
        params.append(category)
    if voltage_max is not None:
        conditions.append("voltage_max >= ?")
        params.append(voltage_max)
    if current_max is not None:
        conditions.append("current_max >= ?")
        params.append(current_max)
    if package:
        conditions.append("package LIKE ?")
        params.append(f"%{package}%")

    where = " AND ".join(conditions)
    query = f"SELECT * FROM components WHERE {where} ORDER BY price ASC LIMIT ?"
    params.append(limit)

    rows = conn.execute(query, params).fetchall()
    alternatives = []
    for row in rows:
        d = dict(row)
        score = _similarity_score(d, category, voltage_max, current_max, package)
        alternatives.append({**d, "alt_score": score})

    alternatives.sort(key=lambda x: x.get("alt_score", 0), reverse=True)
    return alternatives


def _similarity_score(
    comp: dict,
    category: Optional[str],
    voltage_max: Optional[float],
    current_max: Optional[float],
    package: Optional[str],
) -> float:
    """Score how similar a component is (higher = better alternative)."""
    score = 0.0
    if category and comp.get("category") == category:
        score += 40.0
    if voltage_max is not None and comp.get("voltage_max"):
        if comp["voltage_max"] >= voltage_max:
            score += 20.0
        else:
            score -= 10.0
    if current_max is not None and comp.get("current_max"):
        if comp["current_max"] >= current_max:
            score += 20.0
        else:
            score -= 10.0
    if package and comp.get("package"):
        if package.lower() in comp["package"].lower():
            score += 15.0
    # Prefer in-stock items
    if comp.get("stock", 0) > 0:
        score += 5.0
    return score


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _extract_voltage_min(specs: dict) -> Optional[float]:
    for key in ("voltage_rating", "voltage_rated", "supply_voltage"):
        v = specs.get(key, {}).get("value")
        if v:
            nums = re.findall(r"[\d.]+", str(v))
            if nums:
                return float(nums[0])
    return None


def _extract_voltage_max(specs: dict) -> Optional[float]:
    v = _extract_voltage_min(specs)
    return v


def _extract_current(specs: dict) -> Optional[float]:
    for key in ("current_rating", "current_rated", "output_current"):
        v = specs.get(key, {}).get("value")
        if v:
            nums = re.findall(r"[\d.]+", str(v))
            if nums:
                val = float(nums[0])
                if "ma" in str(v).lower():
                    val /= 1000.0
                return val
    return None


def _extract_temp_range(specs: dict) -> tuple:
    for key in ("operating_temperature", "temperature_range"):
        v = specs.get(key, {}).get("value")
        if v:
            nums = re.findall(r"-?[\d.]+", str(v))
            if len(nums) >= 2:
                return float(nums[0]), float(nums[1])
    return None, None


def _extract_pin_count(specs: dict) -> Optional[int]:
    for key in ("pin_count", "number_of_pins", "pins"):
        v = specs.get(key, {}).get("value")
        if v:
            nums = re.findall(r"\d+", str(v))
            if nums:
                return int(nums[0])
    return None


def _extract_price(item: dict) -> float:
    offers = item.get("offers") or []
    for o in offers:
        prices = o.get("prices") or []
        for p in prices:
            if p.get("price"):
                try:
                    return float(p["price"])
                except (ValueError, TypeError):
                    pass
    return 0.0


def _extract_stock(item: dict) -> int:
    offers = item.get("offers") or []
    for o in offers:
        qty = o.get("in_stock_quantity", 0)
        if qty:
            return int(qty)
    return 0


def _extract_alternatives(item: dict) -> list[str]:
    alts = item.get("similar_parts") or []
    return [a.get("mpn", "") for a in alts if a.get("mpn")]


def _categorize(specs: dict, description: str) -> str:
    desc = (description or "").lower()
    combined = " ".join(str(v.get("value", "")).lower() for v in (specs or {}).values())
    text = desc + " " + combined
    if any(k in text for k in ("microcontroller", "mcu", "arm", "avr", "esp", "stm32", "pic")):
        return "mcu"
    if any(k in text for k in ("imu", "gyroscope", "accelerometer", "6-axis", "9-axis", "9-dof")):
        return "imu"
    if any(k in text for k in ("barometer", "pressure sensor", "altimeter")):
        return "barometer"
    if any(k in text for k in ("gps", "gnss", "glonass", "galileo")):
        return "gps"
    if any(k in text for k in ("magnetometer", "compass", "3-axis magnetic")):
        return "magnetometer"
    if any(k in text for k in ("regulator", "ldo", "buck", "boost", "dc-dc")):
        return "regulator"
    if any(k in text for k in ("capacitor", "ceramic", "electrolytic", "uf", "nf ")):
        return "capacitor"
    if any(k in text for k in ("resistor", "ohm", "kω", "mω")):
        return "resistor"
    if any(k in text for k in ("diode", "schottky", "zener", "rectifier")):
        return "diode"
    if any(k in text for k in ("led", "light emitting")):
        return "led"
    if any(k in text for k in ("mosfet", "fet", "transistor")):
        return "mosfet"
    if any(k in text for k in ("connector", "usb", "header", "jst", "molex")):
        return "connector"
    if any(k in text for k in ("crystal", "oscillator", "resonator", "mhz")):
        return "crystal"
    if any(k in text for k in ("radio", "wifi", "ble", "bluetooth", "lora", "nrf")):
        return "radio"
    if any(k in text for k in ("motor driver", "h-bridge", "esc", "drv8833", "tb6612")):
        return "motor_driver"
    if any(k in text for k in ("flash", "storage", "sd card", "eeprom")):
        return "storage"
    if any(k in text for k in ("level shifter", "txb0104", "bss138")):
        return "level_shifter"
    if any(k in text for k in ("current sensor", "acs712", "ina219")):
        return "current_sensor"
    if any(k in text for k in ("buzzer", "speaker")):
        return "buzzer"
    if any(k in text for k in ("sensor", "temperature", "humidity")):
        return "sensor"
    return "ic"


def _lcsc_category(raw: str) -> str:
    raw = raw.lower()
    if "resistor" in raw:
        return "resistor"
    if "capacitor" in raw:
        return "capacitor"
    if "diode" in raw:
        return "diode"
    if "led" in raw:
        return "led"
    if "transistor" in raw or "mosfet" in raw:
        return "mosfet"
    if "crystal" in raw or "oscillator" in raw:
        return "crystal"
    if "connector" in raw:
        return "connector"
    if "inductor" in raw:
        return "other"
    return "ic"


def _lcsc_num(val) -> Optional[float]:
    if val is None:
        return None
    nums = re.findall(r"[\d.]+", str(val))
    if nums:
        return float(nums[0])
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
async def fetch_online(part_number: str) -> Optional[dict]:
    """Try online sources (Octopart → LCSC) to resolve a part number."""
    # 1) Octopart
    result = await _search_octopart(part_number)
    if result and result.get("found"):
        return result

    # 2) LCSC (good for generic passives)
    result = await _search_lcsc(part_number)
    if result and result.get("found"):
        return result

    return None

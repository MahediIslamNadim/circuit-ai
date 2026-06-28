"""Smart Component Resolution System — cache → AI → online → alternative.

Resolution chain:
  1. Local DB cache (instant repeat lookups)
  2. AI provider (OpenRouter / any LLM) — for unknown parts.
  3. Online distributors (Octopart, LCSC) — real manufacturer data.
  4. Alternative suggestion — same spec, package, voltage from local DB.
  5. Offline fallback — deterministic catalog so the endpoint never hard-fails.

Successful fetches are written back into the components table, so the
searchable component library grows as users explore new parts.
"""
import os
import json
import asyncio
from typing import Optional

# Columns that live directly on the `components` table.
_DB_COLUMNS = (
    "part_number", "manufacturer", "category", "package",
    "voltage_min", "voltage_max", "current_max", "footprint",
    "datasheet_url", "description", "specs", "aliases", "price", "stock",
)

_FETCH_PROMPT = """You are a senior electronics component engineer with full \
knowledge of manufacturer datasheets. Given a part number, return ONLY a JSON \
object describing it. Use real datasheet values; never invent a part that does \
not exist — if you are unsure, set "found" to false.

Return exactly this shape:
{
  "found": true,
  "part_number": "canonical part number",
  "manufacturer": "manufacturer name",
  "category": "mcu|imu|barometer|gps|magnetometer|regulator|capacitor|resistor|diode|crystal|connector|led|esc|motor_driver|sensor|mosfet|radio|ic|other",
  "package": "e.g. LQFP-64",
  "footprint": "e.g. LQFP-64",
  "voltage_min": 0.0,
  "voltage_max": 0.0,
  "current_max_mA": 0.0,
  "datasheet_url": "best-known datasheet URL or empty string",
  "description": "one concise sentence",
  "specs": {"key": "value"},
  "pinout": [{"pin": "1", "name": "VDD", "type": "power|input|output|io|passive"}],
  "alternatives": ["pin/function compatible part numbers"],
  "estimated_price_usd": 0.0
}"""


def _get_conn():
    # Imported lazily so this module has no import-time dependency on the db pkg.
    from db import get_db
    return get_db()


def _row_to_dict(row) -> dict:
    d = dict(row)
    if isinstance(d.get("specs"), str):
        try:
            d["specs"] = json.loads(d["specs"])
        except (json.JSONDecodeError, TypeError):
            pass
    # Cached/seeded rows often have no pinout — attach one from the offline catalog so
    # the schematic-symbol preview always has real (or sensibly defaulted) pins.
    specs = d.get("specs") if isinstance(d.get("specs"), dict) else {}
    if not d.get("pinout") and not specs.get("pinout"):
        try:
            from app.services import offline_catalog
            d["pinout"] = offline_catalog.pinout_for(d.get("part_number", ""), d.get("category"), d.get("package"))
        except Exception:
            pass
    return d


def get_cached(part_number: str) -> Optional[dict]:
    """Return a cached component row (exact or alias match), or None."""
    conn = _get_conn()
    row = conn.execute(
        "SELECT * FROM components WHERE part_number = ? COLLATE NOCASE",
        (part_number,),
    ).fetchone()
    if not row:
        row = conn.execute(
            "SELECT * FROM components WHERE aliases LIKE ?",
            (f"%{part_number}%",),
        ).fetchone()
    return _row_to_dict(row) if row else None


def _upsert(record: dict) -> None:
    """Insert or update a component record, keyed on part_number."""
    conn = _get_conn()
    data = {k: record.get(k) for k in _DB_COLUMNS}
    data["part_number"] = record["part_number"]
    if isinstance(data.get("specs"), (dict, list)):
        data["specs"] = json.dumps(data["specs"])
    cols = [k for k in _DB_COLUMNS if data.get(k) is not None]
    placeholders = ", ".join("?" for _ in cols)
    updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c != "part_number")
    conn.execute(
        f"INSERT INTO components ({', '.join(cols)}) VALUES ({placeholders}) "
        f"ON CONFLICT(part_number) DO UPDATE SET {updates}",
        [data[c] for c in cols],
    )
    conn.commit()


def _offline_record(part_number: str) -> dict:
    """Build a record from the offline datasheet catalog (no network)."""
    from app.services import offline_catalog
    from app.services.ai_service import PART_ROLES, COMPONENT_LOOKUP

    # 1) Rich offline catalog: known parts (with pinouts) + passive value synthesis.
    rec = offline_catalog.lookup(part_number)
    if rec:
        return rec

    # 2) Last resort: a role string from the lookup tables, else a generic part so the
    #    fetcher still returns something usable instead of an empty card.
    key = part_number.strip()
    lk = key.lower().replace(" ", "")
    resolved = COMPONENT_LOOKUP.get(lk, key)
    role = PART_ROLES.get(resolved) or PART_ROLES.get(resolved.upper()) or ""
    return {
        "found": bool(role),
        "part_number": resolved,
        "manufacturer": "",
        "category": "other",
        "package": "",
        "footprint": "",
        "voltage_min": None,
        "voltage_max": None,
        "current_max": None,
        "datasheet_url": "",
        "description": role or f"{resolved} — no datasheet on record; try fetching online.",
        "specs": {},
        "pinout": offline_catalog._default_pinout("other", ""),
        "alternatives": [],
        "price": 0.0,
        "stock": 0,
        "source": "offline",
    }


def _normalize_ai(raw: dict) -> dict:
    """Map the AI JSON shape onto our DB/record shape."""
    specs = raw.get("specs") or {}
    # Carry pinout/alternatives inside specs so they survive in the DB.
    if raw.get("pinout"):
        specs["pinout"] = raw["pinout"]
    if raw.get("alternatives"):
        specs["alternatives"] = raw["alternatives"]
    cur = raw.get("current_max_mA")
    return {
        "found": bool(raw.get("found", True)),
        "part_number": raw.get("part_number", "").strip(),
        "manufacturer": raw.get("manufacturer", ""),
        "category": raw.get("category", "other"),
        "package": raw.get("package", ""),
        "footprint": raw.get("footprint", raw.get("package", "")),
        "voltage_min": raw.get("voltage_min"),
        "voltage_max": raw.get("voltage_max"),
        "current_max": float(cur) if isinstance(cur, (int, float)) else None,
        "datasheet_url": raw.get("datasheet_url", ""),
        "description": raw.get("description", ""),
        "specs": specs,
        "pinout": raw.get("pinout", []),
        "alternatives": raw.get("alternatives", []),
        "price": float(raw.get("estimated_price_usd") or 0.0),
        "stock": 0,
        "source": "ai",
    }


async def _fetch_ai(part_number: str) -> Optional[dict]:
    """Query the LLM for component data. Returns None if unavailable/failed."""
    if not os.getenv("OPENAI_API_KEY"):
        return None
    try:
        from app.services.ai_service import call_llm_with_retry

        raw_text = await call_llm_with_retry(
            messages=[
                {"role": "system", "content": _FETCH_PROMPT},
                {"role": "user", "content": f"Part number: {part_number}"},
            ],
            temperature=0.1,
        )
        raw = json.loads(raw_text)
        normalized = _normalize_ai(raw)
        if not normalized["part_number"]:
            normalized["part_number"] = part_number.strip()
        return normalized
    except (RuntimeError, json.JSONDecodeError, KeyError, Exception):
        return None


async def _fetch_online(part_number: str) -> Optional[dict]:
    """Fetch from online distributors (Octopart, LCSC). Returns None if all fail."""
    try:
        from app.services.online_fetcher import fetch_online
        return await fetch_online(part_number)
    except Exception:
        return None


def _find_local_alternatives(
    part_number: str,
    category: Optional[str] = None,
    voltage_max: Optional[float] = None,
    current_max: Optional[float] = None,
    package: Optional[str] = None,
    limit: int = 5,
) -> list[dict]:
    """Find alternative components from local DB matching similar specs."""
    try:
        from app.services.online_fetcher import find_alternatives
        return find_alternatives(part_number, category, voltage_max, current_max, package, limit)
    except Exception:
        return []


def _build_not_found_response(part_number: str, category: Optional[str] = None) -> dict:
    """Build a 'not found' response with alternative suggestions from local DB."""
    alternatives = _find_local_alternatives(part_number, category=category)
    alt_message = ""
    if alternatives:
        alt_parts = [a.get("part_number", "?") for a in alternatives[:3]]
        alt_message = f" Try these alternatives: {', '.join(alt_parts)}"

    return {
        "found": False,
        "part_number": part_number,
        "manufacturer": "",
        "category": category or "other",
        "package": "",
        "footprint": "",
        "voltage_min": None,
        "voltage_max": None,
        "current_max": None,
        "datasheet_url": "",
        "description": f"{part_number} — not found in any source.{alt_message}",
        "specs": {},
        "pinout": [],
        "alternatives": [a.get("part_number", "?") for a in alternatives],
        "price": 0.0,
        "stock": 0,
        "source": "not_found",
    }


async def fetch_component(part_number: str, force_refresh: bool = False) -> dict:
    """Fetch enriched data for a part number using the full resolution chain.

    Chain: cache → AI → online (Octopart/LCSC) → local alternative → offline fallback.
    Always returns a record (never raises past validation).
    """
    part_number = (part_number or "").strip()
    if not part_number:
        raise ValueError("part_number is required")

    # 1) Local cache (instant, unless force_refresh)
    if not force_refresh:
        cached = get_cached(part_number)
        if cached:
            cached["source"] = "cache"
            cached["found"] = True
            return cached

    # 2) AI provider (if key configured)
    ai = await _fetch_ai(part_number)
    if ai and ai.get("found"):
        try:
            _upsert(ai)
        except Exception:
            pass  # caching is best-effort; never fail the request on it
        return ai

    # 3) Online distributors (Octopart / LCSC)
    online = await _fetch_online(part_number)
    if online and online.get("found"):
        try:
            _upsert(online)
        except Exception:
            pass
        return online

    # 4) Try AI result even if "found=False" — maybe the AI had partial info
    if ai and ai.get("category") != "other":
        return ai

    # 5) Alternative suggestion (different component, same specs)
    # Determine category from whatever data we have (AI, online, or offline fallback)
    cat = None
    if ai and ai.get("category"):
        cat = ai["category"]
    elif online and online.get("category"):
        cat = online["category"]
    else:
        # Build offline record to get category for alternative search
        _offline = _offline_record(part_number)
        cat = _offline.get("category")
    # Try with category first, then without for broader matches
    alternatives = _find_local_alternatives(part_number, category=cat)
    if not alternatives:
        alternatives = _find_local_alternatives(part_number)
    if alternatives:
        best = alternatives[0]
        best["source"] = "alternative"
        best["description"] = (
            f"{part_number} not found — suggested alternative: {best.get('part_number')} "
            f"(by {best.get('manufacturer', 'unknown')})"
        )
        best["alternatives"] = [a.get("part_number", "?") for a in alternatives[1:4]]
        best["found"] = True
        return best

    # 6) Offline fallback (deterministic catalog)
    offline = _offline_record(part_number)
    if offline.get("found"):
        return offline

    # 7) Full not-found response with any partial alternatives
    return _build_not_found_response(part_number, category=None)


async def fetch_many(part_numbers: list[str], force_refresh: bool = False) -> list[dict]:
    """Fetch several components concurrently."""
    tasks = [fetch_component(pn, force_refresh) for pn in part_numbers]
    return await asyncio.gather(*tasks)


async def resolve_component(part_number: str) -> dict:
    """High-level resolution: full chain with explicit resolution method.

    Returns a dict with:
      - component: the best available component data
      - resolution_method: which step succeeded ("cache", "ai", "online", "alternative", "offline", "not_found")
      - alternatives: list of alternative parts (if any)
    """
    part_number = (part_number or "").strip()
    if not part_number:
        raise ValueError("part_number is required")

    # Try full chain
    result = await fetch_component(part_number, force_refresh=True)

    source = result.get("source", "unknown")
    if source == "cache":
        resolution_method = "cache"
    elif source == "ai":
        resolution_method = "ai"
    elif source == "online":
        resolution_method = "online"
    elif source == "alternative":
        resolution_method = "alternative"
    elif source == "offline":
        resolution_method = "offline"
    else:
        resolution_method = "not_found"

    # If not found, try harder: purely local DB alternative search
    if resolution_method == "not_found":
        alts = _find_local_alternatives(part_number, limit=10)
        if alts:
            result = {
                **result,
                "part_number": alts[0].get("part_number", part_number),
                "manufacturer": alts[0].get("manufacturer", ""),
                "category": alts[0].get("category", "other"),
                "description": f"{part_number} discontinued — best alternative: {alts[0].get('part_number')}",
                "alternatives": [a.get("part_number") for a in alts],
            }
            resolution_method = "alternative"
            result["found"] = True

    return {
        "component": result,
        "resolution_method": resolution_method,
        "alternatives": result.get("alternatives", []),
    }

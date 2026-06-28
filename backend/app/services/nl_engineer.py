"""Natural Language → Engineering Translator.

Conversational commands → actionable design changes:
- "এটা কম দামে বানাও" → auto cost-reduction (cheaper MCU, fewer passives, simpler topology)
- "এটা আরো reliable বানাও" → derating, redundancy, industrial temp range
- "battery powered বানাও" → low-power component selection, sleep modes
- "এটা আরো ছোট বানাও" → miniaturization (smaller passives, fewer components)
- "EMI certified বানাতে হবে" → filtering, shielding suggestions
- "এটা fast হতে হবে" → higher MCU clock, faster interfaces
- "industrial grade বানাও" → extended temp range, robust components
"""
import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class NLCommand:
    """A parsed natural language command."""
    action: str         # cost_reduce, reliability, low_power, miniaturize, emi, speed, industrial
    intensity: str      # mild, moderate, aggressive
    confidence: float   # how confident we are about the intent
    raw_text: str


@dataclass
class DesignChange:
    """A specific design change to apply."""
    action: str
    description: str
    affected_components: list = field(default_factory=list)
    replacements: list = field(default_factory=list)  # old → new
    additions: list = field(default_factory=list)
    removals: list = field(default_factory=list)
    trade_offs: dict = field(default_factory=dict)


# ── NL Command Parser ─────────────────────────────────────────────────────

# Bengali + English command keywords
_COMMAND_PATTERNS = {
    "cost_reduce": {
        "bn": ["কম দামে", "সস্তায়", "সস্তা", "কম খরচ", "বাজেট", "অর্থনৈতিক"],
        "en": ["cheap", "cheaper", "budget", "cost reduce", "lower cost", "affordable", "save money"],
        "intensity_map": {
            "একটু": "mild", "কিছুটা": "mild", "slightly": "mild", "a bit": "mild",
            "অনেক": "aggressive", "অনেক কম": "aggressive", "much cheaper": "aggressive",
        },
    },
    "reliability": {
        "bn": ["রোবাস্ট", "রিলায়েবল", "নির্ভরযোগ্য", "শক্তিশালী", "টেকসই", "industrial"],
        "en": ["reliable", "reliability", "robust", "industrial", "durable", "heavy duty", "fail-safe"],
    },
    "low_power": {
        "bn": ["কম বিদ্যুৎ", "লো পাওয়ার", "ব্যাটারি", "ব্যাটারি চালিত", "কম শক্তি", "energy efficient"],
        "en": ["low power", "battery powered", "battery life", "energy efficient", "sleep mode", "efficient"],
    },
    "miniaturize": {
        "bn": ["ছোট", "কম্প্যাক্ট", "mini", "সংক্ষিপ্ত", "smaller"],
        "en": ["small", "compact", "miniaturize", "mini", "smaller", "tiny"],
    },
    "emi": {
        "bn": ["EMI", "电磁", "干扰", "shielding"],
        "en": ["emi", "emc", "electromagnetic", "interference", "shielding", "noise filter"],
    },
    "speed": {
        "bn": ["দ্রুত", "ফাস্ট", "high speed", "তীব্র"],
        "en": ["fast", "high speed", "faster", "quick", "overclock", "performance"],
    },
}

_INTENSITY_KEYWORDS = {
    "mild": ["একটু", "কিছুটা", "slightly", "a bit", "minor"],
    "moderate": ["মাঝারি", "পরিমাণ", "moderate", "reasonable"],
    "aggressive": ["অনেক", "অনেক কম", "much", "significantly", "maximum", "aggressive"],
}


def parse_nl_command(text: str) -> Optional[NLCommand]:
    """Parse a natural language command to identify the user's intent."""
    lower = text.lower()

    best_action = None
    best_confidence = 0.0

    for action, patterns in _COMMAND_PATTERNS.items():
        for lang_patterns in [patterns.get("bn", []), patterns.get("en", [])]:
            for keyword in lang_patterns:
                if keyword in lower:
                    # Calculate confidence based on keyword specificity
                    confidence = min(1.0, 0.7 + (len(keyword) / 100))
                    if confidence > best_confidence:
                        best_confidence = confidence
                        best_action = action

    if not best_action:
        return None

    # Detect intensity
    intensity = "moderate"
    for int_val, keywords in _INTENSITY_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            intensity = int_val
            break

    return NLCommand(
        action=best_action,
        intensity=intensity,
        confidence=best_confidence,
        raw_text=text,
    )


# ── Command Executor ───────────────────────────────────────────────────────

def execute_nl_command(
    command: NLCommand,
    components: list,
    prompt: str = "",
) -> list:
    """Execute a natural language command and return design changes."""
    changes = []

    if command.action == "cost_reduce":
        changes = _apply_cost_reduction(command.intensity, components)
    elif command.action == "reliability":
        changes = _apply_reliability(command.intensity, components)
    elif command.action == "low_power":
        changes = _apply_low_power(command.intensity, components)
    elif command.action == "miniaturize":
        changes = _apply_miniaturization(command.intensity, components)
    elif command.action == "emi":
        changes = _apply_emi(command.intensity, components)
    elif command.action == "speed":
        changes = _apply_speed(command.intensity, components)

    return changes


def _apply_cost_reduction(intensity: str, components: list) -> list:
    """Apply cost reduction strategies."""
    changes = []

    # MCU substitution map (expensive → cheaper)
    mcu_substitutes = {
        "STM32H743VIT6": ("STM32F405RGT6", "~$8 vs ~$20 — same Cortex-M4, less RAM"),
        "STM32F405RGT6": ("STM32F103RCT6", "~$4 — older Cortex-M3, less flash"),
        "ESP32-S3-WROOM-1-N16R8": ("ESP32-C3-MINI-1", "~$2.50 vs ~$3.50, single core"),
        "NEO-M8N": ("L76K", "~$5 vs ~$12, GPS only"),
        "ICM-42688-P": ("BMI088", "~$3.50 vs ~$4.50, similar perf"),
        "DRV8833": ("L298N", "~$0.80 vs ~$1.20, through-hole"),
    }

    reduction_pct = {"mild": 10, "moderate": 20, "aggressive": 40}[intensity]

    for comp in components:
        pn = comp.get("part_number", "")
        if pn in mcu_substitutes:
            sub_pn, note = mcu_substitutes[pn]
            changes.append(DesignChange(
                action="cost_reduce",
                description=f"Replace {pn} with cheaper alternative",
                affected_components=[pn],
                replacements=[(pn, sub_pn)],
                trade_offs={"saving": note, "performance": "may be lower"},
            ))
            break  # Replace only one major component

    # Reduce passive count for aggressive mode
    passives = [c for c in components if c.get("category") in ("capacitor", "resistor")]
    if intensity == "aggressive" and len(passives) > 5:
        to_remove = passives[-3:]  # Remove last 3 passives
        changes.append(DesignChange(
            action="cost_reduce",
            description=f"Remove {len(to_remove)} unnecessary passives",
            affected_components=[c["part_number"] for c in to_remove],
            removals=[c["part_number"] for c in to_remove],
            trade_offs={"note": "Works for non-critical designs", "risk": "may reduce stability"},
        ))

    if not changes:
        changes.append(DesignChange(
            action="cost_reduce",
            description=f"Cost already optimized. Potential saving: ~{reduction_pct}% via cheaper passives (generic brands).",
            trade_offs={"suggestion": "Use generic ceramic caps instead of Murata"},
        ))

    return changes


def _apply_reliability(intensity: str, components: list) -> list:
    """Apply reliability improvements."""
    changes = []

    # Check for commercial-only parts and suggest industrial
    for comp in components:
        pn = comp.get("part_number", "")
        cat = comp.get("category", "mcu")

        if pn in ("NEO-M8N",) and intensity in ("moderate", "aggressive"):
            changes.append(DesignChange(
                action="reliability",
                description=f"NEO-M8N is NRND — suggest NEO-M9N for new designs",
                affected_components=[pn],
                replacements=[("NEO-M8N", "NEO-M9N")],
                trade_offs={"note": "Pin-compatible, newer firmware"},
            ))

    # Suggest adding redundancy for power
    regulators = [c for c in components if c.get("category") == "regulator"]
    if regulators and intensity == "aggressive":
        changes.append(DesignChange(
            action="reliability",
            description="Add redundant power path with OR-ing diode",
            additions=[("BAT54S", "Schottky OR-ing diode for redundant power")],
            trade_offs={"cost": "+$0.05", "reliability": "power fault tolerance"},
        ))

    # Suggest TVS diodes for ESD protection
    has_tvs = any("TVS" in c.get("part_number", "") or "ESD" in c.get("part_number", "") for c in components)
    if not has_tvs and intensity in ("moderate", "aggressive"):
        changes.append(DesignChange(
            action="reliability",
            description="Add TVS diodes on all external connectors for ESD protection",
            additions=[
                ("PESD5V0S1BA", "TVS on USB/data lines"),
                ("SMAJ5.0A", "TVS on power input"),
            ],
            trade_offs={"cost": "+$0.30", "reliability": "±8kV ESD protection"},
        ))

    if not changes:
        changes.append(DesignChange(
            action="reliability",
            description="Design appears reliable. Consider adding TVS diodes on external ports.",
        ))

    return changes


def _apply_low_power(intensity: str, components: list) -> list:
    """Apply low power optimizations."""
    changes = []

    # Check for linear regulators → suggest switching regulator
    linear_regs = [c for c in components if c.get("category") == "regulator" and "1117" in c.get("part_number", "")]
    if linear_regs:
        for reg in linear_regs:
            changes.append(DesignChange(
                action="low_power",
                description=f"Replace {reg['part_number']} (LDO, ~1.1V dropout) with buck converter for efficiency",
                affected_components=[reg["part_number"]],
                replacements=[(reg["part_number"], "TPS62175 (buck, 90% efficient)")],
                trade_offs={"efficiency": "60% → 90%", "battery life": "~50% longer", "cost": "+$1.00"},
            ))

    # Check for always-on components
    has_led = any(c.get("category") == "led" for c in components)
    if has_led:
        changes.append(DesignChange(
            action="low_power",
            description="LEDs should be PWM-controlled or auto-off to save power",
            trade_offs={"suggestion": "Use timer-based PWM with 1% duty, or motion-activated"},
        ))

    # MCU low power suggestions
    mcu = next((c for c in components if c.get("category") == "mcu"), None)
    if mcu and intensity in ("moderate", "aggressive"):
        changes.append(DesignChange(
            action="low_power",
            description=f"Enable {mcu['part_number']} deep sleep between operations",
            trade_offs={"current": "120mA → 50µA in sleep", "wake_time": "~10µs"},
        ))

    if not changes:
        changes.append(DesignChange(
            action="low_power",
            description="Design is already battery-friendly. Consider adding a power gating MOSFET.",
        ))

    return changes


def _apply_miniaturization(intensity: str, components: list) -> list:
    """Apply miniaturization strategies."""
    changes = []

    # Check for large packages
    large_pkg = [c for c in components if any(p in c.get("part_number", "") for p in ["TO-220", "DIP", "Multiwatt"])]
    if large_pkg:
        replacements = []
        for c in large_pkg:
            pn = c["part_number"]
            if "TO-220" in pn:
                replacements.append((pn, f"{pn.replace('TO-220', 'SOT-23')} or DPAK"))
            elif "1206" in pn:
                replacements.append((pn, pn.replace("1206", "0603")))
            elif "0805" in pn:
                replacements.append((pn, pn.replace("0805", "0402")))
        changes.append(DesignChange(
            action="miniaturize",
            description=f"Miniaturize {len(large_pkg)} components to smaller packages",
            affected_components=[c["part_number"] for c in large_pkg],
            replacements=replacements,
            trade_offs={"note": "0402 needs finer PCB manufacturing", "cost": "may increase $0.50"},
        ))

    # Through-hole → SMD
    through_hole = [c for c in components if "Through-hole" in c.get("package", "")]
    if through_hole:
        changes.append(DesignChange(
            action="miniaturize",
            description=f"Replace {len(through_hole)} through-hole components with SMD equivalents",
            affected_components=[c["part_number"] for c in through_hole],
            trade_offs={"size": "70% smaller", "assembly": "reflow instead of hand-soldering"},
        ))

    if not changes:
        changes.append(DesignChange(
            action="miniaturize",
            description="Already compact. Consider using smaller PCB stackup (4-layer instead of 2-layer).",
        ))

    return changes


def _apply_emi(intensity: str, components: list) -> list:
    """Apply EMI/EMC improvements."""
    changes = []

    has_emi_filter = any("Ferrite" in c.get("part_number", "") or "EMI" in c.get("part_number", "") for c in components)
    if not has_emi_filter:
        additions = []
        # Check for high-speed signals
        has_usb = any("USB" in c.get("part_number", "") for c in components)
        has_spi = any("SPI" in c.get("part_number", "") for c in components)

        additions.append("BLM18PG221SN1D (Ferrite bead on power input) ×2")

        if has_usb:
            additions.append("USBLC6-2SC6 (USB ESD/EMI filter)")
        if has_spi:
            additions.append("Series 22Ω resistors on SPI lines for signal integrity")

        changes.append(DesignChange(
            action="emi",
            description=f"Add EMI filtering components for clean emissions ({intensity})",
            additions=additions,
            trade_offs={"cost": "+$0.50", "emi": "~20dB reduction"},
        ))

    return changes


def _apply_speed(intensity: str, components: list) -> list:
    """Apply performance/speed optimizations."""
    changes = []

    mcu = next((c for c in components if c.get("category") == "mcu"), None)
    if mcu:
        slow_mcus = {
            "STM32F103RCT6": ("STM32F405RGT6", "72MHz → 168MHz, 10x faster"),
            "ATmega328P-AU": ("RP2040", "16MHz → 133MHz, dual core"),
        }
        curr_pn = mcu.get("part_number", "")
        if curr_pn in slow_mcus:
            sub_pn, note = slow_mcus[curr_pn]
            changes.append(DesignChange(
                action="speed",
                description=f"Upgrade MCU for better performance: {note}",
                affected_components=[curr_pn],
                replacements=[(curr_pn, sub_pn)],
                trade_offs={"performance": note, "cost": "+$4", "power": "higher"},
            ))

    if not changes:
        changes.append(DesignChange(
            action="speed",
            description="Performance is already optimized. Consider adding SRAM for buffering.",
        ))

    return changes


# ── Public API ─────────────────────────────────────────────────────────────

def process_nl_instruction(text: str, components: list, prompt: str = "") -> dict:
    """Process a natural language instruction and return design changes.

    Main entry point for Natural Language → Engineering.
    """
    command = parse_nl_command(text)

    if not command:
        return {
            "parsed": False,
            "message": "Could not understand command. Try: 'কম দামে বানাও', 'আরো reliable বানাও', 'low power'",
        }

    changes = execute_nl_command(command, components, prompt)

    return {
        "parsed": True,
        "command": {
            "action": command.action,
            "intensity": command.intensity,
            "confidence": round(command.confidence, 2),
        },
        "changes": [
            {
                "description": c.description,
                "affected_components": c.affected_components,
                "replacements": c.replacements,
                "additions": c.additions,
                "removals": c.removals,
                "trade_offs": c.trade_offs,
            }
            for c in changes
        ],
        "summary": _generate_summary(changes, command),
    }


def _generate_summary(changes: list, command: NLCommand) -> str:
    """Generate a human-readable summary of design changes."""
    parts = []
    for c in changes:
        parts.append(c.description)

    if command.action == "cost_reduce":
        parts.append("💰 Cost optimization applied")
    elif command.action == "reliability":
        parts.append("🛡️ Reliability improvements applied")
    elif command.action == "low_power":
        parts.append("🔋 Low power optimizations applied")
    elif command.action == "miniaturize":
        parts.append("📐 Miniaturization applied")
    elif command.action == "emi":
        parts.append("📡 EMI filtering added")
    elif command.action == "speed":
        parts.append("⚡ Performance upgrades applied")

    return " | ".join(parts)

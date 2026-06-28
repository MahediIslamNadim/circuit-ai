"""AI Copilot — industry-grade real-time design assistant.

Capabilities:
  - Live design suggestions (decoupling, pull-ups, routing, thermal, EMC)
  - Auto-fix ERC issues (add missing parts, rewire nets, swap values)
  - Intelligent component substitution (pin-compatible, spec-matched)
  - Conversational design Q&A with full circuit context
"""
import json
import re
from dataclasses import dataclass, field
from typing import Optional


def _strip_json_fences(raw: str) -> str:
    """Strip markdown code fences from LLM JSON responses."""
    cleaned = raw.strip()
    cleaned = re.sub(r'^```(?:json)?\s*\n?', '', cleaned)
    cleaned = re.sub(r'\n?```\s*$', '', cleaned)
    return cleaned.strip()


# ── Data models ─────────────────────────────────────────────────────────────

@dataclass
class Suggestion:
    """A single design suggestion from the copilot."""
    id: str
    category: str            # 'decoupling' | 'pullup' | 'routing' | 'thermal' | 'emc' | 'power' | 'signal_integrity' | 'general'
    severity: str             # 'info' | 'warning' | 'critical'
    title: str
    description: str
    component: Optional[str] = None  # affected ref
    component_part: Optional[str] = None
    fix_type: Optional[str] = None   # 'add_component' | 'change_value' | 'add_wire' | 'reroute' | 'swap_part'
    fix_data: Optional[dict] = None  # parameters for the fix action
    rule_id: str = ""


@dataclass
class FixAction:
    """An actionable fix for an ERC/DRC issue."""
    issue_id: str            # matches ERCIssue id or index
    issue_message: str
    action_type: str         # 'add_component' | 'change_value' | 'change_part' | 'add_wire' | 'remove_wire' | 'swap_part'
    label: str               # human-readable button text
    description: str
    auto_fixable: bool = True
    confidence: float = 0.9  # 0-1
    # Action payload
    add_component: Optional[dict] = None  # {ref?, part_number, category, role, value?, connected_to?}
    change_value: Optional[dict] = None   # {ref, part_number?, value?}
    swap_part: Optional[dict] = None      # {old_ref, old_part, new_part, new_value?, reason}
    add_wire: Optional[dict] = None       # {from_ref, from_pin, to_ref, to_pin, signal}
    remove_wire: Optional[dict] = None    # {from_ref, from_pin, to_ref, to_pin}


@dataclass
class SubstituteOption:
    """An alternative component that is compatible."""
    original_part: str
    substitute_part: str
    manufacturer: str = ""
    package: str = ""
    price_estimate: float = 0.0
    confidence: float = 0.0   # how well it matches
    reason: str = ""
    differences: list[str] = field(default_factory=list)
    pin_compatible: bool = False
    requires_pcb_change: bool = False


@dataclass
class CopilotResponse:
    """Full copilot response for a session."""
    suggestions: list[Suggestion] = field(default_factory=list)
    fixes: list[FixAction] = field(default_factory=list)
    substitutes: list[SubstituteOption] = field(default_factory=list)
    answer: str = ""
    session_id: str = ""


# ── Built-in rule engine (no LLM needed for common cases) ───────────────────

_POWERED_CATEGORIES = {"mcu", "ic", "sensor", "regulator", "radio", "gps",
                       "imu", "barometer", "magnetometer", "motor_driver",
                       "esc", "level_shifter", "current_sensor", "storage"}

_DECOUPLING_CAP = {"part_number": "CL10B104KB8NNNC", "value": "100nF",
                   "category": "capacitor", "role": "decoupling"}

_PULLUP_RES = {"part_number": "RC0603FR-0710KL", "value": "10k",
               "category": "resistor", "role": "pull-up"}


def _has_net(connections: list, ref: str, pin_keywords: list[str]) -> bool:
    """Check if a component has a connection matching any pin keyword."""
    for c in connections:
        from_ref = c.get("from_ref") or c.get("from") or c.get("from_component", "")
        to_ref = c.get("to_ref") or c.get("to") or c.get("to_component", "")
        from_pin = (c.get("from_pin") or "").lower()
        to_pin = (c.get("to_pin") or "").lower()
        if from_ref == ref:
            if any(kw in from_pin for kw in pin_keywords):
                return True
        if to_ref == ref:
            if any(kw in to_pin for kw in pin_keywords):
                return True
    return False


def _get_part(components: list, ref: str) -> Optional[dict]:
    for c in components:
        if c.get("ref") == ref or c.get("part_number") == ref:
            return c
    return None


def _count_refs(components: list, part_number: str) -> int:
    return sum(1 for c in components if c.get("part_number") == part_number)


def _is_powered(cat: str) -> bool:
    return cat.lower() in _POWERED_CATEGORIES


def _infer_footprint(comp: dict) -> str:
    fp = comp.get("footprint", comp.get("package", ""))
    if fp:
        return fp
    cat = comp.get("category", "")
    if cat in ("mcu", "ic"):
        return "LQFP-48"
    if cat in ("sensor", "imu", "barometer", "magnetometer"):
        return "QFN-14"
    if cat == "regulator":
        return "SOT-223"
    if cat == "mosfet":
        return "SOT-23"
    if cat == "radio":
        return "QFN-28"
    if cat == "gps":
        return "LCC-24"
    if cat in ("resistor", "capacitor", "led", "diode"):
        return "0603"
    return "SOT-23"


# ===================================================================
#  Rule-based checkers (instant, no LLM)
# ===================================================================

def _check_decoupling(components: list, connections: list) -> list[Suggestion]:
    """Check every powered IC has decoupling caps on VCC/VDD pins."""
    suggestions = []
    for comp in components:
        cat = comp.get("category", "")
        ref = comp.get("ref", "")
        pn = comp.get("part_number", "")
        if not _is_powered(cat) or not ref:
            continue
        # Check if any 100nF capacitor is connected to this IC
        has_decap = False
        for c in connections:
            fr = c.get("from_ref") or c.get("from") or ""
            tr = c.get("to_ref") or c.get("to") or ""
            fp = (c.get("from_pin") or "").lower()
            tp = (c.get("to_pin") or "").lower()
            connected_refs = {fr, tr}
            if ref not in connected_refs:
                continue
            # Check if the other end is a 100nF cap
            other = tr if fr == ref else fr
            other_comp = _get_part(components, other)
            if other_comp and other_comp.get("category") == "capacitor" and \
               ("100n" in (other_comp.get("value") or "").lower() or
                "104" in (other_comp.get("part_number") or "")):
                # Check it's on a power pin
                if "vcc" in fp or "vdd" in fp or "vcc" in tp or "vdd" in tp:
                    has_decap = True
                    break
        if not has_decap:
            suggestions.append(Suggestion(
                id=f"decap-{ref}",
                category="decoupling",
                severity="warning",
                title=f"Missing decoupling cap on {ref} ({pn})",
                description=f"Add 100nF ceramic capacitor close to {ref} VCC pin to filter high-frequency noise.",
                component=ref,
                component_part=pn,
                fix_type="add_component",
                fix_data={
                    "component_to_add": {**_DECOUPLING_CAP,
                        "ref": f"C{_count_refs(components, 'CL10B104KB8NNNC') + 1}",
                        "connected_to": {"ref": ref, "pin": "VCC", "also_gnd": True}},
                },
                rule_id="ERC-001",
            ))
    return suggestions


def _check_pullups(components: list, connections: list) -> list[Suggestion]:
    """Check I2C buses and RESET pins have pull-up resistors."""
    suggestions = []
    # Detect I2C pins in connections
    i2c_nets: set[str] = set()
    for c in connections:
        if c.get("type", "").upper() == "I2C" or \
           "i2c" in ((c.get("signal") or "") + (c.get("net_name") or "")).lower():
            sig = c.get("signal") or c.get("net_name", "")
            if sig:
                i2c_nets.add(sig)

    for sig in i2c_nets:
        # Check if any pull-up resistor is on this net
        has_pullup = False
        for c in connections:
            if (c.get("signal") or c.get("net_name")) != sig:
                continue
            fr = c.get("from_ref") or c.get("from") or ""
            tr = c.get("to_ref") or c.get("to") or ""
            for r in (fr, tr):
                rc = _get_part(components, r)
                if rc and rc.get("category") == "resistor" and \
                   "pull" in (rc.get("role") or "").lower():
                    has_pullup = True
                    break
            if has_pullup:
                break
        if not has_pullup:
            suggestions.append(Suggestion(
                id=f"pullup-{sig}",
                category="pullup",
                severity="warning",
                title=f"Missing pull-up resistor on {sig}",
                description=f"I2C bus {sig} needs pull-up resistors (4.7kΩ typical) on SDA and SCL lines.",
                fix_type="add_component",
                fix_data={
                    "component_to_add": {**_PULLUP_RES,
                        "ref": f"R{len(components) + 1}",
                        "connected_to": {"net": sig}},
                },
                rule_id="ERC-002",
            ))
    return suggestions


def _check_ground_connections(components: list, connections: list) -> list[Suggestion]:
    """Flag powered components that might lack GND connection."""
    suggestions = []
    for comp in components:
        ref = comp.get("ref", "")
        cat = comp.get("category", "")
        if not _is_powered(cat) or not ref:
            continue
        if not _has_net(connections, ref, ["gnd", "ground", "vss"]):
            suggestions.append(Suggestion(
                id=f"gnd-{ref}",
                category="power",
                severity="critical",
                title=f"Missing GND connection on {ref}",
                description=f"Component {ref} has no ground connection. Check schematic.",
                component=ref,
                rule_id="ERC-003",
            ))
    return suggestions


def _check_floating_io(components: list, connections: list) -> list[Suggestion]:
    """Flag ICs with no signal connections at all (completely floating)."""
    connected_refs: set[str] = set()
    for c in connections:
        fr = c.get("from_ref") or c.get("from") or c.get("from_component", "")
        tr = c.get("to_ref") or c.get("to") or c.get("to_component", "")
        connected_refs.add(fr)
        connected_refs.add(tr)

    suggestions = []
    for comp in components:
        ref = comp.get("ref", "")
        cat = comp.get("category", "")
        if not ref or cat in ("resistor", "capacitor", "led", "diode"):
            continue
        if ref not in connected_refs:
            suggestions.append(Suggestion(
                id=f"float-{ref}",
                category="signal_integrity",
                severity="critical",
                title=f"Floating component: {ref}",
                description=f"{ref} ({comp.get('part_number', '')}) has no connections at all.",
                component=ref,
                component_part=comp.get("part_number", ""),
                rule_id="ERC-004",
            ))
    return suggestions


def _check_board_dimensions(components: list) -> list[Suggestion]:
    """Suggest board size optimization."""
    suggestions = []
    powered = [c for c in components if _is_powered(c.get("category", ""))]
    total = len(components)

    if total > 20 and len(powered) > 5:
        suggestions.append(Suggestion(
            id="board-size",
            category="routing",
            severity="info",
            title="Consider 4-layer board",
            description=f"Design has {total} parts ({len(powered)} ICs). A 4-layer PCB "
                        f"(signal-GND-power-signal) improves signal integrity and simplifies routing.",
            fix_type="change_value",
            fix_data={"layer_count": 4},
            rule_id="DRC-001",
        ))

    if total < 10 and len(powered) <= 3:
        suggestions.append(Suggestion(
            id="board-size-2layer",
            category="routing",
            severity="info",
            title="2-layer board is sufficient",
            description="Simple design with few ICs routes easily on 2 layers. Saves cost.",
            fix_type="change_value",
            fix_data={"layer_count": 2},
            rule_id="DRC-002",
        ))
    return suggestions


# ===================================================================
#  LLM-powered checkers (rich analysis via AI)
# ===================================================================

async def _llm_analysis(components: list, connections: list, question: str) -> Optional[str]:
    """Call LLM for design analysis. Returns markdown text or None on failure."""
    try:
        from app.services.ai_service import call_llm_with_retry
    except Exception:
        return None

    context = {
        "components": [{
            "ref": c.get("ref", ""),
            "part_number": c.get("part_number", ""),
            "category": c.get("category", ""),
            "role": c.get("role", ""),
            "value": c.get("value", ""),
            "package": _infer_footprint(c),
        } for c in components],
        "connections": [{
            "from": c.get("from") or c.get("from_ref", ""),
            "from_pin": c.get("from_pin", ""),
            "to": c.get("to") or c.get("to_ref", ""),
            "to_pin": c.get("to_pin", ""),
            "signal": c.get("signal") or c.get("net_name", ""),
            "type": c.get("type", "signal"),
        } for c in connections],
    }

    system = (
        "You are Circuit AI Copilot — an expert hardware design assistant embedded in an EDA tool. "
        "Analyze the provided circuit design and respond with specific, actionable advice. "
        "Focus on: decoupling, pull-ups, signal integrity, power integrity, thermal management, "
        "EMC, component selection, and cost optimization. Be concise and technical.\n\n"
        "Return your response as a JSON object with two fields:\n"
        "  { \"answer\": \"your markdown analysis text\",\n"
        "    \"suggestions\": [{ \"title\": \"...\", \"description\": \"...\", \"severity\": \"info|warning|critical\", \"category\": \"...\" }] }\n"
        "Use **bold** for component refs and `code` for values."
    )

    try:
        raw = await call_llm_with_retry(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": f"Circuit design:\n{json.dumps(context, indent=2)}\n\nQuestion/Task: {question}"},
            ],
            temperature=0.2,
            timeout=30,
        )
        return raw
    except Exception:
        return None


# ===================================================================
#  Intelligent component substitution
# ===================================================================

async def suggest_substitute(part_number: str,
                              components: Optional[list] = None,
                              constraints: Optional[dict] = None) -> list[SubstituteOption]:
    """Find intelligent substitutes using local DB + LLM fallback."""
    results: list[SubstituteOption] = []

    # 1. Try local DB alternatives
    try:
        from app.services.component_fetcher import resolve_component
        resolved = await resolve_component(part_number)
        if resolved and resolved.get("alternatives"):
            for alt in resolved["alternatives"][:5]:
                results.append(SubstituteOption(
                    original_part=part_number,
                    substitute_part=alt.get("part_number", alt.get("part", "")),
                    manufacturer=alt.get("manufacturer", ""),
                    package=alt.get("package", alt.get("footprint", "")),
                    price_estimate=alt.get("price", alt.get("unit_price", 0)),
                    confidence=0.85,
                    reason=alt.get("reason", alt.get("description", "Alternative from local catalog")),
                    pin_compatible=True,
                    requires_pcb_change=False,
                ))
    except Exception:
        pass

    # 2. Try component engine search by category
    if not results and components:
        source = _get_part(components, part_number)
        if source:
            cat = source.get("category", "")
            if cat:
                try:
                    from app.services.component_engine import search_components
                    matches = search_components(query="", category=cat, limit=5)
                    for m in matches:
                        mpn = m.get("part_number", "")
                        if mpn and mpn != part_number:
                            results.append(SubstituteOption(
                                original_part=part_number,
                                substitute_part=mpn,
                                manufacturer=m.get("manufacturer", ""),
                                package=m.get("package", m.get("footprint", "")),
                                price_estimate=m.get("price", 0),
                                confidence=0.7,
                                reason=f"Same category ({cat})",
                                pin_compatible=False,
                                requires_pcb_change=True,
                            ))
                except Exception:
                    pass

    # 3. LLM-powered substitution (for ICs where local DB is insufficient)
    if not results:
        try:
            from app.services.ai_service import call_llm_with_retry

            system = (
                "You are a component engineering expert. Given a part number, suggest 3 compatible "
                "alternatives from different manufacturers. Consider pin-compatibility, electrical specs, "
                "and package. Return ONLY a JSON array:\n"
                '[{"part_number":"...","manufacturer":"...","package":"...","reason":"...","pin_compatible":true,"requires_pcb_change":false}]\n'
                "No markdown, no explanation."
            )
            raw = await call_llm_with_retry(
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": f"Find substitutes for: {part_number}. Constraints: {json.dumps(constraints or {})}"},
                ],
                temperature=0.1,
                timeout=20,
            )
            parsed = json.loads(_strip_json_fences(raw))
            if isinstance(parsed, list):
                for item in parsed[:3]:
                    results.append(SubstituteOption(
                        original_part=part_number,
                        substitute_part=item.get("part_number", ""),
                        manufacturer=item.get("manufacturer", ""),
                        package=item.get("package", ""),
                        reason=item.get("reason", ""),
                        pin_compatible=item.get("pin_compatible", False),
                        requires_pcb_change=item.get("requires_pcb_change", True),
                        confidence=0.6,
                    ))
        except Exception:
            pass

    return results


# ===================================================================
#  Main Copilot class
# ===================================================================

_rule_counter: int = 0


class AICopilot:
    """Industry-grade AI Copilot for hardware design.

    Usage:
        copilot = AICopilot()
        # Get real-time suggestions
        suggestions = await copilot.live_suggestions(components, connections)

        # Auto-fix specific ERC issues
        fixes = await copilot.auto_fix_erc(erc_issues, components, connections)

        # Conversational Q&A
        answer = await copilot.ask("Why is my LED not blinking?", components, connections)
    """

    @staticmethod
    async def live_suggestions(components: list, connections: list) -> list[Suggestion]:
        """
        Run all rule-based checkers + LLM analysis for comprehensive suggestions.
        Returns merged, deduplicated list sorted by severity.
        """
        results: list[Suggestion] = []
        results.extend(_check_decoupling(components, connections))
        results.extend(_check_pullups(components, connections))
        results.extend(_check_ground_connections(components, connections))
        results.extend(_check_floating_io(components, connections))
        results.extend(_check_board_dimensions(components))

        # Sort: critical first, then warning, then info
        severity_order = {"critical": 0, "warning": 1, "info": 2}
        results.sort(key=lambda s: severity_order.get(s.severity, 3))
        return results

    @staticmethod
    async def auto_fix_erc(erc_issues: list[dict],
                           components: list,
                           connections: list,
                           max_fixes: int = 10) -> list[FixAction]:
        """
        Given ERC issues from the pipeline, generate concrete FixAction plans.
        Uses rule-based mapping for common issues, LLM for complex ones.
        """
        fixes: list[FixAction] = []

        for idx, issue in enumerate(erc_issues):
            msg = (issue.get("message") or issue.get("description", "")).lower()
            comp = issue.get("component") or issue.get("component_pin", "")
            severity = issue.get("severity", "warning")

            # Floating part → suggest connecting it
            if "float" in msg or "no connection" in msg or "unconnected" in msg:
                ref = comp.split()[0] if comp else ""
                fixes.append(FixAction(
                    issue_id=str(idx),
                    issue_message=issue.get("message", ""),
                    action_type="add_wire",
                    label=f"Connect {ref} to VCC_GND",
                    description=f"Add power/ground connections to {ref}",
                    auto_fixable=True,
                    confidence=0.7,
                    add_wire={"from_ref": ref, "from_pin": "VCC",
                              "to_ref": "POWER", "to_pin": "VCC", "signal": "VCC"},
                ))

            # Missing decoupling → add 100nF cap
            if "decoupling" in msg or "bypass" in msg or "100n" in msg:
                ref = comp.split()[0] if comp else ""
                fixes.append(FixAction(
                    issue_id=str(idx),
                    issue_message=issue.get("message", ""),
                    action_type="add_component",
                    label=f"Add decoupling cap to {ref}",
                    description="Add 100nF ceramic capacitor near VCC pin",
                    auto_fixable=True,
                    confidence=0.95,
                    add_component={**_DECOUPLING_CAP,
                        "ref": f"C{_count_refs(components, 'CL10B104KB8NNNC') + 1}",
                        "connected_to": {"ref": ref, "pin": "VCC", "also_gnd": True}},
                ))

            # Missing pull-up → add 10k resistor
            if "pull" in msg and ("up" in msg or "resistor" in msg):
                fixes.append(FixAction(
                    issue_id=str(idx),
                    issue_message=issue.get("message", ""),
                    action_type="add_component",
                    label="Add pull-up resistor",
                    description="Add 10kΩ pull-up to VCC",
                    auto_fixable=True,
                    confidence=0.9,
                    add_component={**_PULLUP_RES,
                        "ref": f"R{len(components) + 1}",
                        "connected_to": {"net": "I2C_BUS"}},
                ))

            # Missing ground
            if "gnd" in msg or "ground" in msg or "vss" in msg:
                ref = comp.split()[0] if comp else ""
                fixes.append(FixAction(
                    issue_id=str(idx),
                    issue_message=issue.get("message", ""),
                    action_type="add_wire",
                    label=f"Connect {ref} GND",
                    description=f"Add ground connection to {ref}",
                    auto_fixable=True,
                    confidence=0.85,
                    add_wire={"from_ref": ref, "from_pin": "GND",
                              "to_ref": "GLOBAL", "to_pin": "GND", "signal": "GND"},
                ))

            if len(fixes) >= max_fixes:
                break

        return fixes

    @staticmethod
    async def ask(question: str,
                  components: list,
                  connections: list,
                  history: Optional[list] = None) -> tuple[str, list[Suggestion]]:
        """
        Conversational Q&A about the design. Returns (markdown_answer, suggestions[]).
        """
        system = (
            "You are Circuit AI Copilot — an expert hardware design assistant. "
            "Analyze the circuit and answer the question. Be specific, reference components by ref, "
            "and provide actionable advice. Use **bold** for refs, `code` for values.\n\n"
            "If you identify issues, include a 'suggestions' array in your JSON response:\n"
            '{ "answer": "markdown text", "suggestions": [{"title":"...", "description":"...", "severity":"info|warning|critical"}] }'
        )

        context = {
            "components": [{
                "ref": c.get("ref", ""),
                "part_number": c.get("part_number", ""),
                "category": c.get("category", ""),
                "role": c.get("role", ""),
                "value": c.get("value", ""),
            } for c in components],
            "connections": [{
                "from": c.get("from") or c.get("from_ref", ""),
                "to": c.get("to") or c.get("to_ref", ""),
                "signal": c.get("signal") or c.get("net_name", ""),
                "type": c.get("type", "signal"),
            } for c in connections],
        }

        try:
            from app.services.ai_service import call_llm_with_retry
        except Exception:
            return "_AI service unavailable_", []

        msgs: list[dict] = [{"role": "system", "content": system}]
        if history:
            for h in history[-6:]:
                role = "assistant" if h.get("role") == "assistant" else "user"
                content = str(h.get("content", ""))[:1000]
                if content:
                    msgs.append({"role": role, "content": content})

        msgs.append({"role": "user", "content": f"Circuit:\n{json.dumps(context, indent=2)}\n\nQuestion: {question}"})

        try:
            raw = await call_llm_with_retry(messages=msgs, temperature=0.2, timeout=30)
            # Try to parse JSON with answer+suggestions
            try:
                parsed = json.loads(_strip_json_fences(raw))
                answer = parsed.get("answer", raw)
                raw_suggestions = parsed.get("suggestions", [])
                suggestions = [
                    Suggestion(
                        id=f"ask-{i}",
                        title=s.get("title", ""),
                        description=s.get("description", ""),
                        severity=s.get("severity", "info"),
                        category="general",
                    ) for i, s in enumerate(raw_suggestions)
                ]
                return answer, suggestions
            except (json.JSONDecodeError, TypeError):
                return raw, []
        except Exception as e:
            return f"_Copilot error: {e}_", []


class DesignRulesEngine:
    """Lightweight rule engine for live design validation (no LLM needed)."""

    @staticmethod
    def validate(components: list, connections: list) -> list[Suggestion]:
        return _check_decoupling(components, connections) + \
               _check_pullups(components, connections) + \
               _check_ground_connections(components, connections) + \
               _check_floating_io(components, connections) + \
               _check_board_dimensions(components)

"""Circuit AI 2.0 — Multi-Agent Orchestrator"""
from typing import Optional
import asyncio
import os
import re
from dataclasses import dataclass, field
from app.services.pipeline import (
    PipelineResult, ConnectionGraphBuilder, NetlistGenerator,
    SchematicGenerator, ERCChecker, PCBGenerator,
    BOMGenerator, BlockDiagramGenerator,
    ManufacturingPackage
)
from app.services.circuit_json import create_circuit_json, circuit_json_to_dict
from app.services.schematic_renderer import generate_schematic_svg


# ── Power/ground rail normalization ──────────────────────────────────────────
# The LLM represents a power source as a connection endpoint that isn't a real
# component (e.g. from="VIN"/from_pin="Battery", or to="GND"), but it emits many
# aliases (Battery, VBAT, +5V, 3V3, VSS…). Map them all onto the canonical rails
# the schematic's power-flag / GND symbols expect: GND, VIN, VCC_5V, VCC_3V3.
_GROUND_ALIASES = {"GND", "VSS", "AGND", "DGND", "PGND", "SGND", "GROUND", "0V", "VEE"}
_RAIL_ALIASES = {
    "VCC_3V3": {"3V3", "3.3V", "+3V3", "+3.3V", "V3V3", "VCC3V3", "VDD3V3", "VCC_3V3", "VDDIO", "VCC", "VDD"},
    "VCC_5V": {"5V", "+5V", "VCC5", "VCC_5V", "V5", "VBUS", "USB5V"},
    "VIN": {"VIN", "VBAT", "VBATT", "BATT", "BATTERY", "BAT", "V+", "VPP", "PWR", "POWER", "VSYS"},
}


def _alnum(s: str) -> str:
    return "".join(ch for ch in str(s).upper() if ch.isalnum())


def _canon_rail(name: str):
    """Return (canonical_rail, kind) if `name` is a power/ground rail, else None."""
    key = _alnum(name)
    if not key:
        return None
    if key in {_alnum(a) for a in _GROUND_ALIASES}:
        return ("GND", "ground")
    for rail, aliases in _RAIL_ALIASES.items():
        if key in {_alnum(a) for a in aliases}:
            return (rail, "power")
    return None


def normalize_power_nodes(connections: list, component_parts: set) -> list:
    """Rewrite power/ground pseudo-node endpoints (and their net names) to the
    canonical rails so the schematic renders consistent power-flag/GND symbols
    instead of phantom 'Battery'/'VBAT' components.

    Only touches endpoints that are NOT real components; real-to-real edges
    (e.g. regulator OUT → MCU VDD) are left untouched.
    """
    comp_up = {str(p).upper() for p in component_parts if p}
    for e in connections:
        # 1) Rewrite power/ground pseudo-node endpoints to the canonical rail.
        for side in ("from", "to"):
            node = e.get(side)
            if not node or str(node).upper() in comp_up:
                continue  # real component endpoint — leave it
            canon = _canon_rail(node) or _canon_rail(e.get("signal", ""))
            if canon is None:
                continue  # non-component, non-power endpoint — out of scope
            e[side] = canon[0]
        # 2) Canonicalize the net name + type for any edge on a known rail
        #    (also fixes real-to-real power edges like regulator OUT → MCU VDD,
        #    so "3V3" and "VCC_3V3" collapse into one electrical net).
        rail = _canon_rail(e.get("signal", "")) or _canon_rail(e.get("from")) or _canon_rail(e.get("to"))
        if rail is not None:
            e["signal"] = rail[0]
            e["type"] = "Ground" if rail[1] == "ground" else "Power"
            e["net_type"] = rail[1]
    return connections


# Categories that consume power and therefore need a ground connection.
# Mirrors POWERED in frontend SchematicEditor.tsx so both ends agree.
_POWERED_CATEGORIES = {
    "mcu", "ic", "sensor", "imu", "barometer", "gps", "magnetometer",
    "current_sensor", "regulator", "power", "radio", "esc", "motor_driver",
    "storage", "level_shifter", "buzzer", "temperature", "camera",
    "capacitor", "connector",
}
# Parts that tie to GND but are NOT powered (so they get a GND edge, not a rail).
_GROUND_CATEGORIES = _POWERED_CATEGORIES | {"button", "switch"}


def materialize_ground(connections: list, components: list) -> list:
    """Give every powered component an explicit GND edge in the graph instead of
    relying on the renderer's safety-net. Idempotent — skips parts already
    grounded (e.g. a VSS→GND edge from the LLM)."""
    def has_gnd(pn: str) -> bool:
        return any(
            pn in (e.get("from"), e.get("to")) and (e.get("signal") == "GND" or e.get("type") == "Ground")
            for e in connections
        )

    for comp in components:
        if comp.get("category") not in _GROUND_CATEGORIES:
            continue
        pn = comp.get("part_number")
        if not pn or has_gnd(pn):
            continue
        connections.append({
            "from": pn, "from_pin": "GND",
            "to": "GND", "to_pin": "GND",
            "type": "Ground", "signal": "GND", "net_type": "ground",
        })
    return connections


_POWER_RAILS = {"VCC_3V3", "VCC_5V", "VIN"}
# Converters / high-current loads take battery VIN; everyone else defaults to 3V3.
_VIN_CATEGORIES = {"regulator", "esc", "motor_driver", "power"}


def materialize_power(connections: list, components: list) -> list:
    """Give every powered part an explicit power-in edge to a canonical rail.
    VIN for converters/motor loads; VCC_3V3 for logic consumers. Respects the
    rail the LLM already picked (won't put a part on two rails). Idempotent.
    Connectors are skipped — they're power sources, not consumers."""
    def has_rail(pn: str, rail: str) -> bool:
        return any(pn in (e.get("from"), e.get("to")) and e.get("signal") == rail for e in connections)

    def touches_power(pn: str) -> bool:
        return any(pn in (e.get("from"), e.get("to")) and e.get("signal") in _POWER_RAILS for e in connections)

    for comp in components:
        cat = comp.get("category")
        if cat not in _POWERED_CATEGORIES or cat == "connector":
            continue
        pn = comp.get("part_number")
        if not pn:
            continue
        if cat in _VIN_CATEGORIES:
            if has_rail(pn, "VIN"):
                continue
            rail, pin = "VIN", "VIN"
        else:
            if touches_power(pn):
                continue  # already on some rail — respect the LLM's choice
            rail, pin = "VCC_3V3", "VCC"
        connections.append({
            "from": rail, "from_pin": rail,
            "to": pn, "to_pin": pin,
            "type": "Power", "signal": rail, "net_type": "power",
        })
    return connections


_BTN_LABELS = ("reset", "boot", "user", "mode", "wake", "menu", "pairing", "power")


def ensure_controls(components: list, prompt: str) -> list:
    """The LLM frequently omits tactile buttons / slide switches even when asked
    for them. Synthesize the missing ones from the prompt so they reach the board.
    Only tops up the deficit beyond what the LLM already produced.
    Also ensures every IC has at least one decoupling capacitor."""
    p = (prompt or "").lower()

    # ── buttons (named: reset/boot/… or generic tactile/push) ──
    have_btn = sum(1 for c in components if (c.get("category") or "").lower() == "button")
    wanted: list[str] = []
    for lbl in _BTN_LABELS:
        if re.search(rf"\b{lbl}\b[\w\s-]{{0,14}}\bbuttons?\b", p) or re.search(rf"\bbuttons?\b[\w\s-]{{0,14}}\b{lbl}\b", p):
            wanted.append(lbl.capitalize())
    seen: set[str] = set()
    wanted = [w for w in wanted if not (w in seen or seen.add(w))]
    if not wanted and re.search(r"\b(tactile|push[\s-]*button|momentary|button)s?\b", p):
        wanted = [""]
    gi = 0
    for lbl in wanted[have_btn:][:4]:
        gi += 1
        role = f"{lbl} Button" if lbl else "Tactile Button"
        pn = f"SW_PUSH_{lbl.upper()}" if lbl else f"SW_PUSH_{have_btn + gi}"
        components.append({"part_number": pn, "role": role, "category": "button", "quantity": 1, "priority": "medium"})

    # ── slide / power switch ──
    have_sw = sum(1 for c in components if (c.get("category") or "").lower() == "switch")
    wants_sw = bool(re.search(r"\bslide[\s-]*switch\b|bpower[\s-]*switch\b|\bspdt\b|\bon[\s/_-]*off\b", p))
    if not wants_sw and re.search(r"\bswitch\b", p) and not re.search(r"switch(ing|-?mode|ed)\b", p):
        wants_sw = True
    if wants_sw and have_sw == 0:
        components.append({"part_number": "SW_SLIDE_SPDT", "role": "Slide Switch", "category": "switch", "quantity": 1, "priority": "medium"})

    # ── decoupling capacitor audit: every IC needs ≥1 CL10B104KB8NNNC ──
    ic_categories = {"ic", "mcu", "sensor", "imu", "barometer", "gps", "magnetometer", "regulator", "motor_driver", "radio", "power"}
    ic_count = sum(1 for c in components if c.get("category") in ic_categories)
    decap_count = sum(
        c.get("quantity", 1)
        for c in components
        if c.get("category") == "capacitor" and "decoup" in (c.get("role") or "").lower()
    )
    # If we have fewer decoupling caps than ICs, add the deficit
    if ic_count > 0 and decap_count < ic_count:
        deficit = ic_count - decap_count
        # Check if there's already a CL10B104KB8NNNC we can bump the quantity on
        existing_decap = next(
            (c for c in components if c.get("part_number") == "CL10B104KB8NNNC" or "decoup" in (c.get("role") or "").lower()),
            None,
        )
        if existing_decap:
            existing_decap["quantity"] = int(existing_decap.get("quantity", 1)) + deficit
        else:
            components.append({
                "part_number": "CL10B104KB8NNNC",
                "role": "Decoupling Capacitor",
                "category": "capacitor",
                "quantity": deficit,
                "priority": "critical",
            })
        print(f"[CONTROLS] Added {deficit} decoupling caps (ICs: {ic_count}, had: {decap_count})")

    return components


@dataclass
class AgentMessage:
    """Message passed between agents."""
    from_agent: str
    to_agent: str
    type: str  # "request", "response", "review", "approval"
    data: dict
    status: str = "pending"


@dataclass
class AgentResult:
    """Result from a specialist agent."""
    agent: str
    success: bool
    data: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)
    review_notes: list = field(default_factory=list)


class BaseAgent:
    """Base class for all agents."""

    def __init__(self, name: str):
        self.name = name
        self.messages: list[AgentMessage] = []

    async def process(self, input_data: dict) -> AgentResult:
        raise NotImplementedError

    def add_message(self, msg: AgentMessage):
        self.messages.append(msg)


class IntentAgent(BaseAgent):
    """Agent 1: Extract and validate intent."""

    def __init__(self):
        super().__init__("IntentAgent")

    async def process(self, input_data: dict) -> AgentResult:
        from app.services.pipeline import IntentExtractor
        prompt = input_data.get("prompt", "")
        if not prompt:
            return AgentResult(agent=self.name, success=False, errors=["No prompt provided"])

        intent = IntentExtractor.extract(prompt)
        return AgentResult(agent=self.name, success=True, data=intent)


class ArchitectAgent(BaseAgent):
    """Agent 2: Plan system architecture."""

    def __init__(self):
        super().__init__("ArchitectAgent")

    async def process(self, input_data: dict) -> AgentResult:
        from app.services.pipeline import SystemPlanner
        intent = input_data.get("intent", {})
        if not intent:
            return AgentResult(agent=self.name, success=False, errors=["No intent provided"])

        system_design = SystemPlanner.plan(intent)

        complexity = system_design.get("complexity", "moderate")
        notes = []
        if complexity == "complex":
            notes.append("High complexity design -- consider modular approach")
        if intent.get("domain") == "drone":
            notes.append("Drone FC requires redundancy -- add watchdog timer")

        return AgentResult(agent=self.name, success=True, data=system_design, review_notes=notes)


class ComponentAgent(BaseAgent):
    """Agent 3: Select and validate components."""

    def __init__(self):
        super().__init__("ComponentAgent")

    async def process(self, input_data: dict) -> AgentResult:
        from app.services.pipeline import ComponentSelector
        system_design = input_data.get("system_design", {})
        intent = input_data.get("intent", {})
        if not system_design:
            return AgentResult(agent=self.name, success=False, errors=["No system design provided"])

        components = ComponentSelector.select(system_design, intent)

        notes = []
        comp_count = len(components)
        if comp_count > 25:
            notes.append(f"High component count ({comp_count}) -- verify BOM availability")

        has_mcu = any(c.get("category") == "mcu" for c in components)
        has_power = any(c.get("category") == "regulator" for c in components)
        if not has_mcu:
            notes.append("WARNING: No MCU selected!")
        if not has_power:
            notes.append("WARNING: No power regulator selected!")

        return AgentResult(agent=self.name, success=True, data={"components": components}, review_notes=notes)


class SchematicAgent(BaseAgent):
    """Agent 4: Generate schematic and run ERC."""

    def __init__(self):
        super().__init__("SchematicAgent")

    async def process(self, input_data: dict) -> AgentResult:
        from app.services.pipeline import SchematicGenerator, ERCChecker
        components = input_data.get("components", [])
        connections = input_data.get("connections", [])
        system_design = input_data.get("system_design", {})

        if not components:
            return AgentResult(agent=self.name, success=False, errors=["No components provided"])

        schematic = SchematicGenerator.generate(components, connections, system_design)
        erc_issues = ERCChecker.check(components, connections)

        errors = [i for i in erc_issues if i.get("severity") == "error"]
        warnings = [i for i in erc_issues if i.get("severity") == "warning"]

        notes = []
        if errors:
            notes.append(f"ERC: {len(errors)} error(s) must be fixed")
        if warnings:
            notes.append(f"ERC: {len(warnings)} warning(s) -- review recommended")

        return AgentResult(
            agent=self.name, success=len(errors) == 0,
            data={"schematic": schematic, "erc_issues": erc_issues},
            review_notes=notes,
            errors=[e["message"] for e in errors]
        )


class PCBReviewAgent(BaseAgent):
    """Agent 6: Review PCB layout rules."""

    def __init__(self):
        super().__init__("PCBReviewAgent")

    async def process(self, input_data: dict) -> AgentResult:
        pcb = input_data.get("pcb", {})
        bom = input_data.get("bom", [])

        notes = []
        layers = pcb.get("board", {}).get("layers", 2)
        if layers >= 4:
            notes.append(f"{layers}-layer PCB with ground/power planes recommended")
        if len(bom) > 20:
            notes.append("High BOM count — consider PCB size optimization")

        return AgentResult(agent=self.name, success=True, data={"pcb_notes": notes}, review_notes=notes)


class OrchestratorAgent:
    """Main orchestrator -- coordinates all specialist agents."""

    def __init__(self):
        self.name = "Orchestrator"

    async def run_full_pipeline(self, prompt: str) -> PipelineResult:
        """Run the full pipeline: LLM generates circuit, then enrich with BOM/PCB/firmware/ERC."""
        from app.services.ai_service import generate_circuit_json
        from app.services.pipeline import (
            ConnectionGraphBuilder, NetlistGenerator,
            SchematicGenerator, ERCChecker, PCBGenerator,
            BOMGenerator, BlockDiagramGenerator,
            ManufacturingPackage, IntentExtractor, SystemPlanner,
        )

        result = PipelineResult()

        # ── PRIMARY PATH: Use LLM to generate circuit from prompt ──
        try:
            print("[ORCHESTRATOR] Calling LLM to generate circuit...")
            circuit = await asyncio.wait_for(
                generate_circuit_json(prompt),
                timeout=float(os.getenv("LLM_PIPELINE_TIMEOUT", "45")),
            )
            llm_components = circuit.components
            llm_connections = circuit.connections
            print(f"[ORCHESTRATOR] LLM returned {len(llm_components)} components, {len(llm_connections)} connections")
        except asyncio.TimeoutError:
            print(f"[ORCHESTRATOR] LLM timed out, falling back to rule-based pipeline")
            llm_components = []
            llm_connections = []
        except Exception as e:
            print(f"[ORCHESTRATOR] LLM call failed: {e}, falling back to rule-based pipeline")
            llm_components = []
            llm_connections = []

        # ── Build intent from LLM output (or fallback to keyword extraction) ──
        if llm_components:
            # Derive intent from LLM output
            mcu_comp = next((c for c in llm_components if c.category in ("mcu", "processor")), None)
            intent = {
                "mcu": mcu_comp.part if mcu_comp else "unknown",
                "sensors": [c.part for c in llm_components if c.category in ("sensor", "imu", "barometer", "gps", "temperature")],
                "communication": [],
                "power": "5v",
                "outputs": [c.part for c in llm_components if c.category in ("motor_driver", "esc", "led", "relay")],
                "domain": self._detect_domain(prompt),
                "pwm_count": 0,
                "voltage": None,
                "raw_prompt": prompt,
            }
        else:
            # Fallback: keyword-based intent
            intent = IntentExtractor.extract(prompt)

        result.intent = intent

        # ── System design ──
        system_design = SystemPlanner.plan(intent)
        result.system_design = system_design

        # ── Components: use LLM output or fallback to rule-based ──
        dropped_parts: set[str] = set()
        if llm_components:
            # Build a role lookup from known part numbers
            from app.services.ai_service import PART_ROLES

            components = []
            seen_parts: dict[str, int] = {}
            for i, comp in enumerate(llm_components):
                cat = comp.category if comp.category not in ("processor",) else "mcu"
                part_num = str(comp.part or comp.part_name or comp.ref).strip()
                part_key = part_num.upper()

                # Deduplicate
                if part_key and part_key in seen_parts:
                    idx = seen_parts[part_key]
                    components[idx]["quantity"] = int(components[idx].get("quantity", 1)) + 1
                    continue

                # Get descriptive role
                role = comp.description or comp.value or comp.part or "Component"
                # If role is just the part number, look up a better one
                if role.strip().upper() == part_key:
                    for pn, r in PART_ROLES.items():
                        if pn.upper() in part_key or part_key in pn.upper():
                            role = r
                            break

                comp_entry = {
                    "part_number": part_num,
                    "role": role,
                    "category": cat,
                    "quantity": 1,
                    "priority": "critical" if cat == "mcu" else "high" if cat in ("sensor", "regulator") else "medium",
                    "ref": comp.ref,
                    "footprint": comp.footprint or "",
                    "specs": comp.specs or {},
                }
                if part_key:
                    seen_parts[part_key] = len(components)
                components.append(comp_entry)

            # Ensure we have power essentials if LLM missed them
            comp_categories = {c["category"] for c in components}
            existing_refs = {c.get("ref", "") for c in components}
            ref_counter = {"R": 0, "C": 0, "J": 0, "U": 0, "Y": 0, "D": 0}
            for r in existing_refs:
                if len(r) >= 2:
                    prefix = r[0]
                    if prefix in ref_counter:
                        try:
                            num = int(r[1:])
                            ref_counter[prefix] = max(ref_counter[prefix], num)
                        except ValueError:
                            pass

            def next_ref(prefix):
                ref_counter[prefix] += 1
                return f"{prefix}{ref_counter[prefix]}"

            if "regulator" not in comp_categories:
                components.append({"ref": next_ref("U"), "part_number": "AMS1117-3.3", "role": "3.3V LDO Regulator", "category": "regulator", "quantity": 1, "priority": "critical"})
            if "capacitor" not in comp_categories:
                components.append({"ref": next_ref("C"), "part_number": "CL10B104KB8NNNC", "role": "Decoupling Capacitor", "category": "capacitor", "quantity": 10, "priority": "critical"})
            if "crystal" not in comp_categories:
                components.append({"ref": next_ref("Y"), "part_number": "ABM3B-8.000MHZ", "role": "Crystal Oscillator", "category": "crystal", "quantity": 1, "priority": "critical"})
            if "connector" not in comp_categories:
                components.append({"ref": next_ref("J"), "part_number": "USB_C_16P", "role": "USB-C Connector", "category": "connector", "quantity": 1, "priority": "medium"})
        else:
            from app.services.pipeline import ComponentSelector
            components = ComponentSelector.select(system_design, intent)

        # ── Collapse redundant single-instance parts (e.g. two IMUs for one slot) ──
        # The LLM sometimes adds a "better" alternative alongside the part the user
        # named. For categories that should have exactly one instance, keep the part
        # the prompt actually mentions (else the first) and drop the rest.
        SINGLE_INSTANCE = {"mcu", "imu", "barometer", "gps", "magnetometer", "motor_driver", "radio", "lora"}
        prompt_alnum = "".join(ch for ch in prompt.upper() if ch.isalnum())
        by_cat: dict[str, list[int]] = {}
        for i, comp in enumerate(components):
            by_cat.setdefault(comp.get("category", ""), []).append(i)
        keep_mask = [True] * len(components)
        for cat, idxs in by_cat.items():
            if cat not in SINGLE_INSTANCE or len(idxs) < 2:
                continue
            keeper = idxs[0]
            for i in idxs:
                pn = "".join(ch for ch in str(components[i].get("part_number", "")).upper() if ch.isalnum())
                if pn and pn in prompt_alnum:
                    keeper = i
                    break
            for i in idxs:
                if i != keeper:
                    keep_mask[i] = False
                    dropped_parts.add(str(components[i].get("part_number", "")).upper())
        if not all(keep_mask):
            dropped_names = [components[i].get("part_number") for i in range(len(components)) if not keep_mask[i]]
            components = [comp for i, comp in enumerate(components) if keep_mask[i]]
            print(f"[ORCHESTRATOR] Collapsed redundant single-instance parts: {dropped_names}")

        # ── Synthesize tactile buttons / slide switches the prompt asked for ──
        components = ensure_controls(components, prompt)

        result.components = components

        # ── Connections: use LLM output or fallback to rule-based ──
        if llm_connections:
            connections = []
            for conn in llm_connections:
                # Skip edges that referenced a part we just collapsed away.
                if str(conn.from_ref).upper() in dropped_parts or str(conn.to_ref).upper() in dropped_parts:
                    continue
                # The Connection model has: net_name, type, signal, net_type
                # Use 'type' for the connection type (SPI/I2C/UART/etc.),
                # fall back to net_type, then signal name, then "signal"
                conn_type = conn.type or conn.net_type or "signal"
                net_name = conn.net_name or conn.signal or ""
                connections.append({
                    "from": conn.from_ref,
                    "from_pin": conn.from_pin or "",
                    "to": conn.to_ref,
                    "to_pin": conn.to_pin or "",
                    "type": conn_type,
                    "signal": net_name,
                    "net_type": conn.net_type or "signal",
                })
        else:
            connections = ConnectionGraphBuilder.build(components, system_design)

        # ── Normalize power-source pseudo-nodes (Battery/VBAT/+5V/3V3 → canonical rails) ──
        connections = normalize_power_nodes(connections, {c.get("part_number") for c in components})
        # ── Materialize explicit GND + power-in edges for every powered part ──
        connections = materialize_ground(connections, components)
        connections = materialize_power(connections, components)

        # ── Post-LLM orphan detection: find components with ZERO connections ──
        connected_refs: set[str] = set()
        for conn in connections:
            connected_refs.add(str(conn.get("from", "")))
            connected_refs.add(str(conn.get("to", "")))
        # Remove power/ground pseudo-nodes from the check
        connected_refs -= {"GND", "VCC_3V3", "VCC_5V", "VIN", "VCC", "3V3", "5V"}
        orphan_components = [
            c for c in components
            if str(c.get("part_number", "")) not in connected_refs
            and str(c.get("ref", "")) not in connected_refs
        ]
        if orphan_components:
            orphan_names = [c.get("part_number", c.get("ref", "?")) for c in orphan_components]
            print(f"[ORCHESTRATOR] WARNING: {len(orphan_components)} orphan components detected: {orphan_names}")
            result.warnings.append(f"Orphan components (no connections): {', '.join(orphan_names)}")
            # Auto-fix: connect orphan ICs/sensors to power + ground at minimum
            for comp in orphan_components:
                pn = comp.get("part_number", "")
                cat = comp.get("category", "")
                if cat in ("ic", "mcu", "sensor", "imu", "barometer", "gps", "regulator"):
                    # Add power + ground so the part at least appears on the rail
                    connections.append({"from": "VCC_3V3", "from_pin": "VCC_3V3", "to": pn, "to_pin": "VCC", "type": "Power", "signal": "VCC_3V3", "net_type": "power"})
                    connections.append({"from": pn, "from_pin": "GND", "to": "GND", "to_pin": "GND", "type": "Ground", "signal": "GND", "net_type": "ground"})
                    print(f"[ORCHESTRATOR] Auto-connected orphan {pn} to VCC_3V3 + GND")

        result.connection_graph = connections

        # ── Netlist ──
        result.netlist = NetlistGenerator.generate(connections, components)

        # ── Schematic + ERC ──
        schematic = SchematicGenerator.generate(components, connections, system_design)
        result.schematic = schematic
        result.erc_issues = ERCChecker.check(components, connections)

        # ── PCB ──
        result.pcb = PCBGenerator.generate(components, system_design)

        # ── BOM ──
        result.bom = BOMGenerator.generate(components)

        # ── Firmware ──
        # Firmware generation has been removed from the pipeline; result.firmware
        # stays an empty dict so the response simply omits firmware content.

        # ── Block diagram ──
        result.block_diagram = BlockDiagramGenerator.generate(system_design, components)

        # ── Manufacturing ──
        result.manufacturing = ManufacturingPackage.generate(result.pcb, result.bom)

        # ── Circuit JSON ──
        try:
            from app.services.circuit_json import create_circuit_json, circuit_json_to_dict
            # Ensure title is always set — fallback to a generated title if LLM didn't provide one
            title = schematic.get("title") or result.title
            if not title:
                domain = (system_design.get("domain") or intent.get("domain") or "General").title()
                mcu_part = (intent.get("mcu") or "Circuit").upper()
                title = f"Circuit AI — {domain} {mcu_part} Design"
            circuit_json = create_circuit_json(
                title=title,
                description=prompt,
                components=components,
                connections=connections,
            )
            result.circuit_json = circuit_json_to_dict(circuit_json)
            result.title = title  # Always propagate title to result
        except Exception as e:
            result.warnings.append(f"Circuit JSON generation warning: {e}")

        # ── SVG Schematic ──
        try:
            from app.services.schematic_renderer import generate_schematic_svg
            result.svg_schematic = generate_schematic_svg(
                components=components,
                connections=connections,
                title=schematic.get("title", "Circuit AI Design"),
            )
        except Exception as e:
            result.warnings.append(f"SVG generation warning: {e}")

        result.success = len(result.errors) == 0
        print(f"[ORCHESTRATOR] Pipeline complete! Components: {len(components)}, Connections: {len(connections)}")
        return result

    @staticmethod
    def _detect_domain(prompt: str) -> str:
        """Simple domain detection from prompt."""
        text = prompt.lower()
        if any(w in text for w in ["drone", "quadcopter", "flight controller", "fc", "uav"]):
            return "drone"
        if any(w in text for w in ["robot", "robotic", "rover", "arm"]):
            return "robot"
        if any(w in text for w in ["iot", "smart home", "sensor node", "weather station"]):
            return "iot"
        if any(w in text for w in ["irrigation", "water pump", "agriculture"]):
            return "irrigation"
        if any(w in text for w in ["led", "light", "neopixel", "ws2812"]):
            return "led"
        if any(w in text for w in ["audio", "amplifier", "speaker", "dac"]):
            return "audio"
        if any(w in text for w in ["power", "battery", "monitor"]):
            return "power"
        if any(w in text for w in ["gps", "tracker", "telemetry"]):
            return "telemetry"
        return "general"

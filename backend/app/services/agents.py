"""Circuit AI 2.0 — Multi-Agent Orchestrator (parallel DAG over HarnessOS)

Rewired to use agent_runtime.py PlannerAgent + SupervisorAgent for parallel
DAG execution. Utility functions (rail normalization, ground/power materialization,
control synthesis) remain here as they are imported by ConnectionAgent.
"""
from typing import Optional
import asyncio
import os
import re
import json
from dataclasses import dataclass, field
from app.services.pipeline import (
    PipelineResult, ConnectionGraphBuilder, NetlistGenerator,
    SchematicGenerator, ERCChecker, PCBGenerator,
    BOMGenerator, BlockDiagramGenerator,
    ManufacturingPackage
)
from app.services.circuit_json import create_circuit_json, circuit_json_to_dict
from app.services.schematic_renderer import generate_schematic_svg
from app.services.harness.service import (
    create_run, finish_run, create_issue, register_artifact, log_event,
)
from app.services.agent_runtime import (
    PlannerAgent, default_supervisor, Task,
)


# ═══════════════════════════════════════════════════════════════════════════
# Power/ground rail normalization — kept here because ConnectionAgent in
# agent_runtime.py imports them via `from app.services.agents import ...`
# ═══════════════════════════════════════════════════════════════════════════

_GROUND_ALIASES = {"GND", "VSS", "AGND", "DGND", "PGND", "SGND", "GROUND", "0V", "VEE"}
_RAIL_ALIASES = {
    "VCC_3V3": {"3V3", "3.3V", "+3V3", "+3.3V", "V3V3", "VCC3V3", "VDD3V3", "VCC_3V3", "VDDIO", "VCC", "VDD"},
    "VCC_5V": {"5V", "+5V", "VCC5", "VCC_5V", "V5", "VBUS", "USB5V"},
    "VIN": {"VIN", "VBAT", "VBATT", "BATT", "BATTERY", "BAT", "V+", "VPP", "PWR", "POWER", "VSYS"},
}

_POWERED_CATEGORIES = {
    "mcu", "ic", "sensor", "imu", "barometer", "gps", "magnetometer",
    "current_sensor", "regulator", "power", "radio", "esc", "motor_driver",
    "storage", "level_shifter", "buzzer", "temperature", "camera",
    "capacitor", "connector",
}
_GROUND_CATEGORIES = _POWERED_CATEGORIES | {"button", "switch"}
_POWER_RAILS = {"VCC_3V3", "VCC_5V", "VIN"}
_VIN_CATEGORIES = {"regulator", "esc", "motor_driver", "power"}
_BTN_LABELS = ("reset", "boot", "user", "mode", "wake", "menu", "pairing", "power")


def _alnum(s: str) -> str:
    return "".join(ch for ch in str(s).upper() if ch.isalnum())


def _canon_rail(name: str):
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
    comp_up = {str(p).upper() for p in component_parts if p}
    for e in connections:
        for side in ("from", "to"):
            node = e.get(side)
            if not node or str(node).upper() in comp_up:
                continue
            canon = _canon_rail(node) or _canon_rail(e.get("signal", ""))
            if canon is None:
                continue
            e[side] = canon[0]
        rail = _canon_rail(e.get("signal", "")) or _canon_rail(e.get("from")) or _canon_rail(e.get("to"))
        if rail is not None:
            e["signal"] = rail[0]
            e["type"] = "Ground" if rail[1] == "ground" else "Power"
            e["net_type"] = rail[1]
    return connections


def materialize_ground(connections: list, components: list) -> list:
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


def materialize_power(connections: list, components: list) -> list:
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
                continue
            rail, pin = "VCC_3V3", "VCC"
        connections.append({
            "from": rail, "from_pin": rail,
            "to": pn, "to_pin": pin,
            "type": "Power", "signal": rail, "net_type": "power",
        })
    return connections


def ensure_controls(components: list, prompt: str) -> list:
    p = (prompt or "").lower()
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

    have_sw = sum(1 for c in components if (c.get("category") or "").lower() == "switch")
    wants_sw = bool(re.search(r"\bslide[\s-]*switch\b|bpower[\s-]*switch\b|\bspdt\b|\bon[\s/_-]*off\b", p))
    if not wants_sw and re.search(r"\bswitch\b", p) and not re.search(r"switch(ing|-?mode|ed)\b", p):
        wants_sw = True
    if wants_sw and have_sw == 0:
        components.append({"part_number": "SW_SLIDE_SPDT", "role": "Slide Switch", "category": "switch", "quantity": 1, "priority": "medium"})

    ic_categories = {"ic", "mcu", "sensor", "imu", "barometer", "gps", "magnetometer", "regulator", "motor_driver", "radio", "power"}
    ic_count = sum(1 for c in components if c.get("category") in ic_categories)
    decap_count = sum(
        c.get("quantity", 1)
        for c in components
        if c.get("category") == "capacitor" and "decoup" in (c.get("role") or "").lower()
    )
    if ic_count > 0 and decap_count < ic_count:
        deficit = ic_count - decap_count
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
    return components


@dataclass
class AgentMessage:
    from_agent: str
    to_agent: str
    type: str
    data: dict
    status: str = "pending"


@dataclass
class AgentResult:
    agent: str
    success: bool
    data: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)
    review_notes: list = field(default_factory=list)


class BaseAgent:
    def __init__(self, name: str):
        self.name = name
        self.messages: list[AgentMessage] = []

    async def process(self, input_data: dict) -> AgentResult:
        raise NotImplementedError

    def add_message(self, msg: AgentMessage):
        self.messages.append(msg)


# ═══════════════════════════════════════════════════════════════════════════
# OrchestratorAgent — now uses parallel DAG from agent_runtime.py
# ═══════════════════════════════════════════════════════════════════════════

class OrchestratorAgent:
    """Main orchestrator — uses PlannerAgent + SupervisorAgent for parallel DAG execution."""

    def __init__(self):
        self.name = "Orchestrator"
        self.planner = PlannerAgent()
        self.supervisor = default_supervisor()

    async def run_full_pipeline(self, prompt: str) -> PipelineResult:
        """Run the full pipeline as a parallel DAG with HarnessOS lifecycle."""
        from app.services.ai_service import generate_circuit_json

        result = PipelineResult()

        # ── 1. HarnessOS run setup ──
        run_id = ""
        try:
            run_id = create_run(
                workspace_id="ws_circuit_ai",
                project_id="proj_circuit_ai",
                session_type="pipeline",
            )
        except Exception:
            pass

        # ── 2. LLM primary path ──
        llm_components = []
        llm_connections = []
        dropped_parts: set[str] = set()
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
            print("[ORCHESTRATOR] LLM timed out, falling back to rule-based")
        except Exception as e:
            print(f"[ORCHESTRATOR] LLM failed: {e}, falling back to rule-based")

        # ── 3. Build intent ──
        from app.services.pipeline import IntentExtractor, SystemPlanner, ComponentSelector

        if llm_components:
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
            intent = IntentExtractor.extract(prompt)

        result.intent = intent
        system_design = SystemPlanner.plan(intent)
        result.system_design = system_design

        # ── 4. Build components from LLM output or fallback ──
        components = []
        if llm_components:
            from app.services.ai_service import PART_ROLES
            seen_parts: dict[str, int] = {}
            for i, comp in enumerate(llm_components):
                cat = comp.category if comp.category not in ("processor",) else "mcu"
                part_num = str(comp.part or comp.part_name or comp.ref).strip()
                part_key = part_num.upper()
                if part_key and part_key in seen_parts:
                    idx = seen_parts[part_key]
                    components[idx]["quantity"] = int(components[idx].get("quantity", 1)) + 1
                    continue
                role = comp.description or comp.value or comp.part or "Component"
                if role.strip().upper() == part_key:
                    for pn, r in PART_ROLES.items():
                        if pn.upper() in part_key or part_key in pn.upper():
                            role = r
                            break
                comp_entry = {
                    "part_number": part_num, "role": role, "category": cat,
                    "quantity": 1, "priority": "critical" if cat == "mcu" else "high" if cat in ("sensor", "regulator") else "medium",
                    "ref": comp.ref, "footprint": comp.footprint or "", "specs": comp.specs or {},
                }
                if part_key:
                    seen_parts[part_key] = len(components)
                components.append(comp_entry)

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
            components = ComponentSelector.select(system_design, intent)

        # ── 5. Collapse redundant parts ──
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
            components = [comp for i, comp in enumerate(components) if keep_mask[i]]

        # ── 6. Synthesize controls ──
        components = ensure_controls(components, prompt)
        result.components = components

        # ── 7. Build connections from LLM or fallback ──
        if llm_connections:
            connections = []
            for conn in llm_connections:
                if str(conn.from_ref).upper() in dropped_parts or str(conn.to_ref).upper() in dropped_parts:
                    continue
                conn_type = conn.type or conn.net_type or "signal"
                net_name = conn.net_name or conn.signal or ""
                connections.append({
                    "from": conn.from_ref, "from_pin": conn.from_pin or "",
                    "to": conn.to_ref, "to_pin": conn.to_pin or "",
                    "type": conn_type, "signal": net_name, "net_type": conn.net_type or "signal",
                })
        else:
            connections = ConnectionGraphBuilder.build(components, system_design)

        connections = normalize_power_nodes(connections, {c.get("part_number") for c in components})
        connections = materialize_ground(connections, components)
        connections = materialize_power(connections, components)

        # ── 8. Orphan detection ──
        connected_refs: set[str] = set()
        for conn in connections:
            connected_refs.add(str(conn.get("from", "")))
            connected_refs.add(str(conn.get("to", "")))
        connected_refs -= {"GND", "VCC_3V3", "VCC_5V", "VIN", "VCC", "3V3", "5V"}
        orphan_components = [
            c for c in components
            if str(c.get("part_number", "")) not in connected_refs
            and str(c.get("ref", "")) not in connected_refs
        ]
        for comp in orphan_components:
            pn = comp.get("part_number", "")
            cat = comp.get("category", "")
            if cat in ("ic", "mcu", "sensor", "imu", "barometer", "gps", "regulator"):
                connections.append({"from": "VCC_3V3", "from_pin": "VCC_3V3", "to": pn, "to_pin": "VCC", "type": "Power", "signal": "VCC_3V3", "net_type": "power"})
                connections.append({"from": pn, "from_pin": "GND", "to": "GND", "to_pin": "GND", "type": "Ground", "signal": "GND", "net_type": "ground"})

        result.connection_graph = connections

        # ── 9. Create HarnessOS issues for each pipeline stage ──
        issue_ids: dict[str, str] = {}
        stage_names = ["schematic", "pcb", "bom", "critic"]
        for s in stage_names:
            try:
                iss_id = create_issue(project_id="proj_circuit_ai", task=s)
                issue_ids[s] = iss_id
            except Exception:
                pass

        # ── 10. Parallel DAG with Critic review loop ──
        # Schematic → PCB (serial chain), Critic runs after in review loop.
        # execute_with_review will re-execute schematic/pcb if critic finds errors.

        tasks = [
            Task(
                id="t_sch",
                name="Generate schematic + netlist + ERC",
                agent="schematic",
                data={
                    "components": components, "connections": connections,
                    "system_design": system_design,
                    "run_id": run_id,
                    "issue_id": issue_ids.get("schematic", ""),
                    "intent": intent,
                },
                depends_on=[],
            ),
            Task(
                id="t_pcb",
                name="Design PCB + BOM + manufacturing",
                agent="pcb",
                data={
                    "components": components, "system_design": system_design,
                    "run_id": run_id,
                    "issue_id": issue_ids.get("pcb", ""),
                    "intent": intent,
                },
                depends_on=["t_sch"],
            ),
        ]

        critic_task = Task(
            id="t_critic",
            name="Critic review",
            agent="critic",
            data={
                "reviews": [],
                "run_id": run_id,
                "issue_id": issue_ids.get("critic", ""),
                "components": components,
                "connections": connections,
                "intent": intent,
            },
            depends_on=["t_sch", "t_pcb"],
        )

        for t in tasks:
            if t.agent == "schematic":
                t.data["components"] = components
                t.data["connections"] = connections
                t.data["system_design"] = system_design
            elif t.agent == "pcb":
                t.data["components"] = components
                t.data["system_design"] = system_design

        task_results = await self.supervisor.execute_with_review(tasks, critic_task)

        # ── 11. Extract results ──
        sch_result = task_results.get("t_sch")
        if sch_result and sch_result.success:
            result.schematic = sch_result.data.get("schematic", {})
            result.netlist = sch_result.data.get("netlist", [])
            result.erc_issues = sch_result.data.get("erc_issues", [])
        else:
            # Fallback sequential
            result.netlist = NetlistGenerator.generate(connections, components)
            result.schematic = SchematicGenerator.generate(components, connections, system_design)
            result.erc_issues = ERCChecker.check(components, connections)

        pcb_result = task_results.get("t_pcb")
        if pcb_result and pcb_result.success:
            result.pcb = pcb_result.data.get("pcb", {})
            result.bom = pcb_result.data.get("bom", [])
            result.block_diagram = pcb_result.data.get("block_diagram", {})
            result.manufacturing = pcb_result.data.get("manufacturing", {})
        else:
            result.pcb = PCBGenerator.generate(components, system_design)
            result.bom = BOMGenerator.generate(components)
            result.block_diagram = BlockDiagramGenerator.generate(system_design, components)
            result.manufacturing = ManufacturingPackage.generate(result.pcb, result.bom, result.components)

        critic_result = task_results.get("t_critic")
        if critic_result and critic_result.success:
            critic_issues = critic_result.data.get("critic_issues", [])
            for issue in critic_issues:
                if isinstance(issue, dict):
                    sev = issue.get("severity", "info")
                    msg = issue.get("message", "")
                    comp = issue.get("component", "")
                    tag = "[Critic Err]" if sev == "error" else "[Critic Warn]" if sev == "warning" else "[Critic]"
                    line = f"{tag} {msg}"
                    if comp:
                        line += f" ({comp})"
                    result.warnings.append(line)
                else:
                    result.warnings.append(f"[Critic] {issue}")

        # ── 12. Circuit JSON ──
        try:
            title = result.schematic.get("title") or result.title or f"Circuit AI — {intent.get('domain', 'General').title()} Design"
            circuit_json = create_circuit_json(
                title=title, description=prompt,
                components=components, connections=connections,
            )
            result.circuit_json = circuit_json_to_dict(circuit_json)
            result.title = title
        except Exception as e:
            result.warnings.append(f"Circuit JSON generation warning: {e}")

        # ── 13. SVG Schematic ──
        try:
            result.svg_schematic = generate_schematic_svg(
                components=components, connections=connections,
                title=result.schematic.get("title", "Circuit AI Design"),
            )
        except Exception as e:
            result.warnings.append(f"SVG generation warning: {e}")

        # ── 14. Flux AI Intelligence Layer (parallel batch) ──
        flux_tasks = [
            self._run_flux_analyze_and_enhance(prompt, components, connections),
            self._run_flux_circuit_reasoning(prompt, components, connections),
            self._run_flux_erc_drc(components, connections),
            self._run_flux_bom_intelligence(components),
        ]
        flux_results = await asyncio.gather(*flux_tasks, return_exceptions=True)

        for fr in flux_results:
            if isinstance(fr, dict):
                result.erc_issues.extend(fr.get("erc_issues", []))
                result.warnings.extend(fr.get("warnings", []))
                if "circuit_reasoning" in fr:
                    result.circuit_reasoning = fr["circuit_reasoning"]
                if "bom_intelligence" in fr:
                    result.bom_intelligence = fr["bom_intelligence"]

        # ── 15. Log artifacts ──
        if run_id:
            try:
                register_artifact(
                    project_id="proj_circuit_ai",
                    kind="circuit_json",
                    path="",
                    workspace_id="ws_circuit_ai",
                    metadata={"component_count": len(components), "connection_count": len(connections)},
                )
                log_event(run_id, "pipeline.completed", {"prompt": prompt[:80], "components": len(components), "connections": len(connections)})
                finish_run(run_id)
            except Exception:
                pass

        if not result.title:
            domain = (system_design.get("domain") or intent.get("domain") or "General").title()
            mcu_part = (intent.get("mcu") or "Circuit").upper()
            result.title = f"Circuit AI — {domain} {mcu_part} Design"

        # ── 16. Log to Agent Memory ──
        try:
            from app.services.agent_memory import (
                log_user_prompt, log_design_iteration, log_pipeline_result,
                log_conversation_turn,
            )
            log_user_prompt(prompt, intent)
            log_design_iteration(
                iteration=1,
                component_count=len(components),
                connection_count=len(connections),
                erc_error_count=len([e for e in result.erc_issues if e.get("severity") == "error"]),
                summary=result.title or prompt[:100],
            )
            log_pipeline_result(
                prompt=prompt,
                component_count=len(components),
                connection_count=len(connections),
                erc_count=len(result.erc_issues),
                success=result.success,
                duration_s=0.0,  # caller can override
            )
        except Exception:
            pass

        result.success = len(result.errors) == 0
        print(f"[ORCHESTRATOR] Parallel pipeline complete! Components: {len(components)}, Connections: {len(connections)}")
        return result

    async def _run_flux_analyze_and_enhance(self, prompt: str, components: list, connections: list) -> dict:
        try:
            from app.services.ai_engineer import analyze_and_enhance
            ai_analysis = analyze_and_enhance(prompt, components, connections)
            issues = []
            warnings = []
            if ai_analysis.get("review", {}).get("erc_issues"):
                for issue in ai_analysis["review"]["erc_issues"]:
                    issues.append({
                        "severity": issue.get("severity", "info"), "message": issue.get("message", ""),
                        "component": issue.get("component", ""), "pin": issue.get("pin", ""),
                        "suggestion": issue.get("suggestion", ""), "source": "ai_engineer",
                    })
            if ai_analysis.get("review", {}).get("optimization_suggestions"):
                for opt in ai_analysis["review"]["optimization_suggestions"]:
                    warnings.append(f"[AI Engineer] {opt}")
            return {"erc_issues": issues, "warnings": warnings}
        except Exception as e:
            return {"erc_issues": [], "warnings": [f"[FLUX_AI] AI Engineer skipped: {e}"]}

    async def _run_flux_circuit_reasoning(self, prompt: str, components: list, connections: list) -> dict:
        try:
            from app.services.circuit_reasoning import enhance_with_circuit_reasoning
            cr = enhance_with_circuit_reasoning(prompt, components, connections)
            warnings = []
            if cr.get("template_circuits"):
                warnings.append(f"[CircuitReasoning] Applied {len(cr['template_circuits'])} template circuits")
            if cr.get("recommendations"):
                for rec in cr["recommendations"]:
                    warnings.append(f"[CircuitReasoning] {rec}")
            return {"circuit_reasoning": cr, "warnings": warnings, "erc_issues": []}
        except Exception as e:
            return {"circuit_reasoning": None, "warnings": [f"[FLUX_AI] Circuit Reasoning skipped: {e}"], "erc_issues": []}

    async def _run_flux_erc_drc(self, components: list, connections: list) -> dict:
        try:
            from app.services.erc_drc import run_full_analysis
            report = run_full_analysis(components, connections)
            issues = []
            warnings = []
            if report.erc_issues:
                for issue in report.erc_issues:
                    issues.append({
                        "severity": issue.severity, "message": issue.message,
                        "component": issue.component, "pin": issue.pin,
                        "suggestion": issue.suggestion, "source": "erc_drc",
                    })
            if report.drc_issues:
                for issue in report.drc_issues:
                    warnings.append(f"[DRC] {issue.message}")
            if report.power_budget:
                warnings.append(f"[PowerBudget] Total: {report.power_budget.get('total_power_w', 0):.3f}W | Estimate: {report.power_budget.get('battery_life_hours', 'N/A')}h")
            return {"erc_issues": issues, "warnings": warnings}
        except Exception as e:
            return {"erc_issues": [], "warnings": [f"[FLUX_AI] ERC/DRC skipped: {e}"]}

    async def _run_flux_bom_intelligence(self, components: list) -> dict:
        try:
            from app.services.bom_intelligence import bom_intelligence_report
            report = bom_intelligence_report(components)
            warnings = []
            if report.get("risk_items"):
                for item in report["risk_items"][:3]:
                    warnings.append(f"[BOM] {item.get('part_number','')}: {item.get('risk','')}")
            if report.get("cost_savings"):
                total_saved = sum(s.get("estimated_savings", 0) for s in report["cost_savings"])
                warnings.append(f"[BOM] Potential savings: ${total_saved:.2f}")
            return {"bom_intelligence": report, "warnings": warnings, "erc_issues": []}
        except Exception as e:
            return {"bom_intelligence": None, "warnings": [f"[FLUX_AI] BOM Intelligence skipped: {e}"], "erc_issues": []}

    @staticmethod
    def _detect_domain(prompt: str) -> str:
        text = prompt.lower()
        if any(w in text for w in ["drone", "quadcopter", "flight controller", "fc", "uav"]):
            return "drone"
        if any(w in text for w in ["robot", "robotic", "rover", "arm"]):
            return "robot"
        if any(w in text for w in ["iot", "smart home", "sensor node", "weather station"]):
            return "iot"
        if any(w in text for w in ["led", "light", "neopixel", "ws2812"]):
            return "led"
        if any(w in text for w in ["power", "battery", "monitor"]):
            return "power"
        if any(w in text for w in ["gps", "tracker", "telemetry"]):
            return "telemetry"
        return "general"

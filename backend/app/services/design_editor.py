"""
Conversational design editor.

Applies a natural-language change request ("add a buzzer", "remove the GPS",
"change MCU to STM32H743", "make it 4-layer", "add decoupling caps") to an
existing component list, then re-runs the deterministic downstream pipeline so
the whole design (connections, schematic, ERC, PCB, BOM, firmware) stays
consistent. This is what powers the chat AI-agent loop (/api/v2/refine).
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any, Optional

from app.services.pipeline import (
    IntentExtractor, SystemPlanner, ConnectionGraphBuilder, NetlistGenerator,
    SchematicGenerator, ERCChecker, PCBGenerator,
    BOMGenerator, BlockDiagramGenerator, ManufacturingPackage,
)


class DesignEditor:
    """Parse a chat instruction and mutate the component list."""

    @classmethod
    def apply(cls, instruction: str, components: list, intent: dict) -> tuple[list, dict, str, bool]:
        """Returns (components, intent, summary, handled). handled=False means the
        rule engine couldn't confidently map the request → caller may try the LLM."""
        text = (instruction or "").lower().strip()
        comps: list[dict] = [dict(c) for c in (components or [])]
        intent = dict(intent or {})
        changes: list[str] = []
        did = False  # whether a concrete change was actually made

        def present(pn: str) -> bool:
            return any(str(c.get("part_number", "")).upper() == pn.upper() for c in comps)

        def matches(c: dict, token: str) -> bool:
            t = token.lower().strip()
            if not t:
                return False
            return (t in str(c.get("part_number", "")).lower()
                    or t == str(c.get("category", "")).lower()
                    or t in str(c.get("role", "")).lower()
                    or t == str(c.get("ref", "")).lower())

        def add(pn: str, category: str, role: str, qty: int = 1, priority: str = "high") -> bool:
            if present(pn):
                return False
            comps.append({"part_number": pn, "category": category, "role": role,
                          "quantity": qty, "priority": priority})
            return True

        # ── REMOVE / DELETE ──
        m = re.search(r'\b(?:remove|delete|drop|get rid of|take out|without)\b\s+(?:the\s+|a\s+|an\s+)?(.+)', text)
        if m:
            target = re.sub(r'[.!?]+$', '', m.group(1)).strip()
            target = re.sub(r'\b(component|part|chip|from (the )?(circuit|design|board))\b', '', target).strip()
            before = len(comps)
            comps = [c for c in comps if not matches(c, target)]
            n = before - len(comps)
            if n:
                changes.append(f"Removed {n} part(s) matching '{target}'"); did = True
            else:
                changes.append(f"Nothing matched '{target}' to remove")

        # ── REPLACE A WITH B / CHANGE MCU TO X ──
        m = re.search(r'\b(?:replace|change|swap|switch|use)\b\s+(?:the\s+)?(.+?)\s+\b(?:to|with|for|into|instead of)\b\s+([a-z0-9][\w\-\.]+)', text)
        if m:
            src, dst = m.group(1).strip(), m.group(2).strip().upper()
            tgt = next((c for c in comps if matches(c, src)), None)
            if not tgt and ("mcu" in src or "microcontroller" in src or "processor" in src):
                tgt = next((c for c in comps if c.get("category") == "mcu"), None)
            if tgt:
                old = tgt.get("part_number")
                tgt["part_number"] = dst
                changes.append(f"Changed {old} → {dst}"); did = True
            else:
                changes.append(f"Couldn't find '{src}' to replace")

        # ── LAYER COUNT ──
        m = re.search(r'(\d+)\s*[- ]?layer', text)
        if m:
            intent["_layers"] = max(1, min(int(m.group(1)), 8))
            changes.append(f"Set board to {intent['_layers']} layers"); did = True

        # ── ADD (named parts + common fixes) ──
        add_intent = bool(re.search(r'\b(add|include|put|insert|attach|connect|need|also|fix|missing)\b', text))
        if add_intent:
            ext = IntentExtractor.extract(instruction)
            added: list[str] = []
            for n in ext.get("named_parts", []):
                if add(n["part_number"], n["category"], n["role"]):
                    added.append(n["part_number"])
            # common engineering fixes
            if ("decoupling" in text or "bypass cap" in text) and add("CL10B104KB8NNNC", "capacitor", "Decoupling Capacitor", 10, "high"):
                added.append("decoupling caps")
            if re.search(r'pull[- ]?up', text) and add("RC0603FR-0710KL", "resistor", "Pull-up Resistor", 4, "high"):
                added.append("pull-up resistors")
            if "level shifter" in text or "level-shifter" in text:
                if add("TXB0108PWR", "level_shifter", "Level Shifter", 1, "high"):
                    added.append("level shifter")
            if "regulator" in text and not any(c.get("category") == "regulator" for c in comps):
                if add("AMS1117-3.3", "regulator", "3.3V Regulator", 1, "critical"):
                    added.append("AMS1117-3.3")
            if "crystal" in text or "oscillator" in text:
                if add("ABM3B-8.000MHZ", "crystal", "Crystal Oscillator", 1, "high"):
                    added.append("crystal")
            if added:
                changes.append("Added: " + ", ".join(added)); did = True

        if not changes:
            changes.append("I couldn't map that to a specific change.")

        return comps, intent, "; ".join(changes), did


_LLM_EDIT_SYSTEM = (
    "You are an expert hardware engineer editing an EXISTING circuit. You receive the current "
    "circuit as JSON (components + connections) and a change request. Apply the change and return "
    "ONLY a JSON object with keys:\n"
    '  "components": [{"part_number","category","role","quantity"}],\n'
    '  "connections": [{"from","from_pin","to","to_pin","type","signal"}],\n'
    '  "summary": "one short sentence describing what you changed".\n'
    "Rules: keep all existing parts and connections unless the request changes them. Use real "
    "manufacturer part numbers. 'from'/'to' are part_number strings. category is one of: mcu, ic, "
    "sensor, imu, barometer, gps, magnetometer, regulator, power, radio, esc, motor_driver, "
    "connector, storage, crystal, capacitor, resistor, diode, led, mosfet, buzzer, level_shifter, "
    "other. type is one of: SPI, I2C, UART, USB, Power, Ground, GPIO, PWM, Analog, signal. Return the "
    "FULL updated component and connection lists, not just the delta."
)


async def llm_edit(instruction: str, components: list, connections: list, intent: dict
                   ) -> Optional[tuple[list, list, str]]:
    """Use the LLM to apply a complex/free-form edit. Returns (components, connections, summary)
    or None if the LLM is unavailable or returns nothing usable."""
    try:
        from app.services.ai_service import client, MODEL
    except Exception:
        return None

    current = {
        "components": [{
            "part_number": c.get("part_number") or c.get("part"),
            "category": c.get("category", "other"),
            "role": c.get("role", ""),
            "quantity": c.get("quantity", 1),
        } for c in (components or [])],
        "connections": [{
            "from": cn.get("from") or cn.get("from_component"),
            "from_pin": cn.get("from_pin", ""),
            "to": cn.get("to") or cn.get("to_component"),
            "to_pin": cn.get("to_pin", ""),
            "type": cn.get("type") or cn.get("net_type", "signal"),
            "signal": cn.get("signal", "") or cn.get("net_name", ""),
        } for cn in (connections or [])],
    }
    user = (f"Current circuit:\n{json.dumps(current, ensure_ascii=False)}\n\n"
            f"Change request: {instruction}\n\nReturn the full updated circuit JSON.")
    try:
        resp = await asyncio.wait_for(
            client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "system", "content": _LLM_EDIT_SYSTEM},
                          {"role": "user", "content": user}],
                response_format={"type": "json_object"},
                temperature=0.2,
            ),
            timeout=float(os.getenv("LLM_PIPELINE_TIMEOUT", "45")),
        )
        data = json.loads(resp.choices[0].message.content)
    except Exception as e:
        print(f"[REFINE] LLM edit failed: {e}")
        return None

    raw_comps = data.get("components") or []
    ncomps = []
    for c in raw_comps:
        pn = str(c.get("part_number") or c.get("part") or "").strip()
        if not pn:
            continue
        ncomps.append({
            "part_number": pn, "category": (c.get("category") or "other").lower(),
            "role": c.get("role", "") or c.get("description", ""),
            "quantity": c.get("quantity", 1) or 1, "priority": c.get("priority", "high"),
        })
    if not ncomps:
        return None
    nconns = []
    for cn in (data.get("connections") or []):
        frm, to = str(cn.get("from", "")).strip(), str(cn.get("to", "")).strip()
        if not frm or not to:
            continue
        nconns.append({
            "from": frm, "from_pin": cn.get("from_pin", ""), "to": to, "to_pin": cn.get("to_pin", ""),
            "type": cn.get("type", "signal"), "signal": cn.get("signal", "") or cn.get("net", ""),
            "net_type": cn.get("type", "signal"),
        })
    summary = (data.get("summary") or "Applied your change.").strip()
    return ncomps, nconns, summary


_ASK_SYSTEM = (
    "You are an expert embedded-hardware engineer assistant inside an EDA tool (Circuit AI). "
    "Answer the user's question about THEIR circuit, which is provided as JSON context. Be accurate, "
    "concise and practical: explain components, power architecture, buses/interfaces, trade-offs, and "
    "review the design for issues (missing decoupling, voltage mismatches, floating pins, etc.) when "
    "asked. Use light markdown — **bold**, `code`, and bullet lists. You are in ASK mode and CANNOT "
    "modify the design; if the user asks you to add/remove/change something, briefly tell them to "
    "switch to Agent mode. Keep answers under ~180 words unless they ask for more detail."
)


async def answer_question(question: str, components: list, connections: list,
                          intent: dict, history: list) -> Optional[str]:
    """Answer a question about the current design (Ask mode). Returns markdown text or None."""
    try:
        from app.services.ai_service import client, MODEL
    except Exception:
        return None

    ctx = {
        "components": [{
            "part_number": c.get("part_number") or c.get("part"),
            "category": c.get("category", "other"),
            "role": c.get("role", ""),
        } for c in (components or [])],
        "connections": [{
            "from": cn.get("from") or cn.get("from_component"),
            "to": cn.get("to") or cn.get("to_component"),
            "signal": cn.get("signal", "") or cn.get("net_name", ""),
            "type": cn.get("type") or cn.get("net_type", "signal"),
        } for cn in (connections or [])],
        "intent": {k: v for k, v in (intent or {}).items() if not k.startswith("_")},
    }
    msgs: list[dict] = [{"role": "system", "content": _ASK_SYSTEM}]
    for h in (history or [])[-6:]:
        role = "assistant" if h.get("role") == "assistant" else "user"
        content = str(h.get("content", ""))[:1200]
        if content:
            msgs.append({"role": role, "content": content})
    has_design = bool(ctx["components"])
    ctx_str = f"Current circuit:\n{json.dumps(ctx, ensure_ascii=False)}\n\n" if has_design else "(No design generated yet — answer as a general hardware question.)\n\n"
    msgs.append({"role": "user", "content": f"{ctx_str}Question: {question}"})

    try:
        resp = await asyncio.wait_for(
            client.chat.completions.create(model=MODEL, messages=msgs, temperature=0.3),
            timeout=float(os.getenv("LLM_PIPELINE_TIMEOUT", "45")),
        )
        return (resp.choices[0].message.content or "").strip() or None
    except Exception as e:
        print(f"[ASK] failed: {e}")
        return None


def assemble_design(components: list, intent: dict, prompt: str = "",
                    connections: Optional[list] = None) -> dict[str, Any]:
    """Run the downstream pipeline for a component list. If `connections` is provided
    (e.g. from the LLM editor) they are used as-is; otherwise built deterministically."""
    intent = dict(intent or {})
    system_design = SystemPlanner.plan(intent)

    if connections is None:
        connections = ConnectionGraphBuilder.build(components, system_design)
    netlist = NetlistGenerator.generate(connections, components)
    schematic = SchematicGenerator.generate(components, connections, system_design)
    erc = ERCChecker.check(components, connections)
    pcb = PCBGenerator.generate(components, system_design)

    # honour an explicit layer change from the chat instruction
    layers = intent.get("_layers")
    if layers:
        pcb.setdefault("board", {})["layers"] = layers
        pcb["layer_stackup"] = []  # let the frontend fall back to its preset for this count

    bom = BOMGenerator.generate(components)

    block = BlockDiagramGenerator.generate(system_design, components)
    manufacturing = ManufacturingPackage.generate(pcb, bom)

    circuit_json: dict = {}
    try:
        from app.services.circuit_json import create_circuit_json, circuit_json_to_dict
        circuit_json = circuit_json_to_dict(create_circuit_json(
            title=schematic.get("title", "Circuit AI Design"),
            description=prompt, components=components, connections=connections,
        ))
    except Exception:
        pass

    return {
        "components": components, "connection_graph": connections, "netlist": netlist,
        "schematic": schematic, "erc_issues": erc, "pcb": pcb, "bom": bom,
        "firmware": {}, "block_diagram": block, "manufacturing": manufacturing,
        "circuit_json": circuit_json, "system_design": system_design, "intent": intent,
    }

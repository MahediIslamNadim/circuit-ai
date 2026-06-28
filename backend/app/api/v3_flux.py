"""
Circuit AI 3.0 — Flux AI Alternative Engine

New API endpoints:
  POST /api/v3/generate         — Full AI pipeline (NL → schematic → PCB → BOM)
  POST /api/v3/copilot          — AI Copilot chat (ask questions, get suggestions)
  POST /api/v3/optimize         — Optimize existing design
  POST /api/v3/auto-route       — AI-powered auto-routing
  POST /api/v3/component-search — AI-powered component search
  GET  /api/v3/design-score     — Score a design (physics-aware)
"""

import json
import re
import math
import asyncio
from typing import Optional
from dataclasses import dataclass, field, asdict
from fastapi import APIRouter, HTTPException, Request, Depends
from pydantic import BaseModel, model_validator

# ─── Request/Response Models ───

class CopilotRequest(BaseModel):
    message: str
    context: Optional[dict] = None  # current design context
    session_id: Optional[str] = None  # conversation session for history

class OptimizeRequest(BaseModel):
    design: Optional[dict] = None  # current circuit design (full object)
    # Allow direct/flat params as fallback
    circuit_type: Optional[str] = None
    components: Optional[list] = None
    goals: Optional[list] = None  # ["minimize_cost", "minimize_size", "maximize_reliability"]

    @model_validator(mode="after")
    def validate_not_empty(self):
        if not self.design and not self.circuit_type and not self.components:
            raise ValueError("At least one of 'design', 'circuit_type', or 'components' must be provided")
        return self

    def get_design(self) -> dict:
        if self.design:
            return self.design
        # Build design from flat params
        design = {}
        if self.circuit_type:
            design["circuit_type"] = self.circuit_type
        if self.components:
            design["components"] = [{"category": c.lower() if isinstance(c, str) else c} for c in self.components]
        return design

class AutoRouteRequest(BaseModel):
    design: dict
    constraints: Optional[dict] = None

class ComponentSearchRequest(BaseModel):
    query: str
    category: Optional[str] = None

class DesignScoreRequest(BaseModel):
    design: Optional[dict] = None
    circuit_type: Optional[str] = None
    components: Optional[list] = None

    @model_validator(mode="after")
    def validate_not_empty(self):
        if not self.design and not self.circuit_type and not self.components:
            raise ValueError("At least one of 'design', 'circuit_type', or 'components' must be provided")
        return self

    def get_design(self) -> dict:
        if self.design:
            return self.design
        design = {}
        if self.circuit_type:
            design["circuit_type"] = self.circuit_type
        if self.components:
            design["components"] = [{"category": c.lower() if isinstance(c, str) else c} for c in self.components]
        return design

# ─── AI Copilot Engine ───

COPILOT_SYSTEM_PROMPT = """You are Circuit AI Copilot — an expert electronics engineering assistant integrated into a browser-based EDA tool. You help users design circuits through natural language conversation.

## Core Capabilities
1. **Circuit Design** — Design complete circuits from NL descriptions
2. **Component Selection** — Recommend optimal components with specific part numbers
3. **Design Review** — Analyze existing designs, find issues, suggest improvements
4. **Troubleshooting** — Debug circuit issues systematically
5. **Education** — Explain electronics concepts and best practices
6. **PCB Layout** — Placement, routing, stackup, DRC advice

## Response Guidelines
- Be concise but thorough. Use markdown for readability.
- Include **specific part numbers** (e.g. STM32F405RGT6, AMS1117-3.3, ICM-42688-P)
- Provide **reasoning** behind your suggestions
- When the user asks for a design change (add/remove/replace component), respond with a JSON block inside ```json ... ``` that the frontend can use.

## Structured Output (for design operations)
When the user wants to modify the design, include this JSON block:
```json
{
  "action": "add_component" | "remove_component" | "modify_component" | "add_connection" | "review" | "generate",
  "component": { "part_number": "...", "category": "...", "value": "...", "ref": "..." },
  "reason": "Why this change is needed"
}
```

## Always consider
- Component availability & cost
- Power consumption & thermal management
- Signal integrity for high-speed designs
- DFM constraints
- EMC/EMI considerations
- Decoupling capacitors on every IC VCC pin
- Pull-up resistors on I2C lines
- Current-limiting resistors on LEDs
"""

import uuid
import time
import traceback


class ConversationSession:
    """Tracks conversation history for a copilot session."""
    
    def __init__(self, session_id: str = None):
        self.session_id = session_id or str(uuid.uuid4())[:8]
        self.messages: list[dict] = []
        self.created_at = time.time()
        self.last_active = time.time()
    
    def add_message(self, role: str, content: str):
        self.messages.append({"role": role, "content": content})
        self.last_active = time.time()
    
    def get_history(self, max_tokens: int = 2000) -> list[dict]:
        """Get conversation history, trimming old messages to stay within token budget."""
        # Rough estimate: 1 token ≈ 4 chars
        budget_chars = max_tokens * 4
        result = []
        total = 0
        for msg in reversed(self.messages):
            cost = len(msg["content"]) + 50  # overhead
            if total + cost > budget_chars:
                break
            result.insert(0, msg)
            total += cost
        return result


class AICopilot:
    """AI Copilot — conversational circuit design assistant with real LLM integration."""
    
    # Session storage (in-memory; consider Redis for production)
    _sessions: dict[str, ConversationSession] = {}
    
    def __init__(self, ai_service):
        self.ai_service = ai_service
        # Cache the llm client
        self._client = None
        self._model = None
    
    def _get_client(self):
        if self._client is None:
            from app.services.ai_service import client, MODEL
            self._client = client
            self._model = MODEL
        return self._client, self._model
    
    def _get_or_create_session(self, session_id: str = None) -> ConversationSession:
        if session_id and session_id in self._sessions:
            sess = self._sessions[session_id]
            sess.last_active = time.time()
            return sess
        sess = ConversationSession(session_id)
        self._sessions[sess.session_id] = sess
        # Cleanup old sessions (>30 min idle)
        now = time.time()
        stale = [sid for sid, s in self._sessions.items() if now - s.last_active > 1800]
        for sid in stale:
            del self._sessions[sid]
        return sess
    
    def _build_context_prompt(self, context: dict = None) -> str:
        """Build detailed circuit context for the system prompt."""
        if not context:
            return ""
        parts = []
        components = context.get("components", []) or context.get("result", {}).get("components", [])
        if components:
            parts.append(f"**Current Design — {len(components)} components:**")
            for c in components:
                ref = c.get("ref", c.get("part_number", "?"))
                cat = c.get("category", "other")
                val = c.get("value", "")
                pn = c.get("part_number", c.get("part_name", ""))
                parts.append(f"- {ref} ({cat}): {pn} {f'({val})' if val else ''}")
        
        connections = context.get("connection_graph", []) or context.get("result", {}).get("connection_graph", [])
        if connections:
            parts.append(f"\n**Connections: {len(connections)} nets**")
        
        erc = context.get("erc_issues", []) or context.get("result", {}).get("erc_issues", [])
        if erc:
            parts.append(f"\n**ERC Issues: {len(erc)}**")
            for issue in erc[:5]:
                parts.append(f"- [{issue.get('severity','info')}] {issue.get('message','')}")
        
        schematic = context.get("schematic", {}) or context.get("result", {}).get("schematic", {})
        if schematic:
            parts.append(f"\n**Title:** {schematic.get('title', 'Untitled')}")
        
        return "\n".join(parts)
    
    async def _call_llm_with_retry(self, messages: list[dict], max_retries: int = 2) -> str | None:
        """Call the LLM with retry logic. Returns None if all retries fail."""
        client, model = self._get_client()
        last_error = None
        
        for attempt in range(max_retries + 1):
            try:
                response = await asyncio.wait_for(
                    client.chat.completions.create(
                        model=model,
                        messages=messages,
                        temperature=0.7,
                        max_tokens=1500,
                    ),
                    timeout=45.0
                )
                content = response.choices[0].message.content
                if content and content.strip():
                    return content.strip()
            except asyncio.TimeoutError:
                last_error = "LLM timed out (45s)"
            except Exception as e:
                last_error = str(e)
                if attempt < max_retries:
                    await asyncio.sleep(1.0 * (attempt + 1))
        return None
    
    def _parse_structured_response(self, text: str) -> dict | None:
        """Extract a JSON block from the LLM response for structured actions."""
        # Try ```json ... ``` block first
        m = re.search(r'```json\s*([\s\S]*?)```', text)
        if m:
            try:
                return json.loads(m.group(1).strip())
            except json.JSONDecodeError:
                pass
        # Try bare {...} as last resort
        m = re.search(r'\{[^{}]*"action"[\s\S]*?\}', text)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
        return None
    
    def _build_llm_messages(self, message: str, context: dict = None, session: ConversationSession = None) -> list[dict]:
        """Build the full messages array for the LLM call."""
        system = COPILOT_SYSTEM_PROMPT
        ctx_prompt = self._build_context_prompt(context)
        if ctx_prompt:
            system += f"\n\n## Current Design Context\n{ctx_prompt}"
        
        messages = [{"role": "system", "content": system}]
        
        # Add conversation history
        if session:
            for msg in session.get_history():
                messages.append(msg)
        
        # Add current user message
        messages.append({"role": "user", "content": message})
        return messages
    
    async def chat(self, message: str, context: dict = None) -> dict:
        """Process a copilot message and return structured response.
        
        Returns:
            dict with keys: type, message, structured (optional), session_id (optional)
        """
        # Get or create conversation session
        session_id = (context or {}).get("session_id")
        session = self._get_or_create_session(session_id)
        session.add_message("user", message)
        
        # Build LLM messages
        llm_messages = self._build_llm_messages(message, context, session)
        
        # Try LLM call with retry
        llm_response = await self._call_llm_with_retry(llm_messages)
        
        if llm_response:
            session.add_message("assistant", llm_response)
            
            # Try to parse structured data
            structured = self._parse_structured_response(llm_response)
            
            # Clean JSON blocks from displayed message (show them as structured data)
            display_text = re.sub(r'```json[\s\S]*?```', '', llm_response).strip()
            
            result = {
                "type": "text",
                "message": display_text or llm_response,
                "session_id": session.session_id,
            }
            if structured:
                result["structured"] = structured
            return result
        
        # LLM unavailable — use intelligent fallback
        fallback_text = self._intelligent_fallback(message, context)
        session.add_message("assistant", fallback_text)
        return {
            "type": "text",
            "message": fallback_text,
            "session_id": session.session_id,
        }
    
    def _intelligent_fallback(self, message: str, context: dict = None) -> str:
        """Generate a context-aware response when the LLM is unavailable.
        
        Uses the actual rule engines (DesignOptimizer, ComponentSearchEngine, etc.)
        instead of hardcoded text.
        """
        msg = message.lower()
        design = context or {}
        lines = []
        
        # Try to use DesignOptimizer for review/score requests
        if any(w in msg for w in ["review", "score", "grade", "optimize", "improve"]):
            try:
                result = DesignOptimizer.optimize(design, ["maximize_reliability"])
                score = result.get("score", 75)
                grade = result.get("grade", "B")
                issues = result.get("issues", [])
                suggestions = result.get("suggestions", [])
                
                lines.append(f"**Design Review — Grade: {grade} ({score}/100)**\n")
                if issues:
                    lines.append("**Issues Found:**")
                    for iss in issues[:5]:
                        sev = "❌" if iss.get("severity") == "high" else "⚠️"
                        lines.append(f"- {sev} **{iss.get('severity','info').title()}**: {iss.get('message','')}")
                        if iss.get("fix"):
                            lines.append(f"  → {iss['fix']}")
                if suggestions:
                    lines.append("\n**Suggestions:**")
                    for s in suggestions[:3]:
                        lines.append(f"- {s.get('message','')}")
                return "\n".join(lines)
            except Exception:
                pass
        
        # Try ComponentSearchEngine for component/part requests
        if any(w in msg for w in ["component", "part", "chip", "ic", "sensor", "mcu"]):
            # Extract a potential search term
            search_term = message.strip()
            for prefix in ["find ", "search ", "recommend ", "suggest ", "show "]:
                if search_term.lower().startswith(prefix):
                    search_term = search_term[len(prefix):].strip()
            if len(search_term) > 2:
                try:
                    results = ComponentSearchEngine.search(search_term)
                    if results:
                        lines.append(f"**Component Search Results for \"{search_term}\":**\n")
                        for r in results[:6]:
                            pn = r.get("part", r.get("part_number", "?"))
                            desc = r.get("desc", r.get("description", ""))
                            price = r.get("price", "?")
                            pkg = r.get("package", "")
                            lines.append(f"- **{pn}** — {desc} (${price}, {pkg})")
                        return "\n".join(lines)
                except Exception:
                    pass
        
        # Try to detect circuit design generation request
        if any(w in msg for w in ["design", "generate", "build", "create", "make", "circuit"]):
            lines.append("**Circuit Design Assistant**\n")
            lines.append("I'd be happy to help design a circuit! Since the AI model is currently unavailable, here's a quick template:")
            lines.append("")
            lines.append("To generate a complete design, please try:")
            lines.append("1. Click one of the **example prompts** above")
            lines.append("2. Or use the chat with a detailed description like:")
            lines.append('   _"Design an STM32 flight controller with IMU, barometer, and 6 PWM outputs"_')
            lines.append("3. Or click **Generate** with a prompt in the main input")
            return "\n".join(lines)
        
        # PCB / Layout requests
        if any(w in msg for w in ["pcb", "layout", "rout", "board", "placement"]):
            lines.append("**PCB Layout Guidelines:**\n")
            lines.append("1. **Decoupling caps** within 5mm of each IC VCC pin")
            lines.append("2. **Star topology** for power distribution")
            lines.append("3. **I2C lines**: 4.7kΩ pull-ups, keep unterminated stubs short")
            lines.append("4. **SPI lines**: series resistors (22-33Ω) near source for signal integrity")
            lines.append("5. **Differential pairs** (USB, HDMI): matched length, 90Ω impedance")
            lines.append("6. **Ground plane**: unbroken under high-speed traces, via stitching around edges")
            return "\n".join(lines)
        
        # General help response with available capabilities
        lines.append("**Circuit AI Copilot**\n")
        lines.append("I can help you with:")
        lines.append("- 🔧 **Circuit Design** — Describe what you want to build")
        lines.append("- 📋 **Component Selection** — Specific part recommendations")
        lines.append("- ⚡ **Optimization** — Cost, size, reliability trade-offs")
        lines.append("- 🛣️ **PCB Layout** — Placement, routing, stackup advice")
        lines.append("- 📊 **Design Review** — Find issues and get a score")
        lines.append("- 🔍 **Troubleshooting** — Debug circuit problems")
        lines.append("")
        lines.append("_Note: The AI model is currently unavailable. Responses are from local rules._")
        lines.append("_Please ensure your API key is configured for full AI features._")
        return "\n".join(lines)


# ─── Design Optimizer ───

class DesignOptimizer:
    """AI-powered design optimization engine."""
    
    @staticmethod
    def optimize(design: dict, goals: list = None) -> dict:
        """Optimize a circuit design based on goals."""
        if goals is None:
            goals = ["minimize_cost", "minimize_size"]
        
        suggestions = []
        score = 100
        issues = []
        
        components = design.get("components", [])
        connections = design.get("connections", [])
        
        # Check 1: Decoupling capacitors
        ic_count = sum(1 for c in components if c.get("category") in ("mcu", "ic", "sensor", "regulator"))
        cap_count = sum(1 for c in components if c.get("category") == "capacitor")
        
        if ic_count > 0 and cap_count < ic_count:
            missing = ic_count - cap_count
            issues.append({
                "type": "missing_decoupling",
                "severity": "high",
                "message": f"Missing {missing} decoupling capacitor(s). Each IC needs at least one 100nF cap.",
                "fix": f"Add {missing}x 100nF ceramic capacitors near IC power pins"
            })
            score -= missing * 5
        
        # Check 2: LED current limiting resistors
        led_count = sum(1 for c in components if c.get("category") == "led")
        resistor_count = sum(1 for c in components if c.get("category") == "resistor")
        
        if led_count > 0:
            led_resistors = sum(1 for c in components if "led" in c.get("role", "").lower() and c.get("category") == "resistor")
            if led_resistors < led_count:
                issues.append({
                    "type": "missing_led_resistor",
                    "severity": "high",
                    "message": f"{led_count} LED(s) found but only {led_resistors} current-limiting resistor(s).",
                    "fix": "Add 330Ω-1kΩ resistor in series with each LED"
                })
                score -= 10
        
        # Check 3: Power regulation
        has_regulator = any(c.get("category") == "regulator" for c in components)
        has_mcu = any(c.get("category") == "mcu" for c in components)
        
        if has_mcu and not has_regulator:
            issues.append({
                "type": "missing_regulator",
                "severity": "medium",
                "message": "No voltage regulator found. MCU needs stable power supply.",
                "fix": "Add AMS1117-3.3 LDO regulator for 3.3V MCU power"
            })
            score -= 15
        
        # Check 4: Unconnected components
        connected_parts = set()
        for conn in connections:
            connected_parts.add(conn.get("from_ref", ""))
            connected_parts.add(conn.get("to_ref", ""))
        
        all_parts = set(c.get("ref", "") for c in components)
        unconnected = all_parts - connected_parts
        
        if unconnected:
            issues.append({
                "type": "unconnected_components",
                "severity": "high",
                "message": f"Unconnected components: {', '.join(unconnected)}",
                "fix": "Add connections for all components to complete the circuit"
            })
            score -= len(unconnected) * 8
        
        # Check 5: I2C pull-up resistors
        has_i2c = any(c.get("category") in ("sensor", "imu", "barometer") for c in components)
        if has_i2c:
            has_pullup = any("pull" in c.get("role", "").lower() for c in components)
            if not has_pullup:
                issues.append({
                    "type": "missing_i2c_pullup",
                    "severity": "medium",
                    "message": "I2C devices detected but no pull-up resistors found.",
                    "fix": "Add 4.7kΩ-10kΩ pull-up resistors on SDA and SCL lines"
                })
                score -= 10
        
        # Check 6: Crystal load capacitors
        has_crystal = any(c.get("category") == "crystal" for c in components)
        if has_crystal:
            crystal_caps = sum(1 for c in components if c.get("category") == "capacitor" and "load" in c.get("role", "").lower())
            if crystal_caps < 2:
                issues.append({
                    "type": "missing_crystal_caps",
                    "severity": "medium",
                    "message": "Crystal oscillator needs load capacitors (typically 22pF).",
                    "fix": "Add 2x 22pF capacitors from crystal pins to GND"
                })
                score -= 8
        
        # Generate optimization suggestions based on goals
        if "minimize_cost" in goals:
            suggestions.append({
                "type": "cost_optimization",
                "message": "Cost optimization: Consider using 0402 passives instead of 0603 (cheaper in bulk)"
            })
            suggestions.append({
                "type": "cost_optimization", 
                "message": "Use generic STM32F103 instead of F405 if you don't need FPU (saves ~$3)"
            })
        
        if "minimize_size" in goals:
            suggestions.append({
                "type": "size_optimization",
                "message": "Size optimization: Use 0402 or 0201 passives for smaller footprint"
            })
            suggestions.append({
                "type": "size_optimization",
                "message": "Consider QFN packages instead of QFP for ICs (smaller footprint)"
            })
        
        if "maximize_reliability" in goals:
            suggestions.append({
                "type": "reliability_optimization",
                "message": "Reliability: Add TVS diodes on all external connectors for ESD protection"
            })
            suggestions.append({
                "type": "reliability_optimization",
                "message": "Add reverse polarity protection diode on power input"
            })
        
        return {
            "score": max(0, score),
            "grade": "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F",
            "issues": issues,
            "suggestions": suggestions,
            "component_count": len(components),
            "connection_count": len(connections),
            "optimization_goals": goals,
        }


# ─── Auto Router ───

class AutoRouter:
    """AI-powered PCB auto-router."""
    
    @staticmethod
    def generate_routes(design: dict, constraints: dict = None) -> dict:
        """Generate PCB routing from circuit design."""
        if constraints is None:
            constraints = {
                "board_width_mm": 50,
                "board_height_mm": 50,
                "trace_width_mm": 0.25,
                "clearance_mm": 0.25,
                "via_drill_mm": 0.3,
                "via_pad_mm": 0.6,
                "layers": 2,
            }
        
        components = design.get("components", [])
        connections = design.get("connections", [])
        
        # Generate component placements (grid-based)
        placements = []
        grid_x, grid_y = 5, 5  # 5mm grid
        cols = max(1, int(constraints["board_width_mm"] / grid_x))
        
        for i, comp in enumerate(components):
            row = i // cols
            col = i % cols
            placements.append({
                "ref": comp.get("ref", f"U{i+1}"),
                "part_number": comp.get("part_number", ""),
                "x_mm": 5 + col * grid_x,
                "y_mm": 5 + row * grid_y,
                "rotation": 0,
                "layer": "top",
                "category": comp.get("category", "other"),
            })
        
        # Generate traces from connections
        traces = []
        trace_width = constraints["trace_width_mm"]
        
        # Build placement lookup
        placement_map = {p["ref"]: p for p in placements}
        
        for conn in connections:
            from_ref = conn.get("from_ref", "")
            to_ref = conn.get("to_ref", "")
            
            if from_ref in placement_map and to_ref in placement_map:
                fp = placement_map[from_ref]
                tp = placement_map[to_ref]
                
                # Simple Manhattan routing
                mid_x = (fp["x_mm"] + tp["x_mm"]) / 2
                
                traces.append({
                    "net_name": conn.get("net_name", f"NET_{from_ref}_{to_ref}"),
                    "from_ref": from_ref,
                    "from_pin": conn.get("from_pin", ""),
                    "to_ref": to_ref,
                    "to_pin": conn.get("to_pin", ""),
                    "width_mm": trace_width,
                    "layer": "top",
                    "type": conn.get("type", "signal"),
                    "path": [
                        {"x": fp["x_mm"], "y": fp["y_mm"]},
                        {"x": mid_x, "y": fp["y_mm"]},
                        {"x": mid_x, "y": tp["y_mm"]},
                        {"x": tp["x_mm"], "y": tp["y_mm"]},
                    ],
                })
        
        # Generate vias for layer transitions
        vias = []
        if constraints.get("layers", 2) > 1:
            # Add ground vias near each component
            for p in placements:
                if p["category"] in ("mcu", "ic", "sensor"):
                    vias.append({
                        "x_mm": p["x_mm"] + 2,
                        "y_mm": p["y_mm"] + 2,
                        "drill_mm": constraints["via_drill_mm"],
                        "pad_mm": constraints["via_pad_mm"],
                        "net": "GND",
                    })
        
        # Generate ground pour
        ground_pour = {
            "layer": "bottom",
            "net": "GND",
            "clearance_mm": constraints["clearance_mm"],
            "fill_style": "solid",
            "polygon": [
                {"x": 0, "y": 0},
                {"x": constraints["board_width_mm"], "y": 0},
                {"x": constraints["board_width_mm"], "y": constraints["board_height_mm"]},
                {"x": 0, "y": constraints["board_height_mm"]},
            ],
        }
        
        # Board outline
        board_outline = {
            "width_mm": constraints["board_width_mm"],
            "height_mm": constraints["board_height_mm"],
            "corner_radius_mm": 1.0,
            "mounting_holes": [
                {"x_mm": 2.5, "y_mm": 2.5, "diameter_mm": 3.0},
                {"x_mm": constraints["board_width_mm"] - 2.5, "y_mm": 2.5, "diameter_mm": 3.0},
                {"x_mm": 2.5, "y_mm": constraints["board_height_mm"] - 2.5, "diameter_mm": 3.0},
                {"x_mm": constraints["board_width_mm"] - 2.5, "y_mm": constraints["board_height_mm"] - 2.5, "diameter_mm": 3.0},
            ],
        }
        
        # DRC check
        drc_violations = AutoRouter._check_drc(placements, traces, constraints)
        
        return {
            "placements": placements,
            "traces": traces,
            "vias": vias,
            "ground_pour": ground_pour,
            "board_outline": board_outline,
            "constraints": constraints,
            "drc_violations": drc_violations,
            "stats": {
                "total_traces": len(traces),
                "total_vias": len(vias),
                "routed_nets": len(set(t["net_name"] for t in traces)),
                "unrouted_nets": max(0, len(connections) - len(traces)),
                "board_area_sqmm": constraints["board_width_mm"] * constraints["board_height_mm"],
                "trace_length_mm_mm": sum(
                    math.sqrt((p["path"][-1]["x"] - p["path"][0]["x"])**2 + 
                             (p["path"][-1]["y"] - p["path"][0]["y"])**2)
                    for p in traces if "path" in p
                ),
            },
        }
    
    @staticmethod
    def _check_drc(placements: list, traces: list, constraints: dict) -> list:
        """Check design rules."""
        violations = []
        clearance = constraints.get("clearance_mm", 0.25)
        
        # Check component spacing
        for i, p1 in enumerate(placements):
            for p2 in placements[i+1:]:
                dist = math.sqrt((p1["x_mm"] - p2["x_mm"])**2 + (p1["y_mm"] - p2["y_mm"])**2)
                if dist < 2.0:  # Min 2mm between components
                    violations.append({
                        "type": "component_placement",
                        "severity": "warning",
                        "message": f"Components {p1['ref']} and {p2['ref']} are only {dist:.1f}mm apart (min 2mm recommended)",
                    })
        
        # Check board boundaries
        for p in placements:
            if p["x_mm"] < 2 or p["y_mm"] < 2:
                violations.append({
                    "type": "board_edge",
                    "severity": "error",
                    "message": f"Component {p['ref']} is too close to board edge",
                })
        
        return violations


# ─── Component Search Engine ───

class ComponentSearchEngine:
    """AI-powered component search with intelligent matching."""
    
    CATALOG = {
        "mcu": [
            {"part": "STM32F405RGT6", "desc": "ARM Cortex-M4, 168MHz, 1MB Flash", "price": 8.50, "package": "LQFP-64"},
            {"part": "STM32H743VIT6", "desc": "ARM Cortex-M7, 480MHz, 2MB Flash", "price": 15.00, "package": "LQFP-100"},
            {"part": "ESP32-S3-WROOM-1-N16R8", "desc": "WiFi/BLE, Dual-core 240MHz", "price": 3.50, "package": "Module"},
            {"part": "RP2040", "desc": "Dual-core ARM M0+, 133MHz", "price": 1.00, "package": "QFN-56"},
            {"part": "ATmega328P-AU", "desc": "8-bit AVR, 20MHz, 32KB Flash", "price": 2.00, "package": "TQFP-32"},
            {"part": "nRF52840", "desc": "BLE 5.0, ARM M4F, 64MHz", "price": 5.00, "package": "QFN-73"},
        ],
        "sensor": [
            {"part": "ICM-42688-P", "desc": "6-axis IMU, 32kHz ODR", "price": 4.50, "package": "LGA-14"},
            {"part": "MPU-6000", "desc": "6-axis IMU, 8kHz ODR", "price": 2.00, "package": "QFN-24"},
            {"part": "BMI088", "desc": "High-g IMU, 6.4kHz", "price": 6.00, "package": "LGA-16"},
            {"part": "BMP280", "desc": "Barometer, ±1hPa accuracy", "price": 1.50, "package": "LGA-8"},
            {"part": "MS5611-01BA03", "desc": "High-res barometer, 0.012hPa", "price": 5.00, "package": "MSOP-8"},
        ],
        "regulator": [
            {"part": "AMS1117-3.3", "desc": "LDO, 3.3V, 1A", "price": 0.10, "package": "SOT-223"},
            {"part": "MP2307DN", "desc": "Buck, 3A, 4.75-23V in", "price": 0.50, "package": "SOIC-8"},
            {"part": "MP1584EN", "desc": "Buck, 3A, 4.5-28V in", "price": 0.30, "package": "SOIC-8"},
            {"part": "TLV62569", "desc": "Buck, 2A, 1.8-5.5V in", "price": 0.80, "package": "SOT-23-5"},
        ],
        "connector": [
            {"part": "USB_C_16P", "desc": "USB-C 2.1, 16-pin SMD", "price": 0.15, "package": "SMD"},
            {"part": "JST_GH_1.25_4P", "desc": "JST-GH 1.25mm, 4-pin", "price": 0.10, "package": "SMD"},
            {"part": "JST_PH_2.0_2P", "desc": "JST-PH 2.0mm, 2-pin", "price": 0.05, "package": "SMD"},
            {"part": "Conn_01x04", "desc": "Pin header, 2.54mm, 4-pin", "price": 0.02, "package": "THT"},
        ],
        "radio": [
            {"part": "NRF24L01+", "desc": "2.4GHz, 2Mbps, SPI", "price": 1.00, "package": "Module"},
            {"part": "LORA_SX1276", "desc": "LoRa, 868/915MHz", "price": 3.00, "package": "Module"},
            {"part": "CC1101", "desc": "Sub-1GHz, 500kbps", "price": 2.00, "package": "QFN-20"},
        ],
    }
    
    @classmethod
    def search(cls, query: str, category: str = None) -> list:
        """Search components with AI-powered matching."""
        results = []
        query_lower = query.lower()
        
        categories = [category] if category else cls.CATALOG.keys()
        
        for cat in categories:
            if cat not in cls.CATALOG:
                continue
            for comp in cls.CATALOG[cat]:
                score = 0
                part_lower = comp["part"].lower()
                desc_lower = comp["desc"].lower()
                
                # Exact match
                if query_lower == part_lower:
                    score = 100
                # Part number contains query
                elif query_lower in part_lower:
                    score = 80
                # Description contains query
                elif query_lower in desc_lower:
                    score = 60
                # Keyword match
                else:
                    keywords = query_lower.split()
                    for kw in keywords:
                        if kw in part_lower:
                            score += 30
                        if kw in desc_lower:
                            score += 15
                
                if score > 0:
                    results.append({
                        **comp,
                        "category": cat,
                        "relevance_score": score,
                    })
        
        # Sort by relevance
        results.sort(key=lambda x: x["relevance_score"], reverse=True)
        return results[:10]  # Top 10 results


# ─── Auth Dependency (optional — allows anonymous but tracks user when available) ───

from app.services.auth_service import get_user_from_token as _get_user
from app.services.auth_service import UserProfile as _UserProfile


async def _optional_user(request: Request) -> Optional[_UserProfile]:
    """Extract user from Bearer token if present; return None for anonymous."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
        user = _get_user(token)
        return user
    return None


# ─── Router Setup ───

router = APIRouter(prefix="/api/v3", tags=["v3"])

# Import ai_service from parent module
from app.services.ai_service import generate_circuit_json
copilot = AICopilot(generate_circuit_json)


class V3GenerateRequest(BaseModel):
    prompt: str
    project_name: Optional[str] = None


@router.post("/generate")
async def v3_generate(request: V3GenerateRequest, user=Depends(_optional_user)):
    """Full AI generation pipeline — NL prompt → complete circuit design (Flux AI)."""
    if not request.prompt or len(request.prompt.strip()) < 3:
        raise HTTPException(status_code=400, detail="Prompt too short")
    from app.services.agents import OrchestratorAgent
    orchestrator = OrchestratorAgent()
    result = await orchestrator.run_full_pipeline(request.prompt)
    return {
        "success": result.success,
        "project_id": result.project_id,
        "title": result.title or "Circuit AI Design",
        "intent": result.intent,
        "system_design": result.system_design,
        "components": result.components,
        "connection_graph": result.connection_graph,
        "netlist": result.netlist,
        "schematic": result.schematic,
        "erc_issues": result.erc_issues,
        "pcb": result.pcb,
        "bom": result.bom,
        "block_diagram": result.block_diagram,
        "manufacturing": result.manufacturing,
        "circuit_json": result.circuit_json,
        "svg_schematic": result.svg_schematic,
        "warnings": result.warnings,
        "errors": result.errors,
        "ai_analysis": getattr(result, 'ai_analysis', None),
        "circuit_reasoning": getattr(result, 'circuit_reasoning', None),
        "erc_drc_report": getattr(result, 'erc_drc_report', None),
        "bom_intelligence": getattr(result, 'bom_intelligence', None),
    }


@router.post("/copilot")
async def copilot_chat(request: CopilotRequest, user=Depends(_optional_user)):
    """AI Copilot — conversational circuit design assistant."""
    try:
        # Merge session_id into context for conversation tracking
        ctx = request.context or {}
        if request.session_id:
            ctx["session_id"] = request.session_id
        response = await copilot.chat(request.message, ctx)
        return {"success": True, **response}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/optimize")
async def optimize_design(request: OptimizeRequest, user=Depends(_optional_user)):
    """Optimize an existing circuit design."""
    try:
        result = DesignOptimizer.optimize(request.get_design(), request.goals)
        return {"success": True, **result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/auto-route")
async def auto_route(request: AutoRouteRequest, user=Depends(_optional_user)):
    """AI-powered PCB auto-routing."""
    try:
        result = AutoRouter.generate_routes(request.design, request.constraints)
        return {"success": True, **result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/component-search")
async def component_search(request: ComponentSearchRequest, user=Depends(_optional_user)):
    """AI-powered component search."""
    try:
        results = ComponentSearchEngine.search(request.query, request.category)
        return {"success": True, "results": results, "count": len(results)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/design-score")
async def design_score(request: DesignScoreRequest, user=Depends(_optional_user)):
    """Score a circuit design (physics-aware)."""
    try:
        result = DesignOptimizer.optimize(request.get_design(), ["maximize_reliability"])
        return {"success": True, **result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/design-validate")
async def design_validate(request: DesignScoreRequest, user=Depends(_optional_user)):
    """Quick design rule check — returns issues without full optimization."""
    try:
        design = request.get_design()
        components = design.get("components", [])
        issues = []
        warnings = []

        # Check: ICs without decoupling capacitors
        ic_cats = ("mcu", "ic", "sensor", "regulator", "imu", "gps", "radio")
        ic_count = sum(1 for c in components if c.get("category") in ic_cats)
        cap_count = sum(1 for c in components if c.get("category") == "capacitor")
        if ic_count > 0 and cap_count < ic_count:
            issues.append({
                "rule": "missing_decoupling",
                "severity": "error",
                "message": f"{ic_count} IC(s) but only {cap_count} capacitor(s). Each IC needs a 100nF decoupling cap.",
            })

        # Check: No power components
        power_cats = ("regulator", "power", "battery")
        has_power = any(c.get("category") in power_cats for c in components)
        if not has_power and len(components) > 3:
            warnings.append({
                "rule": "no_power_source",
                "severity": "warning",
                "message": "No power source (regulator/battery) found in design.",
            })

        # Check: Ground connections
        has_gnd = any(
            "gnd" in str(c.get("category", "")).lower() or
            any("gnd" in str(p).lower() for p in c.get("pins", []))
            for c in components
        )
        if not has_gnd and len(components) > 2:
            warnings.append({
                "rule": "no_ground",
                "severity": "warning",
                "message": "No explicit ground connections found.",
            })

        # Check: Minimum components for a circuit
        if len(components) < 2:
            issues.append({
                "rule": "too_few_components",
                "severity": "error",
                "message": "Design has fewer than 2 components. A circuit needs at least a power source and load.",
            })

        # Score summary
        error_count = sum(1 for i in issues if i["severity"] == "error")
        warn_count = len(warnings)
        passed = error_count == 0

        return {
            "success": True,
            "valid": passed,
            "summary": f"{error_count} error(s), {warn_count} warning(s)",
            "issues": issues,
            "warnings": warnings,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

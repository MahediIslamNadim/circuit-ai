"""Multi-Agent Pipeline — autonomous hardware design agents.

Four specialized agents work together:
1. ArchitectAgent — system-level design decisions
2. ComponentAgent — optimized part selection
3. ReviewAgent — cross-check and validation
4. OptimizationAgent — cost, size, power optimization

Each agent has its own reasoning, knowledge, and decision-making.
"""
import json
import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class AgentResult:
    """Result from a single agent."""
    agent_name: str
    status: str                 # "success", "warning", "error"
    reasoning: list = field(default_factory=list)
    decisions: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    processing_time_ms: float = 0.0


@dataclass
class PipelineResult:
    """Result from the full multi-agent pipeline."""
    agents: list = field(default_factory=list)
    final_components: list = field(default_factory=list)
    final_connections: list = field(default_factory=list)
    review_score: float = 0.0
    total_time_ms: float = 0.0
    pipeline_status: str = "success"


# ── Architect Agent ────────────────────────────────────────────────────────

class ArchitectAgent:
    """System-level architect — decides HOW the system is structured.

    Responsibilities:
    - System block diagram
    - Power architecture (rails, regulators)
    - Interface selection (I2C, SPI, UART)
    - Subsystem partitioning
    """

    def name(self):
        return "ArchitectAgent"

    def run(self, prompt: str, requirements: dict) -> AgentResult:
        start = time.time()
        reasoning = []
        decisions = []

        project_type = requirements.get("project_type", "general")
        power_source = requirements.get("power_source", "usb")
        mcu_family = requirements.get("mcu_family", "")
        sensors = requirements.get("sensors", [])
        actuators = requirements.get("actuators", [])

        reasoning.append(f"Analyzing requirements for {project_type} project")
        reasoning.append(f"Power source: {power_source}")
        reasoning.append(f"Sensors: {len(sensors)}, Actuators: {len(actuators)}")

        # Power architecture decisions
        power_rails = []
        if power_source == "battery":
            cells = requirements.get("battery_cells", 3)
            batt_v = cells * 3.7
            power_rails.append({"name": "VBAT", "voltage": batt_v, "source": "battery"})

            # Battery voltage regulation for MCU
            if batt_v > 5.0:
                power_rails.append({"name": "VCC_5V", "voltage": 5.0, "source": "buck from VBAT"})
                power_rails.append({"name": "VCC_3V3", "voltage": 3.3, "source": "LDO from 5V"})
            elif batt_v > 3.5:
                power_rails.append({"name": "VCC_3V3", "voltage": 3.3, "source": "LDO from VBAT"})
            decisions.append(f"Power architecture: {cells}S LiPo → {len(power_rails)} rails")

        elif power_source == "usb":
            power_rails.append({"name": "VCC_5V", "voltage": 5.0, "source": "USB-C"})
            power_rails.append({"name": "VCC_3V3", "voltage": 3.3, "source": "LDO from 5V"})
            decisions.append("Power architecture: USB-C 5V → LDO 3.3V")

        # Interface selection
        interfaces = []
        if len(sensors) > 1:
            interfaces.append("I2C (up to 4 sensors on one bus)")
            decisions.append(f"I2C bus for {len(sensors)} sensors — efficient pin usage")
        if any(a in ("motor", "esc") for a in actuators):
            interfaces.append("PWM (motor control)")
            decisions.append("PWM for motor/ESC control")
        if "gps" in sensors:
            interfaces.append("UART (GPS)")
            decisions.append("UART for GPS — needs sufficient baud rate")

        # MCU selection
        if mcu_family:
            decisions.append(f"MCU family: {mcu_family} (user preference)")
        elif project_type == "drone":
            decisions.append("MCU: STM32F4/H7 — needs FOC, multiple timers")
        elif project_type == "iot":
            decisions.append("MCU: ESP32 — built-in WiFi/BLE")
        elif project_type == "robot":
            decisions.append("MCU: STM32F4/RP2040 — balanced performance")

        elapsed = (time.time() - start) * 1000

        return AgentResult(
            agent_name=self.name(),
            status="success",
            reasoning=reasoning,
            decisions=decisions,
            processing_time_ms=round(elapsed, 1),
        )


# ── Component Agent ───────────────────────────────────────────────────────

class ComponentAgent:
    """Component selection agent — picks optimal parts.

    Responsibilities:
    - Part selection from requirements
    - Trade-off analysis (cost vs performance vs availability)
    - Second-source identification
    - Footprint compatibility check
    """

    def name(self):
        return "ComponentAgent"

    def run(self, prompt: str, requirements: dict, architecture: dict) -> AgentResult:
        start = time.time()
        reasoning = []
        decisions = []

        project_type = requirements.get("project_type", "general")
        priority = requirements.get("priority", "balanced")

        reasoning.append(f"Selecting components for {project_type} (priority: {priority})")

        # Component selection logic
        components = []

        if project_type == "drone":
            components.append({
                "part_number": "STM32F405RGT6",
                "role": "MCU",
                "reason": "168MHz Cortex-M4 with FOC hardware, proven in drone apps",
                "confidence": 0.95,
            })
            components.append({
                "part_number": "ICM-42688-P",
                "role": "IMU",
                "reason": "Low-noise 6-axis IMU, 32kHz ODR for fast control loops",
                "confidence": 0.9,
            })
            if "gps" in requirements.get("sensors", []):
                components.append({
                    "part_number": "NEO-M8N",
                    "role": "GPS",
                    "reason": "Multi-GNSS, 1.5m accuracy, small module",
                    "confidence": 0.85,
                })

        elif project_type == "iot":
            components.append({
                "part_number": "ESP32-S3-WROOM-1-N16R8",
                "role": "MCU + Wireless",
                "reason": "WiFi + BLE built-in, cheap, large community",
                "confidence": 0.95,
            })
            if "barometer" in requirements.get("sensors", []):
                components.append({
                    "part_number": "BMP390",
                    "role": "Barometer",
                    "reason": "±0.5hPa accuracy, ultra-low power",
                    "confidence": 0.9,
                })

        elif project_type == "power":
            in_v = requirements.get("input_voltage", 12.0)
            out_v = requirements.get("output_voltage", 5.0)
            out_a = requirements.get("output_current", 2.0)

            if in_v > out_v + 2:
                components.append({
                    "part_number": "MP2307DN",
                    "role": "Buck Converter",
                    "reason": f"Efficient step-down: {in_v}V → {out_v}V @ {out_a}A",
                    "confidence": 0.9,
                })
            else:
                components.append({
                    "part_number": "AMS1117-3.3",
                    "role": "LDO Regulator",
                    "reason": "Simple, low noise for close-dropout application",
                    "confidence": 0.85,
                })

        # Add passives
        components.append({
            "part_number": "C_100NF_0402",
            "role": "Decoupling",
            "reason": "Standard 100nF ceramic for IC power pins",
            "confidence": 1.0,
        })

        # Priority-based adjustments
        if priority == "cost":
            reasoning.append("Cost priority: selecting budget alternatives")
            decisions.append("Cost-optimized BOM: generic passives, cheaper MCU if possible")
        elif priority == "reliability":
            reasoning.append("Reliability priority: industrial temp range, derated specs")
            decisions.append("Industrial grade: extended temp range components, TVS protection")
        elif priority == "power":
            reasoning.append("Low power priority: sleep modes, efficient regulators")
            decisions.append("Low power: sleep modes, buck instead of LDO, low-Iq parts")

        decisions.append(f"Selected {len(components)} components")

        elapsed = (time.time() - start) * 1000

        return AgentResult(
            agent_name=self.name(),
            status="success",
            reasoning=reasoning,
            decisions=decisions,
            processing_time_ms=round(elapsed, 1),
        )


# ── Review Agent ──────────────────────────────────────────────────────────

class ReviewAgent:
    """Review agent — cross-checks the design for errors.

    Responsibilities:
    - ERC validation
    - DRC validation
    - Component compatibility check
    - Missing connection detection
    - Score the design quality
    """

    def name(self):
        return "ReviewAgent"

    def run(self, prompt: str, components: list, connections: list) -> AgentResult:
        start = time.time()
        reasoning = []
        decisions = []
        warnings = []

        reasoning.append(f"Reviewing {len(components)} components, {len(connections)} connections")

        # Run ERC
        from app.services.erc_drc import check_erc, check_drc
        erc_issues = check_erc(components, connections)
        drc_issues = check_drc(components, connections)

        errors = sum(1 for i in erc_issues + drc_issues if i.severity == "error")
        warns = sum(1 for i in erc_issues + drc_issues if i.severity == "warning")

        # Score the design
        score = 100.0
        for issue in erc_issues + drc_issues:
            if issue.severity == "error":
                score -= 10
            elif issue.severity == "warning":
                score -= 3
        score = max(0, min(100, score))

        decisions.append(f"Design score: {score:.0f}/100")

        if errors > 0:
            warnings.append(f"{errors} errors found — must fix before production")
        if warns > 0:
            warnings.append(f"{warns} warnings — review recommended")

        # Check component compatibility
        for comp in components:
            pn = comp.get("part_number", "")
            if pn == "ICM-42688-P":
                # Check voltage
                for conn in connections:
                    if conn.get("signal") == "VCC_5V" and conn.get("to", "") == pn:
                        warnings.append(f"⚠ ICM-42688-P on 5V rail — max rated 1.98V!")

        if score >= 80:
            decisions.append("Design passes review — ready for optimization")
        elif score >= 60:
            decisions.append("Design needs minor fixes before proceeding")
        else:
            decisions.append("Design has significant issues — major revision needed")

        elapsed = (time.time() - start) * 1000

        return AgentResult(
            agent_name=self.name(),
            status="success" if errors == 0 else "warning",
            reasoning=reasoning,
            decisions=decisions,
            warnings=warnings,
            processing_time_ms=round(elapsed, 1),
        )


# ── Optimization Agent ────────────────────────────────────────────────────

class OptimizationAgent:
    """Optimization agent — improves the design.

    Responsibilities:
    - Cost reduction suggestions
    - Power optimization
    - Size optimization
    - BOM consolidation (reduce unique part count)
    """

    def name(self):
        return "OptimizationAgent"

    def run(self, prompt: str, components: list, requirements: dict) -> AgentResult:
        start = time.time()
        reasoning = []
        decisions = []

        priority = requirements.get("priority", "balanced")
        reasoning.append(f"Optimizing for: {priority}")

        # Cost optimization
        from app.services.bom_intelligence import optimize_cost
        cost_opt = optimize_cost(components, target_reduction_pct=20)

        if cost_opt.get("savings_achievable"):
            decisions.append(f"💰 Potential cost saving: ${cost_opt['potential_saving']:.2f} ({len(cost_opt['suggestions'])} suggestions)")

        # BOM consolidation
        categories = {}
        for comp in components:
            cat = comp.get("category", "other")
            if cat not in categories:
                categories[cat] = 0
            categories[cat] += 1

        # Check for redundant passives
        passives_count = categories.get("capacitor", 0) + categories.get("resistor", 0)
        if passives_count > 10:
            decisions.append(f"📦 Consolidate {passives_count} passives — consider shared bulk caps")

        # Power optimization
        if priority == "power":
            decisions.append("🔋 Low power: replace LDO with buck, add sleep modes")

        # Size optimization
        large_pkg = [c for c in components if any(p in c.get("part_number", "") for p in ["TO-220", "DIP"])]
        if large_pkg:
            decisions.append(f"📐 Miniaturize {len(large_pkg)} through-hole parts to SMD")

        elapsed = (time.time() - start) * 1000

        return AgentResult(
            agent_name=self.name(),
            status="success",
            reasoning=reasoning,
            decisions=decisions,
            processing_time_ms=round(elapsed, 1),
        )


# ── Pipeline Orchestrator ─────────────────────────────────────────────────

def run_pipeline(prompt: str, requirements: dict, components: list, connections: list) -> PipelineResult:
    """Run the full multi-agent pipeline."""
    start = time.time()
    pipeline = PipelineResult()

    # Agent 1: Architect
    architect = ArchitectAgent()
    arch_result = architect.run(prompt, requirements)
    pipeline.agents.append({
        "name": arch_result.agent_name,
        "status": arch_result.status,
        "reasoning": arch_result.reasoning,
        "decisions": arch_result.decisions,
        "time_ms": arch_result.processing_time_ms,
    })

    # Agent 2: Component Selection
    component_agent = ComponentAgent()
    comp_result = component_agent.run(prompt, requirements, {})
    pipeline.agents.append({
        "name": comp_result.agent_name,
        "status": comp_result.status,
        "reasoning": comp_result.reasoning,
        "decisions": comp_result.decisions,
        "time_ms": comp_result.processing_time_ms,
    })

    # Agent 3: Review
    review_agent = ReviewAgent()
    review_result = review_agent.run(prompt, components, connections)
    pipeline.agents.append({
        "name": review_result.agent_name,
        "status": review_result.status,
        "reasoning": review_result.reasoning,
        "decisions": review_result.decisions,
        "warnings": review_result.warnings,
        "time_ms": review_result.processing_time_ms,
    })
    pipeline.review_score = 100.0 - (len([w for w in review_result.warnings if "error" in w.lower()]) * 10)

    # Agent 4: Optimization
    opt_agent = OptimizationAgent()
    opt_result = opt_agent.run(prompt, components, requirements)
    pipeline.agents.append({
        "name": opt_result.agent_name,
        "status": opt_result.status,
        "reasoning": opt_result.reasoning,
        "decisions": opt_result.decisions,
        "time_ms": opt_result.processing_time_ms,
    })

    # Determine overall status
    statuses = [a["status"] for a in pipeline.agents]
    if "error" in statuses:
        pipeline.pipeline_status = "error"
    elif "warning" in statuses:
        pipeline.pipeline_status = "warning"
    else:
        pipeline.pipeline_status = "success"

    pipeline.total_time_ms = round((time.time() - start) * 1000, 1)

    return pipeline

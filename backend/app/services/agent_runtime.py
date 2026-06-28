"""Agent Runtime — Parallel DAG execution over HarnessOS.

Provides:
  - AgentWorker: base class wrapping HarnessOS leases/checkpoints/events/artifacts
  - PlannerAgent: decomposes a design prompt into a dependency DAG of tasks
  - SupervisorAgent: executes the DAG in parallel batches, handles failures/retries
"""

from __future__ import annotations
import asyncio
import json
import os
import uuid
import time
from dataclasses import dataclass, field
from typing import Optional, Callable, Awaitable
from app.services.harness.service import (
    get_db, create_run, finish_run, create_issue, update_issue_status,
    acquire_lease, release_lease, heartbeat_lease,
    create_checkpoint, log_event, register_artifact,
)
from app.services.agent_memory import log_decision, log_error


# ── Task definition ──────────────────────────────────────────────────────

@dataclass
class Task:
    id: str
    name: str
    agent: str               # agent type name, e.g. "architect", "component"
    depends_on: list[str] = field(default_factory=list)
    data: dict = field(default_factory=dict)
    priority: int = 5
    retry_count: int = 0
    max_retries: int = 2
    status: str = "pending"  # pending | running | done | failed | skipped

    def to_dict(self):
        return {
            "id": self.id, "name": self.name, "agent": self.agent,
            "depends_on": self.depends_on, "priority": self.priority,
            "retry_count": self.retry_count, "max_retries": self.max_retries,
            "status": self.status,
        }


@dataclass
class TaskResult:
    task_id: str
    success: bool
    data: dict = field(default_factory=dict)
    error: str = ""
    artifacts: list[dict] = field(default_factory=list)


# ── AgentWorker base class ───────────────────────────────────────────────

class AgentWorker:
    """Base class for agents that run tasks with HarnessOS integration.

    Subclasses override `process(task) -> dict` to implement their logic.
    """

    name: str = "base"

    async def __call__(self, task: Task) -> TaskResult:
        return await self.run(task)

    async def run(self, task: Task) -> TaskResult:
        """Execute task with HarnessOS lifecycle: lease → process → log decisions → checkpoint → release."""
        task_issue_id = task.data.get("issue_id", "")
        run_id = task.data.get("run_id", "")

        # Acquire HarnessOS lease
        lease_id = ""
        if run_id and task_issue_id:
            try:
                lease_id = acquire_lease(
                    workspace_id="ws_circuit_ai",
                    project_id="proj_circuit_ai",
                    issue_id=task_issue_id,
                    agent_id=f"agent_{self.name}",
                    ttl_minutes=5,
                )
            except Exception:
                lease_id = ""

        log_event(run_id, f"{self.name}.started",
                  {"task": task.id, "name": task.name}, issue_id=task_issue_id)

        try:
            result_data = await self.process(task)

            # Log decisions to agent memory
            self._log_memory(task, result_data)

            # Register artifacts
            artifacts = []
            for art in result_data.pop("artifacts", []):
                try:
                    art_id = register_artifact(
                        workspace_id="ws_circuit_ai",
                        project_id="proj_circuit_ai",
                        issue_id=task_issue_id,
                        kind=art.get("kind", "output"),
                        path=art.get("path", ""),
                        metadata=art.get("metadata", {}),
                    )
                    artifacts.append({"id": art_id, **art})
                except Exception:
                    pass

            # Save checkpoint
            try:
                create_checkpoint(
                    run_id=run_id,
                    issue_id=task_issue_id,
                    title=f"{self.name}: {task.name}",
                    summary=result_data.get("summary", ""),
                    task_status="done",
                    next_step=result_data.get("next_step", ""),
                    artifact_ids=[a.get("id", "") for a in artifacts],
                )
            except Exception:
                pass

            log_event(run_id, f"{self.name}.completed",
                      {"task": task.id, "result_summary": result_data.get("summary", "")}, issue_id=task_issue_id)

            # Release lease
            if lease_id:
                try:
                    release_lease(lease_id)
                except Exception:
                    pass

            if task_issue_id:
                try:
                    update_issue_status(task_issue_id, "done")
                except Exception:
                    pass

            return TaskResult(
                task_id=task.id,
                success=True,
                data=result_data,
                artifacts=artifacts,
            )

        except Exception as e:
            log_event(run_id, f"{self.name}.failed",
                      {"task": task.id, "error": str(e)}, issue_id=task_issue_id)

            if lease_id:
                try:
                    release_lease(lease_id)
                except Exception:
                    pass

            if task_issue_id:
                try:
                    update_issue_status(task_issue_id, "failed")
                except Exception:
                    pass

            return TaskResult(
                task_id=task.id,
                success=False,
                error=str(e),
            )

    def _log_memory(self, task: Task, result_data: dict):
        """Log decisions/errors from this task execution to agent memory."""
        try:
            summary = result_data.get("summary", f"{self.name}: {task.name}")
            log_decision(
                agent=self.name,
                component=task.id,
                action=task.name,
                rationale=summary,
            )
            # Log component choices if present
            for key in ("components", "connections"):
                items = result_data.get(key, [])
                if items:
                    log_decision(
                        agent=self.name,
                        component=key,
                        action=f"generated {len(items)} {key}",
                        rationale=f"{len(items)} {key} produced by {self.name}",
                    )
        except Exception:
            pass  # memory logging is best-effort

    async def process(self, task: Task) -> dict:
        """Override this in subclasses. Return dict with at least 'summary'."""
        raise NotImplementedError


# ── Concrete Agents ──────────────────────────────────────────────────────

class IntentAgent(AgentWorker):
    name = "intent"

    async def process(self, task: Task) -> dict:
        from app.services.pipeline import IntentExtractor
        prompt = task.data.get("prompt", "")
        intent = IntentExtractor.extract(prompt)
        return {
            "summary": f"Parsed intent: {intent.get('high_level', prompt[:80])}",
            "intent": intent,
        }


class ArchitectAgent(AgentWorker):
    name = "architect"

    async def process(self, task: Task) -> dict:
        from app.services.pipeline import SystemPlanner
        intent = task.data.get("intent", {})
        system_design = SystemPlanner.plan(intent)
        return {
            "summary": f"System design: {len(system_design.get('subsystems', []))} subsystems",
            "system_design": system_design,
        }


class ComponentAgent(AgentWorker):
    name = "component"

    async def process(self, task: Task) -> dict:
        from app.services.pipeline import ComponentSelector
        system_design = task.data.get("system_design", {})
        intent = task.data.get("intent", {})
        components = ComponentSelector.select(system_design, intent)
        return {
            "summary": f"Selected {len(components)} components",
            "components": components,
        }


class ConnectionAgent(AgentWorker):
    name = "connection"

    async def process(self, task: Task) -> dict:
        from app.services.pipeline import ConnectionGraphBuilder
        from app.services.agents import normalize_power_nodes, materialize_ground, materialize_power
        components = task.data.get("components", [])
        component_parts = {c.get("part_number") or c.get("part") for c in components}
        connections = ConnectionGraphBuilder.build(
            components, task.data.get("system_design", {})
        )
        connections = normalize_power_nodes(connections, component_parts)
        connections = materialize_ground(connections, components)
        connections = materialize_power(connections, components)
        return {
            "summary": f"Built {len(connections)} connections",
            "connections": connections,
        }


class SchematicAgent(AgentWorker):
    name = "schematic"

    async def process(self, task: Task) -> dict:
        from app.services.pipeline import SchematicGenerator, NetlistGenerator, ERCChecker
        components = task.data.get("components", [])
        connections = task.data.get("connections", [])
        system_design = task.data.get("system_design", {})
        feedback = task.data.get("fix_feedback", [])

        # Apply critic feedback before regenerating
        if feedback:
            print(f"[SchematicAgent] Applying {len(feedback)} critic fixes")
            for fix in feedback:
                msg = fix.get("message", "")
                comp = fix.get("component", "")
                if "regulator" in msg.lower() and comp:
                    if not any(c.get("part_number") == comp for c in components):
                        components.append({
                            "part_number": comp, "role": "Regulator (critic fix)",
                            "category": "regulator", "quantity": 1, "priority": "critical",
                        })

        netlist = NetlistGenerator.generate(connections, components)
        schematic = SchematicGenerator.generate(netlist, system_design)
        erc = ERCChecker.check(components, netlist)
        return {
            "summary": f"Schematic generated: {len(erc)} ERC issues",
            "schematic": schematic,
            "netlist": netlist,
            "erc_issues": erc,
            "components": components,
        }


class PCBAgent(AgentWorker):
    name = "pcb"

    async def process(self, task: Task) -> dict:
        from app.services.pipeline import PCBGenerator, BOMGenerator, BlockDiagramGenerator, ManufacturingPackage
        components = task.data.get("components", [])
        system_design = task.data.get("system_design", {})
        feedback = task.data.get("fix_feedback", [])

        if feedback:
            print(f"[PCBAgent] Applying {len(feedback)} critic fixes")
            for fix in feedback:
                msg = fix.get("message", "")
                comp = fix.get("component", "")
                if "power rail" in msg.lower() and comp:
                    pcb_power = system_design.get("pcb", {}).get("power_rails_override", [])
                    pcb_power.append({"name": comp, "max_current_a": 5.0})
                    system_design.setdefault("pcb", {})["power_rails_override"] = pcb_power

        pcb = PCBGenerator.generate(components, system_design)
        bom = BOMGenerator.generate(components)
        diagram = BlockDiagramGenerator.generate(components, pcb)
        mfg = ManufacturingPackage.generate(pcb, bom)
        return {
            "summary": f"PCB: {pcb.get('board', {}).get('width_mm', 0)}x{pcb.get('board', {}).get('height_mm', 0)}mm, {len(bom)} BOM items",
            "pcb": pcb,
            "bom": bom,
            "block_diagram": diagram,
            "manufacturing": mfg,
            "system_design": system_design,
            "components": components,
        }


@dataclass
class ReviewAnnotation:
    """Annotated feedback from critic — identifies which task/agent to fix."""
    task_id: str           # which task to re-execute
    agent: str             # which agent type
    severity: str          # "error" | "warning" | "info"
    message: str           # human-readable description
    fix_suggestion: str = ""  # what to change
    component: str = ""    # affected component part_number

    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id, "agent": self.agent,
            "severity": self.severity, "message": self.message,
            "fix_suggestion": self.fix_suggestion, "component": self.component,
        }


class CriticAgent(AgentWorker):
    name = "critic"

    async def process(self, task: Task) -> dict:
        issues: list[ReviewAnnotation] = []
        reviews = task.data.get("reviews", [])

        # ── ERC check ──
        erc = task.data.get("erc_issues", [])
        for e in erc:
            if e.get("severity") == "error":
                issues.append(ReviewAnnotation(
                    task_id="t_sch", agent="schematic",
                    severity="error", message=e.get("message", "ERC error"),
                    component=e.get("component_pin", e.get("component", "")),
                ))

        # ── Power budget check ──
        pcb = task.data.get("pcb", {})
        for rail in pcb.get("power_rails", []) if pcb else []:
            current = rail.get("estimated_current_a", 0)
            capacity = rail.get("max_current_a", 0)
            if capacity > 0 and current > capacity * 0.8:
                issues.append(ReviewAnnotation(
                    task_id="t_pcb", agent="pcb",
                    severity="warning",
                    message=f"Power rail {rail.get('name', '')} at {current:.1f}A exceeds 80% of {capacity:.1f}A capacity",
                    fix_suggestion="Increase trace width or select a higher-current regulator",
                    component=rail.get("name", ""),
                ))

        # ── Missing critical components ──
        components = task.data.get("components", [])
        comp_cats = {c.get("category", "") for c in components}
        if "regulator" not in comp_cats and task.data.get("intent", {}).get("power", ""):
            issues.append(ReviewAnnotation(
                task_id="t_comp", agent="component",
                severity="error",
                message="No voltage regulator selected — powered components need a regulated supply",
                fix_suggestion="Add a 3.3V or 5V regulator (e.g. AMS1117-3.3)",
            ))
        if task.data.get("intent", {}).get("mcu") not in ("unknown", "") and "mcu" not in comp_cats:
            issues.append(ReviewAnnotation(
                task_id="t_comp", agent="component",
                severity="error",
                message=f"MCU {task.data.get('intent', {}).get('mcu')} not found in component list",
                fix_suggestion="Ensure MCU is included in the component selection",
            ))

        # ── Review existing reviews (from prior cycles) ──
        for r in reviews:
            data = r.get("data", {})
            erc2 = data.get("erc_issues", []) or []
            for e in erc2:
                if e.get("severity") == "error":
                    issues.append(ReviewAnnotation(
                        task_id="t_sch", agent="schematic",
                        severity="error", message=e.get("message", ""),
                        component=e.get("component_pin", ""),
                    ))

        # ── Robotics DRC check ──
        connections = task.data.get("connections", [])
        try:
            from app.services.robot_drc import robotics_drc
            drc_issues = robotics_drc(components, connections)
            for di in drc_issues:
                issues.append(ReviewAnnotation(
                    task_id="t_sch", agent="schematic",
                    severity=di.get("severity", "warning"),
                    message=di.get("message", ""),
                    component=di.get("component_pin", ""),
                    fix_suggestion=di.get("message", ""),
                ))
        except Exception:
            pass

        return {
            "summary": f"Critic: {len(issues)} issues" if issues else "Critic: all checks passed",
            "critic_issues": [i.to_dict() for i in issues],
            "annotations": [i.to_dict() for i in issues],
        }


# ── PlannerAgent: decompose prompt into task DAG ─────────────────────────

class PlannerAgent:
    """Decomposes a design prompt into a dependency DAG of tasks."""

    def plan(self, prompt: str, run_id: str = "", project_id: str = "proj_circuit_ai") -> list[Task]:
        tasks = []
        lower = prompt.lower()

        has_existing_components = "{components}" in prompt or bool(
            json.loads(prompt.split("|||")[1]) if "|||" in prompt else False
        )

        # Task 1: Intent parsing — always first
        t1 = Task(
            id=f"t_{uuid.uuid4().hex[:8]}",
            name="Parse intent",
            agent="intent",
            data={"prompt": prompt, "run_id": run_id, "project_id": project_id},
            depends_on=[],
        )
        tasks.append(t1)

        prev_id = t1.id

        if not has_existing_components:
            # Task 2: System architecture
            t2 = Task(
                id=f"t_{uuid.uuid4().hex[:8]}",
                name="Design system architecture",
                agent="architect",
                data={"run_id": run_id, "project_id": project_id},
                depends_on=[prev_id],
            )
            tasks.append(t2)
            prev_id = t2.id

            # Task 3: Component selection
            t3 = Task(
                id=f"t_{uuid.uuid4().hex[:8]}",
                name="Select components",
                agent="component",
                data={"run_id": run_id, "project_id": project_id},
                depends_on=[prev_id],
            )
            tasks.append(t3)
            prev_id = t3.id

            # Task 4: Connection graph (depends on components + architecture)
            t4 = Task(
                id=f"t_{uuid.uuid4().hex[:8]}",
                name="Build connection graph",
                agent="connection",
                data={"run_id": run_id, "project_id": project_id},
                depends_on=[t3.id, t2.id],
            )
            tasks.append(t4)
            prev_id = t4.id

        # Task 5: Schematic + netlist + ERC
        t5 = Task(
            id=f"t_{uuid.uuid4().hex[:8]}",
            name="Generate schematic",
            agent="schematic",
            data={"run_id": run_id, "project_id": project_id},
            depends_on=[prev_id],
        )
        tasks.append(t5)

        # Task 6: PCB + BOM + manufacturing
        t6 = Task(
            id=f"t_{uuid.uuid4().hex[:8]}",
            name="Design PCB and BOM",
            agent="pcb",
            data={"run_id": run_id, "project_id": project_id},
            depends_on=[t5.id],
        )
        tasks.append(t6)

        # Task 7: Critic review (reviews everything, depends on all)
        all_ids = [t.id for t in tasks[1:]]
        t7 = Task(
            id=f"t_{uuid.uuid4().hex[:8]}",
            name="Critic review",
            agent="critic",
            data={"run_id": run_id, "project_id": project_id},
            depends_on=all_ids,
        )
        tasks.append(t7)

        return tasks

    async def plan_async(self, prompt: str, run_id: str = "") -> list[Task]:
        return self.plan(prompt, run_id)


# ── SupervisorAgent: DAG executor with review loop ───────────────────────

class SupervisorAgent:
    """Executes a DAG of tasks in parallel batches with Critic review loop.

    - Runs ready tasks concurrently (parallel batches)
    - Retries failed tasks up to max_retries
    - After all tasks complete, runs CriticAgent
    - If critic finds issues (errors), re-executes affected tasks with feedback
    - Max review cycles: `max_review_cycles` (default 3)
    """

    def __init__(self, max_review_cycles: int = 3):
        self._agents: dict[str, AgentWorker] = {}
        self.max_review_cycles = max_review_cycles

    def register(self, agent: AgentWorker):
        self._agents[agent.name] = agent

    def get_agent(self, name: str) -> Optional[AgentWorker]:
        return self._agents.get(name)

    async def execute(
        self,
        tasks: list[Task],
        task_results: Optional[dict[str, TaskResult]] = None,
    ) -> dict[str, TaskResult]:
        """Execute task DAG in parallel batches. Returns task_id → TaskResult."""
        return await self._execute_batch(tasks, task_results)

    async def execute_with_review(
        self,
        tasks: list[Task],
        critic_task: Task,
        task_results: Optional[dict[str, TaskResult]] = None,
    ) -> dict[str, TaskResult]:
        """Execute DAG with Critic review loop (max self.max_review_cycles)."""
        if task_results is None:
            task_results = {}

        for cycle in range(1, self.max_review_cycles + 1):
            print(f"[SUPERVISOR] Review cycle {cycle}/{self.max_review_cycles}")

            # Re-seed critic with latest results
            for t in tasks:
                tr = task_results.get(t.id)
                if tr and tr.success:
                    critic_task.data.setdefault("reviews", []).append({
                        "task_id": t.id,
                        "data": tr.data,
                    })

            # Execute current batch (skips already-done tasks)
            task_results = await self._execute_batch(tasks, task_results)

            # Collect all results for critic context
            for t in tasks:
                tr = task_results.get(t.id)
                if tr and tr.success:
                    critic_task.data.update(tr.data)

            # Run critic
            critic_task.status = "running"
            critic_agent = self._agents.get("critic")
            if not critic_agent:
                print("[SUPERVISOR] No critic agent registered — skipping review")
                break

            critic_result = await critic_agent.run(critic_task)
            task_results[critic_task.id] = critic_result
            critic_task.status = "done" if critic_result.success else "failed"

            if not critic_result.success:
                print(f"[SUPERVISOR] Critic failed — aborting review")
                break

            annotations: list[dict] = critic_result.data.get("annotations", [])
            errors = [a for a in annotations if a["severity"] == "error"]
            warnings = [a for a in annotations if a["severity"] == "warning"]

            print(f"[SUPERVISOR] Cycle {cycle}: {len(errors)} errors, {len(warnings)} warnings")

            if not errors:
                print("[SUPERVISOR] No errors — review passed")
                break

            # Re-execute tasks that have error annotations
            affected_task_ids = {a["task_id"] for a in errors}
            for t in tasks:
                if t.id in affected_task_ids:
                    t.status = "pending"
                    t.retry_count = 0
                    # Attach feedback so the agent knows what to fix
                    task_feedback = [a for a in errors if a["task_id"] == t.id]
                    t.data["fix_feedback"] = task_feedback
                    if t.id in task_results:
                        del task_results[t.id]
                    print(f"[SUPERVISOR] Re-queueing {t.name} with {len(task_feedback)} fixes")

            # Clear stale critic result
            if critic_task.id in task_results:
                del task_results[critic_task.id]
            critic_task.data["reviews"] = []

        return task_results

    async def _execute_batch(
        self,
        tasks: list[Task],
        task_results: Optional[dict[str, TaskResult]] = None,
        _depth: int = 0,
    ) -> dict[str, TaskResult]:
        """Execute task DAG in parallel batches — core algorithm."""
        if task_results is None:
            task_results = {}

        remaining = {t.id: t for t in tasks if t.status != "done"}
        if not remaining:
            return task_results

        # Harvest results from completed dependencies into task data
        for t in remaining.values():
            for dep_id in t.depends_on:
                dep_result = task_results.get(dep_id)
                if dep_result and dep_result.success:
                    t.data.update(dep_result.data)

        # Tasks with all deps satisfied
        ready = [
            t for t in remaining.values()
            if all(
                dep_result.success if (dep_result := task_results.get(d)) else False
                for d in t.depends_on
            )
        ]

        if not ready:
            # Check for stuck tasks (deps failed)
            stuck = [
                t for t in remaining.values()
                if any(
                    d not in task_results or not task_results[d].success
                    for d in t.depends_on
                )
            ]
            for t in stuck:
                failed_deps = [
                    d for d in t.depends_on
                    if d in task_results and not task_results[d].success
                ]
                if failed_deps:
                    t.status = "skipped"
                    task_results[t.id] = TaskResult(
                        task_id=t.id, success=False,
                        error=f"Dependency failed: {failed_deps[-1]}",
                    )
            remaining = {tid: t for tid, t in remaining.items() if t.status != "skipped"}
            ready = [
                t for t in remaining.values()
                if all(
                    dep_result.success if (dep_result := task_results.get(d)) else False
                    for d in t.depends_on
                )
            ]

        if not ready:
            return task_results

        # Mark as running
        for t in ready:
            t.status = "running"

        # Run in parallel
        batch = []
        for t in ready:
            agent = self._agents.get(t.agent)
            if agent:
                batch.append(agent.run(t))
            else:
                task_results[t.id] = TaskResult(
                    task_id=t.id, success=False,
                    error=f"No agent registered for '{t.agent}'",
                )

        batch_results = await asyncio.gather(*batch, return_exceptions=True)

        for i, t in enumerate(ready):
            r = batch_results[i]
            if isinstance(r, TaskResult):
                task_results[t.id] = r
                t.status = "done" if r.success else "failed"
            elif isinstance(r, Exception):
                task_results[t.id] = TaskResult(
                    task_id=t.id, success=False, error=str(r),
                )
                t.status = "failed"

        # Retry failed tasks
        retried_any = False
        for t in ready:
            if t.status == "failed" and t.retry_count < t.max_retries:
                t.retry_count += 1
                t.status = "pending"
                retried_any = True
                if t.id in task_results:
                    del task_results[t.id]

        if not retried_any or _depth > 50:
            return task_results

        return await self._execute_batch(tasks, task_results, _depth=_depth + 1)


# ── Convenience: build default supervisor with all agents ────────────────

def default_supervisor() -> SupervisorAgent:
    s = SupervisorAgent()
    s.register(IntentAgent())
    s.register(ArchitectAgent())
    s.register(ComponentAgent())
    s.register(ConnectionAgent())
    s.register(SchematicAgent())
    s.register(PCBAgent())
    s.register(CriticAgent())
    return s

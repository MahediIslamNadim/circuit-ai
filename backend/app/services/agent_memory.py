"""Agent Memory System — semantic memory, decision logging, learning from feedback.

Wraps the HarnessOS `harness_memory_links` table with high-level semantics:
  - agent.decision: component/connection choices with rationale
  - agent.error: errors encountered and resolutions
  - user.prompt: user prompts and extracted intents
  - user.correction: user corrections to agent outputs
  - user.feedback: accept/reject on suggestions
  - design.iteration: design snapshots per iteration
  - pipeline.result: overall pipeline results
  - component.preference: user's preferred parts per category
"""

from __future__ import annotations
import json
from datetime import datetime
from typing import Optional

_PROJECT_ID = "proj_circuit_ai"


# ── Memory helpers ──────────────────────────────────────────────────────

def _mem(kind: str, ref: str, summary: str) -> str:
    """Store a memory entry via HarnessOS. Returns memory ID."""
    from app.services.harness.service import store_memory
    return store_memory(
        project_id=_PROJECT_ID,
        memory_kind=kind,
        memory_ref=ref,
        summary=summary,
    )


def _get(kind: Optional[str] = None, limit: int = 50) -> list[dict]:
    """Retrieve memories, optionally filtered by kind."""
    from app.services.harness.service import get_memories
    all_mems = get_memories(project_id=_PROJECT_ID, memory_kind=kind)
    return all_mems[:limit]


# ── Decision logging ────────────────────────────────────────────────────

def log_decision(agent: str, component: str, action: str, rationale: str, success: bool = True):
    """Log a design decision: e.g. 'ComponentAgent selected ESP32 for WiFi/BT control'."""
    return _mem(
        "agent.decision",
        f"{agent}:{component}:{datetime.now().isoformat()}",
        json.dumps({
            "agent": agent,
            "component": component,
            "action": action,
            "rationale": rationale,
            "success": success,
            "ts": datetime.now().isoformat(),
        })
    )


def log_error(agent: str, component: str, error: str, resolution: str = ""):
    """Log an agent error and how it was resolved."""
    return _mem(
        "agent.error",
        f"{agent}:{component}:{datetime.now().isoformat()}",
        json.dumps({
            "agent": agent,
            "component": component,
            "error": error,
            "resolution": resolution,
            "ts": datetime.now().isoformat(),
        })
    )


def get_decisions(agent: Optional[str] = None, limit: int = 30) -> list[dict]:
    """Retrieve recent design decisions, optionally filtered by agent."""
    memories = _get("agent.decision", limit=limit * 2)
    results = []
    for m in memories:
        try:
            data = json.loads(m.get("summary", "{}"))
            if agent and data.get("agent") != agent:
                continue
            results.append(data)
        except (json.JSONDecodeError, TypeError):
            continue
        if len(results) >= limit:
            break
    return results


def get_errors(agent: Optional[str] = None, limit: int = 20) -> list[dict]:
    """Retrieve recent agent errors."""
    memories = _get("agent.error", limit=limit * 2)
    results = []
    for m in memories:
        try:
            data = json.loads(m.get("summary", "{}"))
            if agent and data.get("agent") != agent:
                continue
            results.append(data)
        except (json.JSONDecodeError, TypeError):
            continue
        if len(results) >= limit:
            break
    return results


# ── User interaction memory ─────────────────────────────────────────────

def log_user_prompt(prompt: str, intent: dict):
    """Log a user prompt and extracted intent."""
    return _mem(
        "user.prompt",
        f"prompt:{datetime.now().isoformat()}",
        json.dumps({
            "prompt": prompt[:500],
            "intent": intent,
            "ts": datetime.now().isoformat(),
        })
    )


def log_user_correction(agent: str, original: dict, correction: dict, feedback: str = ""):
    """Log a user correction to an agent's output."""
    return _mem(
        "user.correction",
        f"{agent}:{datetime.now().isoformat()}",
        json.dumps({
            "agent": agent,
            "original": original,
            "correction": correction,
            "feedback": feedback,
            "ts": datetime.now().isoformat(),
        })
    )


def log_user_feedback(suggestion_id: str, accepted: bool, agent: str = ""):
    """Log user accept/reject on a suggestion — the learning signal."""
    return _mem(
        "user.feedback",
        f"{suggestion_id}:{datetime.now().isoformat()}",
        json.dumps({
            "suggestion_id": suggestion_id,
            "accepted": accepted,
            "agent": agent,
            "ts": datetime.now().isoformat(),
        })
    )


def get_user_feedback(agent: Optional[str] = None, limit: int = 50) -> list[dict]:
    """Retrieve user feedback, computing acceptance rate per agent."""
    memories = _get("user.feedback", limit=limit * 2)
    results = []
    for m in memories:
        try:
            data = json.loads(m.get("summary", "{}"))
            if agent and data.get("agent") != agent:
                continue
            results.append(data)
        except (json.JSONDecodeError, TypeError):
            continue
        if len(results) >= limit:
            break
    return results


def get_acceptance_rate(agent: Optional[str] = None) -> dict:
    """Compute acceptance rate per agent from feedback history."""
    feedback = get_user_feedback(agent=agent, limit=1000)
    total = len(feedback)
    if total == 0:
        return {"total": 0, "accepted": 0, "rejected": 0, "rate": 0.0}
    accepted = sum(1 for f in feedback if f.get("accepted"))
    return {
        "total": total,
        "accepted": accepted,
        "rejected": total - accepted,
        "rate": accepted / total,
    }


# ── Component preference learning ───────────────────────────────────────

def log_component_preference(category: str, part_number: str, chosen: bool = True, context: str = ""):
    """Log component preference — learns which parts user prefers per category."""
    return _mem(
        "component.preference",
        f"{category}:{part_number}:{datetime.now().isoformat()}",
        json.dumps({
            "category": category,
            "part_number": part_number,
            "chosen": chosen,
            "context": context,
            "ts": datetime.now().isoformat(),
        })
    )


def get_preferred_parts(category: str, top_n: int = 3) -> list[str]:
    """Get the user's most-preferred parts for a given category."""
    memories = _get("component.preference", limit=200)
    scores: dict[str, float] = {}
    for m in memories:
        try:
            data = json.loads(m.get("summary", "{}"))
            if data.get("category") != category:
                continue
            pn = data.get("part_number", "")
            chosen = data.get("chosen", False)
            scores[pn] = scores.get(pn, 0) + (1.0 if chosen else -0.5)
        except (json.JSONDecodeError, TypeError):
            continue
    sorted_parts = sorted(scores.items(), key=lambda x: -x[1])
    return [pn for pn, _ in sorted_parts[:top_n]]


# ── Design iteration memory ─────────────────────────────────────────────

def log_design_iteration(iteration: int, component_count: int, connection_count: int,
                         erc_error_count: int, summary: str = ""):
    """Log a design iteration snapshot."""
    return _mem(
        "design.iteration",
        f"iter_{iteration}",
        json.dumps({
            "iteration": iteration,
            "component_count": component_count,
            "connection_count": connection_count,
            "erc_error_count": erc_error_count,
            "summary": summary,
            "ts": datetime.now().isoformat(),
        })
    )


def get_iteration_history(limit: int = 20) -> list[dict]:
    """Retrieve design iteration history."""
    memories = _get("design.iteration", limit=limit * 2)
    results = []
    for m in memories:
        try:
            data = json.loads(m.get("summary", "{}"))
            results.append(data)
        except (json.JSONDecodeError, TypeError):
            continue
        if len(results) >= limit:
            break
    return results


# ── Conversation history ────────────────────────────────────────────────

def log_conversation_turn(user_message: str, agent_response: str, agent: str = "assistant"):
    """Log a conversation turn (user → agent)."""
    return _mem(
        "conversation.turn",
        f"{agent}:{datetime.now().isoformat()}",
        json.dumps({
            "agent": agent,
            "user_message": user_message[:500],
            "agent_response": agent_response[:2000],
            "ts": datetime.now().isoformat(),
        })
    )


def get_conversation_history(limit: int = 20) -> list[dict]:
    """Retrieve recent conversation turns."""
    memories = _get("conversation.turn", limit=limit * 2)
    results = []
    for m in memories:
        try:
            data = json.loads(m.get("summary", "{}"))
            results.append(data)
        except (json.JSONDecodeError, TypeError):
            continue
        if len(results) >= limit:
            break
    return results


# ── Pipeline result memory ──────────────────────────────────────────────

def log_pipeline_result(prompt: str, component_count: int, connection_count: int,
                        erc_count: int, success: bool, duration_s: float):
    """Log a full pipeline run result."""
    return _mem(
        "pipeline.result",
        f"run:{datetime.now().isoformat()}",
        json.dumps({
            "prompt": prompt[:200],
            "component_count": component_count,
            "connection_count": connection_count,
            "erc_count": erc_count,
            "success": success,
            "duration_s": duration_s,
            "ts": datetime.now().isoformat(),
        })
    )


def get_pipeline_stats(limit: int = 50) -> dict:
    """Get pipeline statistics: run count, avg components, success rate."""
    memories = _get("pipeline.result", limit=limit)
    runs = []
    for m in memories:
        try:
            data = json.loads(m.get("summary", "{}"))
            runs.append(data)
        except (json.JSONDecodeError, TypeError):
            continue

    if not runs:
        return {"total_runs": 0, "avg_components": 0, "success_rate": 0}

    total = len(runs)
    successful = sum(1 for r in runs if r.get("success"))
    avg_comps = sum(r.get("component_count", 0) for r in runs) / total
    avg_conns = sum(r.get("connection_count", 0) for r in runs) / total
    avg_duration = sum(r.get("duration_s", 0) for r in runs) / total

    return {
        "total_runs": total,
        "successful_runs": successful,
        "success_rate": successful / total,
        "avg_components": round(avg_comps, 1),
        "avg_connections": round(avg_conns, 1),
        "avg_duration_s": round(avg_duration, 1),
    }

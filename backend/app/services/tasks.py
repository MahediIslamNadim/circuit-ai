"""
Async Celery tasks for Circuit AI.

Long-running operations (circuit generation, design refinement) run here
so the API responds immediately with a task ID and the client polls for results.
"""
import json
import traceback
from celery import states
from celery.exceptions import Ignore

from app.services.celery_app import celery_app


# ─── In-memory task result store (fallback when Redis is unavailable) ───────

_fallback_store: dict[str, dict] = {}
_fallback_index = 0


def _store_result(task_id: str, status: str, result: dict = None, error: str = None):
    """Store result in the fallback dict when Celery backend is unavailable."""
    _fallback_store[task_id] = {
        "task_id": task_id,
        "status": status,
        "result": result,
        "error": error,
    }


def get_fallback_result(task_id: str) -> dict | None:
    return _fallback_store.get(task_id)


# ─── Helpers ────────────────────────────────────────────────────────────────

def _run_pipeline_sync(prompt: str) -> dict:
    """Run the full multi-agent pipeline synchronously (blocking)."""
    import asyncio
    from app.services.agents import OrchestratorAgent

    loop = asyncio.new_event_loop()
    try:
        orch = OrchestratorAgent()
        result = loop.run_until_complete(orch.run_full_pipeline(prompt))
        return {
            "success": result.success,
            "title": result.title or "Circuit AI Design",
            "components": result.components,
            "connection_graph": result.connection_graph,
            "netlist": result.netlist,
            "schematic": result.schematic,
            "erc_issues": result.erc_issues,
            "pcb": result.pcb,
            "bom": result.bom,
            "errors": result.errors,
            "warnings": result.warnings,
        }
    finally:
        loop.close()


def _run_copilot_sync(message: str, context: dict = None) -> dict:
    """Run the copilot synchronously."""
    import asyncio
    from app.api.v3_flux import copilot

    loop = asyncio.new_event_loop()
    try:
        result = loop.run_until_complete(copilot.chat(message, context))
        return result
    finally:
        loop.close()


# ─── Celery Tasks ───────────────────────────────────────────────────────────

@celery_app.task(bind=True, max_retries=1, soft_time_limit=120, time_limit=150)
def generate_circuit(self, prompt: str):
    """Generate a complete circuit design from NL prompt (async)."""
    task_id = self.request.id
    try:
        self.update_state(state="PROGRESS", meta={"progress": 0, "status": "Analyzing prompt..."})
        result = _run_pipeline_sync(prompt)

        if result.get("success"):
            self.update_state(state="PROGRESS", meta={"progress": 100, "status": "Done"})
            _store_result(task_id, "SUCCESS", result)
            return {"status": "SUCCESS", "result": result}
        else:
            err = result.get("errors", ["Generation failed"])
            _store_result(task_id, "FAILURE", error=str(err))
            raise Exception(str(err))
    except Exception as exc:
        self.update_state(state=states.FAILURE, meta={"error": str(exc)})
        _store_result(task_id, "FAILURE", error=str(exc))
        raise Ignore()


@celery_app.task(bind=True, max_retries=1, soft_time_limit=60, time_limit=90)
def copilot_chat(self, message: str, context: dict = None):
    """Run copilot chat asynchronously."""
    task_id = self.request.id
    try:
        result = _run_copilot_sync(message, context)
        _store_result(task_id, "SUCCESS", result)
        return {"status": "SUCCESS", "result": result}
    except Exception as exc:
        self.update_state(state=states.FAILURE, meta={"error": str(exc)})
        _store_result(task_id, "FAILURE", error=str(exc))
        raise Ignore()

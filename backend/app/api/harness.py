"""
Circuit AI — HarnessOS API Endpoints
RESTful API for task management, history, and agent orchestration
"""
from fastapi import APIRouter, HTTPException, Query
from typing import Optional, List
from pydantic import BaseModel
from app.services.harness.service import (
    create_workspace, get_workspace,
    create_project, get_project, list_projects,
    create_campaign,
    create_run, finish_run, get_run, list_runs,
    create_issue, get_issue, update_issue_status, list_issues, get_next_pending_issue,
    acquire_lease, release_lease, heartbeat_lease, recover_stale_leases,
    create_checkpoint, get_checkpoints,
    log_event, get_events,
    register_artifact, get_artifacts,
    store_memory, get_memories,
    get_dashboard_summary,
    record_circuit_generation, record_agent_checkpoint,
)

router = APIRouter(tags=["harness"])


# ─── Dashboard ──────────────────────────────────────────────────────────────

class DashboardResponse(BaseModel):
    issues_by_status: dict
    total_runs: int
    recent_events: list
    artifacts_by_kind: dict
    active_leases: int


@router.get("/dashboard", response_model=DashboardResponse)
async def dashboard(project_id: Optional[str] = None):
    """Get comprehensive dashboard summary."""
    return get_dashboard_summary(project_id)


# ─── Workspaces ─────────────────────────────────────────────────────────────

class CreateWorkspaceRequest(BaseModel):
    name: str
    kind: str = "circuit_ai"


@router.post("/workspaces")
async def create_workspace_api(req: CreateWorkspaceRequest):
    ws_id = create_workspace(req.name, req.kind)
    return {"id": ws_id, "name": req.name}


@router.get("/workspaces/{ws_id}")
async def get_workspace_api(ws_id: str):
    ws = get_workspace(ws_id)
    if not ws:
        raise HTTPException(404, "Workspace not found")
    return ws


# ─── Projects ───────────────────────────────────────────────────────────────

class CreateProjectRequest(BaseModel):
    workspace_id: str = "ws_circuit_ai"
    key: str
    name: str
    domain: str = "hardware"


@router.post("/projects")
async def create_project_api(req: CreateProjectRequest):
    proj_id = create_project(req.workspace_id, req.key, req.name, req.domain)
    return {"id": proj_id, "key": req.key}


@router.get("/projects")
async def list_projects_api(workspace_id: Optional[str] = None):
    return list_projects(workspace_id)


@router.get("/projects/{proj_id}")
async def get_project_api(proj_id: str):
    proj = get_project(proj_id)
    if not proj:
        raise HTTPException(404, "Project not found")
    return proj


# ─── Runs ───────────────────────────────────────────────────────────────────

class CreateRunRequest(BaseModel):
    project_id: str = "proj_circuit_ai"
    campaign_id: Optional[str] = None
    session_type: str = "generation"
    host: str = "circuit_ai"


@router.post("/runs")
async def create_run_api(req: CreateRunRequest):
    run_id = create_run("ws_circuit_ai", req.project_id, req.campaign_id, req.session_type, req.host)
    return {"id": run_id}


@router.get("/runs/{run_id}")
async def get_run_api(run_id: str):
    run = get_run(run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return run


@router.get("/runs")
async def list_runs_api(project_id: Optional[str] = None, limit: int = 20):
    return list_runs(project_id, limit)


@router.post("/runs/{run_id}/finish")
async def finish_run_api(run_id: str, notes: Optional[str] = None):
    finish_run(run_id, notes)
    return {"status": "finished"}


# ─── Issues (Tasks) ─────────────────────────────────────────────────────────

class CreateIssueRequest(BaseModel):
    project_id: str = "proj_circuit_ai"
    task: str
    priority: str = "medium"
    size: str = "M"
    campaign_id: Optional[str] = None
    milestone_id: Optional[str] = None
    depends_on: Optional[List[str]] = None


@router.post("/issues")
async def create_issue_api(req: CreateIssueRequest):
    issue_id = create_issue(
        req.project_id, req.task, req.priority, req.size,
        req.campaign_id, req.milestone_id, req.depends_on
    )
    return {"id": issue_id}


@router.get("/issues/{issue_id}")
async def get_issue_api(issue_id: str):
    issue = get_issue(issue_id)
    if not issue:
        raise HTTPException(404, "Issue not found")
    return issue


@router.get("/issues")
async def list_issues_api(project_id: Optional[str] = None, status: Optional[str] = None):
    return list_issues(project_id, status)


@router.patch("/issues/{issue_id}/status")
async def update_issue_status_api(issue_id: str, status: str, blocked_reason: Optional[str] = None):
    update_issue_status(issue_id, status, blocked_reason)
    return {"status": status}


@router.get("/issues/next/pending")
async def get_next_pending_api(project_id: str = "proj_circuit_ai"):
    issue = get_next_pending_issue(project_id)
    if not issue:
        return {"message": "No pending issues with resolved dependencies"}
    return issue


# ─── Leases ────────────────────────────────────────────────────────────────

class AcquireLeaseRequest(BaseModel):
    agent_id: str
    issue_id: Optional[str] = None
    ttl_minutes: int = 30


@router.post("/leases")
async def acquire_lease_api(req: AcquireLeaseRequest):
    lease_id = acquire_lease("ws_circuit_ai", "proj_circuit_ai", req.agent_id, req.issue_id, req.ttl_minutes)
    if not lease_id:
        raise HTTPException(409, "Issue already leased or conflict")
    return {"lease_id": lease_id}


@router.post("/leases/{lease_id}/release")
async def release_lease_api(lease_id: str):
    release_lease(lease_id)
    return {"status": "released"}


@router.post("/leases/{lease_id}/heartbeat")
async def heartbeat_lease_api(lease_id: str):
    heartbeat_lease(lease_id)
    return {"status": "ok"}


@router.post("/leases/recover")
async def recover_leases_api():
    recover_stale_leases()
    return {"status": "recovery initiated"}


# ─── Checkpoints ────────────────────────────────────────────────────────────

class CreateCheckpointRequest(BaseModel):
    run_id: str
    title: str
    summary: str
    task_status: str
    next_step: str
    issue_id: Optional[str] = None
    artifact_ids: Optional[List[str]] = None


@router.post("/checkpoints")
async def create_checkpoint_api(req: CreateCheckpointRequest):
    cp_id = create_checkpoint(
        req.run_id, req.title, req.summary, req.task_status,
        req.next_step, req.issue_id, req.artifact_ids
    )
    return {"id": cp_id}


@router.get("/checkpoints/{issue_id}")
async def get_checkpoints_api(issue_id: str):
    return get_checkpoints(issue_id)


# ─── Events ─────────────────────────────────────────────────────────────────

class LogEventRequest(BaseModel):
    run_id: str
    kind: str
    payload: dict
    issue_id: Optional[str] = None


@router.post("/events")
async def log_event_api(req: LogEventRequest):
    event_id = log_event(req.run_id, req.kind, req.payload, req.issue_id)
    return {"id": event_id}


@router.get("/events/{issue_id}")
async def get_events_api(issue_id: str, limit: int = 50):
    return get_events(issue_id, limit)


# ─── Artifacts ──────────────────────────────────────────────────────────────

class RegisterArtifactRequest(BaseModel):
    project_id: str = "proj_circuit_ai"
    kind: str
    path: str
    campaign_id: Optional[str] = None
    issue_id: Optional[str] = None
    metadata: Optional[dict] = None


@router.post("/artifacts")
async def register_artifact_api(req: RegisterArtifactRequest):
    art_id = register_artifact(
        req.project_id, req.kind, req.path,
        "ws_circuit_ai", req.campaign_id, req.issue_id, req.metadata
    )
    return {"id": art_id}


@router.get("/artifacts")
async def get_artifacts_api(project_id: str = "proj_circuit_ai", kind: Optional[str] = None):
    return get_artifacts(project_id, kind)


# ─── Memory ─────────────────────────────────────────────────────────────────

class StoreMemoryRequest(BaseModel):
    project_id: str = "proj_circuit_ai"
    memory_kind: str = "context"
    memory_ref: str
    summary: str


@router.post("/memory")
async def store_memory_api(req: StoreMemoryRequest):
    mem_id = store_memory(req.project_id, req.memory_kind, req.memory_ref, req.summary)
    return {"id": mem_id}


@router.get("/memory")
async def get_memories_api(project_id: str = "proj_circuit_ai", memory_kind: Optional[str] = None):
    return get_memories(project_id, memory_kind)


# ─── Circuit AI Integration ─────────────────────────────────────────────────

class RecordGenerationRequest(BaseModel):
    prompt: str
    result_data: dict
    project_id: str = "proj_circuit_ai"


@router.post("/record-generation")
async def record_generation_api(req: RecordGenerationRequest):
    """Record a complete circuit generation event."""
    result = record_circuit_generation(req.prompt, req.result_data, req.project_id)
    return result


class AgentCheckpointRequest(BaseModel):
    agent_name: str
    action: str
    result: dict
    project_id: str = "proj_circuit_ai"


@router.post("/agent-checkpoint")
async def agent_checkpoint_api(req: AgentCheckpointRequest):
    """Record an individual agent checkpoint."""
    cp_id = record_agent_checkpoint(req.agent_name, req.action, req.result, req.project_id)
    return {"checkpoint_id": cp_id}

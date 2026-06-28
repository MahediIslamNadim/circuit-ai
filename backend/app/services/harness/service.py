"""
Circuit AI — HarnessOS Integration Service
Advanced task management, persistence, and agent orchestration
"""
import os
import json
import uuid
import sqlite3
import threading
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "data", "circuit_ai.db")

_conn = None
_lock = threading.Lock()


def get_db():
    global _conn
    if _conn is None:
        with _lock:
            if _conn is None:
                os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
                _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
                _conn.row_factory = sqlite3.Row
                _conn.execute("PRAGMA journal_mode=WAL")
                _conn.execute("PRAGMA foreign_keys=ON")
                _conn.execute("PRAGMA busy_timeout=10000")
    return _conn


def init_harness_db():
    """Initialize HarnessOS schema in the Circuit AI database."""
    conn = get_db()
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_path, "r") as f:
        schema = f.read()
    conn.executescript(schema)
    conn.commit()
    print("[HarnessOS] Schema initialized successfully")


# ─── Workspace Operations ──────────────────────────────────────────────────

def create_workspace(name: str, kind: str = "circuit_ai") -> str:
    conn = get_db()
    ws_id = f"ws_{uuid.uuid4().hex[:12]}"
    conn.execute(
        "INSERT INTO harness_workspaces (id, name, kind) VALUES (?, ?, ?)",
        (ws_id, name, kind)
    )
    conn.commit()
    return ws_id


def get_workspace(ws_id: str) -> Optional[dict]:
    conn = get_db()
    row = conn.execute("SELECT * FROM harness_workspaces WHERE id=?", (ws_id,)).fetchone()
    return dict(row) if row else None


# ─── Project Operations ─────────────────────────────────────────────────────

def create_project(workspace_id: str, key: str, name: str, domain: str = "hardware") -> str:
    conn = get_db()
    proj_id = f"proj_{uuid.uuid4().hex[:12]}"
    conn.execute(
        "INSERT INTO harness_projects (id, workspace_id, key, name, domain) VALUES (?, ?, ?, ?, ?)",
        (proj_id, workspace_id, key, name, domain)
    )
    conn.commit()
    return proj_id


def get_project(proj_id: str) -> Optional[dict]:
    conn = get_db()
    row = conn.execute("SELECT * FROM harness_projects WHERE id=?", (proj_id,)).fetchone()
    return dict(row) if row else None


def list_projects(workspace_id: Optional[str] = None) -> List[dict]:
    conn = get_db()
    if workspace_id:
        rows = conn.execute(
            "SELECT * FROM harness_projects WHERE workspace_id=? ORDER BY created_at DESC",
            (workspace_id,)
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM harness_projects ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]


# ─── Campaign Operations ───────────────────────────────────────────────────

def create_campaign(project_id: str, name: str, objective: str) -> str:
    conn = get_db()
    camp_id = f"camp_{uuid.uuid4().hex[:12]}"
    conn.execute(
        "INSERT INTO harness_campaigns (id, project_id, name, objective) VALUES (?, ?, ?, ?)",
        (camp_id, project_id, name, objective)
    )
    conn.commit()
    return camp_id


# ─── Run Operations ─────────────────────────────────────────────────────────

def create_run(workspace_id: str, project_id: str, campaign_id: Optional[str] = None,
               session_type: str = "generation", host: str = "circuit_ai") -> str:
    conn = get_db()
    run_id = f"run_{uuid.uuid4().hex[:12]}"
    conn.execute(
        "INSERT INTO harness_runs (id, workspace_id, project_id, campaign_id, session_type, host) VALUES (?, ?, ?, ?, ?, ?)",
        (run_id, workspace_id, project_id, campaign_id, session_type, host)
    )
    conn.commit()
    return run_id


def finish_run(run_id: str, notes: Optional[str] = None):
    conn = get_db()
    conn.execute(
        "UPDATE harness_runs SET status='finished', finished_at=datetime('now'), notes=? WHERE id=?",
        (notes, run_id)
    )
    conn.commit()


def get_run(run_id: str) -> Optional[dict]:
    conn = get_db()
    row = conn.execute("SELECT * FROM harness_runs WHERE id=?", (run_id,)).fetchone()
    return dict(row) if row else None


def list_runs(project_id: Optional[str] = None, limit: int = 20) -> List[dict]:
    conn = get_db()
    if project_id:
        rows = conn.execute(
            "SELECT * FROM harness_runs WHERE project_id=? ORDER BY started_at DESC LIMIT ?",
            (project_id, limit)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM harness_runs ORDER BY started_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


# ─── Issue (Task) Operations ────────────────────────────────────────────────

def create_issue(project_id: str, task: str, priority: str = "medium",
                 size: str = "M", campaign_id: Optional[str] = None,
                 milestone_id: Optional[str] = None,
                 depends_on: Optional[List[str]] = None) -> str:
    conn = get_db()
    issue_id = f"iss_{uuid.uuid4().hex[:12]}"
    depends_json = json.dumps(depends_on or [])
    conn.execute(
        """INSERT INTO harness_issues 
           (id, project_id, campaign_id, milestone_id, task, priority, size, depends_on)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (issue_id, project_id, campaign_id, milestone_id, task, priority, size, depends_json)
    )
    conn.commit()
    return issue_id


def get_issue(issue_id: str) -> Optional[dict]:
    conn = get_db()
    row = conn.execute("SELECT * FROM harness_issues WHERE id=?", (issue_id,)).fetchone()
    return dict(row) if row else None


def update_issue_status(issue_id: str, status: str, blocked_reason: Optional[str] = None):
    conn = get_db()
    conn.execute(
        "UPDATE harness_issues SET status=?, blocked_reason=?, updated_at=datetime('now') WHERE id=?",
        (status, blocked_reason, issue_id)
    )
    conn.commit()


def list_issues(project_id: Optional[str] = None, status: Optional[str] = None) -> List[dict]:
    conn = get_db()
    query = "SELECT * FROM harness_issues"
    params = []
    conditions = []
    if project_id:
        conditions.append("project_id=?")
        params.append(project_id)
    if status:
        conditions.append("status=?")
        params.append(status)
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY created_at DESC"
    rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def get_next_pending_issue(project_id: str) -> Optional[dict]:
    """Get the next pending issue that has no unresolved dependencies."""
    conn = get_db()
    issues = conn.execute(
        """SELECT * FROM harness_issues 
           WHERE project_id=? AND status='pending' 
           ORDER BY priority ASC, created_at ASC""",
        (project_id,)
    ).fetchall()
    
    for issue in issues:
        deps = json.loads(issue["depends_on"] or "[]")
        if not deps:
            return dict(issues)
        # Check if all dependencies are done
        all_done = True
        for dep_id in deps:
            dep = conn.execute("SELECT status FROM harness_issues WHERE id=?", (dep_id,)).fetchone()
            if dep and dep["status"] not in ("done", "failed"):
                all_done = False
                break
        if all_done:
            return dict(issue)
    return None


# ─── Lease Operations (prevent duplicate agent work) ────────────────────────

def acquire_lease(workspace_id: str, project_id: str, agent_id: str,
                  issue_id: Optional[str] = None, ttl_minutes: int = 30) -> Optional[str]:
    conn = get_db()
    # Check if issue already has an active lease
    if issue_id:
        existing = conn.execute(
            "SELECT id FROM harness_leases WHERE issue_id=? AND status='active' AND released_at IS NULL",
            (issue_id,)
        ).fetchone()
        if existing:
            return None  # Already leased
    
    lease_id = f"lease_{uuid.uuid4().hex[:12]}"
    expires_at = (datetime.now() + timedelta(minutes=ttl_minutes)).isoformat()
    conn.execute(
        """INSERT INTO harness_leases (id, workspace_id, project_id, issue_id, agent_id, expires_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (lease_id, workspace_id, project_id, issue_id, agent_id, expires_at)
    )
    conn.commit()
    return lease_id


def release_lease(lease_id: str):
    conn = get_db()
    conn.execute(
        "UPDATE harness_leases SET status='released', released_at=datetime('now') WHERE id=?",
        (lease_id,)
    )
    conn.commit()


def heartbeat_lease(lease_id: str):
    conn = get_db()
    conn.execute(
        "UPDATE harness_leases SET last_heartbeat_at=datetime('now') WHERE id=?",
        (lease_id,)
    )
    conn.commit()


def recover_stale_leases(ttl_minutes: int = 60):
    """Recover leases that have expired without heartbeat."""
    conn = get_db()
    cutoff = (datetime.now() - timedelta(minutes=ttl_minutes)).isoformat()
    conn.execute(
        """UPDATE harness_leases SET status='needs_recovery'
           WHERE status='active' AND expires_at < ?""",
        (cutoff,)
    )
    conn.commit()


# ─── Checkpoint Operations ──────────────────────────────────────────────────

def create_checkpoint(run_id: str, title: str, summary: str, task_status: str,
                      next_step: str, issue_id: Optional[str] = None,
                      artifact_ids: Optional[List[str]] = None) -> str:
    conn = get_db()
    cp_id = f"cp_{uuid.uuid4().hex[:12]}"
    artifact_ids_json = json.dumps(artifact_ids or [])
    conn.execute(
        """INSERT INTO harness_checkpoints 
           (id, run_id, issue_id, title, summary, task_status, next_step, artifact_ids_json)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (cp_id, run_id, issue_id, title, summary, task_status, next_step, artifact_ids_json)
    )
    conn.commit()
    return cp_id


def get_checkpoints(issue_id: str) -> List[dict]:
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM harness_checkpoints WHERE issue_id=? ORDER BY created_at DESC",
        (issue_id,)
    ).fetchall()
    return [dict(r) for r in rows]


# ─── Event (Audit Trail) Operations ─────────────────────────────────────────

def log_event(run_id: str, kind: str, payload: dict, issue_id: Optional[str] = None) -> str:
    conn = get_db()
    event_id = f"evt_{uuid.uuid4().hex[:12]}"
    conn.execute(
        "INSERT INTO harness_events (id, run_id, issue_id, kind, payload) VALUES (?, ?, ?, ?, ?)",
        (event_id, run_id, issue_id, kind, json.dumps(payload))
    )
    conn.commit()
    return event_id


def get_events(issue_id: str, limit: int = 50) -> List[dict]:
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM harness_events WHERE issue_id=? ORDER BY created_at DESC LIMIT ?",
        (issue_id, limit)
    ).fetchall()
    return [dict(r) for r in rows]


# ─── Artifact Operations ────────────────────────────────────────────────────

def register_artifact(project_id: str, kind: str, path: str,
                      workspace_id: str = "ws_circuit_ai",
                      campaign_id: Optional[str] = None,
                      issue_id: Optional[str] = None,
                      metadata: Optional[dict] = None) -> str:
    conn = get_db()
    art_id = f"art_{uuid.uuid4().hex[:12]}"
    conn.execute(
        """INSERT INTO harness_artifacts 
           (id, workspace_id, project_id, campaign_id, issue_id, kind, path, metadata_json)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (art_id, workspace_id, project_id, campaign_id, issue_id, kind, path, json.dumps(metadata or {}))
    )
    conn.commit()
    return art_id


def get_artifacts(project_id: str, kind: Optional[str] = None) -> List[dict]:
    conn = get_db()
    if kind:
        rows = conn.execute(
            "SELECT * FROM harness_artifacts WHERE project_id=? AND kind=? ORDER BY created_at DESC",
            (project_id, kind)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM harness_artifacts WHERE project_id=? ORDER BY created_at DESC",
            (project_id,)
        ).fetchall()
    return [dict(r) for r in rows]


# ─── Memory Operations ──────────────────────────────────────────────────────

def store_memory(project_id: str, memory_kind: str, memory_ref: str, summary: str,
                 workspace_id: str = "ws_circuit_ai") -> str:
    conn = get_db()
    mem_id = f"mem_{uuid.uuid4().hex[:12]}"
    conn.execute(
        """INSERT INTO harness_memory_links 
           (id, workspace_id, project_id, memory_kind, memory_ref, summary)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (mem_id, workspace_id, project_id, memory_kind, memory_ref, summary)
    )
    conn.commit()
    return mem_id


def get_memories(project_id: str, memory_kind: Optional[str] = None) -> List[dict]:
    conn = get_db()
    if memory_kind:
        rows = conn.execute(
            "SELECT * FROM harness_memory_links WHERE project_id=? AND memory_kind=? ORDER BY created_at DESC",
            (project_id, memory_kind)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM harness_memory_links WHERE project_id=? ORDER BY created_at DESC",
            (project_id,)
        ).fetchall()
    return [dict(r) for r in rows]


# ─── Dashboard / Summary ────────────────────────────────────────────────────

def get_dashboard_summary(project_id: Optional[str] = None) -> dict:
    """Get a comprehensive dashboard summary."""
    conn = get_db()
    
    # Issue counts by status
    issue_status_counts = {}
    if project_id:
        rows = conn.execute(
            "SELECT status, COUNT(*) as count FROM harness_issues WHERE project_id=? GROUP BY status",
            (project_id,)
        ).fetchall()
    else:
        rows = conn.execute("SELECT status, COUNT(*) as count FROM harness_issues GROUP BY status").fetchall()
    for row in rows:
        issue_status_counts[row["status"]] = row["count"]
    
    # Run counts
    run_count = conn.execute(
        "SELECT COUNT(*) as cnt FROM harness_runs WHERE project_id=?" if project_id else "SELECT COUNT(*) as cnt FROM harness_runs",
        (project_id,) if project_id else ()
    ).fetchone()["cnt"]
    
    # Recent events
    recent_events = conn.execute(
        "SELECT * FROM harness_events ORDER BY created_at DESC LIMIT 10"
    ).fetchall()
    
    # Artifact counts by kind
    if project_id:
        artifact_counts = conn.execute(
            "SELECT kind, COUNT(*) as count FROM harness_artifacts WHERE project_id=? GROUP BY kind",
            (project_id,)
        ).fetchall()
    else:
        artifact_counts = conn.execute("SELECT kind, COUNT(*) as count FROM harness_artifacts GROUP BY kind").fetchall()
    
    return {
        "issues_by_status": issue_status_counts,
        "total_runs": run_count,
        "recent_events": [dict(e) for e in recent_events],
        "artifacts_by_kind": {row["kind"]: row["count"] for row in artifact_counts},
        "active_leases": conn.execute(
            "SELECT COUNT(*) as cnt FROM harness_leases WHERE status='active'"
        ).fetchone()["cnt"],
    }


# ─── Lifecycle: Circuit AI → HarnessOS Bridge ──────────────────────────────

def record_circuit_generation(prompt: str, result_data: dict, 
                               project_id: str = "proj_circuit_ai",
                               workspace_id: str = "ws_circuit_ai") -> dict:
    """Record a complete circuit generation event in HarnessOS."""
    # Create a run for this generation
    run_id = create_run(workspace_id, project_id, session_type="generation")
    
    # Create issues for each major component
    issues_created = []
    components = result_data.get("components", [])
    for comp in components[:5]:  # Limit to top 5 components
        issue_id = create_issue(
            project_id=project_id,
            task=f"Design and verify {comp.get('part_number', 'component')} - {comp.get('category', 'generic')}",
            priority=comp.get("priority", "medium"),
            size="M"
        )
        issues_created.append(issue_id)
    
    # Register artifacts
    artifacts_created = []
    if result_data.get("schematic_svg"):
        art_id = register_artifact(
            project_id=project_id,
            kind="schematic_svg",
            path=f"/output/schematic_{run_id}.svg",
            workspace_id=workspace_id,
            metadata={"format": "svg", "generator": "circuit_ai"}
        )
        artifacts_created.append(art_id)
    
    if result_data.get("circuit_json"):
        art_id = register_artifact(
            project_id=project_id,
            kind="circuit_json",
            path=f"/output/circuit_{run_id}.json",
            workspace_id=workspace_id,
            metadata={"format": "json", "generator": "circuit_ai"}
        )
        artifacts_created.append(art_id)
    
    # Log the generation event
    log_event(
        run_id=run_id,
        kind="generation_complete",
        payload={
            "prompt": prompt,
            "component_count": len(components),
            "issues_created": len(issues_created),
            "artifacts_created": len(artifacts_created)
        }
    )
    
    # Create checkpoint
    checkpoint_id = create_checkpoint(
        run_id=run_id,
        title="Circuit Generation Complete",
        summary=f"Generated circuit with {len(components)} components",
        task_status="done",
        next_step="Review schematic and proceed to PCB layout"
    )
    
    return {
        "run_id": run_id,
        "issues": issues_created,
        "artifacts": artifacts_created,
        "checkpoint": checkpoint_id
    }


def record_agent_checkpoint(agent_name: str, action: str, result: dict,
                             project_id: str = "proj_circuit_ai",
                             workspace_id: str = "ws_circuit_ai") -> str:
    """Record an individual agent's checkpoint for audit trail."""
    run_id = create_run(workspace_id, project_id, session_type=f"agent_{agent_name}")
    
    log_event(
        run_id=run_id,
        kind="agent_checkpoint",
        payload={
            "agent": agent_name,
            "action": action,
            "result_summary": result.get("summary", str(result)[:200])
        }
    )
    
    checkpoint_id = create_checkpoint(
        run_id=run_id,
        title=f"{agent_name}: {action}",
        summary=result.get("summary", f"Agent {agent_name} completed {action}"),
        task_status="done",
        next_step=result.get("next_step", "Continue to next agent")
    )
    
    return checkpoint_id

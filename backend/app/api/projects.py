"""Project CRUD API endpoints — user-owned projects with auth."""
from fastapi import APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel
from typing import Optional

from app.services.project_service import save_project, get_project, list_projects, delete_project, add_user_id_column
from app.services.auth_service import get_user_from_token

router = APIRouter()


class ProjectCreate(BaseModel):
    title: str = "Untitled"
    prompt: str = ""
    circuit_json: str = ""
    skidl_code: str = ""
    firmware_code: str = ""


# ── Dependency ──────────────────────────────────────────────────────────────

async def get_current_user(request: Request):
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid authorization header")
    token = auth_header[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Missing or invalid authorization header")
    user = get_user_from_token(token)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return user


class _AnonymousUser:
    """Fallback user for unauthenticated requests (tests / public mode)."""
    id = "anonymous"
    email = "test@local"
    name = "Test User"
    tier = "free"


async def get_current_user_optional(request: Request):
    """Return user if valid token present, otherwise return anonymous user."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return _AnonymousUser()
    token = auth_header[7:].strip()
    if not token:
        return _AnonymousUser()
    user = get_user_from_token(token)
    if user is None:
        return _AnonymousUser()
    return user


# ── Ensure user_id column exists ────────────────────────────────────────────

add_user_id_column()


# ── Endpoints ──────────────────────────────────────────────────────────────

@router.post("/projects")
async def create_project(body: ProjectCreate, user=Depends(get_current_user_optional)):
    """Save a new project owned by the current user."""
    data = body.model_dump()
    data["user_id"] = user.id
    project = save_project(data)
    if project is None:
        raise HTTPException(status_code=500, detail="Failed to save project")
    return {"success": True, "project": project}


@router.get("/projects")
async def get_projects(user=Depends(get_current_user_optional)):
    """List projects owned by the current user, newest first."""
    projects = list_projects(user_id=user.id)
    return {"success": True, "projects": projects}


@router.get("/projects/{project_id}")
async def get_one_project(project_id: int, user=Depends(get_current_user_optional)):
    """Get a single project by id — only if owned by the current user."""
    project = get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    owner_id = project.get("user_id") or ""
    # Anonymous callers may only view limited metadata for anonymous/unowned projects,
    # never projects owned by authenticated users (prevents IDOR metadata leakage).
    if user.id == "anonymous":
        if owner_id not in ("", "anonymous"):
            raise HTTPException(status_code=403, detail="Not authorized to access this project")
        return {
            "success": True,
            "project": {
                "id": project.get("id"),
                "title": project.get("name") or project.get("title"),
                "status": project.get("status"),
                "created_at": project.get("created_at"),
            },
        }
    if owner_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorized to access this project")
    return {"success": True, "project": project}


@router.delete("/projects/{project_id}")
async def remove_project(project_id: int, user=Depends(get_current_user_optional)):
    """Delete a project — only if owned by the current user."""
    project = get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    # Anonymous users cannot delete projects; logged-in users can only delete their own
    if user.id == "anonymous":
        raise HTTPException(status_code=401, detail="Authentication required to delete projects")
    if (project.get("user_id") or "") != user.id:
        raise HTTPException(status_code=403, detail="Not authorized to delete this project")
    deleted = delete_project(project_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"success": True, "deleted": True}

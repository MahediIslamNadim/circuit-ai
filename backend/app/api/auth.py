"""Authentication API endpoints — signup, login, me, logout."""
from fastapi import APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel
from app.services.auth_service import signup, login, get_user_from_token

router = APIRouter()


# ── Request Schemas ────────────────────────────────────────────────────────

class AuthRequest(BaseModel):
    email: str
    password: str
    name: str = ""


class LoginRequest(BaseModel):
    email: str
    password: str


# ── Dependency: extract current user from Bearer token ─────────────────────

async def get_current_user(request: Request):
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid authorization header")
    token = auth_header[7:]  # strip "Bearer "
    user = get_user_from_token(token)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return user


# ── Endpoints ──────────────────────────────────────────────────────────────

@router.post("/auth/signup")
async def auth_signup(body: AuthRequest):
    """Register a new user and return an access token."""
    if not body.email or not body.password:
        raise HTTPException(status_code=400, detail="Email and password are required")
    result = signup(email=body.email, password=body.password, name=body.name)
    if result is None:
        raise HTTPException(status_code=409, detail="Email already registered")
    return {"access_token": result["access_token"], "user": result["user"]}


@router.post("/auth/login")
async def auth_login(body: LoginRequest):
    """Authenticate and return an access token."""
    if not body.email or not body.password:
        raise HTTPException(status_code=400, detail="Email and password are required")
    result = login(email=body.email, password=body.password)
    if result is None:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return {"access_token": result["access_token"], "user": result["user"]}


@router.get("/auth/me")
async def auth_me(user=Depends(get_current_user)):
    """Return the current authenticated user's profile."""
    return user.to_dict()


@router.post("/auth/logout")
async def auth_logout(user=Depends(get_current_user)):
    """
    Client-side logout. Token is discarded by the client.
    Returns success so the client can clear localStorage.
    """
    return {"success": True, "message": "Logged out successfully"}

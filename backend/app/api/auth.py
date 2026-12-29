"""Authentication API endpoints — signup, login, me, logout."""
from fastapi import APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel
from app.services.auth_service import signup, login, get_user_from_token, revoke_token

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

def _extract_bearer_token(request: Request) -> str:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid authorization header")
    token = auth_header[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Missing or invalid authorization header")
    return token


async def get_current_user(request: Request):
    token = _extract_bearer_token(request)
    user = get_user_from_token(token)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return user


# ── Endpoints ──────────────────────────────────────────────────────────────

@router.post("/auth/signup")
async def auth_signup(body: AuthRequest):
    """Register a new user and return an access token."""
    email = body.email.strip()
    if not email or not body.password.strip():
        raise HTTPException(status_code=400, detail="Email and password are required")
    if "@" not in email or any(ch.isspace() for ch in email):
        raise HTTPException(status_code=400, detail="Invalid email format")
    result = signup(email=email, password=body.password, name=body.name)
    if result is None:
        raise HTTPException(status_code=409, detail="Email already registered")
    return {"access_token": result["access_token"], "user": result["user"]}


@router.post("/auth/login")
async def auth_login(body: LoginRequest):
    """Authenticate and return an access token."""
    if not body.email.strip() or not body.password:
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
async def auth_logout(request: Request, user=Depends(get_current_user)):
    """Revoke the caller's access token server-side and return logout confirmation."""
    token = _extract_bearer_token(request)
    revoke_token(token)
    return {"success": True, "message": "Logged out successfully"}

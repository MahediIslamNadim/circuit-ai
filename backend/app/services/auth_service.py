"""Authentication service — SQLite-based user management with JWT tokens & revocation."""
import sqlite3
import os
import uuid
import secrets
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

import bcrypt
from jose import jwt, JWTError

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────

_SECRET_KEY_ENV = "JWT_SECRET"


def _get_secret_key() -> str:
    key = os.environ.get(_SECRET_KEY_ENV)
    if key and key != "circuit-ai-secret-key-change-in-production":
        return key
    if key == "circuit-ai-secret-key-change-in-production":
        logger.warning(
            "JWT_SECRET is set to the default insecure value! "
            "Generate a strong secret: python -c \"import secrets; print(secrets.token_hex(32))\""
        )
    generated = secrets.token_hex(32)
    logger.warning(
        "JWT_SECRET environment variable not set. "
        "Generated a temporary secret — tokens will be invalidated on restart. "
        "Set JWT_SECRET in .env for persistent sessions."
    )
    return generated


SECRET_KEY = _get_secret_key()
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_DAYS = 30

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "auth.db")


# bcrypt only hashes the first 72 bytes of a password; truncate explicitly so
# long passwords don't raise (bcrypt 4.x rejects secrets > 72 bytes).
def _pw_bytes(password: str) -> bytes:
    return password.encode("utf-8")[:72]


# ── Helpers ────────────────────────────────────────────────────────────────

def _get_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL DEFAULT '',
            hashed_password TEXT NOT NULL,
            tier TEXT NOT NULL DEFAULT 'free',
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS revoked_tokens (
            jti TEXT PRIMARY KEY,
            expires_at TEXT NOT NULL
        )
        """
    )
    return conn


class UserProfile:
    def __init__(self, id: str, email: str, name: str, tier: str, created_at: str):
        self.id = id
        self.email = email
        self.name = name
        self.tier = tier
        self.created_at = created_at

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "email": self.email,
            "name": self.name,
            "tier": self.tier,
            "created_at": self.created_at,
        }


def _hash_password(password: str) -> str:
    return bcrypt.hashpw(_pw_bytes(password), bcrypt.gensalt()).decode("utf-8")


def _verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(_pw_bytes(plain_password), hashed_password.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def _create_access_token(user_id: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(days=ACCESS_TOKEN_EXPIRE_DAYS)
    payload = {"sub": user_id, "jti": str(uuid.uuid4()), "exp": expire}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    """Decode a JWT token. Returns payload dict or None if invalid/expired."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        return None


def revoke_token(token: str) -> bool:
    """Revoke a JWT token server-side by storing its jti until expiration."""
    payload = decode_token(token)
    if payload is None:
        return False
    jti = payload.get("jti")
    if not jti:
        return False

    exp = payload.get("exp")
    if isinstance(exp, (int, float)):
        expires_at = datetime.fromtimestamp(exp, tz=timezone.utc).isoformat()
    else:
        expires_at = (datetime.now(timezone.utc) + timedelta(days=ACCESS_TOKEN_EXPIRE_DAYS)).isoformat()

    now_iso = datetime.now(timezone.utc).isoformat()
    conn = _get_conn()
    try:
        conn.execute("DELETE FROM revoked_tokens WHERE expires_at < ?", (now_iso,))
        conn.execute(
            "INSERT OR IGNORE INTO revoked_tokens (jti, expires_at) VALUES (?, ?)",
            (jti, expires_at),
        )
        conn.commit()
        return True
    finally:
        conn.close()


def is_token_revoked(jti: Optional[str]) -> bool:
    """Return True if the given token jti has been revoked."""
    if not jti:
        return False
    conn = _get_conn()
    try:
        row = conn.execute("SELECT 1 FROM revoked_tokens WHERE jti = ?", (jti,)).fetchone()
        return row is not None
    finally:
        conn.close()


def get_user_from_token(token: str) -> Optional[UserProfile]:
    """Validate token (including revocation check) and return UserProfile, or None."""
    payload = decode_token(token)
    if payload is None:
        return None
    if is_token_revoked(payload.get("jti")):
        return None
    user_id = payload.get("sub")
    if user_id is None:
        return None
    conn = _get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            return None
        return UserProfile(
            id=row["id"],
            email=row["email"],
            name=row["name"],
            tier=row["tier"],
            created_at=row["created_at"],
        )
    finally:
        conn.close()


# ── Public API ─────────────────────────────────────────────────────────────

def signup(email: str, password: str, name: str) -> Optional[dict]:
    """Create a new user and return {access_token, user} or None if email exists."""
    user_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    hashed = _hash_password(password)

    conn = _get_conn()
    try:
        conn.execute(
            "INSERT INTO users (id, email, name, hashed_password, tier, created_at) VALUES (?, ?, ?, ?, 'free', ?)",
            (user_id, email.strip().lower(), name.strip(), hashed, now),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        return None
    finally:
        conn.close()

    access_token = _create_access_token(user_id)
    user = UserProfile(id=user_id, email=email.strip().lower(), name=name.strip(), tier="free", created_at=now)
    return {"access_token": access_token, "user": user.to_dict()}


def login(email: str, password: str) -> Optional[dict]:
    """Authenticate a user and return {access_token, user} or None if invalid."""
    conn = _get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
    finally:
        conn.close()

    if row is None:
        return None
    if not _verify_password(password, row["hashed_password"]):
        return None

    access_token = _create_access_token(row["id"])
    user = UserProfile(
        id=row["id"],
        email=row["email"],
        name=row["name"],
        tier=row["tier"],
        created_at=row["created_at"],
    )
    return {"access_token": access_token, "user": user.to_dict()}

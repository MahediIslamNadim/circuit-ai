"""Project service — SQLite-based project save/load with user ownership."""
import sqlite3
import os
from datetime import datetime, timezone

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "projects.db")


def _get_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL DEFAULT '',
            title TEXT NOT NULL,
            prompt TEXT NOT NULL DEFAULT '',
            circuit_json TEXT NOT NULL DEFAULT '',
            skidl_code TEXT NOT NULL DEFAULT '',
            firmware_code TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    return conn


def add_user_id_column():
    """Add user_id column to projects table if it doesn't exist (migration)."""
    conn = _get_conn()
    try:
        cols = [row[1] for row in conn.execute("PRAGMA table_info(projects)").fetchall()]
        if "user_id" not in cols:
            conn.execute("ALTER TABLE projects ADD COLUMN user_id TEXT NOT NULL DEFAULT ''")
            conn.commit()
    finally:
        conn.close()


def save_project(data: dict) -> dict:
    """Insert a new project and return it with id and timestamps."""
    now = datetime.now(timezone.utc).isoformat()
    conn = _get_conn()
    try:
        cur = conn.execute(
            """
            INSERT INTO projects (user_id, title, prompt, circuit_json, skidl_code, firmware_code, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.get("user_id", ""),
                data.get("title", "Untitled"),
                data.get("prompt", ""),
                data.get("circuit_json", ""),
                data.get("skidl_code", ""),
                data.get("firmware_code", ""),
                now,
                now,
            ),
        )
        conn.commit()
        return get_project(cur.lastrowid)
    finally:
        conn.close()


def get_project(project_id: int) -> dict | None:
    """Fetch a single project by id, or None if not found."""
    conn = _get_conn()
    try:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if row is None:
            return None
        return dict(row)
    finally:
        conn.close()


def list_projects(user_id: str | None = None, limit: int = 50) -> list:
    """Return projects newest-first, up to *limit*. Filter by user_id if provided."""
    conn = _get_conn()
    try:
        if user_id:
            rows = conn.execute(
                "SELECT * FROM projects WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM projects ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def delete_project(project_id: int) -> bool:
    """Delete a project. Returns True if a row was deleted."""
    conn = _get_conn()
    try:
        cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()

"""Circuit AI 2.0 — Database Models & Manager (V1 sync)
Uses a single shared connection to avoid locking.
"""
import sqlite3
import json
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "circuit_ai.db")

# Shared connection with lock
_conn = None
import threading
_lock = threading.Lock()


def get_db():
    """Get shared database connection (thread-safe)."""
    global _conn
    if _conn is None:
        with _lock:
            if _conn is None:
                os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
                _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
                _conn.row_factory = sqlite3.Row
                _conn.execute("PRAGMA journal_mode=WAL")
                _conn.execute("PRAGMA foreign_keys=ON")
                _conn.execute("PRAGMA busy_timeout=5000")
    return _conn


def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            prompt TEXT NOT NULL,
            description TEXT,
            status TEXT DEFAULT 'draft',
            category TEXT,
            mcu TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS designs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            version INTEGER DEFAULT 1,
            netlist TEXT,
            schematic_json TEXT,
            pcb_json TEXT,
            block_diagram TEXT,
            system_architecture TEXT,
            connection_graph TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS bom (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            component_id INTEGER,
            part_number TEXT NOT NULL,
            quantity INTEGER DEFAULT 1,
            unit_price REAL DEFAULT 0.0,
            total_price REAL DEFAULT 0.0,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS erc_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            severity TEXT NOT NULL,
            message TEXT NOT NULL,
            component_pin TEXT,
            resolved INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS firmware (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            platform TEXT NOT NULL,
            code TEXT NOT NULL,
            filename TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(status);
        CREATE INDEX IF NOT EXISTS idx_bom_project ON bom(project_id);
        CREATE INDEX IF NOT EXISTS idx_erc_project ON erc_results(project_id);
    """)
    conn.commit()


# ─── Project CRUD ───

def create_project(name, prompt, description=None, category=None, mcu=None):
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO projects (name, prompt, description, category, mcu, status) VALUES (?,?,?,?,?,?)",
        (name, prompt, description, category, mcu, "generated")
    )
    conn.commit()
    return cur.lastrowid


def get_project(project_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    return dict(row) if row else None


def list_projects(limit=20):
    conn = get_db()
    rows = conn.execute("SELECT * FROM projects ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


# ─── Design CRUD ───

def save_design(project_id, netlist=None, schematic_json=None, pcb_json=None,
                block_diagram=None, system_architecture=None, connection_graph=None):
    conn = get_db()
    conn.execute(
        "INSERT INTO designs (project_id, netlist, schematic_json, pcb_json, block_diagram, system_architecture, connection_graph) VALUES (?,?,?,?,?,?,?)",
        (project_id, netlist, schematic_json, pcb_json, block_diagram, system_architecture, connection_graph)
    )
    conn.commit()


def get_designs(project_id):
    conn = get_db()
    rows = conn.execute("SELECT * FROM designs WHERE project_id=? ORDER BY created_at DESC", (project_id,)).fetchall()
    return [dict(r) for r in rows]


def get_netlist(project_id):
    conn = get_db()
    row = conn.execute("SELECT netlist FROM designs WHERE project_id=? ORDER BY created_at DESC LIMIT 1", (project_id,)).fetchone()
    return row["netlist"] if row else None


# ─── BOM ───

def add_bom_item(project_id, part_number, quantity=1, unit_price=0.0, notes=None):
    conn = get_db()
    total = quantity * unit_price
    conn.execute(
        "INSERT INTO bom (project_id, part_number, quantity, unit_price, total_price, notes) VALUES (?,?,?,?,?,?)",
        (project_id, part_number, quantity, unit_price, total, notes)
    )
    conn.commit()


def get_bom(project_id):
    conn = get_db()
    rows = conn.execute("SELECT * FROM bom WHERE project_id=?", (project_id,)).fetchall()
    return [dict(r) for r in rows]


def get_bom_total(project_id):
    conn = get_db()
    row = conn.execute("SELECT COALESCE(SUM(total_price), 0) as total FROM bom WHERE project_id=?", (project_id,)).fetchone()
    return row["total"] if row else 0.0


# ─── ERC ───

def add_erc_issue(project_id, severity, message, component_pin=None):
    conn = get_db()
    conn.execute(
        "INSERT INTO erc_results (project_id, severity, message, component_pin) VALUES (?,?,?,?)",
        (project_id, severity, message, component_pin)
    )
    conn.commit()


def get_erc_issues(project_id):
    conn = get_db()
    rows = conn.execute("SELECT * FROM erc_results WHERE project_id=? AND resolved=0", (project_id,)).fetchall()
    return [dict(r) for r in rows]


# ─── Firmware ───

def save_firmware(project_id, platform, code, filename=None):
    conn = get_db()
    conn.execute(
        "INSERT INTO firmware (project_id, platform, code, filename) VALUES (?,?,?,?)",
        (project_id, platform, code, filename)
    )
    conn.commit()


def get_firmware(project_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM firmware WHERE project_id=? ORDER BY created_at DESC LIMIT 1", (project_id,)).fetchone()
    return dict(row) if row else None

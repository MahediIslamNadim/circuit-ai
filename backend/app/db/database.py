"""Circuit AI 2.0 — SQLite Database Setup"""
import aiosqlite
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "circuit_ai.db")


async def get_db() -> aiosqlite.Connection:
    """Get database connection."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA foreign_keys=ON")
    return db


async def init_db():
    """Initialize all tables."""
    db = await get_db()
    try:
        # Users table
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT,
                plan TEXT DEFAULT 'free',
                credits INTEGER DEFAULT 50,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Projects table
        await db.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                name TEXT NOT NULL,
                prompt TEXT NOT NULL,
                description TEXT,
                status TEXT DEFAULT 'draft',
                mcu TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            )
        """)

        # Components table (component library)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS components (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                part_number TEXT UNIQUE NOT NULL,
                manufacturer TEXT,
                category TEXT,
                package TEXT,
                voltage_min REAL,
                voltage_max REAL,
                current_max REAL,
                footprint TEXT,
                datasheet_url TEXT,
                description TEXT,
                specs TEXT,
                price REAL DEFAULT 0.0,
                stock INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Designs table (stores generated outputs)
        await db.execute("""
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
            )
        """)

        # BOM table
        await db.execute("""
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
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (component_id) REFERENCES components(id) ON DELETE SET NULL
            )
        """)

        # ERC results table
        await db.execute("""
            CREATE TABLE IF NOT EXISTS erc_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                severity TEXT NOT NULL,
                message TEXT NOT NULL,
                component_pin TEXT,
                resolved INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        # Firmware table
        await db.execute("""
            CREATE TABLE IF NOT EXISTS firmware (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                platform TEXT NOT NULL,
                code TEXT NOT NULL,
                filename TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        # Pipeline runs table (tracks generation progress)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS pipeline_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                stage TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                input_data TEXT,
                output_data TEXT,
                error_message TEXT,
                started_at TIMESTAMP,
                completed_at TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        # Sessions table (for user sessions)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                user_id INTEGER,
                data TEXT,
                expires_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)

        # Project templates (pre-defined component sets for common projects)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS project_templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                name_bn TEXT,
                category TEXT NOT NULL,
                description TEXT,
                description_bn TEXT,
                keywords TEXT,
                recommended_components TEXT,
                typical_connections TEXT,
                complexity TEXT DEFAULT 'medium',
                estimated_time_sec INTEGER DEFAULT 30,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Create indexes
        await db.execute("CREATE INDEX IF NOT EXISTS idx_projects_user ON projects(user_id)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_designs_project ON designs(project_id)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_bom_project ON bom(project_id)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_components_category ON components(category)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_components_part ON components(part_number)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_pipeline_project ON pipeline_runs(project_id)")

        await db.commit()
        print("[DB] All tables created successfully")
    finally:
        await db.close()

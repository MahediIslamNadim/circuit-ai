"""Contextual Learning Engine — remembers user preferences and project patterns.

Stores and learns from:
- User's preferred MCU families, manufacturers, price ranges
- Recurring project patterns (drone, IoT, robot, etc.)
- Design patterns that worked well in the past
- Component choices the user liked/disliked
- Design review history — what mistakes were made before
"""
import json
import os
import sqlite3
import threading
from datetime import datetime, timedelta
from typing import Optional
from collections import Counter

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "circuit_ai.db")
_lock = threading.Lock()


def _get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


def _init_learning_table():
    conn = _get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS user_preferences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT UNIQUE NOT NULL,
            value TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS project_patterns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_type TEXT NOT NULL,
            prompt_snippet TEXT NOT NULL,
            mcu TEXT,
            components_used TEXT,
            generation_count INTEGER DEFAULT 1,
            last_used TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS component_affinity (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            part_number TEXT UNIQUE NOT NULL,
            category TEXT,
            times_used INTEGER DEFAULT 1,
            user_rating INTEGER DEFAULT 0,
            last_used TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS design_mistakes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mistake_type TEXT NOT NULL,
            description TEXT,
            context TEXT,
            occurrence_count INTEGER DEFAULT 1,
            last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.commit()
    conn.close()


_init_learning_table()


# ── Preference Manager ─────────────────────────────────────────────────────

class PreferenceManager:
    """Read/write user preferences."""

    @staticmethod
    def set(key: str, value: str):
        conn = _get_conn()
        conn.execute(
            "INSERT INTO user_preferences (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP",
            (key, value),
        )
        conn.commit()
        conn.close()

    @staticmethod
    def get(key: str, default: str = "") -> str:
        conn = _get_conn()
        row = conn.execute("SELECT value FROM user_preferences WHERE key = ?", (key,)).fetchone()
        conn.close()
        return row["value"] if row else default

    @staticmethod
    def get_all() -> dict:
        conn = _get_conn()
        rows = conn.execute("SELECT key, value FROM user_preferences ORDER BY key").fetchall()
        conn.close()
        return {r["key"]: r["value"] for r in rows}


# ── Project Pattern Learner ────────────────────────────────────────────────

class PatternLearner:
    """Learn from past projects to predict what the user needs."""

    @staticmethod
    def record_project(prompt: str, components: list, mcu: str = ""):
        """Record a completed project for pattern learning."""
        # Detect project type from prompt
        project_type = _detect_project_type(prompt)

        # Extract component part numbers
        comp_pn = json.dumps([c.get("part_number", "") for c in components[:10]])

        conn = _get_conn()
        # Check if similar pattern exists
        existing = conn.execute(
            "SELECT id, generation_count FROM project_patterns WHERE project_type = ? AND prompt_snippet = ?",
            (project_type, prompt[:100]),
        ).fetchone()

        if existing:
            conn.execute(
                "UPDATE project_patterns SET generation_count = generation_count + 1, "
                "components_used = ?, last_used = CURRENT_TIMESTAMP WHERE id = ?",
                (comp_pn, existing["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO project_patterns (project_type, prompt_snippet, mcu, components_used) "
                "VALUES (?, ?, ?, ?)",
                (project_type, prompt[:100], mcu, comp_pn),
            )

        # Update component affinity
        for comp in components:
            pn = comp.get("part_number", "")
            cat = comp.get("category", "")
            if pn:
                conn.execute(
                    "INSERT INTO component_affinity (part_number, category) VALUES (?, ?) "
                    "ON CONFLICT(part_number) DO UPDATE SET times_used = times_used + 1, "
                    "category = excluded.category, last_used = CURRENT_TIMESTAMP",
                    (pn, cat),
                )

        conn.commit()
        conn.close()

    @staticmethod
    def predict_components(prompt: str) -> list:
        """Predict what components the user likely needs based on past patterns."""
        project_type = _detect_project_type(prompt)

        conn = _get_conn()
        rows = conn.execute(
            "SELECT components_used, generation_count FROM project_patterns "
            "WHERE project_type = ? ORDER BY generation_count DESC LIMIT 3",
            (project_type,),
        ).fetchall()
        conn.close()

        if not rows:
            return []

        # Most frequently used components across similar projects
        component_counts = Counter()
        for row in rows:
            try:
                comps = json.loads(row["components_used"])
                for pn in comps:
                    if pn:
                        component_counts[pn] += row["generation_count"]
            except (json.JSONDecodeError, TypeError):
                pass

        # Return top components
        return [pn for pn, _ in component_counts.most_common(10)]

    @staticmethod
    def get_preferred_mcu() -> str:
        """Get user's most frequently used MCU."""
        conn = _get_conn()
        row = conn.execute(
            "SELECT mcu, COUNT(*) as cnt FROM project_patterns "
            "WHERE mcu != '' GROUP BY mcu ORDER BY cnt DESC LIMIT 1"
        ).fetchone()
        conn.close()
        return row["mcu"] if row else ""

    @staticmethod
    def get_favorite_components(category: str = "", limit: int = 5) -> list:
        """Get user's most-used components."""
        conn = _get_conn()
        if category:
            rows = conn.execute(
                "SELECT part_number, times_used FROM component_affinity "
                "WHERE category = ? ORDER BY times_used DESC LIMIT ?",
                (category, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT part_number, times_used FROM component_affinity "
                "ORDER BY times_used DESC LIMIT ?",
                (limit,),
            ).fetchall()
        conn.close()
        return [{"part_number": r["part_number"], "times_used": r["times_used"]} for r in rows]


# ── Mistake Learner ────────────────────────────────────────────────────────

class MistakeLearner:
    """Learn from design mistakes to prevent them in the future."""

    @staticmethod
    def record_mistake(mistake_type: str, description: str, context: str = ""):
        """Record a design mistake."""
        conn = _get_conn()
        existing = conn.execute(
            "SELECT id, occurrence_count FROM design_mistakes WHERE mistake_type = ? AND description = ?",
            (mistake_type, description),
        ).fetchone()

        if existing:
            conn.execute(
                "UPDATE design_mistakes SET occurrence_count = occurrence_count + 1, "
                "last_seen = CURRENT_TIMESTAMP WHERE id = ?",
                (existing["id"],),
            )
        else:
            conn.execute(
                "INSERT INTO design_mistakes (mistake_type, description, context) VALUES (?, ?, ?)",
                (mistake_type, description, context),
            )

        conn.commit()
        conn.close()

    @staticmethod
    def get_common_mistakes(limit: int = 5) -> list:
        """Get most frequently occurring mistakes."""
        conn = _get_conn()
        rows = conn.execute(
            "SELECT mistake_type, description, occurrence_count FROM design_mistakes "
            "ORDER BY occurrence_count DESC LIMIT ?",
            (limit,),
        ).fetchall()
        conn.close()
        return [
            {"type": r["mistake_type"], "description": r["description"], "count": r["occurrence_count"]}
            for r in rows
        ]

    @staticmethod
    def get_warnings_for_project(prompt: str) -> list:
        """Generate warnings based on past mistakes for similar projects."""
        project_type = _detect_project_type(prompt)
        conn = _get_conn()
        rows = conn.execute(
            "SELECT mistake_type, description, occurrence_count FROM design_mistakes "
            "WHERE context LIKE ? ORDER BY occurrence_count DESC",
            (f"%{project_type}%",),
        ).fetchall()
        conn.close()

        warnings = []
        for r in rows:
            warnings.append(
                f"⚠ Common mistake ({r['occurrence_count']}x): {r['description']}"
            )

        return warnings


# ── Contextual Suggester ────────────────────────────────────────────────────

class ContextualSuggester:
    """Generate smart suggestions based on learned context."""

    @staticmethod
    def get_startup_suggestions() -> list:
        """Suggestions when user opens the IDE."""
        suggestions = []

        # Check if user has done projects before
        conn = _get_conn()
        count = conn.execute("SELECT COUNT(*) as cnt FROM project_patterns").fetchone()["cnt"]
        conn.close()

        if count == 0:
            suggestions.append("👋 নতুন হয়ে এসেছো? শুরু করো:")
            suggestions.append("  • 'একটা LED circuit বানাও' — সবচেয়ে সহজ")
            suggestions.append("  • 'ড্রোন flight controller বানাও' — প্রজেক্ট লেভেল")
            suggestions.append("  • '5V power supply 2A output' — প্র্যাকটিক্যাল")
        else:
            # Returning user — suggest based on patterns
            pref_mcu = PatternLearner.get_preferred_mcu()
            fav_comps = PatternLearner.get_favorite_components(limit=3)

            suggestions.append(f"🔧 তোমার পছন্দের MCU: {pref_mcu or 'সেট করো'}")
            if fav_comps:
                suggestions.append(f"  • প্রিয় components: {', '.join(c['part_number'] for c in fav_comps)}")

            # Predict next project type
            conn = _get_conn()
            recent = conn.execute(
                "SELECT project_type, COUNT(*) as cnt FROM project_patterns "
                "WHERE last_used > datetime('now', '-7 days') GROUP BY project_type ORDER BY cnt DESC LIMIT 1"
            ).fetchone()
            conn.close()

            if recent:
                suggestions.append(f"  • সাম্প্রতিক pattern: {recent['project_type']}")

        return suggestions

    @staticmethod
    def suggest_improvements(components: list, prompt: str) -> list:
        """Suggest improvements based on learned patterns."""
        suggestions = []

        # Check if user has used better alternatives before
        project_type = _detect_project_type(prompt)
        predicted = PatternLearner.predict_components(prompt)

        current_pns = {c.get("part_number", "") for c in components}

        # Suggest components the user has used before but isn't using now
        for pn in predicted:
            if pn not in current_pns:
                suggestions.append(f"💡 তুমি আগে '{pn}' ব্যবহার করেছো similar project এ — এবারও দরকার হতে পারে")

        # Check for common mistakes
        warnings = MistakeLearner.get_warnings_for_project(prompt)
        suggestions.extend(warnings)

        return suggestions


# ── Helper ─────────────────────────────────────────────────────────────────

def _detect_project_type(prompt: str) -> str:
    """Detect project type from prompt."""
    lower = prompt.lower()
    patterns = {
        "drone": ["drone", "quadcopter", "uav", "flight", "esc", "ড্রোন"],
        "iot": ["iot", "wifi", "sensor node", "home automation", "স্মার্ট"],
        "robot": ["robot", "robotic", "wheel", "navigation", "রোবট"],
        "power": ["power supply", "psu", "regulator", "charger", "পাওয়ার"],
        "led": ["led", "light", "strip", "লাইট"],
        "motor": ["motor", "driver", "stepper", "মোটর"],
        "sensor": ["sensor", "imu", "gps", "সেন্সর"],
        "audio": ["audio", "amplifier", "speaker", "অডিও"],
    }
    for proj_type, keywords in patterns.items():
        if any(kw in lower for kw in keywords):
            return proj_type
    return "general"


# ── Public API ─────────────────────────────────────────────────────────────

def learn_from_generation(prompt: str, components: list, mcu: str = ""):
    """Record a generation for future learning."""
    PatternLearner.record_project(prompt, components, mcu)


def get_contextual_help(prompt: str = "") -> dict:
    """Get contextual help based on user history."""
    return {
        "startup_suggestions": ContextualSuggester.get_startup_suggestions(),
        "preferred_mcu": PatternLearner.get_preferred_mcu(),
        "favorite_components": PatternLearner.get_favorite_components(),
        "common_mistakes": MistakeLearner.get_common_mistakes(),
        "predicted_components": PatternLearner.predict_components(prompt) if prompt else [],
    }


def get_generation_suggestions(prompt: str, components: list) -> list:
    """Get suggestions during generation based on context."""
    return ContextualSuggester.suggest_improvements(components, prompt)

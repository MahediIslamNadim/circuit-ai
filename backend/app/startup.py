"""Database init on startup — runs before app starts serving."""
from db import init_db
from app.services.component_engine import seed_components


def startup():
    """Initialize database and seed data."""
    init_db()
    seed_components()

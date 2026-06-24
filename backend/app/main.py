"""Circuit AI 2.0 — Main FastAPI Application"""
import os
import sys
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from app.api import circuit, health, block_diagram, bom, validate, projects, auth, gerber, kicad
from app.api import generate_v2, v3_flux, v4_browser
from db import init_db
from app.services.component_engine import seed_components
from app.middleware.rate_limit import RateLimitMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    print("[APP] Initializing database...")
    init_db()
    print("[APP] Seeding component database...")
    seed_components()
    print("[APP] Circuit AI 2.0 ready!")
    yield
    print("[APP] Shutting down...")


app = FastAPI(
    title="Circuit AI 2.0",
    description="AI-powered circuit schematic generator — Natural Language to Production Hardware",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Rate limit: 30 requests per minute per IP (disabled in test mode)
_rate_limit = 1000 if os.environ.get("PYTEST_CURRENT_TEST") or "pytest" in sys.modules else 30
app.add_middleware(RateLimitMiddleware, max_requests=_rate_limit, window_seconds=60)

# V1 routes (legacy)
app.include_router(health.router, tags=["health"])
app.include_router(circuit.router, prefix="/api/circuit", tags=["circuit"])
app.include_router(block_diagram.router, prefix="/api/circuit", tags=["block-diagram"])
app.include_router(bom.router, prefix="/api/circuit", tags=["bom"])
app.include_router(validate.router, prefix="/api/circuit", tags=["validate"])
app.include_router(projects.router, prefix="/api", tags=["projects"])
app.include_router(auth.router, prefix="/api", tags=["auth"])
app.include_router(gerber.router, prefix="/api", tags=["gerber"])
app.include_router(kicad.router, prefix="/api", tags=["kicad"])

# V2 routes (new multi-agent pipeline)
app.include_router(generate_v2.router, prefix="/api/v2", tags=["generate-v2"])

# V3 routes (AI copilot, design optimizer, component search)
app.include_router(v3_flux.router)

# V4 routes (browser-based component search & datasheets)
app.include_router(v4_browser.router)


@app.get("/")
async def root():
    return {
        "message": "Circuit AI 2.0 API",
        "version": "2.0.0",
        "docs": "/docs",
        "pipeline": "/api/v2/generate",
        "agents": [
            "IntentAgent",
            "ArchitectAgent",
            "ComponentAgent",
            "SchematicAgent",
            "PCBReviewAgent",
        ],
    }

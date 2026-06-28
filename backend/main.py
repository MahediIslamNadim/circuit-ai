"""Circuit AI 2.0 — FastAPI Application (Unified & Advanced)"""
import os
import sys
import json
import time
import asyncio
import traceback

# Load .env FIRST before any other imports — explicit setenv for production reliability
from dotenv import dotenv_values
_env_vals = dotenv_values(".env")
for _k, _v in _env_vals.items():
    if _v and not _k.startswith("#"):
        os.environ[_k.strip()] = _v.strip()
from typing import Optional, List
from contextlib import asynccontextmanager
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, HTTPException, Query, Depends, Request, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from db import (
    init_db, seed_components, get_db, init_project_templates,
    create_project, get_project, list_projects, update_project, delete_project,
    get_bom, get_bom_total, get_erc_issues, get_netlist, get_firmware, get_designs,
    save_design, add_bom_item, add_erc_issue, save_firmware,
)


# ─── Rate Limiter ───
class RateLimiter:
    def __init__(self, max_requests: int = 10, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: dict[str, list[float]] = defaultdict(list)

    def check(self, client_id: str) -> tuple[bool, int]:
        now = time.time()
        self._requests[client_id] = [t for t in self._requests[client_id] if now - t < self.window_seconds]
        if len(self._requests[client_id]) >= self.max_requests:
            retry_after = int(self.window_seconds - (now - self._requests[client_id][0]))
            return False, retry_after
        self._requests[client_id].append(now)
        return True, 0

rate_limiter = RateLimiter(max_requests=10, window_seconds=60)


# ─── Cache for expensive operations ───
class SimpleCache:
    def __init__(self, ttl: int = 300):
        self._data: dict[str, tuple[float, any]] = {}
        self.ttl = ttl

    def get(self, key: str):
        if key in self._data:
            ts, val = self._data[key]
            if time.time() - ts < self.ttl:
                return val
            del self._data[key]
        return None

    def set(self, key: str, val):
        self._data[key] = (time.time(), val)

    def invalidate(self, prefix: str = ""):
        if not prefix:
            self._data.clear()
        else:
            for k in list(self._data):
                if k.startswith(prefix):
                    del self._data[k]

cache = SimpleCache(ttl=300)


# ─── Lifespan ───
from app.services.monitoring import init_monitoring

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Validate JWT secret
    _jwt_secret = os.environ.get("JWT_SECRET", "")
    _default = "circuit-ai-secret-key-change-in-production"
    if not _jwt_secret or _jwt_secret == _default:
        import secrets as _sec
        print(
            "[SECURITY] JWT_SECRET not set or using default! "
            "Generate a strong secret:\n"
            f"  JWT_SECRET={_sec.token_hex(32)}"
        )

    print("[APP] Initializing database...")
    init_db()
    seed_components()
    init_project_templates()
    try:
        init_monitoring(app)
    except Exception as e:
        print(f"[APP] Monitoring init skipped: {e}")
    print("[APP] Circuit AI 2.0 ready!")
    yield
    print("[APP] Shutting down...")


# ─── App ───
app = FastAPI(
    title="Circuit AI 2.0",
    description="AI-Powered Electronic Circuit Design Platform",
    version="2.1.0",
    lifespan=lifespan,
)

# allow_origins=["*"] together with allow_credentials=True is rejected by
# browsers. Read explicit origins from env (comma-separated); default to local dev.
_origins = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:3000,http://127.0.0.1:3000",
).split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _origins if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Models ───
class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=5, max_length=2000)
    project_name: Optional[str] = Field(None, max_length=200)

class UpdateProjectRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None

class ProjectListResponse(BaseModel):
    projects: list
    total: int
    page: int
    per_page: int


# ─── Health & Info ───
@app.get("/")
async def root():
    return {
        "name": "Circuit AI 2.1",
        "version": "2.1.0",
        "status": "running",
        "docs": "/docs",
        "endpoints": {
            "generate": "/api/v2/generate",
            "projects": "/api/v2/projects",
            "components": "/api/v2/components",
            "fetch_component": "/api/v2/components/{part_number}/fetch",
            "fetch_components_batch": "/api/v2/components/fetch",
            "export_kicad": "/api/v2/export/kicad",
            "export_svg": "/api/v2/export/schematic_svg",
        }
    }

@app.get("/api/health")
async def health():
    db_ok = True
    try:
        conn = get_db()
        conn.execute("SELECT 1")
    except Exception:
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "pipeline": "ready",
        "database": "connected" if db_ok else "error",
        "timestamp": time.time(),
    }


# ─── Components ───
@app.get("/api/v2/components")
async def list_components(
    category: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    cache_key = f"components:{category}:{search}:{limit}:{offset}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    conn = get_db()
    conditions = []
    params = []

    if category:
        conditions.append("category = ?")
        params.append(category)
    if search:
        conditions.append("(part_number LIKE ? OR description LIKE ? OR manufacturer LIKE ?)")
        s = f"%{search}%"
        params.extend([s, s, s])

    where = " AND ".join(conditions) if conditions else "1=1"

    # Get total count
    count_row = conn.execute(f"SELECT COUNT(*) as cnt FROM components WHERE {where}", params).fetchone()
    total = count_row["cnt"] if count_row else 0

    # Get paginated results
    params.extend([limit, offset])
    rows = conn.execute(
        f"SELECT * FROM components WHERE {where} ORDER BY category, part_number LIMIT ? OFFSET ?",
        params
    ).fetchall()

    result = {
        "components": [dict(r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }
    cache.set(cache_key, result)
    return result

@app.get("/api/v2/components/categories")
async def component_categories():
    conn = get_db()
    rows = conn.execute(
        "SELECT category, COUNT(*) as count FROM components GROUP BY category ORDER BY count DESC"
    ).fetchall()
    return {"categories": [{"category": r["category"], "count": r["count"]} for r in rows]}

@app.get("/api/v2/components/{part_number}")
async def get_component(part_number: str):
    cache_key = f"component:{part_number}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    conn = get_db()
    row = conn.execute("SELECT * FROM components WHERE part_number = ?", (part_number,)).fetchone()
    if not row:
        rows = conn.execute("SELECT * FROM components WHERE aliases LIKE ?", (f"%{part_number}%",)).fetchall()
        if rows:
            row = rows[0]
    if not row:
        raise HTTPException(status_code=404, detail="Component not found")
    result = dict(row)
    cache.set(cache_key, result)
    return result


# ─── Component Fetcher (AI-powered enrichment) ───
@app.get("/api/v2/components/{part_number}/fetch")
async def fetch_component_endpoint(
    part_number: str,
    req: Request,
    force: bool = Query(False, description="Bypass cache and re-fetch from AI"),
):
    """Enrich a part number with specs/pinout/datasheet/alternatives via AI.

    Cache → AI (OpenRouter) → deterministic offline fallback.
    """
    ok, retry_after = rate_limiter.check(req.client.host if req.client else "unknown")
    if not ok:
        return JSONResponse(
            status_code=429,
            content={"success": False, "detail": f"Rate limit exceeded. Retry after {retry_after}s."},
            headers={"Retry-After": str(retry_after)},
        )

    from app.services.component_fetcher import fetch_component

    try:
        data = await fetch_component(part_number, force_refresh=force)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if data.get("source") in ("ai",):
        cache.invalidate("components:")  # newly cached part is now searchable
    return {"success": True, "component": data, "source": data.get("source")}


class FetchManyRequest(BaseModel):
    part_numbers: List[str] = Field(..., min_length=1, max_length=20)
    force: bool = False


@app.post("/api/v2/components/fetch")
async def fetch_components_batch(request: FetchManyRequest, req: Request):
    """Fetch/enrich up to 20 components concurrently."""
    ok, retry_after = rate_limiter.check(req.client.host if req.client else "unknown")
    if not ok:
        return JSONResponse(
            status_code=429,
            content={"success": False, "detail": f"Rate limit exceeded. Retry after {retry_after}s."},
            headers={"Retry-After": str(retry_after)},
        )

    from app.services.component_fetcher import fetch_many

    results = await fetch_many(request.part_numbers, force_refresh=request.force)
    cache.invalidate("components:")
    return {"success": True, "components": results, "count": len(results)}


# ─── Smart Component Resolution (cache → AI → online → alternative) ───
@app.get("/api/v2/components/{part_number}/resolve")
async def resolve_component_endpoint(part_number: str, req: Request):
    """Full resolution chain: cache → AI → Octopart/LCSC → local alternative.

    Returns the best available component data with resolution method and alternatives.
    """
    ok, retry_after = rate_limiter.check(req.client.host if req.client else "unknown")
    if not ok:
        return JSONResponse(
            status_code=429,
            content={"success": False, "detail": f"Rate limit exceeded. Retry after {retry_after}s."},
            headers={"Retry-After": str(retry_after)},
        )

    from app.services.component_fetcher import resolve_component

    try:
        data = await resolve_component(part_number)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if data.get("component", {}).get("source") in ("ai", "online"):
        cache.invalidate("components:")
    return {"success": True, **data}
class CreateProjectRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = ""
    prompt: Optional[str] = ""
    category: Optional[str] = "general"
    components: Optional[list] = []

@app.post("/api/v2/projects")
async def create_project_endpoint(request: CreateProjectRequest):
    conn = get_db()
    cursor = conn.execute(
        "INSERT INTO projects (name, description, prompt, category) VALUES (?, ?, ?, ?)",
        (request.name, request.description, request.prompt, request.category)
    )
    conn.commit()
    project_id = cursor.lastrowid
    # Add components if provided
    for comp in request.components:
        if isinstance(comp, dict) and comp.get("mpn"):
            conn.execute(
                "INSERT INTO bom (project_id, mpn, quantity, description) VALUES (?, ?, ?, ?)",
                (project_id, comp["mpn"], comp.get("quantity", 1), comp.get("description", ""))
            )
    conn.commit()
    return {"id": project_id, "name": request.name, "success": True}

@app.get("/api/v2/projects")
async def get_projects(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    category: Optional[str] = None,
    search: Optional[str] = None,
    sort: str = Query("created_at", pattern="^(created_at|updated_at|name)$"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
):
    conn = get_db()
    conditions = []
    params = []

    if category:
        conditions.append("category = ?")
        params.append(category)
    if search:
        conditions.append("(name LIKE ? OR prompt LIKE ?)")
        s = f"%{search}%"
        params.extend([s, s])

    where = " AND ".join(conditions) if conditions else "1=1"

    count_row = conn.execute(f"SELECT COUNT(*) as cnt FROM projects WHERE {where}", params).fetchone()
    total = count_row["cnt"] if count_row else 0

    params.extend([limit, offset])
    rows = conn.execute(
        f"SELECT * FROM projects WHERE {where} ORDER BY {sort} {order} LIMIT ? OFFSET ?",
        params
    ).fetchall()

    projects = []
    for r in rows:
        p = dict(r)
        # Add design count
        p["design_count"] = len(get_designs(p["id"]))
        projects.append(p)

    return {"projects": projects, "total": total, "limit": limit, "offset": offset}

@app.get("/api/v2/projects/{project_id}")
async def get_project_detail(project_id: int):
    cache_key = f"project:{project_id}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    designs = get_designs(project_id)
    bom = get_bom(project_id)
    bom_total = get_bom_total(project_id)
    erc = get_erc_issues(project_id)
    netlist = get_netlist(project_id)
    firmware = get_firmware(project_id)

    latest_design = designs[0] if designs else None

    result = {
        "project": project,
        "designs": designs,
        "latest_design": latest_design,
        "bom": bom,
        "bom_total": bom_total,
        "erc_issues": erc,
        "netlist": netlist,
        "firmware": firmware,
        "design_count": len(designs),
    }
    cache.set(cache_key, result)
    return result

@app.patch("/api/v2/projects/{project_id}")
async def patch_project(project_id: int, req: UpdateProjectRequest):
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    updates = {k: v for k, v in req.dict().items() if v is not None}
    if updates:
        update_project(project_id, **updates)
        cache.invalidate(f"project:{project_id}")
    return get_project(project_id)

@app.delete("/api/v2/projects/{project_id}")
async def delete_project_endpoint(project_id: int):
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    conn = get_db()
    conn.execute("DELETE FROM designs WHERE project_id = ?", (project_id,))
    conn.execute("DELETE FROM bom WHERE project_id = ?", (project_id,))
    conn.execute("DELETE FROM erc_results WHERE project_id = ?", (project_id,))
    conn.execute("DELETE FROM firmware WHERE project_id = ?", (project_id,))
    conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    conn.commit()
    cache.invalidate(f"project:{project_id}")
    return {"success": True, "message": f"Project {project_id} deleted"}


# ─── Generate (V2 Multi-Agent Pipeline) ───
@app.post("/api/v2/generate")
async def generate_v2(request: GenerateRequest, req: Request):
    """Run the full multi-agent pipeline."""
    # Rate limit
    client_ip = req.client.host if req.client else "unknown"
    ok, retry_after = rate_limiter.check(client_ip)
    if not ok:
        return JSONResponse(
            status_code=429,
            content={"success": False, "detail": f"Rate limit exceeded. Retry after {retry_after}s."},
            headers={"Retry-After": str(retry_after)},
        )

    from app.services.agents import OrchestratorAgent

    start = time.time()
    try:
        orch = OrchestratorAgent()
        circuit_result = await asyncio.wait_for(
            orch.run_full_pipeline(request.prompt),
            timeout=120.0,
        )
    except asyncio.TimeoutError:
        elapsed = round(time.time() - start, 2)
        return JSONResponse(
            status_code=504,
            content={
                "success": False, "detail": f"Generation timed out after {elapsed}s. Try a simpler prompt.",
                "generation_time": elapsed,
            },
        )
    except Exception as e:
        traceback.print_exc()
        elapsed = round(time.time() - start, 2)
        return JSONResponse(
            status_code=500,
            content={
                "success": False, "detail": str(e), "generation_time": elapsed,
            },
        )

    elapsed = round(time.time() - start, 2)
    project_id = None
    title = "Untitled"

    if circuit_result.success:
        try:
            title = request.project_name or f"Circuit_{int(time.time())}"
            project_id = create_project(
                title, request.prompt,
                category=circuit_result.intent.get("domain", ""),
                mcu=circuit_result.intent.get("mcu", "unknown"),
            )
            save_design(
                project_id,
                netlist=json.dumps(circuit_result.netlist),
                schematic_json=json.dumps(circuit_result.schematic),
                block_diagram=circuit_result.block_diagram,
                system_architecture=json.dumps(circuit_result.system_design),
                connection_graph=json.dumps(circuit_result.connection_graph),
                circuit_json=json.dumps(circuit_result.circuit_json) if circuit_result.circuit_json else None,
                svg_schematic=circuit_result.svg_schematic or None,
            )
            for item in circuit_result.bom:
                try:
                    add_bom_item(
                        project_id,
                        str(item["part_number"]),
                        int(item.get("quantity", 1)),
                        float(item.get("unit_price", 0.0)),
                        str(item.get("role", "")),
                    )
                except Exception as e:
                    circuit_result.warnings.append(f"BOM item error: {e}")
            for issue in circuit_result.erc_issues:
                add_erc_issue(
                    project_id,
                    issue.get("severity", "info"),
                    issue.get("message", ""),
                    issue.get("component_pin"),
                )
            if circuit_result.firmware:
                save_firmware(
                    project_id,
                    circuit_result.firmware.get("platform", ""),
                    circuit_result.firmware.get("code", ""),
                    circuit_result.firmware.get("filename", ""),
                )
        except Exception as e:
            circuit_result.warnings.append(f"DB warning: {e}")

    # Run AI analysis on the generated circuit
    ai_analysis = None
    circuit_reasoning = None
    erc_drc_report = None
    bom_intelligence = None

    try:
        from app.services.ai_engineer import analyze_and_enhance
        ai_analysis = analyze_and_enhance(
            request.prompt,
            circuit_result.components,
            circuit_result.connection_graph,
        )
    except Exception as e:
        circuit_result.warnings.append(f"AI analysis skipped: {e}")

    try:
        from app.services.circuit_reasoning import enhance_with_circuit_reasoning
        circuit_reasoning = enhance_with_circuit_reasoning(
            request.prompt,
            circuit_result.components,
            circuit_result.connection_graph,
        )
    except Exception as e:
        circuit_result.warnings.append(f"Circuit reasoning skipped: {e}")

    try:
        from app.services.erc_drc import run_full_analysis
        erc = run_full_analysis(circuit_result.components, circuit_result.connection_graph)
        erc_drc_report = {
            "overall_score": erc.overall_score,
            "summary": erc.summary,
            "erc_issues_count": len(erc.erc_issues),
            "drc_issues_count": len(erc.drc_issues),
            "signal_issues_count": len(erc.signal_issues),
            "power_budget": erc.power_budget,
        }
    except Exception as e:
        circuit_result.warnings.append(f"ERC/DRC analysis skipped: {e}")

    try:
        from app.services.bom_intelligence import bom_intelligence_report
        bom_intelligence = bom_intelligence_report(circuit_result.components)
    except Exception as e:
        circuit_result.warnings.append(f"BOM intelligence skipped: {e}")

    cache.invalidate("project:")
    cache.invalidate("components:")

    return {
        "success": circuit_result.success,
        "project_id": project_id,
        "title": title,
        "intent": circuit_result.intent,
        "system_design": circuit_result.system_design,
        "components": circuit_result.components,
        "connection_graph": circuit_result.connection_graph,
        "netlist": circuit_result.netlist,
        "schematic": circuit_result.schematic,
        "circuit_json": circuit_result.circuit_json,
        "svg_schematic": circuit_result.svg_schematic,
        "erc_issues": circuit_result.erc_issues,
        "pcb": circuit_result.pcb,
        "firmware": circuit_result.firmware,
        "bom": circuit_result.bom,
        "block_diagram": circuit_result.block_diagram,
        "manufacturing": circuit_result.manufacturing,
        "errors": circuit_result.errors,
        "warnings": circuit_result.warnings,
        "generation_time": elapsed,
        "ai_analysis": ai_analysis,
        "circuit_reasoning": circuit_reasoning,
        "erc_drc_report": erc_drc_report,
        "bom_intelligence": bom_intelligence,
    }


# ─── Refine (Conversational AI-agent edit) ───
class RefineRequest(BaseModel):
    instruction: str
    components: List[dict] = []
    connections: List[dict] = []
    intent: dict = {}
    history: List[dict] = []
    project_id: Optional[int] = None
    title: Optional[str] = None
    force_llm: bool = False  # "Ask AI" — skip the rule engine and use the LLM


@app.post("/api/v2/refine")
async def refine_v2(request: RefineRequest):
    """Apply a conversational change to an existing design and return the updated design.
    Fast rule engine handles common edits; complex/free-form requests fall back to the LLM."""
    if not request.instruction or len(request.instruction.strip()) < 2:
        raise HTTPException(status_code=400, detail="Instruction too short")
    if not request.components:
        raise HTTPException(status_code=400, detail="No existing design to refine — generate one first")

    from app.services.design_editor import DesignEditor, assemble_design, llm_edit

    start = time.time()
    try:
        # Always compute the rule result first (instant + serves as fallback).
        comps, intent, summary, handled = DesignEditor.apply(request.instruction, request.components, request.intent)
        llm_conns = None
        used_llm = False
        # Use the LLM when forced ("Ask AI"), or when the rules couldn't map the request.
        if request.force_llm or not handled:
            llm_out = await llm_edit(request.instruction, request.components, request.connections, intent)
            if llm_out:
                comps, llm_conns, summary = llm_out
                used_llm = True
            elif request.force_llm and not handled:
                summary = "The AI model is unavailable right now — please try again."
        data = assemble_design(comps, intent, request.instruction, connections=llm_conns)
        if used_llm:
            summary = f"{summary} (AI edit)"
    except Exception as e:
        traceback.print_exc()
        return JSONResponse(status_code=500, content={"success": False, "detail": str(e)})

    return {
        "success": True,
        "project_id": request.project_id,
        "title": request.title or "Circuit AI Design",
        "change_summary": summary,
        "intent": data["intent"],
        "system_design": data["system_design"],
        "components": data["components"],
        "connection_graph": data["connection_graph"],
        "netlist": data["netlist"],
        "schematic": data["schematic"],
        "circuit_json": data["circuit_json"],
        "erc_issues": data["erc_issues"],
        "pcb": data["pcb"],
        "firmware": data["firmware"],
        "bom": data["bom"],
        "block_diagram": data["block_diagram"],
        "manufacturing": data["manufacturing"],
        "errors": [],
        "warnings": [],
        "generation_time": round(time.time() - start, 2),
    }


# ─── Ask (conversational Q&A about the design — read-only) ───
class AskRequest(BaseModel):
    question: str
    components: List[dict] = []
    connections: List[dict] = []
    intent: dict = {}
    history: List[dict] = []


@app.post("/api/v2/ask")
async def ask_v2(request: AskRequest):
    """Answer a question about the current design without modifying it (Ask mode)."""
    if not request.question or len(request.question.strip()) < 2:
        raise HTTPException(status_code=400, detail="Empty question")
    from app.services.design_editor import answer_question
    answer = await answer_question(
        request.question, request.components, request.connections, request.intent, request.history,
    )
    if not answer:
        answer = ("I couldn't reach the AI model right now. Please try again in a moment — or switch "
                  "to **Agent** mode if you want me to actually change the design.")
    return {"success": True, "answer": answer}


# ─── Export ───
@app.get("/api/v2/export/kicad")
async def export_kicad(project_id: int):
    from app.services.kicad_export import KiCadExporter

    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    designs = get_designs(project_id)
    if not designs:
        raise HTTPException(status_code=404, detail="No design data")

    design = designs[0]
    circuit_json_data = {
        "title": project["name"],
        "description": project.get("prompt", ""),
        "components": [],
        "connections": [],
        "power_nets": ["VCC", "3V3", "GND"],
    }

    bom = get_bom(project_id)
    if bom:
        for item in bom:
            circuit_json_data["components"].append({
                "ref": item.get("part_number", "U?"),
                "part_name": item.get("part_number", "Unknown"),
                "value": item.get("role", item.get("notes", "")),
            })

    netlist_raw = get_netlist(project_id)
    if netlist_raw:
        try:
            netlist = json.loads(netlist_raw) if isinstance(netlist_raw, str) else netlist_raw
            for conn in netlist:
                circuit_json_data["connections"].append({
                    "from_ref": conn.get("from_component", ""),
                    "from_pin": conn.get("from_pin", ""),
                    "to_ref": conn.get("to_component", ""),
                    "to_pin": conn.get("to_pin", ""),
                    "net_name": conn.get("net_name", ""),
                })
        except (json.JSONDecodeError, TypeError):
            pass

    if design.get("circuit_json"):
        try:
            circuit_json_data = json.loads(design["circuit_json"])
        except (json.JSONDecodeError, TypeError):
            pass

    kicad_content = KiCadExporter.export(circuit_json_data)
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in project["name"])
    return Response(
        content=kicad_content,
        media_type="application/x-kicad-schematic",
        headers={"Content-Disposition": f"attachment; filename={safe_name}.kicad_sch"},
    )

@app.get("/api/v2/export/schematic_svg")
async def export_schematic_svg(project_id: int):
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    designs = get_designs(project_id)
    if not designs:
        raise HTTPException(status_code=404, detail="No design data")

    design = designs[0]

    # Return stored SVG if available
    if design.get("svg_schematic"):
        return Response(content=design["svg_schematic"], media_type="image/svg+xml")

    # Regenerate from data
    from app.services.schematic_renderer import generate_schematic_svg

    bom = get_bom(project_id)
    components = []
    if bom:
        for item in bom:
            components.append({
                "ref": item.get("part_number", "U?"),
                "part_name": item.get("part_number", "Unknown"),
                "category": item.get("category", ""),
                "role": item.get("role", ""),
            })

    connections = []
    netlist_raw = get_netlist(project_id)
    if netlist_raw:
        try:
            netlist = json.loads(netlist_raw) if isinstance(netlist_raw, str) else netlist_raw
            for conn in netlist:
                connections.append({
                    "from": conn.get("from_component", ""),
                    "from_pin": conn.get("from_pin", ""),
                    "to": conn.get("to_component", ""),
                    "to_pin": conn.get("to_pin", ""),
                    "signal": conn.get("net_name", ""),
                })
        except (json.JSONDecodeError, TypeError):
            pass

    svg_content = generate_schematic_svg(
        components=components, connections=connections, title=project["name"]
    )

    try:
        conn = get_db()
        conn.execute("UPDATE designs SET svg_schematic=? WHERE project_id=?", (svg_content, project_id))
        conn.commit()
    except Exception:
        pass

    return Response(content=svg_content, media_type="image/svg+xml")

@app.get("/api/v2/export/bom_csv")
async def export_bom_csv(project_id: int):
    import csv
    import io

    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    bom = get_bom(project_id)
    if not bom:
        raise HTTPException(status_code=404, detail="No BOM data")

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Ref", "Part Number", "Role", "Category", "Quantity", "Unit Price", "Total Price", "Notes"])
    for i, item in enumerate(bom, 1):
        writer.writerow([
            f"U{i}",
            item.get("part_number", ""),
            item.get("role", ""),
            item.get("category", ""),
            item.get("quantity", 1),
            item.get("unit_price", 0.0),
            item.get("total_price", 0.0),
            item.get("notes", ""),
        ])

    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in project["name"])
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={safe_name}_bom.csv"},
    )


# ─── Helper: extract rich components from project data ───

def _extract_components(project_id: int) -> list[dict]:
    """Try to get rich component data from circuit_json first, fall back to BOM table."""
    designs = get_designs(project_id)
    if designs:
        cj_raw = designs[0].get("circuit_json")
        if cj_raw:
            try:
                cj = json.loads(cj_raw) if isinstance(cj_raw, str) else cj_raw
                comps = cj.get("components", [])
                if comps and any(c.get("ref") for c in comps):
                    return comps
            except (json.JSONDecodeError, TypeError, AttributeError):
                pass

    # Fall back to BOM table — assign synthetic refs
    bom = get_bom(project_id) or []
    result: list[dict] = []
    for idx, item in enumerate(bom):
        pn = item.get("part_number", "Unknown")
        result.append({
            "ref": f"U{idx + 1}",
            "part_number": pn,
            "category": item.get("category", ""),
            "role": item.get("notes", ""),
            "quantity": item.get("quantity", 1),
            "value": item.get("notes", ""),
            "footprint": "",
        })
    return result


def _extract_connections(project_id: int) -> list[dict]:
    """Get connections from netlist or circuit_json. Normalizes key names."""
    raw_conns = []

    designs = get_designs(project_id)
    if designs:
        cj_raw = designs[0].get("circuit_json")
        if cj_raw:
            try:
                cj = json.loads(cj_raw) if isinstance(cj_raw, str) else cj_raw
                raw_conns = cj.get("connections", []) or cj.get("connection_graph", [])
            except (json.JSONDecodeError, TypeError, AttributeError):
                pass

    if not raw_conns:
        netlist_raw = get_netlist(project_id)
        if netlist_raw:
            try:
                raw_conns = json.loads(netlist_raw) if isinstance(netlist_raw, str) else netlist_raw
            except (json.JSONDecodeError, TypeError):
                pass

    # Normalize to a canonical set of keys
    result = []
    for conn in raw_conns:
        from_ref = conn.get("from_ref") or conn.get("from_component") or conn.get("from", "")
        to_ref = conn.get("to_ref") or conn.get("to_component") or conn.get("to", "")
        result.append({
            "from": from_ref,
            "from_ref": from_ref,
            "from_component": from_ref,
            "from_pin": conn.get("from_pin", ""),
            "to": to_ref,
            "to_ref": to_ref,
            "to_component": to_ref,
            "to_pin": conn.get("to_pin", ""),
            "signal": conn.get("signal") or conn.get("net_name", ""),
            "type": conn.get("type", "signal"),
        })
    return result


def _build_cpl_positions(components: list) -> dict[str, tuple[float, float, float, float]]:
    """Build position dict from component list using a grid layout."""
    positions: dict[str, tuple[float, float, float, float]] = {}
    for idx, comp in enumerate(components):
        ref = comp.get("ref", comp.get("part_number", f"U{idx + 1}"))
        col = idx % 4
        row = idx // 4
        positions[ref] = (20 + col * 22, 40 - row * 18, 8, 6)
    return positions


# ─── Manufacturing Export Endpoints ───

@app.get("/api/v2/export/cpl")
async def export_cpl(project_id: int, fmt: str = "jlcpcb"):
    """Export Pick & Place (CPL) file for assembly."""
    from app.services.manufacturing import generate_cpl

    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    components = _extract_components(project_id)
    if not components:
        raise HTTPException(status_code=404, detail="No component data")

    positions = _build_cpl_positions(components)
    cpl = generate_cpl(components, positions, fmt=fmt)
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in project["name"])
    return Response(
        content=cpl,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={safe_name}_cpl.csv"},
    )


@app.get("/api/v2/export/assembly_bom")
async def export_assembly_bom(project_id: int, fmt: str = "jlcpcb"):
    """Export assembly BOM in fab-house format."""
    from app.services.manufacturing import generate_assembly_bom

    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    components = _extract_components(project_id)
    if not components:
        raise HTTPException(status_code=404, detail="No component data")

    assy = generate_assembly_bom(components, fmt=fmt)
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in project["name"])
    return Response(
        content=assy,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={safe_name}_assy_bom.csv"},
    )


@app.get("/api/v2/export/bom_cost")
async def export_bom_cost(project_id: int):
    """Export BOM cost estimate as JSON."""
    from app.services.manufacturing import estimate_bom_cost

    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    components = _extract_components(project_id)
    cost = estimate_bom_cost(components)
    return {"success": True, **cost}


@app.get("/api/v2/export/fab_presets")
async def export_fab_presets():
    """Return available fab design-rule presets."""
    from app.services.manufacturing import FAB_PRESETS
    return {"success": True, "presets": FAB_PRESETS}


@app.get("/api/v2/export/manufacturing_zip")
async def export_manufacturing_zip(project_id: int, fab: str = "jlcpcb"):
    """Export complete manufacturing ZIP bundle (Gerber + Drill + CPL + Assy BOM + cost)."""
    from app.services.manufacturing import generate_manufacturing_zip
    from app.services.gerber_service import generate_gerber

    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    components = _extract_components(project_id)
    connections = _extract_connections(project_id)

    circuit_json = {"title": project["name"], "components": components, "connections": connections}
    gerber = generate_gerber(circuit_json)
    positions = _build_cpl_positions(components)
    zip_bytes = generate_manufacturing_zip(
        components=components,
        connections=connections,
        positions=positions,
        title=project["name"],
        fab=fab,
        gerber_layers=gerber["layers"],
        drill_content=gerber["drill"],
    )

    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in project["name"])
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={safe_name}_manufacturing_{fab}.zip"},
    )


# ─── AI Copilot Endpoints ───
from app.api.copilot import router as copilot_router
app.include_router(copilot_router, prefix="/api")

# ─── Auth Endpoints ───
from app.api.auth import router as auth_router
app.include_router(auth_router, prefix="/api")

# ─── v3 Flux AI Alternative Endpoints ───
from app.api.v3_flux import router as v3_router
app.include_router(v3_router)

# ─── v4 Browser-Use Integration ───
from app.api.v4_browser import router as v4_router
app.include_router(v4_router)

# ─── KiCad Export ───
from app.api.kicad import router as kicad_router
app.include_router(kicad_router, prefix="/api")

from app.api.templates import router as templates_router
app.include_router(templates_router, prefix="/api/v2")

# ─── HarnessOS (task management, persistence) ───
from app.api.harness import router as harness_router
app.include_router(harness_router, prefix="/api/harness")

# ─── V5 Robotics Studio ───
from app.api.robotics import router as robotics_router
app.include_router(robotics_router)

# ─── Metrics Endpoint ───
from app.services.monitoring import metrics


@app.get("/api/v2/metrics")
async def get_metrics():
    """Return in-memory request metrics (counts, latencies, error rates)."""
    return {"success": True, "metrics": metrics.snapshot()}

# ─── Async Task Endpoints (Celery) ───
@app.post("/api/v2/tasks/generate")
async def task_generate(request: GenerateRequest):
    """Submit a circuit generation task and return a task ID for polling."""
    from app.services.tasks import generate_circuit
    from app.services.celery_app import celery_app
    try:
        task = generate_circuit.delay(request.prompt)
        return {
            "success": True,
            "task_id": task.id,
            "status": "PENDING",
            "status_url": f"/api/v2/tasks/{task.id}",
        }
    except Exception as e:
        # Celery/Redis unavailable — run synchronously
        from app.services.tasks import _run_pipeline_sync
        result = _run_pipeline_sync(request.prompt)
        return {
            "success": result.get("success", False),
            "async": False,
            **result,
        }


@app.get("/api/v2/tasks/{task_id}")
async def get_task_status(task_id: str):
    """Poll a task's status and result."""
    from app.services.tasks import get_fallback_result
    from app.services.celery_app import celery_app

    # Try Celery backend first
    try:
        async_result = celery_app.AsyncResult(task_id)
        if async_result.state == "SUCCESS":
            return {
                "task_id": task_id,
                "status": "SUCCESS",
                "result": async_result.result.get("result") if isinstance(async_result.result, dict) else async_result.result,
            }
        elif async_result.state == "FAILURE":
            return {
                "task_id": task_id,
                "status": "FAILURE",
                "error": str(async_result.result) if async_result.result else "Unknown error",
            }
        elif async_result.state in ("PENDING", "PROGRESS"):
            meta = async_result.info or {}
            return {
                "task_id": task_id,
                "status": async_result.state,
                "progress": meta.get("progress", 0),
                "status_text": meta.get("status", ""),
            }
    except Exception:
        pass

    # Fallback: check in-memory store
    fallback = get_fallback_result(task_id)
    if fallback:
        return fallback

    raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

# ─── Pipeline Info ───
@app.get("/api/v2/pipeline-info")
async def pipeline_info():
    return {
        "version": "2.1.0",
        "pipeline_stages": [
            {"stage": 1, "name": "Intent Extraction", "agent": "IntentAgent"},
            {"stage": 2, "name": "System Planning", "agent": "ArchitectAgent"},
            {"stage": 3, "name": "Component Selection", "agent": "ComponentAgent"},
            {"stage": 4, "name": "Connection Graph", "agent": "Orchestrator"},
            {"stage": 5, "name": "Netlist Generation", "agent": "Orchestrator"},
            {"stage": 6, "name": "Schematic Generation", "agent": "SchematicAgent"},
            {"stage": 7, "name": "ERC Check", "agent": "SchematicAgent"},
            {"stage": 8, "name": "PCB Layout", "agent": "PCBReviewAgent"},
            {"stage": 9, "name": "Circuit JSON + SVG Export", "agent": "Orchestrator"},
        ],
        "agents": [
            {"name": "IntentAgent", "role": "NLU — extracts MCU, sensors, power, domain"},
            {"name": "ArchitectAgent", "role": "System Architect — plans subsystems"},
            {"name": "ComponentAgent", "role": "Component Engineer — selects parts from DB"},
            {"name": "SchematicAgent", "role": "Schematic Engineer — generates symbols + ERC"},
            {"name": "PCBReviewAgent", "role": "PCB Reviewer — validates layout rules"},
        ],
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

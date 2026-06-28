"""Circuit AI 2.0 — Multi-Agent Generation API"""
import json
import time
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from app.services.agents import OrchestratorAgent
from app.services.harness.service import record_circuit_generation
from db import get_db

router = APIRouter()


class GenerateRequest(BaseModel):
    prompt: str
    project_name: Optional[str] = None
    project_id: Optional[int] = None


class RefineRequest(BaseModel):
    instruction: str
    components: list = []
    intent: dict = {}
    history: list = []
    project_id: Optional[int] = None
    title: Optional[str] = None


class GenerateResponse(BaseModel):
    model_config = {"populate_by_name": True}
    
    success: bool
    project_id: Optional[int] = None
    title: Optional[str] = None
    change_summary: str = ""
    intent: dict = {}
    system_design: dict = {}
    components: list = []
    connection_graph: list = []
    netlist: list = []
    schematic: dict = {}
    erc_issues: list = []
    pcb: dict = {}
    firmware: dict = {}
    bom: list = []
    block_diagram: str = ""
    manufacturing: dict = {}
    circuit_json: dict = {}
    svg_schematic: str = ""
    errors: list = []
    warnings: list = []
    generation_time: float = 0.0
    ai_analysis: Optional[dict] = None
    circuit_reasoning: Optional[dict] = None
    erc_drc_report: Optional[dict] = None
    bom_intelligence: Optional[dict] = None


@router.post("/generate", response_model=GenerateResponse, response_model_exclude_none=False)
async def generate_circuit(request: GenerateRequest):
    """Run the full multi-agent pipeline to generate a circuit design."""
    if not request.prompt or len(request.prompt.strip()) < 5:
        raise HTTPException(status_code=400, detail="Prompt too short (min 5 chars)")

    start_time = time.time()

    # Run multi-agent pipeline (includes Flux AI intelligence layer)
    orchestrator = OrchestratorAgent()
    result = await orchestrator.run_full_pipeline(request.prompt)

    # Intelligence fields are now populated inside agents.py pipeline
    ai_analysis = getattr(result, 'ai_analysis', None)
    circuit_reasoning = getattr(result, 'circuit_reasoning', None)
    erc_drc_report = getattr(result, 'erc_drc_report', None)
    bom_report = getattr(result, 'bom_intelligence', None)

    generation_time = time.time() - start_time

    # Save to database if successful
    project_id = None
    if result.success:
        try:
            db = get_db()
            try:
                # Create or get project
                project_name = request.project_name or f"Circuit_{int(time.time())}"
                cursor = db.execute(
                    "INSERT INTO projects (name, prompt, status, mcu) VALUES (?, ?, ?, ?)",
                    (project_name, request.prompt, "generated", result.intent.get("mcu", "unknown"))
                )
                project_id = cursor.lastrowid

                # Save design
                db.execute(
                    "INSERT INTO designs (project_id, netlist, schematic_json, block_diagram, system_architecture, connection_graph) VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        project_id,
                        json.dumps(result.netlist),
                        json.dumps(result.schematic),
                        result.block_diagram,
                        json.dumps(result.system_design),
                        json.dumps(result.connection_graph),
                    )
                )

                # Save BOM
                for item in result.bom:
                    db.execute(
                        "INSERT INTO bom (project_id, part_number, quantity, notes) VALUES (?, ?, ?, ?)",
                        (project_id, item["part_number"], item.get("quantity", 1), item.get("role", ""))
                    )

                # Save ERC results
                for issue in result.erc_issues:
                    db.execute(
                        "INSERT INTO erc_results (project_id, severity, message, component_pin) VALUES (?, ?, ?, ?)",
                        (project_id, issue.get("severity", "info"), issue.get("message", ""), issue.get("component_pin"))
                    )

                # Save firmware
                if result.firmware:
                    db.execute(
                        "INSERT INTO firmware (project_id, platform, code, filename) VALUES (?, ?, ?, ?)",
                        (project_id, result.firmware.get("platform", "unknown"), result.firmware.get("code", ""), result.firmware.get("filename", ""))
                    )

                db.commit()
                result.project_id = project_id

                # Record in HarnessOS for persistence & audit trail
                try:
                    harness_data = {
                        "components": result.components,
                        "connection_graph": result.connection_graph,
                        "schematic": result.schematic,
                        "erc_issues": result.erc_issues,
                        "svg_schematic": result.svg_schematic,
                        "circuit_json": result.circuit_json,
                    }
                    record_circuit_generation(request.prompt, harness_data)
                except Exception as e:
                    result.warnings.append(f"HarnessOS record warning: {str(e)}")
            finally:
                pass  # Singleton — don't close
        except Exception as e:
            result.warnings.append(f"DB save warning: {str(e)}")

    return GenerateResponse(
        success=result.success,
        project_id=project_id or result.project_id,
        title=result.title if hasattr(result, 'title') else None,
        intent=result.intent,
        system_design=result.system_design,
        components=result.components,
        connection_graph=result.connection_graph,
        netlist=result.netlist,
        schematic=result.schematic,
        erc_issues=result.erc_issues,
        pcb=result.pcb,
        firmware=result.firmware,
        bom=result.bom,
        block_diagram=result.block_diagram,
        manufacturing=result.manufacturing,
        circuit_json=result.circuit_json,
        svg_schematic=result.svg_schematic,
        errors=result.errors,
        warnings=result.warnings,
        generation_time=round(generation_time, 2),
        ai_analysis=ai_analysis,
        circuit_reasoning=circuit_reasoning,
        erc_drc_report={
            "overall_score": erc_drc_report.overall_score,
            "summary": erc_drc_report.summary,
            "erc_issues_count": len(erc_drc_report.erc_issues),
            "drc_issues_count": len(erc_drc_report.drc_issues),
            "signal_issues_count": len(erc_drc_report.signal_issues),
            "power_budget": erc_drc_report.power_budget,
        } if erc_drc_report else None,
        bom_intelligence=bom_report,
    )


@router.post("/refine", response_model=GenerateResponse)
async def refine_circuit(request: RefineRequest):
    """Apply a conversational edit to an existing design and return the updated design."""
    if not request.instruction or len(request.instruction.strip()) < 2:
        raise HTTPException(status_code=400, detail="Instruction too short")
    if not request.components:
        raise HTTPException(status_code=400, detail="No existing design to refine — generate one first")

    from app.services.design_editor import DesignEditor, assemble_design

    start = time.time()
    comps, intent, summary, handled = DesignEditor.apply(request.instruction, request.components, request.intent)
    data = assemble_design(comps, intent, request.instruction)

    # Run Flux AI intelligence on refined design
    ai_analysis = None
    circuit_reasoning = None
    erc_drc_report = None
    bom_report = None
    try:
        from app.services.ai_engineer import analyze_and_enhance
        ai_analysis = analyze_and_enhance(request.instruction, comps, data.get("connection_graph", []))
    except Exception:
        pass
    try:
        from app.services.circuit_reasoning import enhance_with_circuit_reasoning
        circuit_reasoning = enhance_with_circuit_reasoning(request.instruction, comps, data.get("connection_graph", []))
    except Exception:
        pass
    try:
        from app.services.erc_drc import run_full_analysis
        erc_drc_report = run_full_analysis(comps, data.get("connection_graph", []))
    except Exception:
        pass
    try:
        from app.services.bom_intelligence import bom_intelligence_report
        bom_report = bom_intelligence_report(comps)
    except Exception:
        pass

    return GenerateResponse(
        success=True,
        project_id=request.project_id,
        title=request.title or "Circuit AI Design",
        change_summary=summary,
        intent=data["intent"],
        system_design=data["system_design"],
        components=data["components"],
        connection_graph=data["connection_graph"],
        netlist=data["netlist"],
        schematic=data["schematic"],
        erc_issues=data["erc_issues"],
        pcb=data["pcb"],
        firmware=data["firmware"],
        bom=data["bom"],
        block_diagram=data["block_diagram"],
        manufacturing=data["manufacturing"],
        circuit_json=data["circuit_json"],
        generation_time=round(time.time() - start, 2),
        ai_analysis=ai_analysis,
        circuit_reasoning=circuit_reasoning,
        erc_drc_report={
            "overall_score": erc_drc_report.overall_score,
            "summary": erc_drc_report.summary,
            "erc_issues_count": len(erc_drc_report.erc_issues),
            "drc_issues_count": len(erc_drc_report.drc_issues),
            "signal_issues_count": len(erc_drc_report.signal_issues),
            "power_budget": erc_drc_report.power_budget,
        } if erc_drc_report else None,
        bom_intelligence=bom_report,
    )


@router.get("/pipeline-info")
async def pipeline_info():
    """Get pipeline and agent information."""
    return {
        "version": "2.0",
        "pipeline_stages": [
            {"stage": 1, "name": "Intent Extraction", "agent": "IntentAgent", "description": "Extract structured intent from natural language"},
            {"stage": 2, "name": "System Planning", "agent": "ArchitectAgent", "description": "Plan system architecture and subsystems"},
            {"stage": 3, "name": "Component Selection", "agent": "ComponentAgent", "description": "Select specific components from database"},
            {"stage": 4, "name": "Connection Graph", "agent": "Orchestrator", "description": "Build connection graph between components"},
            {"stage": 5, "name": "Netlist Generation", "agent": "Orchestrator", "description": "Generate netlist from connections"},
            {"stage": 6, "name": "Schematic Generation", "agent": "SchematicAgent", "description": "Generate KiCad-compatible schematic"},
            {"stage": 7, "name": "ERC Check", "agent": "SchematicAgent", "description": "Electrical rule checking"},
            {"stage": 8, "name": "PCB Layout", "agent": "PCBReviewAgent", "description": "PCB layout spec"},
        ],
        "agents": [
            {"name": "IntentAgent", "role": "NLU — extracts MCU, sensors, power, domain from prompt"},
            {"name": "ArchitectAgent", "role": "System Architect — plans subsystems and interfaces"},
            {"name": "ComponentAgent", "role": "Component Engineer — selects parts from 30+ DB"},
            {"name": "SchematicAgent", "role": "Schematic Engineer — generates symbols + runs ERC"},
            {"name": "PCBReviewAgent", "role": "PCB Reviewer — validates layout rules"},
        ],
        "component_database": {
            "categories": ["mcu", "imu", "barometer", "gps", "magnetometer", "regulator", "esc", "radio", "sensor", "connector", "passive"],
            "count": 30,
        },
    }

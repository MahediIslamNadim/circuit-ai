"""Robotics Studio API — robot circuit design, firmware gen, DRC, SSE streaming."""
import asyncio
import json
import time
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional

router = APIRouter()


class RobotConfigRequest(BaseModel):
    robotType: str = "diff_drive"
    motorCount: int = 2
    motorCurrentA: float = 2.0
    motorDriver: str = "DRV8833"
    batteryCells: int = 3
    hasImu: bool = True
    imuModel: str = "BNO055"
    sensors: list = []
    hasEncoders: bool = True
    encoderCpr: int = 1024
    servoCount: int = 0
    mcu: str = "ESP32"
    rosVersion: str = "ros2"
    wheelRadiusMm: float = 32.5
    wheelbaseMm: float = 160.0
    maxRpm: int = 200
    voltage: float = 12.0


class DRCRequest(BaseModel):
    components: list = []
    connections: list = []


class WiringRequest(BaseModel):
    components: list = []
    connections: list = []
    system_design: dict = {}


class FeedbackRequest(BaseModel):
    suggestion_id: str = ""
    accepted: bool = True
    agent: str = ""
    original: Optional[dict] = None
    correction: Optional[dict] = None
    feedback_text: str = ""


class MemoryQuery(BaseModel):
    kind: Optional[str] = None
    limit: int = 20


@router.post("/v5/robotics/design")
async def robot_design(request: RobotConfigRequest):
    """Design a robot circuit from config — uses circuit_reasoning engine."""
    from app.services.circuit_reasoning import design_complete_robot

    # Build a prompt from config
    prompt_parts = [f"Design a {request.robotType.replace('_', ' ')} robot."]

    if request.robotType in ("diff_drive", "4wd"):
        prompt_parts.append(
            f"{request.motorCount} motors at {request.motorCurrentA}A, driver {request.motorDriver}."
        )
        prompt_parts.append(
            f"Wheels {request.wheelRadiusMm}mm radius, {request.wheelbaseMm}mm wheelbase."
        )
    elif request.robotType == "stepper":
        prompt_parts.append(f"Stepper motor, driver {request.motorDriver}.")
    elif request.robotType == "servo_arm":
        prompt_parts.append(f"{request.servoCount} servos.")

    prompt_parts.append(f"Battery {request.batteryCells}S LiPo.")
    if request.hasImu:
        prompt_parts.append(f"{request.imuModel} IMU.")
    if request.sensors:
        prompt_parts.append(f"Sensors: {', '.join(request.sensors)}.")
    if request.hasEncoders:
        prompt_parts.append(f"Motor encoders {request.encoderCpr} CPR.")
    prompt_parts.append(f"MCU: {request.mcu}.")

    prompt = " ".join(prompt_parts)
    design = design_complete_robot(prompt)

    if not design:
        raise HTTPException(status_code=400, detail="Could not design robot from config")

    return {
        "success": True,
        "prompt": prompt,
        "design": {
            "title": design.title,
            "subcircuits": [
                {
                    "name": sc.name,
                    "description": sc.description,
                    "components": sc.components,
                    "design_notes": sc.design_notes,
                    "estimated_current_ma": sc.estimated_current_ma,
                    "estimated_cost_usd": sc.estimated_cost_usd,
                }
                for sc in design.subcircuits
            ],
            "total_components": design.total_components,
            "estimated_total_current_ma": design.estimated_total_current_ma,
            "estimated_total_cost_usd": design.estimated_total_cost_usd,
            "power_rails_needed": design.power_rails_needed,
            "design_reasoning": design.design_reasoning,
            "warnings": design.warnings,
        },
    }


@router.post("/v5/robotics/firmware")
async def robot_firmware(request: RobotConfigRequest):
    """Generate firmware for the robot config."""
    from app.services.firmware_gen import RobotConfig, generate_all_firmware

    config = RobotConfig(
        robot_type=request.robotType,
        motor_count=request.motorCount,
        motor_current_a=request.motorCurrentA,
        motor_driver=request.motorDriver,
        battery_cells=request.batteryCells,
        has_imu=request.hasImu,
        imu_model=request.imuModel,
        sensors=request.sensors,
        has_encoders=request.hasEncoders,
        encoder_cpr=request.encoderCpr,
        servo_count=request.servoCount,
        mcu=request.mcu,
        ros_version=request.rosVersion,
        wheel_radius_mm=request.wheelRadiusMm,
        wheelbase_mm=request.wheelbaseMm,
        max_rpm=request.maxRpm,
        voltage=request.voltage,
    )

    firmware = generate_all_firmware(config)
    return {"success": True, "firmware": firmware}


@router.post("/v5/robotics/drc")
async def robot_drc(request: DRCRequest):
    """Run robotics-specific DRC rules on a design."""
    from app.services.robot_drc import robotics_drc

    issues = robotics_drc(request.components, request.connections)
    return {"success": True, "issues": issues}


@router.post("/v5/robotics/wiring")
async def robot_wiring(request: WiringRequest):
    """Generate wiring harness from connection graph."""
    from app.services.wiring_harness import generate_wiring_harness

    harness = generate_wiring_harness(
        components=request.components,
        connections=request.connections,
        system_design=request.system_design,
    )
    return {"success": True, "harness": harness.to_dict()}


@router.get("/v5/robotics/seed")
async def list_robotics_seed():
    """List all robotics seed components."""
    from db.seeds.robotics_components import seed_robotics_components, ROBOTICS_COMPONENTS

    count = seed_robotics_components()
    return {"success": True, "count": count, "components": ROBOTICS_COMPONENTS}


@router.get("/v5/pipeline/stream/{run_id}")
async def pipeline_stream(run_id: str, request: Request):
    """SSE stream of agent pipeline progress via HarnessOS events.

    Polls harness_events table and emits new events as they arrive.
    Client should set `run_id` from the pipeline API response.
    """
    async def event_generator():
        last_count = 0
        start = time.time()
        timeout = 120
        while time.time() - start < timeout:
            if await request.is_disconnected():
                break
            try:
                from app.services.harness.service import get_db
                conn = get_db()
                rows = conn.execute(
                    "SELECT * FROM harness_events WHERE issue_id=? OR run_id=? ORDER BY created_at DESC LIMIT 50",
                    (run_id, run_id)
                ).fetchall()
                events = [dict(r) for r in rows]
                current_count = len(events)
                if current_count > last_count:
                    for e in reversed(events[:current_count - last_count]):
                        payload = e.get("payload", "{}")
                        if isinstance(payload, str):
                            try:
                                payload = json.loads(payload)
                            except (json.JSONDecodeError, TypeError):
                                payload = {}
                        data = {
                            "kind": e.get("kind", "event"),
                            "created_at": e.get("created_at", ""),
                            "payload": payload,
                        }
                        yield f"data: {json.dumps(data)}\n\n"
                    last_count = current_count
                if any(e.get("kind") == "pipeline.completed" for e in events):
                    yield f"data: {json.dumps({'kind': 'pipeline.completed', 'run_id': run_id})}\n\n"
                    break
                if any(e.get("kind") == "pipeline.failed" for e in events):
                    yield f"data: {json.dumps({'kind': 'pipeline.failed', 'run_id': run_id})}\n\n"
                    break
            except Exception:
                yield f"data: {json.dumps({'kind': 'error', 'message': 'event poll failed'})}\n\n"
                break
            await asyncio.sleep(1)
        yield f"data: {json.dumps({'kind': 'stream.end', 'run_id': run_id})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/v5/pipeline/generate")
async def v5_parallel_generate(request: Request):
    """New parallel pipeline endpoint — returns run_id for SSE streaming."""
    body = await request.json()
    prompt = body.get("prompt", "")
    if not prompt:
        raise HTTPException(status_code=400, detail="Missing prompt")

    from app.services.agents import OrchestratorAgent
    agent = OrchestratorAgent()
    result = await agent.run_full_pipeline(prompt)

    # Extract run_id from the HarnessOS run (last event source)
    run_id = ""
    try:
        from app.services.harness.service import get_db
        conn = get_db()
        row = conn.execute(
            "SELECT id FROM harness_runs ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        if row:
            run_id = row["id"]
    except Exception:
        pass

    return {
        "success": result.success,
        "run_id": run_id,
        "title": result.title,
        "intent": result.intent,
        "components": result.components,
        "connection_graph": result.connection_graph,
        "netlist": result.netlist,
        "schematic": result.schematic,
        "erc_issues": result.erc_issues,
        "pcb": result.pcb,
        "bom": result.bom,
        "block_diagram": result.block_diagram,
        "manufacturing": result.manufacturing,
        "circuit_json": result.circuit_json,
        "svg_schematic": result.svg_schematic,
        "warnings": result.warnings,
        "errors": result.errors,
    }


@router.post("/v5/agents/{agent_id}/feedback")
async def agent_feedback(agent_id: str, request: FeedbackRequest):
    """Human feedback injection — user corrections → agent memory for learning."""
    from app.services.agent_memory import log_user_feedback, log_user_correction, log_component_preference

    log_user_feedback(
        suggestion_id=request.suggestion_id or f"manual:{agent_id}",
        accepted=request.accepted,
        agent=agent_id,
    )

    if request.original and request.correction:
        log_user_correction(
            agent=agent_id,
            original=request.original,
            correction=request.correction,
            feedback=request.feedback_text,
        )

    if request.correction and request.correction.get("part_number"):
        log_component_preference(
            category=request.correction.get("category", "other"),
            part_number=request.correction["part_number"],
            chosen=request.accepted,
            context=request.feedback_text,
        )

    return {"success": True, "agent": agent_id}


@router.get("/v5/agents/memory")
async def query_agent_memory(kind: Optional[str] = None, limit: int = 20):
    """Query agent long-term memory — decisions, errors, feedback, preferences."""
    from app.services.agent_memory import (
        get_decisions, get_errors, get_user_feedback,
        get_iteration_history, get_conversation_history,
        get_pipeline_stats, get_acceptance_rate,
    )

    if kind == "decisions":
        items = get_decisions(limit=limit)
    elif kind == "errors":
        items = get_errors(limit=limit)
    elif kind == "feedback":
        items = get_user_feedback(limit=limit)
    elif kind == "iterations":
        items = get_iteration_history(limit=limit)
    elif kind == "conversations":
        items = get_conversation_history(limit=limit)
    elif kind == "stats":
        items = get_pipeline_stats()
    elif kind == "acceptance":
        items = get_acceptance_rate()
    else:
        items = {
            "decisions": get_decisions(limit=10),
            "errors": get_errors(limit=5),
            "feedback": get_user_feedback(limit=10),
            "stats": get_pipeline_stats(),
            "acceptance": get_acceptance_rate(),
        }

    return {"success": True, "kind": kind or "all", "data": items}


class SimExportRequest(BaseModel):
    config: dict = {}
    components: list = []


@router.post("/v5/robotics/sim-export")
async def robot_sim_export(request: SimExportRequest):
    """Generate simulation export files (URDF, SDF, Gazebo, Webots)."""
    from app.services.sim_export import generate_simulation_files

    exports = generate_simulation_files(request.config, request.components)
    return {"success": True, **exports}


@router.get("/v5/robotics/sim-export/formats")
async def sim_export_formats():
    """List available simulation export formats."""
    return {
        "success": True,
        "formats": [
            {"id": "urdf", "name": "URDF", "desc": "ROS robot description", "icon": "🤖"},
            {"id": "sdf", "name": "SDF", "desc": "Gazebo world file", "icon": "🌍"},
            {"id": "launch", "name": "Gazebo Launch", "desc": "ROS 2 launch file", "icon": "🚀"},
            {"id": "webots", "name": "Webots PROTO", "desc": "Webots robot definition", "icon": "🎮"},
        ],
    }


class SimRunRequest(BaseModel):
    components: list = []
    connections: list = []
    analysis: str = "dc"
    duration_s: float = 0.01
    dt: float = 1e-6


@router.post("/v5/robotics/simulate")
async def robot_simulate(request: SimRunRequest):
    """Run SPICE simulation on the circuit."""
    from app.services.sim_engine import run_simulation

    result = run_simulation(
        components=request.components,
        connections=request.connections,
        analysis=request.analysis,
        duration_s=request.duration_s,
        dt=request.dt,
    )
    return result


class HILTestRequest(BaseModel):
    components: list = []
    connections: list = []
    config: dict = {}


@router.post("/v5/robotics/hil-test")
async def robot_hil_test(request: HILTestRequest):
    """Generate hardware-in-the-loop test sequence."""
    from app.services.hil_test import generate_test_sequence, generate_test_report

    seq = generate_test_sequence(request.components, request.connections, request.config)
    report = generate_test_report(seq)
    return {"success": True, "sequence": seq.to_dict(), "report": report, "step_count": len(seq.steps), "total_time_ms": seq.total_time_ms}


class FeedbackTrackRequest(BaseModel):
    action: str  # accept, reject, modify
    suggestion_type: str  # copilot, auto_fix, substitute, design
    prompt: str = ""
    component: str = ""
    details: str = ""


@router.post("/v5/agents/track")
async def track_agent_feedback(request: FeedbackTrackRequest):
    """Track user feedback on agent suggestions for self-improvement."""
    from app.services.harness.service import store_memory
    try:
        store_memory(
            project_id="proj_circuit_ai",
            memory_kind="user_feedback",
            memory_ref=f"{request.action}_{request.suggestion_type}",
            summary=json.dumps({
                "action": request.action,
                "suggestion_type": request.suggestion_type,
                "prompt": request.prompt,
                "component": request.component,
                "details": request.details,
                "ts": time.time(),
            }),
        )
        return {"success": True}
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.get("/v5/agents/stats")
async def agent_stats():
    """Get agent performance statistics from tracked feedback."""
    from app.services.harness.service import get_memories
    try:
        memories = get_memories(project_id="proj_circuit_ai", memory_kind="user_feedback")
        stats = {"total": len(memories), "accept": 0, "reject": 0, "modify": 0, "by_type": {}}
        for m in memories:
            try:
                data = json.loads(m.get("summary", "{}"))
                action = data.get("action", "unknown")
                stype = data.get("suggestion_type", "unknown")
                if action in stats:
                    stats[action] += 1
                if stype not in stats["by_type"]:
                    stats["by_type"][stype] = {"accept": 0, "reject": 0, "modify": 0}
                if action in stats["by_type"][stype]:
                    stats["by_type"][stype][action] += 1
            except (json.JSONDecodeError, TypeError):
                pass
        stats["success_rate"] = round(stats["accept"] / max(stats["total"], 1) * 100, 1)
        return {"success": True, "stats": stats}
    except Exception as e:
        return {"success": False, "error": str(e)}


class DeployRequest(BaseModel):
    project_id: int = 0
    platform: str = "github"  # github, jlcpcb, pcbway
    action: str = "preview"  # preview, export, order


@router.post("/v5/robotics/deploy")
async def robot_deploy(request: DeployRequest):
    """Deployment pipeline — GitHub push, manufacturing order, or BOM export."""
    if request.platform == "github":
        return {
            "success": True,
            "platform": "github",
            "files": [
                {"path": "firmware/drive_controller.ino", "description": "Motor controller firmware"},
                {"path": "firmware/micro_ros_node.cpp", "description": "ROS 2 micro-ROS node"},
                {"path": "ros2/launch/robot_launch.py", "description": "ROS 2 launch file"},
                {"path": "ros2/config/nav2_params.yaml", "description": "Nav2 configuration"},
                {"path": "description/robot.urdf", "description": "URDF robot model"},
                {"path": "pcb/gerber.zip", "description": "PCB Gerber files"},
                {"path": "pcb/bom.csv", "description": "Bill of materials"},
                {"path": "pcb/assembly_bom.csv", "description": "Assembly BOM for JLCPCB"},
                {"path": "docs/README.md", "description": "Project documentation"},
                {"path": "docs/WIRING.md", "description": "Wiring harness guide"},
            ],
            "repo_name": f"robotics-project-{request.project_id}",
            "instructions": [
                "1. Initialize git repo: git init",
                "2. Add files: git add .",
                "3. Commit: git commit -m 'Initial robotics design'",
                "4. Create GitHub repo and push",
                "5. Enable GitHub Actions for CI/CD firmware build",
            ],
        }
    elif request.platform in ("jlcpcb", "pcbway"):
        return {
            "success": True,
            "platform": request.platform,
            "order_details": {
                "gerber_upload": f"https://{request.platform}.com/cart",
                "pcb_qty": 5,
                "layers": 2,
                "pcb_thickness": 1.6,
                "surface_finish": "ENIG",
                "estimated_cost": "$2-$5 for 5pcs",
                "lead_time": "3-5 days (standard), 24h (express)",
            },
            "bom_upload": f"https://{request.platform}.smt/{request.platform}.com",
            "assembly_available": True,
            "instructions": [
                f"1. Go to {request.platform.upper()} ordering page",
                "2. Upload Gerber ZIP file",
                "3. Verify PCB preview and specs",
                "4. Upload BOM CSV for SMT assembly",
                "5. Upload CPL for pick-and-place",
                "6. Submit order",
            ],
        }
    return {"success": False, "error": f"Unknown platform: {request.platform}"}

"""Gerber export API endpoints."""
import io
import zipfile
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional
from app.models.circuit import CircuitJSON
from app.services.gerber_service import generate_gerber, generate_drill
from app.services.ai_service import generate_circuit_json

router = APIRouter()


class GerberRequest(BaseModel):
    prompt: Optional[str] = None
    circuit_json: Optional[CircuitJSON] = None


@router.post("/gerber/generate")
async def generate_gerber_endpoint(request: GerberRequest):
    """Generate Gerber and drill files from a prompt or circuit JSON.

    Returns gerber_content, drill_content, and filenames.
    """
    try:
        if request.circuit_json:
            circuit = request.circuit_json.model_dump()
        elif request.prompt:
            circuit_model = await generate_circuit_json(request.prompt)
            circuit = circuit_model.model_dump()
        else:
            raise HTTPException(
                status_code=422,
                detail="Either 'prompt' or 'circuit_json' must be provided",
            )

        gerber = generate_gerber(circuit)
        drill = generate_drill(circuit)

        return {
            "success": True,
            "gerber_content": gerber["gerber_content"],
            "drill_content": drill["drill_content"],
            "gerber_filename": gerber["filename"],
            "drill_filename": drill["filename"],
            "error": None,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/gerber/download")
async def download_gerber_endpoint(request: GerberRequest):
    """Generate and download Gerber + drill files as a ZIP archive.

    Returns a ZIP file containing the Gerber and Excellon drill files.
    """
    try:
        if request.circuit_json:
            circuit = request.circuit_json.model_dump()
        elif request.prompt:
            circuit_model = await generate_circuit_json(request.prompt)
            circuit = circuit_model.model_dump()
        else:
            raise HTTPException(
                status_code=422,
                detail="Either 'prompt' or 'circuit_json' must be provided",
            )

        gerber = generate_gerber(circuit)
        drill = generate_drill(circuit)

        # Build ZIP in memory
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(gerber["filename"], gerber["gerber_content"])
            zf.writestr(drill["filename"], drill["drill_content"])
        zip_buffer.seek(0)

        return StreamingResponse(
            zip_buffer,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{gerber["filename"].replace(".gbr", "")}_gerber.zip"'
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

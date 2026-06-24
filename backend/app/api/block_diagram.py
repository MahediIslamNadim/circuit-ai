"""Block diagram API endpoint."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from app.models.circuit import CircuitJSON
from app.services.block_diagram_service import generate_block_diagram
from app.services.ai_service import generate_circuit_json

router = APIRouter()


class BlockDiagramRequest(BaseModel):
    prompt: Optional[str] = None
    circuit_json: Optional[CircuitJSON] = None


class BlockDiagramResponse(BaseModel):
    success: bool
    mermaid: str
    error: Optional[str] = None


@router.post("/block-diagram", response_model=BlockDiagramResponse)
async def create_block_diagram(request: BlockDiagramRequest):
    """Generate a block diagram (Mermaid format) from a prompt or circuit JSON.

    Provide either a prompt (will generate circuit via AI first) or
    a circuit_json directly.
    """
    try:
        if request.circuit_json:
            circuit = request.circuit_json
        elif request.prompt:
            circuit = await generate_circuit_json(request.prompt)
        else:
            raise HTTPException(
                status_code=422,
                detail="Either 'prompt' or 'circuit_json' must be provided.",
            )

        mermaid = generate_block_diagram(circuit)
        return BlockDiagramResponse(success=True, mermaid=mermaid)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

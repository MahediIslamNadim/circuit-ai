"""Circuit generation API endpoints"""
from fastapi import APIRouter, HTTPException
from app.models.circuit import CircuitRequest, CircuitResponse
from app.services.ai_service import generate_circuit_json
from app.services.skidl_service import generate_skidl

router = APIRouter()


@router.post("/generate", response_model=CircuitResponse)
async def generate_circuit(request: CircuitRequest):
    """Generate circuit from natural language prompt."""
    try:
        # Step 1: AI generates circuit JSON from prompt
        circuit_json = await generate_circuit_json(request.prompt)

        # Step 2: Generate SKiDL code from circuit JSON
        skidl_code = generate_skidl(circuit_json)

        return CircuitResponse(
            success=True,
            circuit_json=circuit_json,
            skidl_code=skidl_code,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

"""BOM (Bill of Materials) API endpoint."""
import logging
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.models.circuit import CircuitJSON
from app.services.bom_service import generate_bom

logger = logging.getLogger(__name__)
router = APIRouter()


class BOMRequest(BaseModel):
    circuit_json: CircuitJSON


class BOMItem(BaseModel):
    ref: str
    part_name: str
    value: Optional[str] = None
    footprint: str
    quantity: int
    unit_price: float
    total_price: float
    suppliers: list[str]


class BOMResponse(BaseModel):
    success: bool
    items: list[BOMItem]
    total_estimated_cost: float
    currency: str
    component_count: int
    error: Optional[str] = None


@router.post("/bom", response_model=BOMResponse)
async def create_bom(request: BOMRequest):
    """Generate a Bill of Materials from circuit JSON.

    Returns component list with quantities, estimated costs, and supplier suggestions.
    """
    try:
        bom = generate_bom(request.circuit_json)
        return BOMResponse(success=True, **bom)
    except HTTPException:
        raise
    except Exception:
        logger.exception("Failed to generate Bill of Materials")
        raise HTTPException(status_code=500, detail="Failed to generate Bill of Materials")

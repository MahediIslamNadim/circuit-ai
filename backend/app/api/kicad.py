"""KiCad export API endpoints."""
import logging
from collections import defaultdict
from typing import Optional
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from app.models.circuit import CircuitJSON
from app.services.kicad_export import (
    generate_kicad_netlist,
    generate_bom_csv,
    generate_kicad_symbol_library,
)

logger = logging.getLogger(__name__)
router = APIRouter()

_EXPORT_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
}


class KiCadExportRequest(BaseModel):
    circuit_json: CircuitJSON


class KiCadExportResponse(BaseModel):
    success: bool
    netlist_xml: str
    bom_csv: str
    symbol_library: dict[str, str]
    component_count: int
    net_count: int
    error: Optional[str] = None


@router.post("/kicad/export", response_model=KiCadExportResponse)
async def export_kicad(request: KiCadExportRequest):
    """Export circuit JSON to KiCad-compatible formats.

    Returns:
    - netlist_xml: KiCad netlist XML for PCB import
    - bom_csv: BOM CSV for assembly/ordering
    - symbol_library: KiCad symbol library entries
    """
    try:
        circuit = request.circuit_json
        if isinstance(circuit, dict):
            circuit = CircuitJSON(**circuit)

        netlist_xml = generate_kicad_netlist(circuit)
        bom_csv = generate_bom_csv(circuit)
        symbol_library = generate_kicad_symbol_library(circuit)

        nets = defaultdict(list)
        for conn in (circuit.connections or []):
            signal = conn.signal or conn.net_name or "UNNAMED"
            nets[signal].append(conn)

        return KiCadExportResponse(
            success=True,
            netlist_xml=netlist_xml,
            bom_csv=bom_csv,
            symbol_library=symbol_library,
            component_count=len(circuit.components),
            net_count=len(nets),
        )
    except Exception:
        logger.exception("Failed to export KiCad bundle")
        raise HTTPException(status_code=500, detail="Failed to export KiCad bundle")


@router.post("/kicad/netlist")
async def export_netlist(request: KiCadExportRequest):
    """Export KiCad netlist XML only."""
    try:
        circuit = request.circuit_json
        if isinstance(circuit, dict):
            circuit = CircuitJSON(**circuit)
        xml_content = generate_kicad_netlist(circuit)
        return Response(
            content=xml_content,
            media_type="application/xml; charset=utf-8",
            headers=_EXPORT_SECURITY_HEADERS,
        )
    except Exception:
        logger.exception("Failed to export KiCad netlist")
        raise HTTPException(status_code=500, detail="Failed to export KiCad netlist")


@router.post("/kicad/bom-csv")
async def export_bom_csv(request: KiCadExportRequest):
    """Export BOM CSV for KiCad."""
    try:
        circuit = request.circuit_json
        if isinstance(circuit, dict):
            circuit = CircuitJSON(**circuit)
        csv_content = generate_bom_csv(circuit)
        return Response(
            content=csv_content,
            media_type="text/csv; charset=utf-8",
            headers=_EXPORT_SECURITY_HEADERS,
        )
    except Exception:
        logger.exception("Failed to export KiCad BOM CSV")
        raise HTTPException(status_code=500, detail="Failed to export KiCad BOM CSV")

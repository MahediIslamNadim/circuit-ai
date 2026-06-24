"""
Circuit AI — Browser-Use API Endpoints

AI-powered web automation endpoints:
  POST /api/v4/browser/search        — Search components across suppliers
  POST /api/v4/browser/datasheet     — Get datasheet info
  POST /api/v4/browser/price         — Compare prices across suppliers
  POST /api/v4/browser/stock         — Check stock availability
  POST /api/v4/browser/ref-designs   — Find reference designs
  POST /api/v4/browser/optimize-bom  — Optimize BOM cost
  GET  /api/v4/browser/status        — Check browser-use service status
"""

import json
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.browser_use_service import browser_service, ComponentPrice, DatasheetInfo

router = APIRouter(prefix="/api/v4/browser", tags=["browser-use"])


# ─── Request Models ───

class BrowserSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=200, description="Component to search for")
    supplier: str = Field("octopart", description="Supplier: octopart, digikey, mouser, lcsc")


class DatasheetRequest(BaseModel):
    part_number: str = Field(..., min_length=1, max_length=100)
    manufacturer: str = Field("", max_length=100)


class PriceCompareRequest(BaseModel):
    part_number: str = Field(..., min_length=1, max_length=100)


class StockCheckRequest(BaseModel):
    part_number: str = Field(..., min_length=1, max_length=100)


class RefDesignRequest(BaseModel):
    part_number: str = Field(..., min_length=1, max_length=100)
    application: str = Field("", max_length=200)


class BOMOptimizeRequest(BaseModel):
    bom: list = Field(..., description="List of components with part_number and quantity")


# ─── Endpoints ───

@router.get("/status")
async def browser_status():
    """Check browser-use service status."""
    return {
        "enabled": browser_service.enabled,
        "ready": browser_service.is_ready,
        "headless": browser_service.headless,
        "llm_configured": browser_service.llm is not None,
        "message": "Browser-use is ready!" if browser_service.is_ready else "Browser-use is not ready. Check API key and installation.",
    }


@router.post("/search")
async def search_component(request: BrowserSearchRequest):
    """Search for components across suppliers using AI browser automation."""
    try:
        result = await browser_service.search_component(request.query, request.supplier)
        return {
            "success": True,
            "query": result.query,
            "results": result.results,
            "total_found": result.total_found or len(result.results),
            "source": result.source,
            "error": result.error,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Search error: {str(e)}")


@router.post("/datasheet")
async def get_datasheet(request: DatasheetRequest):
    """Get datasheet information for a component."""
    try:
        result = await browser_service.get_datasheet(request.part_number, request.manufacturer)
        return {
            "success": True,
            "part_number": result.part_number,
            "manufacturer": result.manufacturer,
            "description": result.description,
            "datasheet_url": result.datasheet_url,
            "key_specs": result.key_specs,
            "pinout": result.pinout,
            "features": result.features,
            "applications": result.applications,
            "package_options": result.package_options,
            "summary": result.raw_summary
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Datasheet error: {str(e)}")


@router.post("/price")
async def compare_prices(request: PriceCompareRequest):
    """Compare prices across multiple suppliers."""
    try:
        results = await browser_service.compare_prices(request.part_number)
        return {
            "success": True,
            "part_number": request.part_number,
            "prices": [
                {
                    "supplier": p.supplier,
                    "part_number": p.part_number,
                    "description": p.description,
                    "price_usd": p.price_usd,
                    "stock": p.stock,
                    "moq": p.moq,
                    "datasheet_url": p.datasheet_url,
                }
                for p in results
            ],
            "best_price": min((p.price_usd for p in results if p.price_usd > 0), default=0),
            "suppliers_checked": len(results),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Price comparison error: {str(e)}")


@router.post("/stock")
async def check_stock(request: StockCheckRequest):
    """Check stock availability across suppliers."""
    try:
        result = await browser_service.check_stock(request.part_number)
        return {
            "success": True,
            "part_number": request.part_number,
            "stock": result,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Stock check error: {str(e)}")


@router.post("/ref-designs")
async def find_reference_designs(request: RefDesignRequest):
    """Find reference designs and application notes."""
    try:
        results = await browser_service.find_reference_designs(request.part_number, request.application)
        return {
            "success": True,
            "part_number": request.part_number,
            "application": request.application,
            "reference_designs": results,
            "count": len(results),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Reference design error: {str(e)}")


@router.post("/optimize-bom")
async def optimize_bom(request: BOMOptimizeRequest):
    """Optimize BOM cost by finding cheaper alternatives."""
    try:
        result = await browser_service.optimize_bom_cost(request.bom)
        return {
            "success": True,
            "optimization": result,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"BOM optimization error: {str(e)}")

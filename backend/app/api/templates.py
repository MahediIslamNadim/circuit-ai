"""Project Templates API — Pre-defined component sets for common projects."""
import json
from typing import Optional
from fastapi import APIRouter, HTTPException
from db import get_db

router = APIRouter()


@router.get("/templates")
async def list_templates(category: Optional[str] = None):
    """List project templates with their recommended components."""
    conn = get_db()
    if category:
        templates = conn.execute(
            "SELECT * FROM project_templates WHERE category = ?", (category,)
        ).fetchall()
    else:
        templates = conn.execute("SELECT * FROM project_templates ORDER BY category").fetchall()
    
    result = []
    for t in templates:
        result.append({
            "id": t["id"],
            "name": t["name"],
            "name_bn": t["name_bn"],
            "category": t["category"],
            "description": t["description"],
            "description_bn": t["description_bn"],
            "keywords": t["keywords"],
            "recommended_components": json.loads(t["recommended_components"]) if t["recommended_components"] else [],
            "typical_connections": json.loads(t["typical_connections"]) if t["typical_connections"] else [],
            "complexity": t["complexity"],
            "estimated_time_sec": t["estimated_time_sec"],
        })
    conn.close()
    return {"success": True, "templates": result, "total": len(result)}


@router.get("/templates/{template_id}")
async def get_template(template_id: int):
    """Get a specific project template with full component details."""
    conn = get_db()
    t = conn.execute("SELECT * FROM project_templates WHERE id = ?", (template_id,)).fetchone()
    if not t:
        conn.close()
        raise HTTPException(status_code=404, detail="Template not found")
    
    component_ids = json.loads(t["recommended_components"]) if t["recommended_components"] else []
    components = []
    for pn in component_ids:
        comp = conn.execute("SELECT * FROM components WHERE part_number = ?", (pn,)).fetchone()
        if comp:
            components.append({
                "part_number": comp["part_number"],
                "name": comp["name"],
                "category": comp["category"],
                "description": comp["description"],
                "footprint": comp["footprint"],
                "value": comp["value"],
                "datasheet_url": comp["datasheet_url"],
                "unit_price": comp["unit_price"],
            })
    
    result = {
        "id": t["id"],
        "name": t["name"],
        "name_bn": t["name_bn"],
        "category": t["category"],
        "description": t["description"],
        "description_bn": t["description_bn"],
        "keywords": t["keywords"],
        "components": components,
        "typical_connections": json.loads(t["typical_connections"]) if t["typical_connections"] else [],
        "complexity": t["complexity"],
        "estimated_time_sec": t["estimated_time_sec"],
    }
    conn.close()
    return {"success": True, "template": result}


@router.get("/templates/match")
async def match_template(query: str):
    """Find matching project templates based on a user query."""
    conn = get_db()
    all_templates = conn.execute("SELECT * FROM project_templates").fetchall()
    
    query_lower = query.lower()
    matches = []
    for t in all_templates:
        keywords = (t["keywords"] or "").lower()
        name = (t["name"] or "").lower()
        desc = (t["description"] or "").lower()
        
        score = 0
        for word in query_lower.split():
            if word in keywords:
                score += 3
            if word in name:
                score += 5
            if word in desc:
                score += 1
        
        if score > 0:
            matches.append({
                "id": t["id"],
                "name": t["name"],
                "name_bn": t["name_bn"],
                "category": t["category"],
                "score": score,
                "complexity": t["complexity"],
            })
    
    matches.sort(key=lambda x: -x["score"])
    conn.close()
    return {"success": True, "matches": matches[:5], "query": query}

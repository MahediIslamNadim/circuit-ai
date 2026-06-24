"""Circuit validation API endpoint."""
from fastapi import APIRouter, HTTPException
from app.models.circuit import CircuitJSON

router = APIRouter()


@router.post("/validate")
async def validate_circuit(circuit: CircuitJSON):
    """Validate a circuit JSON and return warnings/suggestions."""
    warnings = []
    suggestions = []

    # Check for missing connections
    if not circuit.connections:
        warnings.append("No connections defined between components")

    # Check for decoupling caps on ICs
    ic_refs = {c.ref for c in circuit.components if c.ref.startswith("U")}
    cap_refs = {c.ref for c in circuit.components if c.ref.startswith("C")}
    if ic_refs and not cap_refs:
        suggestions.append("Add decoupling capacitors near IC power pins (100nF typical)")

    # Check for power nets
    if not circuit.power_nets:
        warnings.append("No power nets defined")
    elif "GND" not in circuit.power_nets:
        warnings.append("GND power net is missing")

    # Check for duplicate refs
    refs = [c.ref for c in circuit.components]
    duplicates = [r for r in refs if refs.count(r) > 1]
    if duplicates:
        warnings.append(f"Duplicate reference designators: {', '.join(set(duplicates))}")

    # Check for unconnected components
    connected_refs = set()
    for conn in circuit.connections:
        connected_refs.add(conn.from_ref)
        connected_refs.add(conn.to_ref)
    all_refs = {c.ref for c in circuit.components}
    unconnected = all_refs - connected_refs
    if unconnected:
        suggestions.append(f"Unconnected components: {', '.join(unconnected)}")

    # Check for pull-up resistors on I2C
    has_i2c = any(
        "I2C" in (conn.net_name or "").upper()
        for conn in circuit.connections
    )
    if has_i2c:
        has_pullups = any(
            c.ref.startswith("R") and c.value and ("4K7" in c.value or "10K" in c.value)
            for c in circuit.components
        )
        if not has_pullups:
            suggestions.append("I2C bus detected — add 4.7kΩ pull-up resistors on SCL and SDA")

    is_valid = len(warnings) == 0

    return {
        "valid": is_valid,
        "warnings": warnings,
        "suggestions": suggestions,
        "component_count": len(circuit.components),
        "connection_count": len(circuit.connections),
    }

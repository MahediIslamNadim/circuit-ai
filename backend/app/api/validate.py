"""Circuit validation API endpoint."""
from collections import Counter
from fastapi import APIRouter
from app.models.circuit import CircuitJSON

router = APIRouter()

_GROUND_NETS = frozenset({"GND", "AGND", "DGND", "VSS"})
_I2C_PULLUP_VALUES = ("4K7", "4.7K", "10K", "2K2", "2.2K")


@router.post("/validate")
async def validate_circuit(circuit: CircuitJSON):
    """Validate a circuit JSON and return warnings/suggestions."""
    warnings: list[str] = []
    suggestions: list[str] = []

    components = circuit.components or []
    connections = circuit.connections or []
    power_nets = circuit.power_nets or []

    if not components:
        warnings.append("No components defined in circuit")

    # Check for missing connections
    if not connections:
        warnings.append("No connections defined between components")

    # Check for decoupling caps on ICs
    ic_refs = {
        (c.ref or "").strip()
        for c in components
        if (c.ref or "").strip().upper().startswith("U")
    }
    cap_refs = {
        (c.ref or "").strip()
        for c in components
        if (c.ref or "").strip().upper().startswith("C")
    }
    if ic_refs and not cap_refs:
        suggestions.append("Add decoupling capacitors near IC power pins (100nF typical)")

    # Check for power nets (case-insensitive ground net check)
    if not power_nets:
        warnings.append("No power nets defined")
    elif not any((n or "").strip().upper() in _GROUND_NETS for n in power_nets):
        warnings.append("GND power net is missing")

    # Check for duplicate refs (deterministic sorted output)
    refs = [(c.ref or "").strip() for c in components if (c.ref or "").strip()]
    ref_counts = Counter(refs)
    duplicates = sorted(r for r, count in ref_counts.items() if count > 1)
    if duplicates:
        warnings.append(f"Duplicate reference designators: {', '.join(duplicates)}")

    # Check for dangling connection references, self-loops, and unconnected components
    all_refs = set(refs)
    connected_refs: set[str] = set()
    dangling_refs: set[str] = set()
    self_loops: list[str] = []

    for conn in connections:
        from_ref = (conn.from_ref or "").strip()
        to_ref = (conn.to_ref or "").strip()
        from_pin = (conn.from_pin or "").strip()
        to_pin = (conn.to_pin or "").strip()

        if from_ref:
            connected_refs.add(from_ref)
            if all_refs and from_ref not in all_refs:
                dangling_refs.add(from_ref)
        if to_ref:
            connected_refs.add(to_ref)
            if all_refs and to_ref not in all_refs:
                dangling_refs.add(to_ref)
        if from_ref and from_ref == to_ref and from_pin and from_pin == to_pin:
            self_loops.append(f"{from_ref}.{from_pin}")

    if dangling_refs:
        warnings.append(
            f"Connections reference unknown components: {', '.join(sorted(dangling_refs))}"
        )
    if self_loops:
        warnings.append(f"Self-loop connections detected: {', '.join(sorted(set(self_loops)))}")

    unconnected = sorted(all_refs - connected_refs)
    if unconnected:
        suggestions.append(f"Unconnected components: {', '.join(unconnected)}")

    # Check for pull-up resistors on I2C (case-insensitive value matching)
    has_i2c = any(
        "I2C" in (conn.net_name or "").upper()
        for conn in connections
    )
    if has_i2c:
        has_pullups = any(
            (c.ref or "").strip().upper().startswith("R")
            and c.value
            and any(v in c.value.upper().replace(" ", "") for v in _I2C_PULLUP_VALUES)
            for c in components
        )
        if not has_pullups:
            suggestions.append("I2C bus detected — add 4.7kΩ pull-up resistors on SCL and SDA")

    is_valid = len(warnings) == 0

    return {
        "valid": is_valid,
        "warnings": warnings,
        "suggestions": suggestions,
        "component_count": len(components),
        "connection_count": len(connections),
    }

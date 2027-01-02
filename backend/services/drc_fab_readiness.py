"""PCB Design-Rule & Fab-House Readiness Auditor for circuit-ai.

Validates PCB design constraints (trace width, clearance, via drill, annular ring,
board dimensions, silkscreen clearance) against popular PCB fab-house capabilities
(JLCPCB, PCBWay, OSHPark) and produces a structured readiness report with tier
classification (`standard` vs `advanced_upcharge` vs `unmanufacturable`).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List


@dataclass(frozen=True)
class FabHouseProfile:
    name: str
    min_trace_mm: float
    min_clearance_mm: float
    min_via_drill_mm: float
    min_annular_ring_mm: float
    min_edge_clearance_mm: float
    min_silkscreen_width_mm: float
    max_board_mm: float


FAB_PROFILES: Dict[str, FabHouseProfile] = {
    "jlcpcb_2layer": FabHouseProfile(
        name="JLCPCB 2-Layer Standard",
        min_trace_mm=0.127,       # 5 mil
        min_clearance_mm=0.127,   # 5 mil
        min_via_drill_mm=0.30,
        min_annular_ring_mm=0.13,
        min_edge_clearance_mm=0.30,
        min_silkscreen_width_mm=0.15,
        max_board_mm=400.0,
    ),
    "jlcpcb_4layer": FabHouseProfile(
        name="JLCPCB 4-Layer Standard",
        min_trace_mm=0.09,        # 3.5 mil
        min_clearance_mm=0.09,
        min_via_drill_mm=0.20,
        min_annular_ring_mm=0.125,
        min_edge_clearance_mm=0.30,
        min_silkscreen_width_mm=0.15,
        max_board_mm=400.0,
    ),
    "pcbway_standard": FabHouseProfile(
        name="PCBWay Standard",
        min_trace_mm=0.152,       # 6 mil
        min_clearance_mm=0.152,
        min_via_drill_mm=0.30,
        min_annular_ring_mm=0.15,
        min_edge_clearance_mm=0.30,
        min_silkscreen_width_mm=0.15,
        max_board_mm=450.0,
    ),
    "oshpark_2layer": FabHouseProfile(
        name="OSH Park 2-Layer",
        min_trace_mm=0.152,       # 6 mil
        min_clearance_mm=0.152,
        min_via_drill_mm=0.254,   # 10 mil
        min_annular_ring_mm=0.127,
        min_edge_clearance_mm=0.381,
        min_silkscreen_width_mm=0.127,
        max_board_mm=300.0,
    ),
}


@dataclass(frozen=True)
class PcbDesignMetrics:
    min_trace_mm: float
    min_clearance_mm: float
    min_via_drill_mm: float
    min_via_pad_mm: float
    edge_clearance_mm: float
    silkscreen_width_mm: float
    board_width_mm: float
    board_height_mm: float
    layer_count: int = 2


@dataclass(frozen=True)
class DrcViolation:
    rule: str
    severity: str  # "error", "warning"
    measured_mm: float
    limit_mm: float
    message: str


def audit_fab_readiness(
    design: PcbDesignMetrics,
    fab_key: str = "jlcpcb_2layer",
) -> Dict[str, Any]:
    """Audit PCB design metrics against a fab-house capability profile."""
    key = fab_key.strip().lower()
    if key not in FAB_PROFILES:
        raise ValueError(f"Unknown fab profile '{fab_key}'. Available: {', '.join(sorted(FAB_PROFILES))}")

    profile = FAB_PROFILES[key]
    violations: List[DrcViolation] = []

    annular_ring_mm = round((design.min_via_pad_mm - design.min_via_drill_mm) / 2.0, 4)

    def _check_min(rule: str, measured: float, limit: float, severity: str = "error") -> None:
        if measured < limit:
            violations.append(
                DrcViolation(
                    rule=rule,
                    severity=severity,
                    measured_mm=round(measured, 4),
                    limit_mm=limit,
                    message=f"{rule} is {measured:.3f} mm, below {profile.name} minimum ({limit:.3f} mm).",
                )
            )
        elif measured < limit * 1.15:
            violations.append(
                DrcViolation(
                    rule=f"{rule}_margin",
                    severity="warning",
                    measured_mm=round(measured, 4),
                    limit_mm=limit,
                    message=f"{rule} ({measured:.3f} mm) is within 15% of {profile.name} limit ({limit:.3f} mm).",
                )
            )

    _check_min("min_trace_width", design.min_trace_mm, profile.min_trace_mm, "error")
    _check_min("min_trace_clearance", design.min_clearance_mm, profile.min_clearance_mm, "error")
    _check_min("min_via_drill", design.min_via_drill_mm, profile.min_via_drill_mm, "error")
    _check_min("min_annular_ring", annular_ring_mm, profile.min_annular_ring_mm, "error")
    _check_min("edge_clearance", design.edge_clearance_mm, profile.min_edge_clearance_mm, "error")
    _check_min("silkscreen_width", design.silkscreen_width_mm, profile.min_silkscreen_width_mm, "warning")

    max_dim = max(design.board_width_mm, design.board_height_mm)
    if max_dim > profile.max_board_mm:
        violations.append(
            DrcViolation(
                rule="max_board_dimension",
                severity="error",
                measured_mm=round(max_dim, 2),
                limit_mm=profile.max_board_mm,
                message=f"Board dimension {max_dim:.1f} mm exceeds {profile.name} max ({profile.max_board_mm:.1f} mm).",
            )
        )

    errors = [v for v in violations if v.severity == "error"]
    warnings = [v for v in violations if v.severity == "warning"]

    score = max(0, 100 - len(errors) * 20 - len(warnings) * 5)
    if not errors:
        status = "fab_ready"
    elif len(errors) <= 2 and design.min_trace_mm >= 0.09 and design.min_via_drill_mm >= 0.15:
        status = "advanced_upcharge"
    else:
        status = "unmanufacturable"

    return {
        "fab_profile": profile.name,
        "status": status,
        "readiness_score": score,
        "annular_ring_mm": annular_ring_mm,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "violations": [asdict(v) for v in violations],
    }

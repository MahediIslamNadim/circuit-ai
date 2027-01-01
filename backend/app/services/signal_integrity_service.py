"""Deterministic PCB Signal Integrity, Controlled Impedance & Digital Bus Auditor.

Provides zero-dependency engineering calculators for:
- Single-ended microstrip & stripline characteristic impedance (IPC-2141 / Hammerstad)
- Edge-coupled differential pair impedance (USB 90 ohm, Ethernet/MIPI 100 ohm, CAN 120 ohm)
- I2C pull-up resistor min/max bounds & E24 standard resistor selection
- High-speed critical trace length, series source termination, and digital bus audits
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional

C_MM_PER_NS = 299.792458  # Speed of light in vacuum (mm/ns)

E24_BASE = (
    1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0,
    2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3,
    4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1,
)

I2CMode = Literal["standard", "fast", "fast_plus"]
BusProtocol = Literal["i2c", "spi", "uart", "can", "usb"]


@dataclass(frozen=True)
class ImpedanceResult:
    topology: str
    z0_ohm: float
    effective_er: float
    propagation_delay_ps_per_mm: float
    target_ohm: Optional[float] = None
    tolerance_pct: float = 10.0
    within_tolerance: Optional[bool] = None
    notes: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class DifferentialImpedanceResult:
    z_odd_ohm: float
    z_diff_ohm: float
    z_single_ohm: float
    coupling_factor: float
    effective_er: float
    propagation_delay_ps_per_mm: float
    target_diff_ohm: Optional[float] = None
    within_tolerance: Optional[bool] = None


@dataclass(frozen=True)
class I2CPullupResult:
    mode: I2CMode
    r_min_ohm: float
    r_max_ohm: float
    recommended_e24_ohm: Optional[float]
    feasible: bool
    warnings: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class BusAuditFinding:
    severity: Literal["info", "warning", "error"]
    code: str
    message: str
    recommendation: str


@dataclass(frozen=True)
class BusAuditReport:
    protocol: BusProtocol
    critical_length_mm: float
    needs_termination: bool
    recommended_series_ohm: Optional[float]
    passed: bool
    findings: List[BusAuditFinding] = field(default_factory=list)


def nearest_e24_resistor(target_ohm: float, lower_bound: float, upper_bound: float) -> Optional[float]:
    """Return the nearest E24 standard resistor inside [lower_bound, upper_bound]."""
    if target_ohm <= 0 or lower_bound > upper_bound:
        return None

    candidates: List[float] = []
    min_exp = max(0, int(math.floor(math.log10(max(lower_bound, 1.0)))) - 1)
    max_exp = int(math.ceil(math.log10(max(upper_bound, 1.0)))) + 1

    for exp in range(min_exp, max_exp + 1):
        scale = 10.0 ** exp
        for base in E24_BASE:
            val = round(base * scale, 2)
            if lower_bound <= val <= upper_bound:
                candidates.append(val)

    if not candidates:
        return None
    return min(candidates, key=lambda r: abs(r - target_ohm))


def calculate_microstrip_impedance(
    trace_width_mm: float,
    dielectric_height_mm: float,
    copper_thickness_mm: float = 0.035,
    er: float = 4.4,
    target_ohm: Optional[float] = None,
    tolerance_pct: float = 10.0,
) -> ImpedanceResult:
    """Compute single-ended surface microstrip Z0 using IPC-2141 / Hammerstad approximation."""
    if trace_width_mm <= 0 or dielectric_height_mm <= 0 or copper_thickness_mm <= 0 or er < 1.0:
        raise ValueError("Geometry dimensions must be positive and er must be >= 1.0")

    w = trace_width_mm
    h = dielectric_height_mm
    t = copper_thickness_mm

    # Effective width accounting for finite copper thickness
    w_eff = w + (t / math.pi) * (1.0 + math.log((2.0 * h) / t))
    ratio = w_eff / h

    # Hammerstad-Jensen effective dielectric constant
    if ratio <= 1.0:
        e_eff = (er + 1.0) / 2.0 + ((er - 1.0) / 2.0) * (
            1.0 / math.sqrt(1.0 + 12.0 / ratio) + 0.04 * (1.0 - ratio) ** 2
        )
        z0 = (60.0 / math.sqrt(e_eff)) * math.log(8.0 / ratio + 0.25 * ratio)
    else:
        e_eff = (er + 1.0) / 2.0 + ((er - 1.0) / 2.0) / math.sqrt(1.0 + 12.0 / ratio)
        z0 = (120.0 * math.pi) / (
            math.sqrt(e_eff) * (ratio + 1.393 + 0.667 * math.log(ratio + 1.444))
        )

    t_pd_ps_mm = (math.sqrt(e_eff) / C_MM_PER_NS) * 1000.0
    within_tol: Optional[bool] = None
    notes: List[str] = []

    if target_ohm is not None and target_ohm > 0:
        err_pct = abs(z0 - target_ohm) / target_ohm * 100.0
        within_tol = err_pct <= tolerance_pct
        if not within_tol:
            direction = "wider" if z0 > target_ohm else "narrower"
            notes.append(
                f"Z0={z0:.1f} ohm deviates {err_pct:.1f}% from {target_ohm:.1f} ohm target; "
                f"use a {direction} trace or adjust dielectric height."
            )

    return ImpedanceResult(
        topology="microstrip",
        z0_ohm=round(z0, 2),
        effective_er=round(e_eff, 3),
        propagation_delay_ps_per_mm=round(t_pd_ps_mm, 3),
        target_ohm=target_ohm,
        tolerance_pct=tolerance_pct,
        within_tolerance=within_tol,
        notes=notes,
    )


def calculate_stripline_impedance(
    trace_width_mm: float,
    plane_spacing_mm: float,
    copper_thickness_mm: float = 0.035,
    er: float = 4.4,
    target_ohm: Optional[float] = None,
    tolerance_pct: float = 10.0,
) -> ImpedanceResult:
    """Compute symmetric stripline Z0 (IPC-2141) between two reference planes."""
    if trace_width_mm <= 0 or plane_spacing_mm <= 0 or copper_thickness_mm <= 0 or er < 1.0:
        raise ValueError("Geometry dimensions must be positive and er must be >= 1.0")
    if copper_thickness_mm >= plane_spacing_mm:
        raise ValueError("copper_thickness_mm must be smaller than plane_spacing_mm")

    # IPC-2141 symmetric stripline: Z0 = (60 / sqrt(er)) * ln(1.9 * b / (0.8 * W + T))
    # where b = plane_spacing_mm (total distance between reference planes)
    denom = 0.8 * trace_width_mm + copper_thickness_mm
    arg = (1.9 * plane_spacing_mm) / denom
    if arg <= 1.0:
        raise ValueError("Trace width is too wide relative to plane spacing for IPC-2141 stripline model")

    z0 = (60.0 / math.sqrt(er)) * math.log(arg)
    t_pd_ps_mm = (math.sqrt(er) / C_MM_PER_NS) * 1000.0
    within_tol: Optional[bool] = None
    notes: List[str] = []

    if target_ohm is not None and target_ohm > 0:
        err_pct = abs(z0 - target_ohm) / target_ohm * 100.0
        within_tol = err_pct <= tolerance_pct
        if not within_tol:
            direction = "wider" if z0 > target_ohm else "narrower"
            notes.append(
                f"Stripline Z0={z0:.1f} ohm deviates {err_pct:.1f}% from {target_ohm:.1f} ohm target; "
                f"try a {direction} trace."
            )

    return ImpedanceResult(
        topology="stripline",
        z0_ohm=round(z0, 2),
        effective_er=round(er, 3),
        propagation_delay_ps_per_mm=round(t_pd_ps_mm, 3),
        target_ohm=target_ohm,
        tolerance_pct=tolerance_pct,
        within_tolerance=within_tol,
        notes=notes,
    )


def calculate_differential_impedance(
    trace_width_mm: float,
    trace_spacing_mm: float,
    dielectric_height_mm: float,
    copper_thickness_mm: float = 0.035,
    er: float = 4.4,
    target_diff_ohm: Optional[float] = 90.0,
    tolerance_pct: float = 10.0,
) -> DifferentialImpedanceResult:
    """Compute edge-coupled microstrip differential pair impedance (Zdiff = 2 * Zodd)."""
    if trace_spacing_mm <= 0:
        raise ValueError("trace_spacing_mm must be positive")

    single = calculate_microstrip_impedance(
        trace_width_mm=trace_width_mm,
        dielectric_height_mm=dielectric_height_mm,
        copper_thickness_mm=copper_thickness_mm,
        er=er,
    )
    coupling = 0.48 * math.exp(-0.96 * (trace_spacing_mm / dielectric_height_mm))
    z_diff = 2.0 * single.z0_ohm * (1.0 - coupling)
    z_odd = z_diff / 2.0

    within_tol: Optional[bool] = None
    if target_diff_ohm is not None and target_diff_ohm > 0:
        within_tol = (abs(z_diff - target_diff_ohm) / target_diff_ohm * 100.0) <= tolerance_pct

    return DifferentialImpedanceResult(
        z_odd_ohm=round(z_odd, 2),
        z_diff_ohm=round(z_diff, 2),
        z_single_ohm=single.z0_ohm,
        coupling_factor=round(coupling, 4),
        effective_er=single.effective_er,
        propagation_delay_ps_per_mm=single.propagation_delay_ps_per_mm,
        target_diff_ohm=target_diff_ohm,
        within_tolerance=within_tol,
    )


# NXP UM10204 I2C bus timing & sink specs: (max_rise_time_ns, vol_max_v, iol_ma, max_cbus_pf)
_I2C_SPECS: Dict[I2CMode, tuple[float, float, float, float]] = {
    "standard": (1000.0, 0.4, 3.0, 400.0),
    "fast": (300.0, 0.4, 3.0, 400.0),
    "fast_plus": (120.0, 0.4, 20.0, 550.0),
}


def calculate_i2c_pullup(
    vdd_v: float,
    bus_capacitance_pf: float,
    mode: I2CMode = "fast",
) -> I2CPullupResult:
    """Calculate valid I2C pull-up bounds per NXP UM10204 and select an E24 resistor."""
    if vdd_v <= 0.5 or bus_capacitance_pf <= 0:
        raise ValueError("vdd_v must be > 0.5V and bus_capacitance_pf must be positive")
    if mode not in _I2C_SPECS:
        raise ValueError(f"Unsupported I2C mode: {mode}")

    tr_ns, vol_max, iol_ma, max_cbus_pf = _I2C_SPECS[mode]
    warnings: List[str] = []

    if bus_capacitance_pf > max_cbus_pf:
        warnings.append(
            f"Bus capacitance ({bus_capacitance_pf:.0f} pF) exceeds {mode}-mode limit ({max_cbus_pf:.0f} pF); "
            "add an I2C bus buffer/repeater."
        )

    r_min = (vdd_v - vol_max) / (iol_ma / 1000.0)
    r_max = (tr_ns * 1e-9) / (0.8473 * (bus_capacitance_pf * 1e-12))

    feasible = r_min <= r_max and bus_capacitance_pf <= max_cbus_pf
    recommended: Optional[float] = None
    if r_min <= r_max:
        # Geometric mean balances rise-time margin and low-power sink current
        geom_target = math.sqrt(r_min * r_max)
        recommended = nearest_e24_resistor(geom_target, r_min, r_max)
    else:
        warnings.append(
            f"No passive pull-up satisfies both sink current (Rmin={r_min:.0f} ohm) "
            f"and rise-time (Rmax={r_max:.0f} ohm) constraints."
        )

    return I2CPullupResult(
        mode=mode,
        r_min_ohm=round(r_min, 1),
        r_max_ohm=round(r_max, 1),
        recommended_e24_ohm=recommended,
        feasible=feasible,
        warnings=warnings,
    )


def audit_digital_bus(
    protocol: BusProtocol,
    trace_length_mm: float,
    rise_time_ns: float,
    z0_ohm: float = 50.0,
    driver_output_ohm: float = 22.0,
    propagation_delay_ps_per_mm: float = 6.2,
    has_termination: bool = False,
    has_pullups: bool = False,
    diff_skew_mm: float = 0.0,
) -> BusAuditReport:
    """Audit a digital bus trace for transmission-line reflections, termination, and protocol rules."""
    if trace_length_mm < 0 or rise_time_ns <= 0 or z0_ohm <= 0 or propagation_delay_ps_per_mm <= 0:
        raise ValueError("Invalid trace/timing parameters")

    # 1/6 rise-time rule for lumped vs distributed transmission line
    t_pd_ns_per_mm = propagation_delay_ps_per_mm / 1000.0
    critical_length_mm = rise_time_ns / (6.0 * t_pd_ns_per_mm)
    needs_termination = trace_length_mm > critical_length_mm
    recommended_rs = max(0.0, round(z0_ohm - driver_output_ohm, 1)) if needs_termination else None

    findings: List[BusAuditFinding] = []

    if needs_termination and not has_termination and protocol in ("spi", "uart"):
        findings.append(
            BusAuditFinding(
                severity="warning",
                code="MISSING_SERIES_TERMINATION",
                message=(
                    f"{protocol.upper()} trace ({trace_length_mm:.1f} mm) exceeds critical length "
                    f"({critical_length_mm:.1f} mm) for {rise_time_ns:.2f} ns rise time."
                ),
                recommendation=f"Place a ~{recommended_rs:.0f} ohm series damping resistor near the driver pin.",
            )
        )

    if protocol == "i2c" and not has_pullups:
        findings.append(
            BusAuditFinding(
                severity="error",
                code="MISSING_I2C_PULLUPS",
                message="I2C SDA/SCL open-drain lines require pull-up resistors to VDD.",
                recommendation="Add pull-up resistors calculated via calculate_i2c_pullup().",
            )
        )

    if protocol == "can" and not has_termination:
        findings.append(
            BusAuditFinding(
                severity="error",
                code="MISSING_CAN_TERMINATION",
                message="CAN differential bus lacks 120 ohm termination resistor.",
                recommendation="Add 120 ohm (or split 60+60 ohm with 4.7 nF cap) termination at both bus ends.",
            )
        )

    if protocol == "usb":
        # USB 2.0 High-Speed intra-pair skew budget ~1.25 mm (approx 7.5 ps)
        if diff_skew_mm > 1.25:
            findings.append(
                BusAuditFinding(
                    severity="error",
                    code="USB_INTRAPAIR_SKEW",
                    message=f"USB D+/D- length mismatch ({diff_skew_mm:.2f} mm) exceeds 1.25 mm skew budget.",
                    recommendation="Length-match D+ and D- traces within <= 1.25 mm using serpentine meanders.",
                )
            )
        if not (81.0 <= z0_ohm <= 99.0):
            findings.append(
                BusAuditFinding(
                    severity="warning",
                    code="USB_IMPEDANCE_OUT_OF_SPEC",
                    message=f"USB differential impedance ({z0_ohm:.1f} ohm) is outside 90 ohm +/-10%.",
                    recommendation="Adjust differential pair width/spacing to hit 90 ohm differential impedance.",
                )
            )

    passed = not any(f.severity == "error" for f in findings)
    return BusAuditReport(
        protocol=protocol,
        critical_length_mm=round(critical_length_mm, 2),
        needs_termination=needs_termination,
        recommended_series_ohm=recommended_rs,
        passed=passed,
        findings=findings,
    )

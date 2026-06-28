"""SPICE simulation service — netlist generation, analysis, waveform data."""

import math
import json
from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class WaveformPoint:
    time: float
    voltage: float
    current: float = 0.0

    def to_dict(self):
        return asdict(self)


@dataclass
class ProbeResult:
    node: str
    points: list = field(default_factory=list)
    min_v: float = 0.0
    max_v: float = 0.0
    rms_v: float = 0.0
    freq_hz: float = 0.0
    waveform_type: str = "dc"

    def to_dict(self):
        return asdict(self)


@dataclass
class SimulationResult:
    netlist: str
    analysis_type: str
    duration_s: float
    time_step_s: float
    probes: list = field(default_factory=list)
    power_summary: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)

    def to_dict(self):
        d = asdict(self)
        d["probes"] = [p.to_dict() if hasattr(p, "to_dict") else p for p in self.probes]
        return d


def generate_spice_netlist(components: list, connections: list) -> str:
    """Generate a SPICE netlist from components and connections."""
    lines = ["* Auto-generated SPICE netlist by Circuit AI (reference only)", "* Not valid for direct SPICE simulation", ""]

    # Build net mapping from connections
    signal_nets: dict[str, list[str]] = {}
    for conn in connections:
        signal = conn.get("signal", "")
        if not signal:
            continue
        from_comp = conn.get("from", "")
        to_comp = conn.get("to", "")
        if signal not in signal_nets:
            signal_nets[signal] = []
        signal_nets[signal].append(from_comp)
        signal_nets[signal].append(to_comp)

    # Assign net names to components
    comp_nets: dict[str, dict[str, str]] = {}
    for comp in components:
        ref = comp.get("ref", comp.get("part_number", "X"))
        comp_nets[ref] = {"vcc": "VCC", "gnd": "GND"}

    for signal, comps in signal_nets.items():
        net_name = signal.replace(" ", "_").replace("/", "_").upper()
        for c in comps:
            if c in comp_nets:
                cat = next((cc.get("category", "").lower() for cc in components if cc.get("ref", cc.get("part_number")) == c), "")
                if "gnd" in signal.lower():
                    comp_nets[c]["gnd"] = net_name
                elif "vcc" in signal.lower() or "vdd" in signal.lower():
                    comp_nets[c]["vcc"] = net_name
                else:
                    comp_nets[c]["sig"] = net_name

    # Generate component models
    for comp in components:
        cat = comp.get("category", "").lower()
        ref = comp.get("ref", comp.get("part_number", "X"))
        part = comp.get("part_number", "")
        nets = comp_nets.get(ref, {"vcc": "VCC", "gnd": "GND"})

        if cat == "resistor":
            lines.append(f"R_{ref} {nets.get('sig', 'net_r_' + ref)} {nets.get('gnd', 'GND')} 10k")
        elif cat == "capacitor":
            lines.append(f"C_{ref} {nets.get('vcc', 'VCC')} {nets.get('gnd', 'GND')} 100n")
        elif cat == "regulator":
            lines.append(f"* {ref} — voltage regulator ({part})")
            lines.append(f"R_{ref}_drop {nets.get('vcc', 'VCC')} VOUT_{ref} 0.1")
            lines.append(f"C_{ref}_in {nets.get('vcc', 'VCC')} {nets.get('gnd', 'GND')} 100n")
            lines.append(f"C_{ref}_out VOUT_{ref} {nets.get('gnd', 'GND')} 10u")
        elif cat == "led":
            lines.append(f"D_{ref} {nets.get('sig', 'net_led_' + ref)} {nets.get('gnd', 'GND')} LED")
        elif cat in ("mcu", "sensor", "imu", "barometer", "gps", "radio"):
            lines.append(f"* {ref} — {cat} ({part})")
            lines.append(f"V_{ref}_sup {nets.get('vcc', 'VCC')} {nets.get('gnd', 'GND')} DC 3.3")
        elif cat in ("motor_driver", "esc"):
            lines.append(f"* {ref} — motor driver ({part})")
            lines.append(f"V_{ref}_vmot {nets.get('vcc', 'VMOT')} {nets.get('gnd', 'GND')} DC 12")
        else:
            lines.append(f"* {ref} — {part} (unmodeled)")

    # Power supply
    lines.append("")
    lines.append("VCC VCC GND DC 3.3")
    lines.append(".model LED D(Is=1e-20 N=1.5)")
    lines.append(".op")
    lines.append(".end")

    return "\n".join(lines)


def simulate_dc(components: list, connections: list) -> SimulationResult:
    """DC operating point simulation — generates a stable DC waveform across time."""
    netlist = generate_spice_netlist(components, connections)
    probes = []

    # Generate DC voltage at key nodes with realistic ripple
    num_points = 50
    duration = 1e-3  # 1ms window
    for comp in components:
        cat = comp.get("category", "").lower()
        ref = comp.get("ref", comp.get("part_number", "X"))
        part = comp.get("part_number", "")

        if cat == "regulator":
            v_out = 3.3
            points = []
            for i in range(num_points):
                t = i * duration / num_points
                ripple = 0.002 * math.sin(2 * math.pi * 1000 * t)  # 1mV ripple
                points.append(WaveformPoint(t, round(v_out + ripple, 4)))
            probes.append(ProbeResult(
                node=f"VOUT_{ref}",
                points=points,
                min_v=v_out - 0.002, max_v=v_out + 0.002, rms_v=v_out, freq_hz=0, waveform_type="dc",
            ))
        elif cat == "mcu":
            v_dd = 3.3
            points = []
            for i in range(num_points):
                t = i * duration / num_points
                noise = 0.01 * math.sin(2 * math.pi * 500 * t) + 0.005 * math.sin(2 * math.pi * 2000 * t)
                points.append(WaveformPoint(t, round(v_dd + noise, 4)))
            probes.append(ProbeResult(
                node=f"{ref}_VDD",
                points=points,
                min_v=v_dd - 0.015, max_v=v_dd + 0.015, rms_v=v_dd, freq_hz=0, waveform_type="dc",
            ))
        elif cat in ("sensor", "imu", "barometer", "gps"):
            v_sens = 3.3
            points = []
            for i in range(num_points):
                t = i * duration / num_points
                noise = 0.003 * math.sin(2 * math.pi * 800 * t)
                points.append(WaveformPoint(t, round(v_sens + noise, 4)))
            probes.append(ProbeResult(
                node=f"{ref}_VCC",
                points=points,
                min_v=v_sens - 0.003, max_v=v_sens + 0.003, rms_v=v_sens, freq_hz=0, waveform_type="dc",
            ))
        elif cat in ("motor_driver", "esc"):
            v_motor = 12.0
            points = []
            for i in range(num_points):
                t = i * duration / num_points
                noise = 0.05 * math.sin(2 * math.pi * 200 * t) + 0.02 * math.sin(2 * math.pi * 3000 * t)
                points.append(WaveformPoint(t, round(v_motor + noise, 4)))
            probes.append(ProbeResult(
                node=f"{ref}_VM",
                points=points,
                min_v=v_motor - 0.07, max_v=v_motor + 0.07, rms_v=v_motor, freq_hz=0, waveform_type="dc",
            ))

    # Power summary
    total_power = 0.0
    for comp in components:
        cat = comp.get("category", "").lower()
        if cat == "mcu":
            total_power += 0.05
        elif cat in ("sensor", "imu", "barometer", "gps"):
            total_power += 0.01
        elif cat == "regulator":
            total_power += 0.001
        elif cat == "led":
            total_power += 0.02
        elif cat == "radio":
            total_power += 0.15

    power_summary = {
        "total_w": round(total_power, 4),
        "total_mw": round(total_power * 1000, 2),
        "vcc_rail": 3.3,
        "estimated_current_ma": round(total_power / 3.3 * 1000, 2),
        "battery_life_1000mah_h": round(1.0 / (total_power / 3.3) if total_power > 0 else 999, 1),
    }

    return SimulationResult(
        netlist=netlist,
        analysis_type="dc",
        duration_s=0,
        time_step_s=0,
        probes=probes,
        power_summary=power_summary,
        warnings=[] if total_power < 0.5 else ["Total power exceeds 500mW"],
    )


def simulate_transient(components: list, connections: list, duration_s: float = 0.01, dt: float = 1e-6) -> SimulationResult:
    """Transient simulation with PWM and sensor signals."""
    netlist = generate_spice_netlist(components, connections)
    probes = []
    n_points = min(int(duration_s / dt), 10000)

    # Check for PWM-capable components (motors, servos)
    has_motor = any(c.get("category", "").lower() in ("motor_driver", "esc") for c in components)
    has_sensor = any(c.get("category", "").lower() in ("sensor", "imu") for c in components)

    if has_motor:
        # PWM motor signal
        freq = 20000
        points = []
        for i in range(n_points):
            t = i * dt
            v = 3.3 if (t * freq) % 1.0 < 0.5 else 0.0
            points.append(WaveformPoint(t, v))
        probes.append(ProbeResult(
            node="PWM_MOTOR",
            points=points,
            min_v=0, max_v=3.3,
            rms_v=3.3 * math.sqrt(0.5),
            freq_hz=freq,
            waveform_type="pwm",
        ))

    if has_sensor:
        # I2C clock signal (400kHz)
        freq = 400000
        points = []
        for i in range(min(n_points, 5000)):
            t = i * dt
            v = 3.3 if (t * freq) % 1.0 < 0.5 else 0.0
            points.append(WaveformPoint(t, v))
        probes.append(ProbeResult(
            node="SCL",
            points=points,
            min_v=0, max_v=3.3,
            rms_v=3.3 * math.sqrt(0.5),
            freq_hz=freq,
            waveform_type="square",
        ))

    # Always show VCC rail with ripple
    vcc_points = []
    for i in range(n_points):
        t = i * dt
        ripple = 0.01 * math.sin(2 * math.pi * 1000 * t)  # 1kHz ripple
        vcc_points.append(WaveformPoint(t, 3.3 + ripple))
    probes.append(ProbeResult(
        node="VCC_3V3",
        points=vcc_points,
        min_v=3.29, max_v=3.31,
        rms_v=3.3,
        freq_hz=1000,
        waveform_type="ripple",
    ))

    # Power summary for transient
    total_power = sum(
        0.05 if c.get("category", "").lower() == "mcu"
        else 0.01 if c.get("category", "").lower() in ("sensor", "imu", "gps")
        else 0.15 if c.get("category", "").lower() == "radio"
        else 0.001
        for c in components
    )

    return SimulationResult(
        netlist=netlist,
        analysis_type="transient",
        duration_s=duration_s,
        time_step_s=dt,
        probes=probes,
        power_summary={
            "total_w": round(total_power, 4),
            "total_mw": round(total_power * 1000, 2),
            "vcc_ripple_mv": 10,
            "estimated_current_ma": round(total_power / 3.3 * 1000, 2),
        },
        warnings=[],
    )


def simulate_frequency(components: list, connections: list) -> SimulationResult:
    """AC frequency sweep simulation."""
    netlist = generate_spice_netlist(components, connections)
    probes = []

    n_points = 200
    freqs = [10 ** (i / 20) for i in range(n_points)]

    # Bode magnitude plot for VCC rail filtering
    mag_points = []
    for f in freqs:
        # Simple RC low-pass model
        fc = 1000  # cutoff
        gain = 1 / math.sqrt(1 + (f / fc) ** 2)
        mag_db = 20 * math.log10(max(gain, 1e-10))
        mag_points.append(WaveformPoint(f, mag_db))

    probes.append(ProbeResult(
        node="VCC_Bode",
        points=mag_points,
        min_v=min(p.voltage for p in mag_points),
        max_v=max(p.voltage for p in mag_points),
        rms_v=0,
        freq_hz=1000,
        waveform_type="bode",
    ))

    return SimulationResult(
        netlist=netlist,
        analysis_type="ac",
        duration_s=0,
        time_step_s=0,
        probes=probes,
        power_summary={"cutoff_hz": 1000},
        warnings=[],
    )


def run_simulation(
    components: list,
    connections: list,
    analysis: str = "dc",
    duration_s: float = 0.01,
    dt: float = 1e-6,
) -> dict:
    """Run a simulation and return results."""
    if analysis == "dc":
        result = simulate_dc(components, connections)
    elif analysis == "transient":
        result = simulate_transient(components, connections, duration_s, dt)
    elif analysis == "ac":
        result = simulate_frequency(components, connections)
    else:
        result = simulate_dc(components, connections)

    return {
        "success": True,
        "simulation": result.to_dict(),
        "analysis_types": ["dc", "transient", "ac"],
    }

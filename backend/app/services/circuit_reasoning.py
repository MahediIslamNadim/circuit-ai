"""Circuit Reasoning Engine — intelligent circuit design decisions.

Goes beyond component selection: understands HOW components work TOGETHER
in a circuit, calculates requirements, and suggests complete sub-circuits.

This is the "hardware engineer brain" — it knows:
- ESC needs: MOSFETs, gate driver, bootstrap caps, current sensing
- Power supply needs: regulator, input/output caps, inductor, feedback
- Motor driver needs: H-bridge, flyback diodes, current sense, isolation
- RF circuit needs: matching network, filtering, antenna matching
- Sensor interface needs: pull-ups, decoupling, ESD protection
"""
import re
from dataclasses import dataclass, field
from typing import Optional


# ── Circuit Knowledge Base ─────────────────────────────────────────────────

@dataclass
class SubCircuit:
    """A functional circuit block with all required components."""
    name: str
    description: str
    components: list = field(default_factory=list)
    connections: list = field(default_factory=list)
    design_notes: list = field(default_factory=list)
    estimated_current_ma: float = 0.0
    estimated_cost_usd: float = 0.0


@dataclass
class CircuitDesign:
    """Complete circuit design with reasoning."""
    title: str
    subcircuits: list = field(default_factory=list)
    total_components: int = 0
    estimated_total_current_ma: float = 0.0
    estimated_total_cost_usd: float = 0.0
    power_rails_needed: list = field(default_factory=list)
    design_reasoning: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


# ── ESC Circuit Designer ───────────────────────────────────────────────────

def design_esc_circuit(
    motor_current_a: float = 10.0,
    battery_cells: int = 3,
    pwm_frequency_khz: float = 24.0,
) -> SubCircuit:
    """Design a complete ESC (Electronic Speed Control) circuit.

    Args:
        motor_current_a: Maximum current per motor phase (amps)
        battery_cells: Number of LiPo cells (3S=11.1V, 4S=14.8V, 6S=22.2V)
        pwm_frequency_khz: PWM switching frequency

    Returns complete ESC design with all components.
    """
    batt_voltage = battery_cells * 3.7  # nominal
    batt_max = battery_cells * 4.2  # fully charged

    # MOSFET selection: needs to handle 2x max current, Vds > 1.5x battery
    mosfet_vds_min = batt_max * 1.5
    mosfet_id_min = motor_current_a * 2  # safety margin

    # For <30V: use logic-level MOSFET; for >30V: need gate driver
    needs_gate_driver = batt_max > 20.0

    components = []

    # 1) High-side and low-side MOSFETs (half-bridge per phase, 3 phases)
    components.append({
        "part_number": "AO3400A" if batt_max < 20 else "IRFZ44N",
        "category": "mosfet",
        "role": "Low-side MOSFET (×3 per ESC)",
        "quantity": 3,
        "specs": {
            "Vds": "30V" if batt_max < 20 else "55V",
            "Id": "5.7A" if batt_max < 20 else "47A",
            "Rds_on": "26mΩ" if batt_max < 20 else "17.5mΩ",
        },
        "reasoning": f"Selected for {motor_current_a}A peak phase current at {batt_max}V battery. 2x safety margin.",
    })

    if needs_gate_driver:
        components.append({
            "part_number": "DRV8301",
            "category": "ic",
            "role": "3-Phase Gate Driver",
            "quantity": 1,
            "specs": {"voltage": "6-60V", "current": "1.7A peak drive"},
            "reasoning": "Needed because battery voltage >20V — cannot directly drive high-side MOSFETs from MCU.",
        })
    else:
        components.append({
            "part_number": "AO3401A",
            "category": "mosfet",
            "role": "High-side P-ch MOSFET (×3)",
            "quantity": 3,
            "specs": {"Vds": "-30V", "Id": "-4.2A"},
            "reasoning": "P-ch for high-side switching — gate driver not needed at <20V battery.",
        })

    # 2) Bootstrap capacitors (for gate driver)
    if needs_gate_driver:
        components.append({
            "part_number": "C_1UF_0603",
            "category": "capacitor",
            "role": "Bootstrap capacitor (×3)",
            "quantity": 3,
            "specs": {"value": "1µF", "voltage": "16V", "type": "ceramic X5R"},
            "reasoning": "Bootstrap caps maintain high-side gate drive voltage during switching.",
        })

    # 3) Current sensing
    components.append({
        "part_number": "ACS712_30A" if motor_current_a > 10 else "ACS712_5A",
        "category": "current_sensor",
        "role": "Phase current sensor (×1 or ×3)",
        "quantity": 1,
        "specs": {"current": "30A" if motor_current_a > 10 else "5A", "sensitivity": "66mV/A" if motor_current_a > 10 else "185mV/A"},
        "reasoning": "Current sensing for overcurrent protection and FOC (Field Oriented Control).",
    })

    # 4) Power decoupling
    components.append({
        "part_number": "C_100UF_1210",
        "category": "capacitor",
        "role": "Bulk decoupling (input)",
        "quantity": 2,
        "specs": {"value": "100µF", "voltage": "35V", "type": "ceramic"},
        "reasoning": "Bulk capacitance to absorb regenerative braking energy and smooth battery voltage.",
    })

    components.append({
        "part_number": "C_100NF_0402",
        "category": "capacitor",
        "role": "High-frequency decoupling (×6)",
        "quantity": 6,
        "specs": {"value": "100nF", "voltage": "50V", "type": "ceramic"},
        "reasoning": "One per MOSFET — suppresses high-frequency switching noise.",
    })

    # 5) Flyback diodes (for inductive kickback)
    components.append({
        "part_number": "SS34",
        "category": "diode",
        "role": "Flyback/Schottky diode (×6)",
        "quantity": 6,
        "specs": {"V": "40V", "I": "3A", "type": "Schottky"},
        "reasoning": "Protects MOSFETs from motor inductive kickback during PWM switching.",
    })

    # 6) Gate resistors
    components.append({
        "part_number": "R_10R_0402",
        "category": "resistor",
        "role": "Gate resistor (×6)",
        "quantity": 6,
        "specs": {"value": "10Ω", "power": "0.0625W"},
        "reasoning": "Limits gate inrush current and reduces EMI from fast switching edges.",
    })

    # 7) Voltage divider for battery monitoring
    components.append({
        "part_number": "R_10K_0402",
        "category": "resistor",
        "role": "Battery voltage divider (×2)",
        "quantity": 2,
        "specs": {"values": "10kΩ + 2.2kΩ", "ratio": "~5.5:1"},
        "reasoning": f"Divides {batt_max}V battery to safe ADC range (<3.3V) for MCU monitoring.",
    })

    return SubCircuit(
        name="ESC (Electronic Speed Control)",
        description=f"3-phase brushless motor driver for {motor_current_a}A at {batt_max}V ({battery_cells}S LiPo)",
        components=components,
        design_notes=[
            f"Switching frequency: {pwm_frequency_khz}kHz",
            f"Battery: {battery_cells}S LiPo ({batt_voltage}V nominal, {batt_max}V max)",
            f"Peak phase current: {motor_current_a}A",
            "Add NTC thermistor for thermal protection",
            "Consider TVS diode on battery input for voltage spikes",
            "Separate power and signal grounds, single-point connection",
        ],
        estimated_current_ma=motor_current_a * 1000 * 3,  # 3 phases
        estimated_cost_usd=sum(c.get("quantity", 1) * 0.5 for c in components),
    )


# ── Power Supply Designer ──────────────────────────────────────────────────

def design_power_supply(
    input_voltage: float = 12.0,
    output_voltage: float = 5.0,
    output_current_a: float = 2.0,
    topology: str = "auto",
) -> SubCircuit:
    """Design a complete power supply circuit.

    Auto-selects topology (buck, boost, LDO) based on requirements.
    """
    components = []
    design_notes = []

    # Auto-select topology
    if topology == "auto":
        if input_voltage > output_voltage + 1.0:
            topology = "buck"
            design_notes.append(f"Buck converter selected: {input_voltage}V → {output_voltage}V (step-down)")
        elif input_voltage < output_voltage:
            topology = "boost"
            design_notes.append(f"Boost converter selected: {input_voltage}V → {output_voltage}V (step-up)")
        else:
            topology = "ldo"
            design_notes.append(f"LDO selected: {input_voltage}V → {output_voltage}V (close dropout)")

    if topology == "buck":
        # Buck converter IC
        components.append({
            "part_number": "MP2307DN",
            "category": "regulator",
            "role": "Buck converter IC",
            "quantity": 1,
            "specs": {"input": "4.75-23V", "output": "0.925-20V", "current": "3A", "frequency": "1.2MHz"},
            "reasoning": f"Efficient buck converter: {input_voltage}V → {output_voltage}V @ {output_current_a}A",
        })

        # Inductor
        inductance_uh = ((input_voltage - output_voltage) * output_voltage) / (input_voltage * 0.3 * output_current_a * 1.2e6) * 1e6
        inductance_uh = max(1.0, min(22.0, inductance_uh))  # clamp to practical range
        components.append({
            "part_number": f"L_{inductance_uh:.0f}UH",
            "category": "inductor",
            "role": "Buck inductor",
            "quantity": 1,
            "specs": {"inductance": f"{inductance_uh:.1f}µH", "current": f"{output_current_a * 1.5:.1f}A", "type": "shielded"},
            "reasoning": f"Calculated for 30% ripple current at 1.2MHz switching.",
        })

        # Input capacitor
        components.append({
            "part_number": "C_10UF_0805",
            "category": "capacitor",
            "role": "Input capacitor",
            "quantity": 2,
            "specs": {"value": "10µF", "voltage": "25V", "type": "ceramic X5R"},
            "reasoning": "Input filtering and energy storage for load transients.",
        })

        # Output capacitor
        components.append({
            "part_number": "C_22UF_1206",
            "category": "capacitor",
            "role": "Output capacitor",
            "quantity": 2,
            "specs": {"value": "22µF", "voltage": "10V", "type": "ceramic X5R"},
            "reasoning": "Output voltage ripple reduction and transient response.",
        })

        # Feedback resistors
        v_ref = 0.925  # MP2307 reference voltage
        r2 = 10.0  # kΩ
        r1 = r2 * (output_voltage / v_ref - 1)
        components.append({
            "part_number": f"R_{r1:.1f}K_0402",
            "category": "resistor",
            "role": "Feedback R1 (top)",
            "quantity": 1,
            "specs": {"value": f"{r1:.1f}kΩ", "purpose": f"sets output to {output_voltage}V"},
            "reasoning": f"Feedback divider: Vout = {v_ref}V × (1 + R1/R2) = {output_voltage}V",
        })
        components.append({
            "part_number": f"R_{r2:.0f}K_0402",
            "category": "resistor",
            "role": "Feedback R2 (bottom)",
            "quantity": 1,
            "specs": {"value": f"{r2:.0f}kΩ"},
            "reasoning": "Feedback divider bottom resistor.",
        })

        # Bootstrap cap
        components.append({
            "part_number": "C_100NF_0402",
            "category": "capacitor",
            "role": "Bootstrap capacitor",
            "quantity": 1,
            "specs": {"value": "100nF", "voltage": "16V"},
            "reasoning": "Bootstrap for high-side MOSFET gate drive.",
        })

        # Schottky diode
        components.append({
            "part_number": "SS34",
            "category": "diode",
            "role": "Freewheeling diode",
            "quantity": 1,
            "specs": {"V": "40V", "I": "3A", "type": "Schottky"},
            "reasoning": "Provides current path for inductor when high-side switch is off.",
        })

    elif topology == "ldo":
        # LDO regulator
        dropout = input_voltage - output_voltage
        power_dissipation = dropout * output_current_a

        components.append({
            "part_number": "AMS1117-3.3" if abs(output_voltage - 3.3) < 0.1 else "LM7805",
            "category": "regulator",
            "role": "LDO regulator",
            "quantity": 1,
            "specs": {"input": f"{input_voltage}V", "output": f"{output_voltage}V", "current": "1A", "dropout": f"{dropout:.1f}V"},
            "reasoning": f"LDO: simple, low noise. Power dissipation: {power_dissipation:.1f}W.",
        })

        if power_dissipation > 0.5:
            design_notes.append(f"⚠ {power_dissipation:.1f}W dissipation — consider heatsink or switch to buck converter")

        components.append({
            "part_number": "C_10UF_0805",
            "category": "capacitor",
            "role": "Input capacitor",
            "quantity": 1,
            "specs": {"value": "10µF", "voltage": "25V"},
            "reasoning": "Input bypass for stability and transient response.",
        })
        components.append({
            "part_number": "C_100NF_0402",
            "category": "capacitor",
            "role": "Output capacitor",
            "quantity": 1,
            "specs": {"value": "100nF", "voltage": "16V"},
            "reasoning": "Output bypass for noise reduction.",
        })

    return SubCircuit(
        name=f"Power Supply ({topology.upper()})",
        description=f"{input_voltage}V → {output_voltage}V @ {output_current_a}A",
        components=components,
        design_notes=design_notes + [
            f"Input: {input_voltage}V",
            f"Output: {output_voltage}V @ {output_current_a}A max",
            f"Efficiency: {'~90%' if topology == 'buck' else '~60%' if topology == 'ldo' else '~85%'}",
        ],
        estimated_current_ma=output_current_a * 1000,
        estimated_cost_usd=sum(c.get("quantity", 1) * 0.3 for c in components),
    )


# ── Motor Driver Designer ──────────────────────────────────────────────────

def design_motor_driver(
    motor_voltage: float = 12.0,
    motor_current_a: float = 2.0,
    bidirectional: bool = True,
    control_type: str = "pwm",  # pwm, dir/pwm, or step/dir
) -> SubCircuit:
    """Design a DC motor driver circuit."""
    components = []

    if bidirectional:
        # H-bridge driver
        components.append({
            "part_number": "DRV8833",
            "category": "motor_driver",
            "role": "Dual H-Bridge Motor Driver",
            "quantity": 1,
            "specs": {"voltage": "2.7-10.8V", "current": "1.5A per bridge"},
            "reasoning": f"H-bridge for bidirectional control. Handles {motor_current_a}A per channel.",
        })

        # If voltage > 10.8V, use external MOSFETs
        if motor_voltage > 10.8:
            components[0] = {
                "part_number": "L298N",
                "category": "motor_driver",
                "role": "Dual Full-Bridge Driver (external MOSFETs)",
                "quantity": 1,
                "specs": {"voltage": "4.5-46V", "current": "2A per bridge"},
                "reasoning": f"L298N supports {motor_voltage}V — DRV8833 limited to 10.8V.",
            }

        # Bootstrap/decoupling
        components.append({
            "part_number": "C_100NF_0402",
            "category": "capacitor",
            "role": "Motor decoupling (×2)",
            "quantity": 2,
            "specs": {"value": "100nF", "voltage": "50V"},
            "reasoning": "Suppresses motor brush noise that can couple into logic supply.",
        })

        components.append({
            "part_number": "C_100UF_1210",
            "category": "capacitor",
            "role": "Motor power bulk cap",
            "quantity": 1,
            "specs": {"value": "100µF", "voltage": "25V"},
            "reasoning": "Bulk capacitance for motor startup current spikes.",
        })

        # Flyback diodes (if not integrated)
        components.append({
            "part_number": "SS34",
            "category": "diode",
            "role": "Flyback diode (×4)",
            "quantity": 4,
            "specs": {"V": "40V", "I": "3A"},
            "reasoning": "Protects from motor inductive kickback during PWM switching.",
        })

        # Current sense resistor
        components.append({
            "part_number": "R_0.1R_1206",
            "category": "resistor",
            "role": "Current sense resistor",
            "quantity": 1,
            "specs": {"value": "0.1Ω", "power": "0.25W", "purpose": "motor current monitoring"},
            "reasoning": f"At {motor_current_a}A, drops {motor_current_a * 0.1:.2f}V — readable by ADC.",
        })

    else:
        # Single direction: simple MOSFET switch
        components.append({
            "part_number": "IRLZ44N",
            "category": "mosfet",
            "role": "N-ch MOSFET switch",
            "quantity": 1,
            "specs": {"Vds": "55V", "Id": "47A", "Rds_on": "22mΩ"},
            "reasoning": f"Logic-level MOSFET for PWM motor control at {motor_voltage}V/{motor_current_a}A.",
        })

        components.append({
            "part_number": "R_10K_0402",
            "category": "resistor",
            "role": "Gate pull-down",
            "quantity": 1,
            "specs": {"value": "10kΩ"},
            "reasoning": "Ensures MOSFET off when MCU pin is floating (during reset).",
        })

        components.append({
            "part_number": "SS34",
            "category": "diode",
            "role": "Flyback diode",
            "quantity": 1,
            "specs": {"V": "40V", "I": "3A"},
            "reasoning": "Protects from motor inductive kickback.",
        })

    return SubCircuit(
        name=f"{'H-Bridge' if bidirectional else 'Single'} Motor Driver",
        description=f"{'Bidirectional' if bidirectional else 'Unidirectional'} DC motor driver: {motor_voltage}V @ {motor_current_a}A",
        components=components,
        design_notes=[
            f"Motor voltage: {motor_voltage}V",
            f"Max current: {motor_current_a}A",
            f"Control: {control_type}",
            "Add flyback diodes if not integrated in driver IC",
            "Consider current limiting for startup inrush",
            "Separate motor and logic power supplies (common GND)",
        ],
        estimated_current_ma=motor_current_a * 1000,
        estimated_cost_usd=sum(c.get("quantity", 1) * 0.4 for c in components),
    )


# ── Sensor Interface Designer ──────────────────────────────────────────────

def design_sensor_interface(
    sensor_type: str = "imu",
    interface: str = "i2c",
    voltage: float = 3.3,
) -> SubCircuit:
    """Design a sensor interface with proper decoupling and protection."""
    components = []

    # Sensor-specific configuration
    sensor_configs = {
        "imu": {
            "part": "ICM-42688-P",
            "role": "6-axis IMU",
            "current_ma": 0.5,
            "notes": "High-precision IMU for motion tracking",
        },
        "barometer": {
            "part": "BMP390",
            "role": "Barometric pressure sensor",
            "current_ma": 3.0,
            "notes": "Altitude estimation, weather sensing",
        },
        "gps": {
            "part": "NEO-M8N",
            "role": "GNSS receiver",
            "current_ma": 40.0,
            "notes": "GPS/GLONASS/Galileo for positioning",
        },
        "magnetometer": {
            "part": "HMC5883L",
            "role": "3-axis magnetometer",
            "current_ma": 0.1,
            "notes": "Compass heading, metal detection",
        },
        "temperature": {
            "part": "DS18B20",
            "role": "Digital temperature sensor",
            "current_ma": 1.0,
            "notes": "Temperature monitoring, thermal protection",
        },
    }

    config = sensor_configs.get(sensor_type, sensor_configs["imu"])

    components.append({
        "part_number": config["part"],
        "category": "sensor",
        "role": config["role"],
        "quantity": 1,
        "specs": {"interface": interface.upper(), "voltage": f"{voltage}V", "current": f"{config['current_ma']}mA"},
        "reasoning": config["notes"],
    })

    # Decoupling (always needed)
    components.append({
        "part_number": "C_100NF_0402",
        "category": "capacitor",
        "role": "Sensor decoupling",
        "quantity": 1,
        "specs": {"value": "100nF", "voltage": "10V"},
        "reasoning": "High-frequency decoupling near sensor VDD pin.",
    })

    # I2C pull-ups (if I2C interface)
    if interface == "i2c":
        components.append({
            "part_number": "R_4.7K_0402",
            "category": "resistor",
            "role": "I2C pull-up (×2 for SDA/SCL)",
            "quantity": 2,
            "specs": {"value": "4.7kΩ"},
            "reasoning": "I2C requires pull-ups. 4.7kΩ is standard for 100kHz, use 2.2kΩ for 400kHz.",
        })

    # ESD protection
    components.append({
        "part_number": "ESD5V0D3",
        "category": "diode",
        "role": "ESD protection",
        "quantity": 1,
        "specs": {"voltage": "5V", "capacitance": "1pF"},
        "reasoning": "Protects sensor from ESD events on connector/cable.",
    })

    # Bulk decoupling
    components.append({
        "part_number": "C_10UF_0603",
        "category": "capacitor",
        "role": "Bulk decoupling",
        "quantity": 1,
        "specs": {"value": "10µF", "voltage": "10V"},
        "reasoning": "Bulk capacitance for sensor during TX/RX bursts.",
    })

    return SubCircuit(
        name=f"Sensor Interface ({sensor_type.upper()})",
        description=f"{config['role']} with {interface.upper()} interface @ {voltage}V",
        components=components,
        design_notes=[
            f"Sensor: {config['part']}",
            f"Interface: {interface.upper()} @ {voltage}V",
            "Place decoupling caps within 5mm of sensor pins",
            "Keep I2C traces short (<10cm) for signal integrity",
            "Consider I2C address conflicts with multiple sensors on same bus",
        ],
        estimated_current_ma=config["current_ma"],
        estimated_cost_usd=sum(c.get("quantity", 1) * 0.2 for c in components),
    )


# ── Complete Circuit Designer ──────────────────────────────────────────────

def design_complete_circuit(prompt: str) -> Optional[CircuitDesign]:
    """Parse a natural language prompt and design a complete circuit.

    This is the main entry point — it figures out what kind of circuit
    the user wants and delegates to the appropriate sub-circuit designer.
    """
    lower = prompt.lower()

    # Detect what kind of circuit
    if any(kw in lower for kw in ["esc", "motor controller", "brushless", "bldc", "drone motor"]):
        # ESC circuit
        current = 10.0
        cells = 3

        # Extract current from prompt
        m = re.search(r'(\d+)\s*[Aa]', prompt)
        if m:
            current = float(m.group(1))

        # Extract battery cells
        m = re.search(r'(\d+)S', prompt)
        if m:
            cells = int(m.group(1))

        esc = design_esc_circuit(motor_current_a=current, battery_cells=cells)

        return CircuitDesign(
            title=f"ESC Design ({current}A, {cells}S LiPo)",
            subcircuits=[esc],
            total_components=len(esc.components),
            estimated_total_current_ma=esc.estimated_current_ma,
            estimated_total_cost_usd=esc.estimated_cost_usd,
            power_rails_needed=[
                {"name": "VBAT", "voltage": f"{cells * 3.7}V nominal"},
                {"name": "VCC_5V", "voltage": "5V (BEC output)"},
                {"name": "VCC_3V3", "voltage": "3.3V (MCU supply)"},
            ],
            design_reasoning=[
                f"ESC for {current}A brushless motor on {cells}S LiPo battery",
                "3-phase topology with 6 MOSFETs total",
                "Gate driver needed for high-side switching",
                "Current sensing for FOC or overcurrent protection",
            ],
        )

    elif any(kw in lower for kw in ["power supply", "psu", "buck", "boost", "regulator", "charger"]):
        # Power supply
        in_v = 12.0
        out_v = 5.0
        out_a = 2.0

        # Extract voltages
        voltages = re.findall(r'(\d+(?:\.\d+)?)\s*[Vv]', prompt)
        if len(voltages) >= 2:
            in_v = float(voltages[0])
            out_v = float(voltages[1])
        elif len(voltages) == 1:
            out_v = float(voltages[0])

        # Extract current
        m = re.search(r'(\d+(?:\.\d+)?)\s*[Aa]', prompt)
        if m:
            out_a = float(m.group(1))

        psu = design_power_supply(input_voltage=in_v, output_voltage=out_v, output_current_a=out_a)

        return CircuitDesign(
            title=f"Power Supply ({in_v}V → {out_v}V @ {out_a}A)",
            subcircuits=[psu],
            total_components=len(psu.components),
            estimated_total_current_ma=psu.estimated_current_ma,
            estimated_total_cost_usd=psu.estimated_cost_usd,
            power_rails_needed=[
                {"name": f"VIN", "voltage": f"{in_v}V"},
                {"name": f"VCC_{out_v:.0f}V", "voltage": f"{out_v}V"},
            ],
            design_reasoning=[
                f"{psu.name} topology selected for {in_v}V → {out_v}V conversion",
                f"Output current: {out_a}A",
                f"Estimated efficiency: {'~90%' if psu.name.startswith('Buck') else '~60%'}",
            ],
        )

    elif any(kw in lower for kw in ["motor driver", "dc motor", "stepper", "servo"]):
        # Motor driver
        voltage = 12.0
        current = 2.0
        bidirectional = "একদিক" not in lower and "single" not in lower

        m = re.search(r'(\d+)\s*[Vv]', prompt)
        if m:
            voltage = float(m.group(1))

        m = re.search(r'(\d+)\s*[Aa]', prompt)
        if m:
            current = float(m.group(1))

        driver = design_motor_driver(
            motor_voltage=voltage,
            motor_current_a=current,
            bidirectional=bidirectional,
        )

        return CircuitDesign(
            title=f"Motor Driver ({voltage}V @ {current}A)",
            subcircuits=[driver],
            total_components=len(driver.components),
            estimated_total_current_ma=driver.estimated_current_ma,
            estimated_total_cost_usd=driver.estimated_cost_usd,
            power_rails_needed=[
                {"name": "VMOTOR", "voltage": f"{voltage}V"},
                {"name": "VCC_3V3", "voltage": "3.3V (logic)"},
            ],
            design_reasoning=[
                f"{'H-bridge' if bidirectional else 'Single MOSFET'} for {'bidirectional' if bidirectional else 'unidirectional'} control",
                f"Motor: {voltage}V @ {current}A",
                "Flyback diodes protect from inductive kickback",
                "Current sense for overcurrent protection",
            ],
        )

    elif any(kw in lower for kw in ["sensor", "imu", "barometer", "gps", "magnetometer"]):
        # Sensor interface
        sensor_type = "imu"
        for s in ["barometer", "gps", "magnetometer", "temperature"]:
            if s in lower:
                sensor_type = s
                break

        interface = "i2c"
        if "spi" in lower:
            interface = "spi"

        sensor = design_sensor_interface(sensor_type=sensor_type, interface=interface)

        return CircuitDesign(
            title=f"Sensor Interface ({sensor_type.upper()})",
            subcircuits=[sensor],
            total_components=len(sensor.components),
            estimated_total_current_ma=sensor.estimated_current_ma,
            estimated_total_cost_usd=sensor.estimated_cost_usd,
            power_rails_needed=[
                {"name": "VCC_3V3", "voltage": "3.3V"},
            ],
            design_reasoning=[
                f"{sensor_type.upper()} sensor with {interface.upper()} interface",
                "Proper decoupling for clean readings",
                "ESD protection for robustness",
            ],
        )

    return None


# ── Robotics Subcircuit Designers ──────────────────────────────────────────

def design_stepper_driver(
    motor_current_a: float = 1.5,
    motor_voltage: float = 12.0,
    microsteps: int = 16,
    stealthchop: bool = True,
) -> SubCircuit:
    """Design a stepper motor driver circuit with current control."""
    components = []

    # Driver IC selection
    if stealthchop and motor_current_a <= 2.0:
        driver = "TMC2209"
        specs = {"voltage": "4.75-29V", "current": "2A RMS", "microsteps": "256", "features": "StealthChop2+StallGuard4"}
        reasoning = "Silent stepper driver with sensorless homing — ideal for 3D printers/CNC."
    elif motor_current_a <= 3.5:
        driver = "A4988"
        specs = {"voltage": "8-35V", "current": "2A", "microsteps": "16", "features": "fixed off-time PWM"}
        reasoning = "Industry-standard stepper driver, 35V/2A, 16 microsteps."
    else:
        driver = "TB6600"
        specs = {"voltage": "9-42V", "current": "4.5A", "microsteps": "32", "features": "optocoupler isolation"}
        reasoning = "High-current stepper driver for NEMA23+ motors."

    components.append({
        "part_number": driver,
        "category": "motor_driver",
        "role": "Stepper motor driver",
        "quantity": 1,
        "specs": specs,
        "reasoning": reasoning,
    })

    # Enable pin pull-up
    components.append({
        "part_number": "R_10K_0402",
        "category": "resistor",
        "role": "Enable pull-up (EN pin)",
        "quantity": 1,
        "specs": {"value": "10kΩ"},
        "reasoning": "Pulls EN high to disable driver during MCU reset.",
    })

    # Current sense resistors (external for A4988/TB6600)
    if driver != "TMC2209":
        r_sense = 0.1 / motor_current_a
        components.append({
            "part_number": f"R_{r_sense:.3f}R_1206",
            "category": "resistor",
            "role": "Current sense resistor",
            "quantity": 2,
            "specs": {"value": f"{r_sense:.3f}Ω", "power": "0.5W"},
            "reasoning": f"Sets motor current to {motor_current_a}A. Rs = Vref / (8 × Ichg).",
        })

    # Microstep selection resistors
    ms_patterns = {1: ("0", "0"), 2: ("1", "0"), 4: ("0", "1"), 8: ("1", "1"), 16: ("0", "0")}
    if microsteps <= 8 and driver in ("A4988",):
        ms1, ms2 = ms_patterns.get(microsteps, ("0", "0"))
        components.append({
            "part_number": "R_10K_0402",
            "category": "resistor",
            "role": f"MS1 pull-{'up' if ms1 == '1' else 'down'}",
            "quantity": 1,
            "specs": {"value": "10kΩ"},
            "reasoning": f"Sets microstep mode to 1/{microsteps}.",
        })
        components.append({
            "part_number": "R_10K_0402",
            "category": "resistor",
            "role": f"MS2 pull-{'up' if ms2 == '1' else 'down'}",
            "quantity": 1,
            "specs": {"value": "10kΩ"},
            "reasoning": f"Sets microstep mode to 1/{microsteps}.",
        })

    # Decoupling
    components.append({
        "part_number": "C_100NF_0402",
        "category": "capacitor",
        "role": "Logic decoupling",
        "quantity": 2,
        "specs": {"value": "100nF", "voltage": "50V"},
        "reasoning": "High-frequency decoupling near driver VDD/VMOT pins.",
    })

    components.append({
        "part_number": "C_47UF_1210",
        "category": "capacitor",
        "role": "Bulk motor decoupling",
        "quantity": 1,
        "specs": {"value": "47µF", "voltage": "50V", "type": "electrolytic"},
        "reasoning": "Bulk capacitance for motor current draw during microsteps.",
    })

    # Flyback protection
    components.append({
        "part_number": "SS34",
        "category": "diode",
        "role": "Flyback diode (×4)",
        "quantity": 4,
        "specs": {"V": "40V", "I": "3A", "type": "Schottky"},
        "reasoning": "Protects driver from back-EMF from motor windings.",
    })

    return SubCircuit(
        name=f"Stepper Driver ({driver})",
        description=f"Stepper motor driver: {motor_voltage}V @ {motor_current_a}A, 1/{microsteps} microsteps",
        components=components,
        design_notes=[
            f"Driver: {driver}, current: {motor_current_a}A, microsteps: 1/{microsteps}",
            "Keep STEP/DIR traces short and away from motor wires",
            "Add TVS diode on motor output for overvoltage protection",
            "Use 4-layer PCB: motor power on inner layer, signals on top",
            "Consider heatsink for driver if current > 1.5A continuous",
            "Separate motor ground and logic ground, join at single point",
        ],
        estimated_current_ma=motor_current_a * 1000,
        estimated_cost_usd=sum(c.get("quantity", 1) * 0.5 for c in components),
    )


def design_servo_circuit(
    servo_count: int = 1,
    servo_type: str = "standard",  # standard, micro, high_torque, continuous
    voltage: float = 5.0,
) -> SubCircuit:
    """Design a servo motor circuit with PWM generation and power distribution."""
    components = []

    # Servo power specs
    power_specs = {
        "standard": {"current_ma": 500, "torque": "4-6 kg·cm", "speed": "0.18s/60°"},
        "micro": {"current_ma": 200, "torque": "0.5-1 kg·cm", "speed": "0.10s/60°"},
        "high_torque": {"current_ma": 2000, "torque": "20-30 kg·cm", "speed": "0.20s/60°"},
        "continuous": {"current_ma": 500, "torque": "continuous rotation", "speed": "0-60 RPM"},
    }
    specs = power_specs.get(servo_type, power_specs["standard"])
    total_ma = specs["current_ma"] * servo_count

    # Servos themselves (user-provided, but listed for BOM clarity)
    components.append({
        "part_number": f"Servo_{servo_type}_SG90" if servo_type == "micro" else f"Servo_{servo_type}_MG996R",
        "category": "other",
        "role": f"Servo motor ({servo_type}) ×{servo_count}",
        "quantity": servo_count,
        "specs": {
            "type": servo_type,
            "torque": specs["torque"],
            "speed": specs["speed"],
            "current": f"{specs['current_ma']}mA each",
        },
        "reasoning": f"{servo_type.capitalize()} servo for precise angular positioning.",
    })

    # External BEC / regulator if total current > 1A (USB limit)
    if total_ma > 1000:
        components.append({
            "part_number": "LM2596" if total_ma > 3000 else "AMS1117-5.0",
            "category": "regulator",
            "role": "Servo BEC (battery eliminator circuit)",
            "quantity": 1,
            "specs": {
                "input": "7-28V" if total_ma > 3000 else "6.5-12V",
                "output": "5V",
                "current": f"{total_ma / 1000:.1f}A",
            },
            "reasoning": f"Total servo current: {total_ma}mA — external regulator needed.",
        })

    # Bulk decoupling for servos
    cap_uf = max(100, int(total_ma / 10))  # ~100µF per amp
    components.append({
        "part_number": f"C_{cap_uf}UF_1210",
        "category": "capacitor",
        "role": "Servo power bulk cap",
        "quantity": 1,
        "specs": {"value": f"{cap_uf}µF", "voltage": "16V", "type": "electrolytic"},
        "reasoning": f"Bulk capacitance for {servo_count} servo(s) — absorbs current spikes during load changes.",
    })

    # per-servo decoupling
    components.append({
        "part_number": "C_100NF_0402",
        "category": "capacitor",
        "role": f"Per-servo decoupling (×{servo_count})",
        "quantity": servo_count,
        "specs": {"value": "100nF", "voltage": "25V"},
        "reasoning": "High-frequency bypass near each servo connector.",
    })

    # Signal filtering resistors
    components.append({
        "part_number": "R_470R_0402",
        "category": "resistor",
        "role": f"PWM signal resistor (×{servo_count})",
        "quantity": servo_count,
        "specs": {"value": "470Ω"},
        "reasoning": "Series resistor on PWM line filters ringing from long servo wires.",
    })

    # TVS diode on power rail
    components.append({
        "part_number": "SMBJ5.0A",
        "category": "diode",
        "role": "TVS on servo power rail",
        "quantity": 1,
        "specs": {"voltage": "5V", "power": "600W"},
        "reasoning": "Protects servos and MCU from voltage spikes on power rail.",
    })

    return SubCircuit(
        name=f"Servo Controller ({servo_count}× {servo_type})",
        description=f"{servo_count} × {servo_type} servo(s) at {voltage}V ({total_ma}mA total)",
        components=components,
        design_notes=[
            f"Servos: {servo_count}× {servo_type} @ {voltage}V ({total_ma}mA peak total)",
            "Use separate servo power — never power servos from MCU 5V pin",
            "PWM frequency: 50Hz (standard), pulse 500-2500µs",
            "Add 470µF cap per servo if running multiple from one BEC",
            "Keep servo signal wires twisted with ground return",
            "Consider servo multiplexer (PCA9685) for >6 servos",
        ],
        estimated_current_ma=total_ma,
        estimated_cost_usd=sum(c.get("quantity", 1) * 0.5 for c in components),
    )


def design_encoder_interface(
    encoder_type: str = "quadrature",  # quadrature, absolute, magnetic
    resolution_cpr: int = 1024,
    voltage: float = 3.3,
) -> SubCircuit:
    """Design an encoder interface circuit with filtering and pull-ups."""
    components = []

    if encoder_type == "quadrature":
        # Quadrature encoder (common for DC motors)
        components.append({
            "part_number": "Generic_Quadrature_Encoder",
            "category": "sensor",
            "role": "Quadrature incremental encoder",
            "quantity": 1,
            "specs": {"type": "optical/magnetic", "cpr": resolution_cpr, "channels": "A, B, Index"},
            "reasoning": f"Incremental encoder: {resolution_cpr} CPR, channels A+B+Index for position/speed.",
        })

        # Schmitt trigger for clean edges
        components.append({
            "part_number": "SN74HC14",
            "category": "ic",
            "role": "Schmitt trigger buffer (×3)",
            "quantity": 1,
            "specs": {"type": "hex inverting", "voltage": "2-6V"},
            "reasoning": "Shapes encoder quadrature edges — critical for accurate counting at high RPM.",
        })

        # Pull-up resistors on encoder lines
        components.append({
            "part_number": "R_10K_0402",
            "category": "resistor",
            "role": "Encoder pull-up resistors (×3)",
            "quantity": 3,
            "specs": {"value": "10kΩ"},
            "reasoning": "Pull-ups on A/B/Index lines. 10kΩ for <2m cable; use 4.7kΩ for longer runs.",
        })

        # RC filter on each channel
        components.append({
            "part_number": "C_100PF_0402",
            "category": "capacitor",
            "role": "Encoder noise filter (×3)",
            "quantity": 3,
            "specs": {"value": "100pF", "voltage": "50V", "type": "C0G"},
            "reasoning": "100pF + 10kΩ creates ~160kHz low-pass filter for encoder noise rejection.",
        })

    elif encoder_type == "absolute":
        # Absolute encoder (SPI / SSI interface)
        components.append({
            "part_number": "AS5048A",
            "category": "sensor",
            "role": "Absolute magnetic encoder",
            "quantity": 1,
            "specs": {"type": "magnetic, SPI", "resolution": "14-bit", "interface": "SPI"},
            "reasoning": f"Absolute encoder, 14-bit (16384 positions), SPI output — no homing needed.",
        })

        # Decoupling + filter cap for AS5048A
        components.append({
            "part_number": "C_100NF_0402",
            "category": "capacitor",
            "role": "Encoder decoupling",
            "quantity": 2,
            "specs": {"value": "100nF", "voltage": "10V"},
            "reasoning": "Decoupling for encoder IC (analog + digital pins).",
        })

    elif encoder_type == "magnetic":
        # Magnetic encoder (I2C)
        components.append({
            "part_number": "MT6701",
            "category": "sensor",
            "role": "Magnetic encoder (I2C)",
            "quantity": 1,
            "specs": {"type": "magnetic, I2C", "resolution": "14-bit", "interface": "I2C"},
            "reasoning": "Magnetic encoder, 14-bit, I2C interface — compact and robust to dust/vibration.",
        })

        # I2C pull-ups
        components.append({
            "part_number": "R_4.7K_0402",
            "category": "resistor",
            "role": "I2C pull-up resistors (×2)",
            "quantity": 2,
            "specs": {"value": "4.7kΩ"},
            "reasoning": "Standard I2C pull-ups for 100kHz bus.",
        })

        components.append({
            "part_number": "C_100NF_0402",
            "category": "capacitor",
            "role": "Encoder decoupling",
            "quantity": 1,
            "specs": {"value": "100nF", "voltage": "10V"},
            "reasoning": "Decoupling for encoder IC.",
        })

    # ESD protection on encoder connector
    components.append({
        "part_number": "ESD5V0D3",
        "category": "diode",
        "role": f"ESD protection on encoder lines (×{3 if encoder_type == 'quadrature' else 4})",
        "quantity": 3 if encoder_type == "quadrature" else 4,
        "specs": {"voltage": "5V", "capacitance": "1pF"},
        "reasoning": "Protects encoder inputs from ESD on external cable.",
    })

    return SubCircuit(
        name=f"Encoder Interface ({encoder_type.upper()})",
        description=f"{encoder_type} encoder interface: {resolution_cpr} CPR, {voltage}V logic",
        components=components,
        design_notes=[
            f"Type: {encoder_type}, resolution: {resolution_cpr} CPR",
            "Use twisted-pair for encoder signals + shield for >1m cable",
            "Keep encoder lines away from motor PWM traces",
            "Schmitt trigger input essential for reliable edge detection",
            "Consider differential RS-422 encoder for long cables (>5m)",
        ],
        estimated_current_ma=10.0,
        estimated_cost_usd=sum(c.get("quantity", 1) * 0.3 for c in components),
    )


def design_power_distribution(
    battery_cells: int = 3,
    main_current_a: float = 30.0,
    rails: list = None,
) -> SubCircuit:
    """Design a power distribution board for multi-motor robots.

    rails: list of dicts with keys: name, voltage, current_a
    """
    if rails is None:
        rails = [
            {"name": "5V_SERVO", "voltage": 5.0, "current_a": 3.0},
            {"name": "3.3V_LOGIC", "voltage": 3.3, "current_a": 1.0},
            {"name": "12V_MOTOR", "voltage": 12.0, "current_a": 10.0},
        ]

    batt_voltage = battery_cells * 3.7
    batt_max = battery_cells * 4.2
    components = []

    # Main XT60 connector
    components.append({
        "part_number": "XT60PW",
        "category": "connector",
        "role": "Battery input connector",
        "quantity": 1,
        "specs": {"type": "XT60", "current": "60A continuous", "voltage": "60V max"},
        "reasoning": f"Industry-standard for LiPo battery connection. Rated for {batt_max}V / {main_current_a}A.",
    })

    # Main fuse
    fuse_a = main_current_a * 1.25
    components.append({
        "part_number": f"FUSE_{fuse_a:.0f}A_ATC",
        "category": "other",
        "role": "Main fuse (ATC blade)",
        "quantity": 1,
        "specs": {"current": f"{fuse_a:.0f}A", "type": "ATC blade", "voltage": "32V"},
        "reasoning": f"Main system fuse: {fuse_a:.0f}A (125% of max continuous current).",
    })

    # Main power switch
    components.append({
        "part_number": "SW_ROBOT_50A",
        "category": "other",
        "role": "Main power switch (high-current)",
        "quantity": 1,
        "specs": {"type": "anti-spark XT60 + switch", "current": "50A"},
        "reasoning": "High-current switch for safe power-up with anti-spark pre-charge circuit.",
    })

    # Anti-spark pre-charge (for capacitive inrush)
    components.append({
        "part_number": "R_100R_2512",
        "category": "resistor",
        "role": "Pre-charge resistor",
        "quantity": 1,
        "specs": {"value": "100Ω", "power": "2W", "purpose": "limiting capacitor inrush current"},
        "reasoning": "Limits inrush current to charge input caps before main switch closes.",
    })

    # Bulk capacitance at battery input
    components.append({
        "part_number": "C_1000UF_50V_ELECTRO",
        "category": "capacitor",
        "role": "Battery input bulk cap",
        "quantity": 2,
        "specs": {"value": "1000µF", "voltage": "50V", "type": "electrolytic low-ESR"},
        "reasoning": "Large bulk capacitance for motor transient current demands. 2000µF total.",
    })

    # TVS on battery input
    components.append({
        "part_number": "SMCJ24A",
        "category": "diode",
        "role": "Battery input TVS",
        "quantity": 1,
        "specs": {"voltage": "24V", "power": "1500W", "type": "bidirectional"},
        "reasoning": f"Protects downstream electronics from voltage spikes at {batt_max}V battery.",
    })

    # Voltage/current monitoring
    components.append({
        "part_number": "INA219",
        "category": "current_sensor",
        "role": "Battery monitor (current + voltage)",
        "quantity": 1,
        "specs": {"interface": "I2C", "voltage": "0-26V", "current": "±3.2A (with shunt)"},
        "reasoning": "I2C power monitor for battery voltage, current, and power consumption telemetry.",
    })

    # Each regulated rail
    for rail in rails:
        rail_v = rail["voltage"]
        rail_a = rail["current_a"]
        rail_name = rail["name"]
        rail_power = rail_v * rail_a

        # Regulator
        if rail_v >= batt_voltage - 1.0:
            # Close to battery: use buck converter
            reg_part = "MP2307DN" if rail_a <= 3.0 else "LM2596"
            components.append({
                "part_number": reg_part,
                "category": "regulator",
                "role": f"Buck converter: {batt_voltage}V → {rail_name} ({rail_v}V @ {rail_a}A)",
                "quantity": 1,
                "specs": {"input": f"{batt_voltage}V", "output": f"{rail_v}V", "current": f"{rail_a}A"},
                "reasoning": f"Efficient buck for {rail_name} rail — {rail_power:.0f}W.",
            })
        else:
            # Significant step-down: use buck
            reg_part = "MP2307DN" if rail_a <= 3.0 else "LM2596"
            components.append({
                "part_number": reg_part,
                "category": "regulator",
                "role": f"Buck converter: {batt_voltage}V → {rail_name} ({rail_v}V @ {rail_a}A)",
                "quantity": 1,
                "specs": {"input": f"{batt_voltage}V", "output": f"{rail_v}V", "current": f"{rail_a}A"},
                "reasoning": f"Efficient buck for {rail_name} rail — {rail_power:.0f}W.",
            })

        # Rail decoupling
        cap_val = int(max(10, rail_a * 100))  # 100µF per amp
        components.append({
            "part_number": f"C_{cap_val}UF_1210",
            "category": "capacitor",
            "role": f"{rail_name} output bulk cap",
            "quantity": 1,
            "specs": {"value": f"{cap_val}µF", "voltage": f"{max(10, int(rail_v * 1.5))}V", "type": "ceramic/electrolytic"},
            "reasoning": f"Output bulk capacitance for {rail_name} rail ({rail_a}A load).",
        })

        # Rail indicator LED
        components.append({
            "part_number": "LED_0805_GREEN",
            "category": "led",
            "role": f"{rail_name} power indicator",
            "quantity": 1,
            "specs": {"color": "green", "current": "2mA", "package": "0805"},
            "reasoning": f"Visual indicator that {rail_name} rail is powered.",
        })

        # Current-limiting resistor for LED
        r_val = max(470, int((rail_v - 2.0) / 0.002))
        components.append({
            "part_number": f"R_{r_val}R_0402",
            "category": "resistor",
            "role": f"{rail_name} LED current limit",
            "quantity": 1,
            "specs": {"value": f"{r_val}Ω", "power": "0.063W"},
            "reasoning": f"Limits LED current to ~2mA at {rail_v}V.",
        })

    return SubCircuit(
        name=f"Power Distribution ({battery_cells}S LiPo)",
        description=f"Power distribution board: {batt_voltage}V battery → {len(rails)} regulated rails, {main_current_a}A main",
        components=components,
        design_notes=[
            f"Battery: {battery_cells}S LiPo ({batt_voltage}V nominal, {batt_max}V max)",
            f"Main current: {main_current_a}A peak",
            "Use 4-layer PCB: top/bottom for signals, inner layers for power/GND planes",
            "Keep high-current traces >5mm width (2oz copper)",
            "Add fuse holder for easy replacement",
            "Consider separate power distribution for analog vs. digital circuits",
            "Use star-ground topology to avoid ground loops between motors and sensors",
        ],
        estimated_current_ma=main_current_a * 1000,
        estimated_cost_usd=sum(c.get("quantity", 1) * 0.6 for c in components),
    )


def design_diff_drive_robot(
    motor_current_a: float = 2.0,
    battery_cells: int = 3,
    has_imu: bool = True,
    has_encoders: bool = True,
    servo_count: int = 0,
    sensor_list: list = None,
) -> CircuitDesign:
    """Design a complete differential drive robot — combines all subcircuits."""
    if sensor_list is None:
        sensor_list = []

    batt_voltage = battery_cells * 3.7

    subcircuits = []
    total_components = []
    total_current_ma = 0.0
    total_cost_usd = 0.0

    # 1. Motor driver (H-bridge for 2 DC motors)
    motor = design_motor_driver(
        motor_voltage=batt_voltage,
        motor_current_a=motor_current_a,
        bidirectional=True,
        control_type="pwm",
    )
    motor.name = "Differential Drive (2× DC Motor)"
    motor.description = f"Dual H-bridge for 2 DC motors: {batt_voltage}V @ {motor_current_a}A each"
    subcircuits.append(motor)
    total_components.extend(motor.components)
    total_current_ma += motor.estimated_current_ma * 2
    total_cost_usd += motor.estimated_cost_usd

    # 2. Power distribution
    rails = [
        {"name": "5V_SERVO", "voltage": 5.0, "current_a": max(0.5, servo_count * 0.5)},
        {"name": "3.3V_LOGIC", "voltage": 3.3, "current_a": 1.0},
    ]
    pwr = design_power_distribution(
        battery_cells=battery_cells,
        main_current_a=motor_current_a * 2 + servo_count * 0.5 + 1.0,
        rails=rails,
    )
    subcircuits.append(pwr)
    total_components.extend(pwr.components)
    total_current_ma += pwr.estimated_current_ma
    total_cost_usd += pwr.estimated_cost_usd

    # 3. IMU interface
    if has_imu:
        imu = design_sensor_interface(sensor_type="imu", interface="i2c", voltage=3.3)
        subcircuits.append(imu)
        total_components.extend(imu.components)
        total_current_ma += imu.estimated_current_ma
        total_cost_usd += imu.estimated_cost_usd

    # 4. Encoder interface
    if has_encoders:
        enc = design_encoder_interface(encoder_type="quadrature", resolution_cpr=1024, voltage=3.3)
        subcircuits.append(enc)
        total_components.extend(enc.components)
        total_current_ma += enc.estimated_current_ma
        total_cost_usd += enc.estimated_cost_usd

    # 5. Servos
    if servo_count > 0:
        servo = design_servo_circuit(servo_count=servo_count, servo_type="standard", voltage=5.0)
        subcircuits.append(servo)
        total_components.extend(servo.components)
        total_current_ma += servo.estimated_current_ma
        total_cost_usd += servo.estimated_cost_usd

    # 6. Additional sensors
    for sensor_type in sensor_list:
        if sensor_type in ("sonar", "ultrasonic", "HC-SR04"):
            # Sonar sensor circuit (simple: trigger/echo + pull-ups)
            sonar = SubCircuit(
                name="Sonar Sensor",
                description="Ultrasonic distance sensor (HC-SR04)",
                components=[
                    {"part_number": "HC-SR04", "category": "sensor", "role": "Ultrasonic distance sensor", "quantity": 1,
                     "specs": {"range": "2-400cm", "voltage": "5V", "current": "15mA"}, "reasoning": "Low-cost obstacle detection."},
                    {"part_number": "R_10K_0402", "category": "resistor", "role": "ECHO pull-up to 5V", "quantity": 1,
                     "specs": {"value": "10kΩ"}, "reasoning": "Pull-up ECHO line to 5V for reliable pulse measurement."},
                ],
                estimated_current_ma=15,
            )
            subcircuits.append(sonar)
            total_components.extend(sonar.components)
            total_current_ma += sonar.estimated_current_ma
        elif sensor_type in ("tof", "VL53L1X"):
            tof = SubCircuit(
                name="ToF Sensor",
                description="Time-of-Flight distance sensor (VL53L1X)",
                components=[
                    {"part_number": "VL53L1X", "category": "sensor", "role": "ToF distance sensor", "quantity": 1,
                     "specs": {"range": "0-4m", "voltage": "3.3V", "interface": "I2C"}, "reasoning": "Precise distance sensing for obstacle avoidance."},
                    {"part_number": "R_4.7K_0402", "category": "resistor", "role": "I2C pull-ups (×2)", "quantity": 2,
                     "specs": {"value": "4.7kΩ"}, "reasoning": "I2C pull-ups for ToF sensor communication."},
                    {"part_number": "C_100NF_0402", "category": "capacitor", "role": "Decoupling", "quantity": 1,
                     "specs": {"value": "100nF", "voltage": "10V"}, "reasoning": "High-frequency decoupling."},
                ],
                estimated_current_ma=20,
            )
            subcircuits.append(tof)
            total_components.extend(tof.components)
            total_current_ma += tof.estimated_current_ma
        elif sensor_type in ("lidar", "LDS-01"):
            lidar = SubCircuit(
                name="Lidar Sensor",
                description="LIDAR distance sensor (LDS-01 / RPLIDAR)",
                components=[
                    {"part_number": "RPLIDAR_A1", "category": "sensor", "role": "360° LIDAR", "quantity": 1,
                     "specs": {"range": "0.15-12m", "voltage": "5V", "interface": "UART", "rate": "5.5Hz"},
                     "reasoning": "360-degree LIDAR for SLAM mapping."},
                    {"part_number": "C_100UF_1210", "category": "capacitor", "role": "LIDAR bulk decoupling", "quantity": 1,
                     "specs": {"value": "100µF", "voltage": "10V"}, "reasoning": "Bulk decoupling for LIDAR motor start-up current."},
                ],
                estimated_current_ma=500,
            )
            subcircuits.append(lidar)
            total_components.extend(lidar.components)
            total_current_ma += lidar.estimated_current_ma

    unique_pns = set()
    total_unique_components = 0
    for comp in total_components:
        pn = comp.get("part_number", "")
        if pn not in unique_pns:
            unique_pns.add(pn)
            total_unique_components += comp.get("quantity", 1)

    return CircuitDesign(
        title="Differential Drive Robot",
        subcircuits=subcircuits,
        total_components=total_unique_components,
        estimated_total_current_ma=total_current_ma,
        estimated_total_cost_usd=total_cost_usd,
        power_rails_needed=[
            {"name": "VBAT", "voltage": f"{batt_voltage}V ({battery_cells}S LiPo)"},
            {"name": "5V_SERVO", "voltage": "5V (servo/encoder rail)"},
            {"name": "3.3V_LOGIC", "voltage": "3.3V (MCU/sensor rail)"},
        ],
        design_reasoning=[
            f"Differential drive: 2× DC motor @ {motor_current_a}A each",
            f"Battery: {battery_cells}S LiPo ({batt_voltage}V)",
            f"{len(subcircuits)} subcircuits: motor driver + power dist + sensors",
            "Star-ground topology for noise isolation",
            "Separate motor and logic power domains",
        ],
        warnings=[
            "Ensure motor driver heat dissipation at >1A continuous",
            "Verify battery C-rating supports peak motor current",
            "Add motor current limiting in firmware for stall protection",
        ],
    )


# ── Update main circuit designer ──────────────────────────────────

def design_complete_robot(prompt: str) -> Optional[CircuitDesign]:
    """Parse a prompt for robot design and return full circuit."""
    lower = prompt.lower()

    if any(kw in lower for kw in ["diff drive", "differential", "2wd", "4wd", "mobile robot"]):
        current = 2.0
        cells = 3
        imu = "imu" not in lower.replace("no imu", "").replace("without imu", "")
        encoders = "encoder" in lower and "no encoder" not in lower
        servos = 0
        sensors = []

        m = re.search(r'(\d+)\s*[Aa]', prompt)
        if m:
            current = float(m.group(1))
        m = re.search(r'(\d+)S', prompt)
        if m:
            cells = int(m.group(1))
        m = re.search(r'(\d+)\s*servo', prompt)
        if m:
            servos = int(m.group(1))

        for s in ["sonar", "ultrasonic", "tof", "lidar"]:
            if s in lower:
                sensors.append(s)

        return design_diff_drive_robot(
            motor_current_a=current,
            battery_cells=cells,
            has_imu=imu,
            has_encoders=encoders,
            servo_count=servos,
            sensor_list=sensors,
        )

    if any(kw in lower for kw in ["stepper", "cnc", "3d printer", "nema"]):
        current = 1.5
        voltage = 12.0
        m = re.search(r'(\d+)\s*[Aa]', prompt)
        if m:
            current = float(m.group(1))
        m = re.search(r'(\d+)\s*[Vv]', prompt)
        if m:
            voltage = float(m.group(1))
        driver = design_stepper_driver(motor_current_a=current, motor_voltage=voltage)
        return CircuitDesign(
            title="Stepper Motor Driver Board",
            subcircuits=[driver],
            total_components=len(driver.components),
            estimated_total_current_ma=driver.estimated_current_ma,
            estimated_total_cost_usd=driver.estimated_cost_usd,
            power_rails_needed=[
                {"name": "VMOT", "voltage": f"{voltage}V"},
                {"name": "VCC_3V3", "voltage": "3.3V (logic)"},
            ],
            design_reasoning=[
                f"Stepper driver: {voltage}V @ {current}A",
                "Step/Dir interface for MCU control",
                "Microstepping for smooth motion",
            ],
        )

    if any(kw in lower for kw in ["servo", "robot arm", "manipulator"]):
        count = 6
        m = re.search(r'(\d+)\s*servo', prompt)
        if m:
            count = int(m.group(1))
        servo = design_servo_circuit(servo_count=count)
        return CircuitDesign(
            title=f"Servo Controller ({count}×)",
            subcircuits=[servo],
            total_components=len(servo.components),
            estimated_total_current_ma=servo.estimated_current_ma,
            estimated_total_cost_usd=servo.estimated_cost_usd,
            power_rails_needed=[
                {"name": "5V_SERVO", "voltage": "5V"},
                {"name": "VCC_3V3", "voltage": "3.3V (logic)"},
            ],
            design_reasoning=[
                f"{count}× servo controller with external BEC",
                "PWM at 50Hz, 500-2500µs pulse range",
                "Bulk decoupling for torque spikes",
            ],
        )

    return None


# ── Update enhance_with_circuit_reasoning ──────────────────────────

def enhance_with_circuit_reasoning(prompt: str, components: list, connections: list) -> dict:
    """Enhance existing design with circuit-level reasoning.

    Called after the main pipeline generates components — adds deeper
    analysis of HOW the components work together.
    """
    # Try robot-specific design first, then fall back to generic circuit
    circuit = design_complete_robot(prompt)
    if not circuit:
        circuit = design_complete_circuit(prompt)

    if not circuit:
        return {
            "circuit_reasoning_available": False,
            "message": "Could not determine circuit type from prompt. Try: 'ESC circuit', 'power supply', 'motor driver', 'sensor interface'.",
        }

    return {
        "circuit_reasoning_available": True,
        "circuit_design": {
            "title": circuit.title,
            "subcircuits": [
                {
                    "name": sc.name,
                    "description": sc.description,
                    "components": sc.components,
                    "design_notes": sc.design_notes,
                    "estimated_current_ma": sc.estimated_current_ma,
                    "estimated_cost_usd": sc.estimated_cost_usd,
                }
                for sc in circuit.subcircuits
            ],
            "total_components": circuit.total_components,
            "estimated_total_current_ma": circuit.estimated_total_current_ma,
            "estimated_total_cost_usd": circuit.estimated_total_cost_usd,
            "power_rails_needed": circuit.power_rails_needed,
            "design_reasoning": circuit.design_reasoning,
        },
    }

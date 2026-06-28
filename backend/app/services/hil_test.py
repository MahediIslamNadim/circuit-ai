"""Hardware-in-the-loop test sequence generator.

Generates automated test sequences for robotics hardware:
- Power-on self-test (POST)
- Motor spin test (forward/reverse/brake)
- Sensor readback validation
- Communication loopback (I2C/SPI/UART)
- Test report generation
"""

import json
import time
from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class TestStep:
    name: str
    description: str
    category: str  # power, motor, sensor, comm, timing
    command: str  # pseudo-code / Arduino command
    expected: str  # expected result
    timeout_ms: int = 1000
    pass_criteria: str = ""
    severity: str = "critical"  # critical, warning, info
    status: str = "pending"  # pending, running, pass, fail, skip

    def to_dict(self):
        return asdict(self)


@dataclass
class TestSequence:
    name: str
    description: str
    robot_type: str
    steps: list = field(default_factory=list)
    total_time_ms: int = 0
    pass_count: int = 0
    fail_count: int = 0
    skip_count: int = 0

    def to_dict(self):
        d = asdict(self)
        d["steps"] = [s.to_dict() if hasattr(s, "to_dict") else s for s in self.steps]
        return d


def generate_test_sequence(components: list, connections: list, config: dict = None) -> TestSequence:
    """Generate a hardware-in-the-loop test sequence from components and config."""
    config = config or {}
    robot_type = config.get("robotType", "diff_drive")

    steps = []

    # ── Power-on Self-Test (POST) ──
    steps.append(TestStep(
        name="Supply Voltage Check",
        description="Verify main battery/supply voltage is within expected range",
        category="power",
        command="float v = readADC(VBAT_PIN) * VOLTAGE_DIVIDER_RATIO;",
        expected=f"Voltage between {config.get('voltage', 12) * 0.8:.1f}V and {config.get('voltage', 12) * 1.1:.1f}V",
        timeout_ms=500,
        pass_criteria="voltage >= 9.6 && voltage <= 13.2",
        severity="critical",
    ))

    steps.append(TestStep(
        name="3.3V Rail Check",
        description="Verify 3.3V regulator output is stable",
        category="power",
        command="float v33 = readADC(V33_PIN);",
        expected="3.15V - 3.45V",
        timeout_ms=500,
        pass_criteria="v33 >= 3.15 && v33 <= 3.45",
        severity="critical",
    ))

    steps.append(TestStep(
        name="5V Rail Check (if present)",
        description="Verify 5V rail for servos/sensors",
        category="power",
        command="float v5 = readADC(V5_PIN);",
        expected="4.75V - 5.25V",
        timeout_ms=500,
        pass_criteria="v5 >= 4.75 && v5 <= 5.25",
        severity="warning",
    ))

    steps.append(TestStep(
        name="MCU Boot Test",
        description="Verify MCU boots and firmware starts correctly",
        category="power",
        command='Serial.println("[POST] MCU Boot OK"); delay(100);',
        expected="Serial output received within 2s",
        timeout_ms=2000,
        pass_criteria="serial_available && serial_contains('[POST] MCU Boot OK')",
        severity="critical",
    ))

    # ── Motor Tests ──
    motor_comps = [c for c in components if c.get("category", "").lower() in ("motor_driver", "esc", "motor")]
    if motor_comps or robot_type in ("diff_drive", "4wd", "ackermann", "tracked"):
        motor_count = config.get("motorCount", 2)

        steps.append(TestStep(
            name="Motor Driver Init",
            description=f"Initialize motor driver and enable {motor_count} channels",
            category="motor",
            command=f"motorDriver.init(); motorDriver.enable({motor_count});",
            expected="Driver responds on I2C/SPI, all channels enabled",
            timeout_ms=1000,
            pass_criteria="motorDriver.isReady() && motorDriver.enabledChannels == motor_count",
            severity="critical",
        ))

        for i in range(motor_count):
            steps.append(TestStep(
                name=f"Motor {i+1} Forward Spin",
                description=f"Spin motor {i+1} forward at 50% duty cycle for 500ms",
                category="motor",
                command=f"motor.setSpeed({i}, 128); delay(500); motor.setSpeed({i}, 0);",
                expected=f"Motor {i+1} spins forward, encoder pulses > 0",
                timeout_ms=1000,
                pass_criteria=f"encoder[{i}].read() > 0",
                severity="critical",
            ))

            steps.append(TestStep(
                name=f"Motor {i+1} Reverse Spin",
                description=f"Spin motor {i+1} reverse at 50% duty cycle for 500ms",
                category="motor",
                command=f"motor.setSpeed({i}, -128); delay(500); motor.setSpeed({i}, 0);",
                expected=f"Motor {i+1} spins reverse, encoder pulses < 0",
                timeout_ms=1000,
                pass_criteria=f"encoder[{i}].read() < 0",
                severity="critical",
            ))

            steps.append(TestStep(
                name=f"Motor {i+1} Brake",
                description=f"Brake motor {i+1} and verify stop",
                category="motor",
                command=f"motor.brake({i}); delay(200);",
                expected=f"Motor {i+1} stops within 200ms",
                timeout_ms=500,
                pass_criteria=f"encoder[{i}].speed() == 0",
                severity="warning",
            ))

    # ── Encoder Tests ──
    if config.get("hasEncoders", False) or any(c.get("category") == "encoder" for c in components):
        steps.append(TestStep(
            name="Encoder Resolution Check",
            description="Verify encoder CPR matches configuration",
            category="sensor",
            command="long count = encoder[0].read(); encoder[0].reset();",
            expected=f"CPR close to {config.get('encoderCpr', 1024)}",
            timeout_ms=1000,
            pass_criteria=f"abs(cpr - {config.get('encoderCpr', 1024)}) < {config.get('encoderCpr', 1024) * 0.1:.0f}",
            severity="warning",
        ))

    # ── IMU Tests ──
    imu_comps = [c for c in components if c.get("category", "").lower() in ("imu",)]
    if imu_comps or config.get("hasImu", False):
        imu_model = config.get("imuModel", "BNO055")
        steps.append(TestStep(
            name=f"{imu_model} Communication Test",
            description=f"Verify I2C communication with {imu_model} IMU",
            category="sensor",
            command=f"imu.begin(); int whoami = imu.readRegister(WHO_AM_I);",
            expected=f"WHO_AM_I register returns expected ID for {imu_model}",
            timeout_ms=1000,
            pass_criteria=f"whoami == {imu_model}_ID",
            severity="critical",
        ))

        steps.append(TestStep(
            name=f"{imu_model} Accelerometer Read",
            description="Read accelerometer data and verify non-zero values",
            category="sensor",
            command="imu.readAcceleration(ax, ay, az);",
            expected="ax, ay, az all non-zero (gravity component)",
            timeout_ms=500,
            pass_criteria="abs(az) > 0.5 && abs(az) < 1.5",  # Should read ~1g
            severity="critical",
        ))

        steps.append(TestStep(
            name=f"{imu_model} Gyroscope Read",
            description="Read gyroscope data and verify near-zero (robot stationary)",
            category="sensor",
            command="imu.readGyroscope(gx, gy, gz);",
            expected="gx, gy, gz near zero (robot not moving)",
            timeout_ms=500,
            pass_criteria="abs(gx) < 5.0 && abs(gy) < 5.0 && abs(gz) < 5.0",
            severity="warning",
        ))

    # ── Distance Sensor Tests ──
    dist_sensors = [c for c in components if c.get("category", "").lower() in ("sensor", "lidar", "barometer", "gps")]
    for sensor in dist_sensors:
        cat = sensor.get("category", "").lower()
        pn = sensor.get("part_number", "SENSOR")
        if cat in ("sensor", "lidar"):
            steps.append(TestStep(
                name=f"{pn} Distance Read",
                description=f"Read distance from {pn} and verify valid range",
                category="sensor",
                command=f"float dist = {pn.lower()}.readDistance();",
                expected="Distance > 0 and < 4000mm",
                timeout_ms=1000,
                pass_criteria="dist > 0 && dist < 4000",
                severity="warning",
            ))
        elif cat == "barometer":
            steps.append(TestStep(
                name=f"{pn} Pressure Read",
                description=f"Read barometric pressure from {pn}",
                category="sensor",
                command=f"float pressure = {pn.lower()}.readPressure();",
                expected="Pressure between 900-1100 hPa",
                timeout_ms=1000,
                pass_criteria="pressure > 900 && pressure < 1100",
                severity="warning",
            ))
        elif cat == "gps":
            steps.append(TestStep(
                name=f"{pn} GPS Fix Check",
                description=f"Check GPS fix status from {pn}",
                category="sensor",
                command=f"bool fix = {pn.lower()}.hasFix();",
                expected="GPS fix acquired (may take time outdoors)",
                timeout_ms=5000,
                pass_criteria="fix == true",
                severity="info",
            ))

    # ── Communication Bus Tests ──
    i2c_comps = [c for c in components if any(
        p.upper() in ("SDA", "SCL", "I2C") for p in c.get("pins", [])
    )]
    if i2c_comps or any(c.get("category") in ("imu", "barometer") for c in components):
        steps.append(TestStep(
            name="I2C Bus Scan",
            description="Scan I2C bus for all expected devices",
            category="comm",
            command="for (byte addr = 1; addr < 127; addr++) { Wire.requestFrom(addr, 1); if (Wire.available()) found++; }",
            expected=f"Found {len(i2c_comps)} I2C devices",
            timeout_ms=2000,
            pass_criteria=f"found >= {len(i2c_comps)}",
            severity="critical",
        ))

    spi_comps = [c for c in components if any(
        p.upper() in ("MOSI", "MISO", "SCK", "CS") for p in c.get("pins", [])
    )]
    if spi_comps:
        steps.append(TestStep(
            name="SPI Bus Loopback",
            description="SPI MOSI-MISO loopback test",
            category="comm",
            command="byte rx = SPI.transfer(0xAA);",
            expected="Received 0xAA on MISO (requires loopback jumper)",
            timeout_ms=500,
            pass_criteria="rx == 0xAA",
            severity="warning",
        ))

    uart_comps = [c for c in components if any(
        p.upper() in ("TX", "RX", "UART") for p in c.get("pins", [])
    )]
    if uart_comps:
        steps.append(TestStep(
            name="UART Loopback Test",
            description="UART TX-RX loopback test",
            category="comm",
            command="Serial2.write(0x55); delay(10); byte rx = Serial2.read();",
            expected="Received 0x55 on UART",
            timeout_ms=200,
            pass_criteria="rx == 0x55",
            severity="warning",
        ))

    # ── Final Integration ──
    steps.append(TestStep(
        name="Free RAM Check",
        description="Verify sufficient free RAM for operation",
        category="power",
        command="int freeRAM = getFreeRAM();",
        expected="Free RAM > 20% of total",
        timeout_ms=100,
        pass_criteria="freeRAM > totalRAM * 0.2",
        severity="warning",
    ))

    steps.append(TestStep(
        name="POST Complete",
        description="All tests passed — system ready for operation",
        category="power",
        command='Serial.println("[POST] All tests PASSED");',
        expected="All previous tests passed",
        timeout_ms=100,
        pass_criteria="all_previous_passed",
        severity="info",
    ))

    total_time = sum(s.timeout_ms for s in steps)

    return TestSequence(
        name=f"{robot_type.replace('_', ' ').title()} Hardware Test Sequence",
        description=f"Automated HIL test for {robot_type} robot with {len(components)} components",
        robot_type=robot_type,
        steps=steps,
        total_time_ms=total_time,
    )


def generate_test_report(sequence: TestSequence) -> str:
    """Generate a markdown test report from a sequence."""
    lines = [
        f"# {sequence.name}",
        f"",
        f"**Robot Type**: {sequence.robot_type}",
        f"**Total Steps**: {len(sequence.steps)}",
        f"**Estimated Time**: {sequence.total_time_ms / 1000:.1f}s",
        f"",
        f"## Test Steps",
        f"",
        f"| # | Category | Test | Expected | Severity |",
        f"|---|----------|------|----------|----------|",
    ]

    for i, step in enumerate(sequence.steps, 1):
        icon = {"power": "⚡", "motor": "⚙️", "sensor": "📡", "comm": "🔗", "timing": "⏱️"}.get(step.category, "🔧")
        lines.append(f"| {i} | {icon} {step.category} | {step.name} | {step.expected} | {step.severity} |")

    lines.extend([
        f"",
        f"## Arduino Test Code",
        f"",
        f"```cpp",
        f"// Auto-generated HIL test by Circuit AI",
        f"void setup() {{",
        f"  Serial.begin(115200);",
        f"  Serial.println(\"[POST] Starting Hardware Test...\");",
    ])

    for step in sequence.steps:
        lines.append(f"  // {step.name}")
        lines.append(f"  {step.command}")

    lines.extend([
        f"  Serial.println(\"[POST] All tests complete!\");",
        f"}}",
        f"void loop() {{ }}",
        f"```",
    ])

    return "\n".join(lines)

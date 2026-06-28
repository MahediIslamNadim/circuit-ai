"""Unit tests for core services: sim_engine, hil_test, firmware_gen, agent_memory, circuit_reasoning."""
import pytest
from unittest.mock import patch, MagicMock


class TestSimEngine:
    def test_simulate_dc_basic(self):
        from app.services.sim_engine import simulate_dc
        components = [
            {"part_number": "AMS1117", "category": "regulator", "pins": ["VIN", "VOUT", "GND"]},
            {"part_number": "ESP32", "category": "mcu", "pins": ["3V3", "GND"]},
        ]
        connections = [
            {"from": "AMS1117", "from_pin": "VOUT", "to": "ESP32", "to_pin": "3V3", "type": "Power", "signal": "VCC_3V3"},
        ]
        result = simulate_dc(components, connections)
        assert len(result.probes) > 0
        for probe in result.probes:
            assert len(probe.points) >= 10

    def test_simulate_dc_power_summary(self):
        from app.services.sim_engine import simulate_dc
        components = [{"part_number": "ESP32", "category": "mcu", "pins": ["3V3", "GND"]}]
        result = simulate_dc(components, [])
        assert "total_w" in result.power_summary
        assert "total_mw" in result.power_summary

    def test_simulate_dc_empty(self):
        from app.services.sim_engine import simulate_dc
        result = simulate_dc([], [])
        assert result.probes == []

    def test_simulate_transient(self):
        from app.services.sim_engine import simulate_transient
        components = [{"part_number": "ESP32", "category": "mcu", "pins": ["3V3", "GND"]}]
        result = simulate_transient(components, [])
        assert len(result.probes) > 0

    def test_simulate_frequency(self):
        from app.services.sim_engine import simulate_frequency
        components = [{"part_number": "ESP32", "category": "mcu", "pins": ["3V3", "GND"]}]
        result = simulate_frequency(components, [])
        assert len(result.probes) > 0

    def test_run_simulation_dc(self):
        from app.services.sim_engine import run_simulation
        components = [{"part_number": "ESP32", "category": "mcu", "pins": ["3V3", "GND"]}]
        result = run_simulation(components, [], analysis="dc")
        assert result["success"] is True
        assert result["simulation"]["analysis_type"] == "dc"
        assert len(result["analysis_types"]) >= 1


class TestHilTest:
    def test_generate_test_sequence(self):
        from app.services.hil_test import generate_test_sequence
        components = [
            {"part_number": "ESP32", "category": "mcu", "pins": ["GPIO4", "GPIO5", "3V3", "GND"]},
            {"part_number": "DRV8833", "category": "motor_driver", "pins": ["AIN1", "AIN2", "VM", "GND"]},
            {"part_number": "BNO055", "category": "imu", "pins": ["SDA", "SCL", "3V3", "GND"]},
        ]
        connections = [
            {"from": "ESP32", "from_pin": "GPIO4", "to": "DRV8833", "to_pin": "AIN1"},
        ]
        config = {"robotType": "diff_drive", "motorCount": 2, "hasImu": True}
        seq = generate_test_sequence(components, connections, config)
        assert len(seq.steps) >= 10

    def test_generate_test_sequence_categories(self):
        from app.services.hil_test import generate_test_sequence
        components = [
            {"part_number": "ESP32", "category": "mcu", "pins": ["GPIO4", "3V3", "GND"]},
            {"part_number": "DRV8833", "category": "motor_driver", "pins": ["AIN1", "VM", "GND"]},
        ]
        connections = [{"from": "ESP32", "from_pin": "GPIO4", "to": "DRV8833", "to_pin": "AIN1"}]
        seq = generate_test_sequence(components, connections, {"motorCount": 2})
        categories = set(s.category for s in seq.steps)
        assert "power" in categories
        assert "motor" in categories

    def test_generate_test_report(self):
        from app.services.hil_test import generate_test_sequence, generate_test_report
        components = [
            {"part_number": "ESP32", "category": "mcu", "pins": ["GPIO4", "3V3", "GND"]},
            {"part_number": "DRV8833", "category": "motor_driver", "pins": ["AIN1", "VM", "GND"]},
        ]
        seq = generate_test_sequence(components, [{"from": "ESP32", "from_pin": "GPIO4", "to": "DRV8833", "to_pin": "AIN1"}], {"motorCount": 2})
        report = generate_test_report(seq)
        assert "# " in report

    def test_empty_components(self):
        from app.services.hil_test import generate_test_sequence
        seq = generate_test_sequence([], [], {})
        assert len(seq.steps) >= 1


class TestFirmwareGen:
    def test_generate_all_firmware(self):
        from app.services.firmware_gen import generate_all_firmware, RobotConfig
        cfg = RobotConfig(
            robot_type="differential", mcu="ESP32",
            motor_count=2, motor_current_a=2.0, motor_driver="DRV8833",
            battery_cells=3, has_imu=True, imu_model="BNO055",
            has_encoders=True, encoder_cpr=1024, servo_count=0,
            sensors=[], ros_version="micro_ros",
        )
        fw = generate_all_firmware(cfg)
        assert "drive_controller.ino" in fw
        assert "micro_ros_node.cpp" in fw
        assert "ros2_launch.launch.py" in fw
        assert "robot.urdf" in fw

    def test_firmware_content_has_motor_control(self):
        from app.services.firmware_gen import generate_all_firmware, RobotConfig
        cfg = RobotConfig(motor_count=2, motor_driver="DRV8833", has_imu=True, has_encoders=True, battery_cells=3, motor_current_a=2.0, mcu="ESP32")
        fw = generate_all_firmware(cfg)
        assert "motor" in fw["drive_controller.ino"].lower() or "drv" in fw["drive_controller.ino"].lower()

    def test_firmware_files_are_strings(self):
        from app.services.firmware_gen import generate_all_firmware, RobotConfig
        cfg = RobotConfig(motor_count=2, motor_driver="DRV8833", has_imu=False, has_encoders=False, battery_cells=3, motor_current_a=2.0, mcu="ESP32")
        fw = generate_all_firmware(cfg)
        for name, code in fw.items():
            assert isinstance(code, str)


class TestAgentMemory:
    def test_log_and_get_decisions(self):
        from app.services.agent_memory import log_decision, get_decisions
        mid = log_decision(agent="test_agent", component="U1", action="add_pullup", rationale="Fix floating pin", success=True)
        assert mid is not None
        decisions = get_decisions(agent="test_agent")
        assert len(decisions) >= 1

    def test_log_error(self):
        from app.services.agent_memory import log_error, get_errors
        mid = log_error(agent="test_agent", component="U1", error="ERC violation", resolution="Add resistor")
        assert mid is not None
        errors = get_errors(agent="test_agent")
        assert len(errors) >= 1

    def test_acceptance_rate(self):
        from app.services.agent_memory import log_user_feedback, get_acceptance_rate
        log_user_feedback(suggestion_id="s1", accepted=True, agent="copilot")
        log_user_feedback(suggestion_id="s2", accepted=False, agent="copilot")
        rate = get_acceptance_rate(agent="copilot")
        assert "total" in rate
        assert "rate" in rate
        assert rate["total"] >= 2

    def test_pipeline_stats(self):
        from app.services.agent_memory import log_pipeline_result, get_pipeline_stats
        log_pipeline_result(prompt="test", component_count=5, connection_count=10, erc_count=2, success=True, duration_s=1.5)
        stats = get_pipeline_stats()
        assert "total_runs" in stats
        assert "success_rate" in stats


class TestCircuitReasoning:
    def test_design_power_supply(self):
        from app.services.circuit_reasoning import design_power_supply
        sub = design_power_supply(input_voltage=12.0, output_voltage=3.3, output_current_a=0.5)
        assert len(sub.components) > 0
        assert sub.estimated_current_ma > 0
        assert sub.estimated_cost_usd > 0

    def test_design_motor_driver(self):
        from app.services.circuit_reasoning import design_motor_driver
        sub = design_motor_driver(motor_voltage=12.0, motor_current_a=2.0)
        assert len(sub.components) > 0

    def test_design_sensor_interface(self):
        from app.services.circuit_reasoning import design_sensor_interface
        sub = design_sensor_interface(sensor_type="imu", interface="i2c")
        assert len(sub.components) > 0

    def test_design_diff_drive_robot(self):
        from app.services.circuit_reasoning import design_diff_drive_robot
        design = design_diff_drive_robot(motor_current_a=2.0, battery_cells=3, has_imu=True, has_encoders=True)
        assert design.total_components > 0
        assert len(design.subcircuits) > 0

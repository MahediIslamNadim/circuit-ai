"""Tests for robotics studio endpoints.

Tests: firmware, wiring, sim-export, simulate, hil-test, deploy, track, stats, seed
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def robot_config():
    return {
        "robotType": "diff_drive", "motorCount": 2, "motorCurrentA": 2.0,
        "motorDriver": "DRV8833", "batteryCells": 3, "hasImu": True,
        "imuModel": "BNO055", "sensors": [], "hasEncoders": True,
        "encoderCpr": 1024, "servoCount": 0, "mcu": "ESP32", "rosVersion": "ros2",
    }


@pytest.fixture
def sample_components():
    return [
        {"part_number": "DRV8833", "category": "motor_driver", "pins": ["AIN1", "AIN2", "VM", "GND"]},
        {"part_number": "ESP32", "category": "mcu", "pins": ["GPIO4", "GPIO5", "3V3", "GND"]},
        {"part_number": "BNO055", "category": "imu", "pins": ["SDA", "SCL", "3V3", "GND"]},
    ]


@pytest.fixture
def sample_connections():
    return [
        {"from": "ESP32", "from_pin": "GPIO4", "to": "DRV8833", "to_pin": "AIN1", "type": "GPIO", "signal": "MOTOR_L"},
        {"from": "ESP32", "from_pin": "3V3", "to": "DRV8833", "to_pin": "VM", "type": "Power", "signal": "VCC_3V3"},
    ]


class TestRoboticsSeed:
    def test_seed_returns_components(self, client):
        res = client.get("/v5/robotics/seed")
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert data["count"] >= 20
        assert len(data["components"]) >= 20

    def test_seed_components_have_fields(self, client):
        res = client.get("/v5/robotics/seed")
        comp = res.json()["components"][0]
        assert "part_number" in comp
        assert "category" in comp


class TestRoboticsFirmware:
    def test_firmware_generates_all_files(self, client, robot_config):
        res = client.post("/v5/robotics/firmware", json=robot_config)
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        fw = data["firmware"]
        assert "drive_controller.ino" in fw
        assert "micro_ros_node.cpp" in fw

    def test_firmware_files_have_content(self, client, robot_config):
        res = client.post("/v5/robotics/firmware", json=robot_config)
        for name, code in res.json()["firmware"].items():
            assert len(code) > 100, f"{name} too short: {len(code)} chars"

    def test_firmware_arduino_includes_motor_control(self, client, robot_config):
        res = client.post("/v5/robotics/firmware", json=robot_config)
        code = res.json()["firmware"]["drive_controller.ino"]
        assert "motor" in code.lower() or "drv" in code.lower() or "pwm" in code.lower()


class TestRoboticsWiring:
    def test_wiring_generates_harness(self, client, sample_components, sample_connections):
        res = client.post("/v5/robotics/wiring", json={
            "components": sample_components, "connections": sample_connections, "system_design": {},
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "harness" in data
        harness = data["harness"]
        assert "wires" in harness
        assert len(harness["wires"]) > 0


class TestSimExport:
    def test_sim_export_returns_success(self, client, robot_config):
        res = client.post("/v5/robotics/sim-export", json={
            "config": robot_config, "components": [],
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True

    def test_sim_export_formats(self, client):
        res = client.get("/v5/robotics/sim-export/formats")
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert len(data["formats"]) >= 4


class TestSimulate:
    def test_dc_simulation(self, client, sample_components, sample_connections):
        res = client.post("/v5/robotics/simulate", json={
            "components": sample_components, "connections": sample_connections, "analysis": "dc",
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert data["simulation"]["analysis_type"] == "dc"

    def test_transient_simulation(self, client, sample_components, sample_connections):
        res = client.post("/v5/robotics/simulate", json={
            "components": sample_components, "connections": sample_connections, "analysis": "transient",
            "duration_s": 0.001,
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True

    def test_dc_probes_have_waveform_points(self, client, sample_components, sample_connections):
        res = client.post("/v5/robotics/simulate", json={
            "components": sample_components, "connections": sample_connections, "analysis": "dc",
        })
        probes = res.json()["simulation"]["probes"]
        for probe in probes:
            assert len(probe["points"]) >= 10

    def test_simulation_power_summary(self, client, sample_components, sample_connections):
        res = client.post("/v5/robotics/simulate", json={
            "components": sample_components, "connections": sample_connections, "analysis": "dc",
        })
        ps = res.json()["simulation"]["power_summary"]
        assert "total_w" in ps
        assert "total_mw" in ps


class TestHILTest:
    def test_hil_generates_steps(self, client, sample_components, sample_connections):
        res = client.post("/v5/robotics/hil-test", json={
            "components": sample_components, "connections": sample_connections,
            "config": {"motorCount": 2, "hasImu": True},
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert data["step_count"] >= 10

    def test_hil_steps_have_categories(self, client, sample_components, sample_connections):
        res = client.post("/v5/robotics/hil-test", json={
            "components": sample_components, "connections": sample_connections,
            "config": {"robotType": "diff_drive", "motorCount": 2, "hasImu": True},
        })
        steps = res.json()["sequence"]["steps"]
        categories = set(s["category"] for s in steps)
        assert "power" in categories
        assert "motor" in categories

    def test_hil_report_is_string(self, client, sample_components, sample_connections):
        res = client.post("/v5/robotics/hil-test", json={
            "components": sample_components, "connections": sample_connections, "config": {},
        })
        report = res.json()["report"]
        assert isinstance(report, str)
        assert "# " in report


class TestDeploy:
    def test_deploy_github_preview(self, client):
        res = client.post("/v5/robotics/deploy", json={
            "project_id": 1, "platform": "github", "action": "preview",
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert len(data["files"]) >= 5
        assert len(data["instructions"]) >= 3

    def test_deploy_jlcpcb(self, client):
        res = client.post("/v5/robotics/deploy", json={
            "project_id": 1, "platform": "jlcpcb", "action": "preview",
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "order_details" in data

    def test_deploy_unknown_platform(self, client):
        res = client.post("/v5/robotics/deploy", json={
            "project_id": 1, "platform": "unknown", "action": "preview",
        })
        data = res.json()
        assert data["success"] is False


class TestAgentTracking:
    def test_track_feedback(self, client):
        res = client.post("/v5/agents/track", json={
            "action": "accept", "suggestion_type": "auto_fix", "component": "ESP32.VCC",
        })
        assert res.status_code == 200
        assert res.json()["success"] is True

    def test_track_reject(self, client):
        res = client.post("/v5/agents/track", json={
            "action": "reject", "suggestion_type": "substitute", "component": "DRV8833",
        })
        assert res.status_code == 200

    def test_stats_returns_metrics(self, client):
        client.post("/v5/agents/track", json={"action": "accept", "suggestion_type": "copilot"})
        client.post("/v5/agents/track", json={"action": "reject", "suggestion_type": "copilot"})
        res = client.get("/v5/agents/stats")
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        stats = data["stats"]
        assert "total" in stats
        assert "success_rate" in stats
        assert stats["total"] >= 2

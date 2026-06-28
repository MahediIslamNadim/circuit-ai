"""Integration tests for the full generate → refine → simulate → firmware pipeline."""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


class TestFullPipeline:
    def test_generate_then_refine(self, client):
        gen = client.post("/api/v2/generate", json={
            "prompt": "Motor control board with ESP32 and DRV8833 driver"
        })
        gen_data = gen.json()
        assert gen_data["success"] is True
        components = gen_data["components"]
        connections = gen_data["connection_graph"]

        refine = client.post("/api/v2/refine", json={
            "instruction": "Add 100nF decoupling caps on each power pin",
            "components": components,
            "connections": connections,
            "intent": gen_data.get("intent", {}),
        })
        refine_data = refine.json()
        assert refine_data["success"] is True
        assert len(refine_data["components"]) >= len(components)

    def test_generate_then_simulate(self, client):
        gen = client.post("/api/v2/generate", json={
            "prompt": "ESP32 with IMU and motor driver"
        })
        gen_data = gen.json()
        assert gen_data["success"] is True

        sim = client.post("/v5/robotics/simulate", json={
            "components": gen_data["components"],
            "connections": gen_data["connection_graph"],
            "analysis": "dc",
        })
        sim_data = sim.json()
        assert sim_data["success"] is True
        assert len(sim_data["simulation"]["probes"]) > 0

    def test_generate_then_firmware(self, client):
        fw = client.post("/v5/robotics/firmware", json={
            "robotType": "diff_drive", "motorCount": 2, "motorDriver": "DRV8833",
            "batteryCells": 3, "hasImu": True, "imuModel": "BNO055",
            "sensors": [], "hasEncoders": True, "encoderCpr": 1024,
            "servoCount": 0, "mcu": "ESP32", "rosVersion": "ros2",
        })
        fw_data = fw.json()
        assert fw_data["success"] is True
        assert len(fw_data["firmware"]) >= 4

    def test_generate_then_wiring(self, client):
        gen = client.post("/api/v2/generate", json={
            "prompt": "Motor control board with ESP32 and DRV8833"
        })
        gen_data = gen.json()
        assert gen_data["success"] is True

        wiring = client.post("/v5/robotics/wiring", json={
            "components": gen_data["components"],
            "connections": gen_data["connection_graph"],
            "system_design": gen_data.get("system_design", {}),
        })
        wiring_data = wiring.json()
        assert wiring_data["success"] is True

    def test_generate_then_hil(self, client):
        gen = client.post("/api/v2/generate", json={
            "prompt": "Motor control robot with encoders and IMU"
        })
        gen_data = gen.json()
        assert gen_data["success"] is True

        hil = client.post("/v5/robotics/hil-test", json={
            "components": gen_data["components"],
            "connections": gen_data["connection_graph"],
            "config": {"motorCount": 2, "hasImu": True, "hasEncoders": True},
        })
        hil_data = hil.json()
        assert hil_data["success"] is True
        assert hil_data["step_count"] >= 10

    def test_generate_then_deploy(self, client):
        gen = client.post("/api/v2/generate", json={"prompt": "Simple LED blinker circuit"})
        gen_data = gen.json()
        assert gen_data["success"] is True

        deploy = client.post("/v5/robotics/deploy", json={
            "project_id": gen_data.get("project_id", 1),
            "platform": "github",
            "action": "preview",
        })
        deploy_data = deploy.json()
        assert deploy_data["success"] is True
        assert len(deploy_data["files"]) >= 5

    def test_full_pipeline_with_tracking(self, client):
        gen = client.post("/api/v2/generate", json={"prompt": "ESP32 motor control"})
        assert gen.json()["success"] is True

        client.post("/v5/agents/track", json={
            "action": "accept", "suggestion_type": "auto_fix", "component": "ESP32",
        })

        stats = client.get("/v5/agents/stats")
        stats_data = stats.json()
        assert stats_data["success"] is True
        assert stats_data["stats"]["total"] >= 1

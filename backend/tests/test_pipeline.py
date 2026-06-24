"""Circuit AI 2.0 — Comprehensive Backend Tests"""
import sys
import os
import json
import pytest

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["PYTHONPATH"] = os.path.join(os.path.dirname(__file__), "..")

from db import get_db, init_db, seed_components
from app.services.component_engine import search_components, get_components_by_category
from app.services.pipeline import (
    IntentExtractor, SystemPlanner, ComponentSelector,
    ConnectionGraphBuilder, NetlistGenerator, SchematicGenerator,
    ERCChecker, PCBGenerator, BOMGenerator,
    BlockDiagramGenerator,
)


def test_database():
    """Test 1: Database initialization."""
    print("TEST 1: Database initialization...")
    init_db()
    seed_components()
    db = get_db()
    try:
        cursor = db.execute("SELECT COUNT(*) FROM components")
        row = cursor.fetchone()
        count = row[0]
        assert count >= 30, f"Expected >= 30 components, got {count}"
        print(f"  PASS — {count} components in database")
    finally:
        pass  # Singleton — don't close


def test_intent_extraction():
    """Test 2: Intent extraction."""
    print("TEST 2: Intent extraction...")
    test_cases = [
        ("Build STM32 drone flight controller", "stm32", "drone"),
        ("ESP32 smart irrigation system", "esp32", "irrigation"),
        ("Arduino robot arm with servos", "atmega", "robot"),
    ]
    for prompt, expected_mcu, expected_domain in test_cases:
        intent = IntentExtractor.extract(prompt)
        assert intent["mcu"] == expected_mcu, f"Expected MCU {expected_mcu}, got {intent['mcu']}"
        assert intent["domain"] == expected_domain, f"Expected domain {expected_domain}, got {intent['domain']}"
        print(f"  PASS — '{prompt[:40]}' -> MCU={intent['mcu']}, domain={intent['domain']}")


def test_system_planning():
    """Test 3: System planning."""
    print("TEST 3: System planning...")
    intent = IntentExtractor.extract("Build STM32 drone with IMU, barometer, GPS, 6 motors")
    system = SystemPlanner.plan(intent)
    assert system["domain"] == "drone"
    assert system["mcu"] == "stm32"
    assert len(system["subsystems"]) >= 3
    assert len(system["interfaces"]) >= 2
    print(f"  PASS — {len(system['subsystems'])} subsystems, {len(system['interfaces'])} interfaces")


def test_component_selection():
    """Test 4: Component selection."""
    print("TEST 4: Component selection...")
    intent = IntentExtractor.extract("Build STM32 drone FC with IMU")
    system = SystemPlanner.plan(intent)
    components = ComponentSelector.select(system, intent)
    assert len(components) >= 5, f"Expected >= 5 components, got {len(components)}"
    has_mcu = any(c["category"] == "mcu" for c in components)
    assert has_mcu, "No MCU in selected components"
    print(f"  PASS — {len(components)} components selected, MCU={'Yes' if has_mcu else 'No'}")


def test_connection_graph():
    """Test 5: Connection graph."""
    print("TEST 5: Connection graph...")
    intent = IntentExtractor.extract("STM32 drone with IMU and barometer")
    system = SystemPlanner.plan(intent)
    components = ComponentSelector.select(system, intent)
    connections = ConnectionGraphBuilder.build(components, system)
    assert len(connections) >= 3, f"Expected >= 3 connections, got {len(connections)}"
    has_spi = any(c["type"] == "SPI" for c in connections)
    has_i2c = any(c["type"] == "I2C" for c in connections)
    print(f"  PASS — {len(connections)} connections, SPI={'Yes' if has_spi else 'No'}, I2C={'Yes' if has_i2c else 'No'}")


def test_netlist():
    """Test 6: Netlist generation."""
    print("TEST 6: Netlist generation...")
    intent = IntentExtractor.extract("STM32 drone")
    system = SystemPlanner.plan(intent)
    components = ComponentSelector.select(system, intent)
    connections = ConnectionGraphBuilder.build(components, system)
    netlist = NetlistGenerator.generate(connections, components)
    assert len(netlist) == len(connections)
    print(f"  PASS — {len(netlist)} netlist entries")


def test_schematic():
    """Test 7: Schematic generation."""
    print("TEST 7: Schematic generation...")
    intent = IntentExtractor.extract("STM32 drone")
    system = SystemPlanner.plan(intent)
    components = ComponentSelector.select(system, intent)
    connections = ConnectionGraphBuilder.build(components, system)
    schematic = SchematicGenerator.generate(components, connections, system)
    assert "symbols" in schematic
    assert "nets" in schematic
    assert len(schematic["symbols"]) == len(components)
    print(f"  PASS — {len(schematic['symbols'])} symbols, title='{schematic['title']}'")


def test_erc():
    """Test 8: ERC checker."""
    print("TEST 8: ERC checker...")
    intent = IntentExtractor.extract("STM32 drone")
    system = SystemPlanner.plan(intent)
    components = ComponentSelector.select(system, intent)
    connections = ConnectionGraphBuilder.build(components, system)
    issues = ERCChecker.check(components, connections)
    assert isinstance(issues, list)
    error_count = len([i for i in issues if i["severity"] == "error"])
    warning_count = len([i for i in issues if i["severity"] == "warning"])
    print(f"  PASS — {len(issues)} issues ({error_count} errors, {warning_count} warnings)")


def test_pcb():
    """Test 9: PCB generation."""
    print("TEST 9: PCB generation...")
    intent = IntentExtractor.extract("STM32 drone")
    system = SystemPlanner.plan(intent)
    components = ComponentSelector.select(system, intent)
    pcb = PCBGenerator.generate(components, system)
    assert pcb["board"]["layers"] >= 2
    assert pcb["board"]["width_mm"] > 0
    assert pcb["ground_pour"] is True
    print(f"  PASS — {pcb['board']['layers']}-layer, {pcb['board']['width_mm']}x{pcb['board']['height_mm']}mm")


def test_bom():
    """Test 11: BOM generation."""
    print("TEST 11: BOM generation...")
    intent = IntentExtractor.extract("STM32 drone")
    system = SystemPlanner.plan(intent)
    components = ComponentSelector.select(system, intent)
    bom = BOMGenerator.generate(components)
    assert len(bom) == len(components)
    print(f"  PASS — {len(bom)} BOM items")


def test_block_diagram():
    """Test 12: Block diagram."""
    print("TEST 12: Block diagram generation...")
    intent = IntentExtractor.extract("STM32 drone")
    system = SystemPlanner.plan(intent)
    components = ComponentSelector.select(system, intent)
    diagram = BlockDiagramGenerator.generate(system, components)
    assert "graph TD" in diagram
    print(f"  PASS — Mermaid diagram ({len(diagram)} chars)")


@pytest.mark.skip(reason="Requires AI service (OpenRouter API) — run manually")
def test_full_pipeline():
    """Test 13: Full pipeline (requires AI)."""
    from app.services.pipeline import run_pipeline
    result = run_pipeline("Build an STM32 based drone flight controller with MPU6000, BMP280 barometer, GPS, and 6 PWM outputs")
    assert result.success is True


@pytest.mark.skip(reason="Requires AI service (OpenRouter API) — run manually")
def test_multi_agent_pipeline():
    """Test 14: Multi-agent pipeline (requires AI)."""
    from app.services.agents import OrchestratorAgent
    orch = OrchestratorAgent()
    result = orch.run_full_pipeline("Build ESP32 weather station with barometer and LoRa radio")
    assert result.success is True


def test_component_search():
    """Test 15: Component search."""
    print("TEST 15: Component search...")
    results = search_components(query="STM32")
    assert len(results) >= 1
    results = search_components(category="mcu")
    assert len(results) >= 3
    results = get_components_by_category("imu")
    assert len(results) >= 2
    print(f"  PASS — search='STM32': {len(results)} results, category='mcu': {len(results)} results")


@pytest.mark.skip(reason="Requires AI service (OpenRouter API) — run manually")
def test_various_prompts():
    """Test 16: Various prompt types (requires AI)."""
    from app.services.pipeline import run_pipeline
    prompts = [
        "Build STM32 drone flight controller",
        "ESP32 smart home sensor node",
        "Arduino robot arm with 4 servos",
        "IoT weather station with LoRa",
        "Power monitoring system with OLED",
    ]
    for prompt in prompts:
        result = run_pipeline(prompt)
        assert result.success is True, f"Failed for: {prompt}"

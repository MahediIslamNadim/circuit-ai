"""Tests for structural ERC rules (app/services/rules.py)."""
from app.services.rules import structural_erc


def _comp(part_number, category="other"):
    return {"part_number": part_number, "category": category}


def _edge(from_part, to_part, signal="", typ="signal"):
    return {"from": from_part, "to": to_part, "signal": signal, "type": typ}


# ── Empty / trivial cases ─────────────────────────────────────────────


def test_empty_components_returns_no_issues():
    assert structural_erc([], []) == []


def test_no_connections_no_ground_error():
    comps = [_comp("STM32F405RGT6", "mcu")]
    issues = structural_erc(comps, [])
    # Should flag: no GND, no power, floating part
    severities = {i["severity"] for i in issues}
    assert "error" in severities  # missing ground + missing power


# ── Ground detection ───────────────────────────────────────────────────


def test_ground_detected_via_type():
    comps = [_comp("STM32F405RGT6", "mcu"), _comp("GND", "ground")]
    conns = [_edge("STM32F405RGT6", "GND", "GND", "ground")]
    issues = structural_erc(comps, conns)
    messages = " ".join(i["message"] for i in issues)
    assert "common ground" not in messages  # no GND error


def test_ground_detected_via_signal_name():
    comps = [_comp("STM32F405RGT6", "mcu"), _comp("VCC", "power")]
    conns = [_edge("STM32F405RGT6", "VCC", "VCC_3V3", "power")]
    # Signal contains "gnd" → should count as ground
    comps2 = [_comp("STM32F405RGT6", "mcu")]
    conns2 = [_edge("STM32F405RGT6", "X1", "GND", "signal")]
    issues = structural_erc(comps2, conns2)
    messages = " ".join(i["message"] for i in issues)
    assert "common ground" not in messages


def test_vss_signal_counts_as_ground():
    comps = [_comp("STM32F405RGT6", "mcu")]
    conns = [_edge("STM32F405RGT6", "U2", "VSS", "signal")]
    issues = structural_erc(comps, conns)
    messages = " ".join(i["message"] for i in issues)
    assert "common ground" not in messages


# ── Power detection ────────────────────────────────────────────────────


def test_power_detected_via_type():
    comps = [_comp("STM32F405RGT6", "mcu"), _comp("VCC", "power")]
    conns = [_edge("STM32F405RGT6", "VCC", "VCC_3V3", "power")]
    issues = structural_erc(comps, conns)
    messages = " ".join(i["message"] for i in issues)
    assert "power rail" not in messages


def test_power_detected_via_signal_name_3v3():
    comps = [_comp("STM32F405RGT6", "mcu")]
    conns = [_edge("STM32F405RGT6", "VCC", "3V3", "signal")]
    issues = structural_erc(comps, conns)
    messages = " ".join(i["message"] for i in issues)
    assert "power rail" not in messages


def test_power_detected_via_signal_name_5v():
    comps = [_comp("ESP32-S3-WROOM-1-N16R8", "mcu")]
    conns = [_edge("ESP32-S3-WROOM-1-N16R8", "VIN", "5V", "signal")]
    issues = structural_erc(comps, conns)
    messages = " ".join(i["message"] for i in issues)
    assert "power rail" not in messages


def test_no_power_needed_for_passive_only():
    comps = [_comp("R1", "resistor"), _comp("C1", "capacitor")]
    conns = [_edge("R1", "C1", "NET1", "signal"), _edge("R1", "GND", "GND", "ground")]
    issues = structural_erc(comps, conns)
    messages = " ".join(i["message"] for i in issues)
    assert "power rail" not in messages  # no active parts


# ── Floating parts ────────────────────────────────────────────────────


def test_floating_mcu_flagged():
    comps = [_comp("STM32F405RGT6", "mcu"), _comp("R1", "resistor")]
    conns = [_edge("R1", "GND", "GND", "ground"), _edge("R1", "VCC", "VCC_3V3", "power")]
    issues = structural_erc(comps, conns)
    floating = [i for i in issues if "floating" in i["message"]]
    assert len(floating) == 1
    assert floating[0]["severity"] == "warning"
    assert "STM32F405RGT6" in floating[0]["message"]


def test_capacitor_exempt_from_floating():
    comps = [_comp("C1", "capacitor")]
    issues = structural_erc(comps, [])
    floating = [i for i in issues if "floating" in i["message"]]
    assert len(floating) == 0


def test_resistor_exempt_from_floating():
    comps = [_comp("R1", "resistor")]
    issues = structural_erc(comps, [])
    floating = [i for i in issues if "floating" in i["message"]]
    assert len(floating) == 0


def test_multiple_floating_parts():
    comps = [_comp("STM32F405RGT6", "mcu"), _comp("ESP32-S3-WROOM-1-N16R8", "radio")]
    conns = [_edge("STM32F405RGT6", "ESP32-S3-WROOM-1-N16R8", "SPI1_SCK", "signal"),
             _edge("STM32F405RGT6", "GND", "GND", "ground"),
             _edge("STM32F405RGT6", "VCC", "VCC_3V3", "power")]
    issues = structural_erc(comps, conns)
    floating = [i for i in issues if "floating" in i["message"]]
    # ESP is referenced, STM is referenced — neither should float
    assert len(floating) == 0


# ── Edge shape compatibility ──────────────────────────────────────────


def test_edge_with_from_component_key():
    """Edges may use 'from_component'/'to_component' instead of 'from'/'to'."""
    comps = [_comp("STM32F405RGT6", "mcu")]
    conns = [{"from_component": "STM32F405RGT6", "to_component": "GND",
              "signal": "GND", "type": "ground"}]
    issues = structural_erc(comps, conns)
    messages = " ".join(i["message"] for i in issues)
    assert "common ground" not in messages


def test_edge_with_net_type_key():
    """Edges may use 'net_type' instead of 'type'."""
    comps = [_comp("STM32F405RGT6", "mcu")]
    conns = [{"from": "STM32F405RGT6", "to": "GND",
              "signal": "GND", "net_type": "ground"}]
    issues = structural_erc(comps, conns)
    messages = " ".join(i["message"] for i in issues)
    assert "common ground" not in messages


def test_edge_with_net_name_key():
    """Edges may use 'net_name' instead of 'signal'."""
    comps = [_comp("STM32F405RGT6", "mcu")]
    conns = [{"from": "STM32F405RGT6", "to": "VCC",
              "net_name": "VCC_3V3", "type": "power"}]
    issues = structural_erc(comps, conns)
    messages = " ".join(i["message"] for i in issues)
    assert "power rail" not in messages


# ── Full valid design ──────────────────────────────────────────────────


def test_fully_valid_design_has_no_errors():
    comps = [
        _comp("STM32F405RGT6", "mcu"),
        _comp("C1", "capacitor"),
        _comp("R1", "resistor"),
    ]
    conns = [
        _edge("STM32F405RGT6", "GND", "GND", "ground"),
        _edge("STM32F405RGT6", "VCC", "VCC_3V3", "power"),
        _edge("C1", "GND", "GND", "ground"),
        _edge("C1", "VCC", "VCC_3V3", "power"),
        _edge("R1", "VCC", "VCC_3V3", "power"),
    ]
    issues = structural_erc(comps, conns)
    errors = [i for i in issues if i["severity"] == "error"]
    assert len(errors) == 0

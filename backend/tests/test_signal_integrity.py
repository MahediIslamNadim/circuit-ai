"""Unit tests for PCB Signal Integrity, Controlled Impedance & Digital Bus Auditor."""

import pytest

from app.services.signal_integrity_service import (
    audit_digital_bus,
    calculate_differential_impedance,
    calculate_i2c_pullup,
    calculate_microstrip_impedance,
    calculate_stripline_impedance,
    nearest_e24_resistor,
)


def test_microstrip_50_ohm_fr4_reference():
    # Typical 4-layer FR-4 stackup: h=0.20mm, er=4.4, w=0.35mm -> ~50 ohm
    res = calculate_microstrip_impedance(
        trace_width_mm=0.35,
        dielectric_height_mm=0.20,
        copper_thickness_mm=0.035,
        er=4.4,
        target_ohm=50.0,
        tolerance_pct=10.0,
    )
    assert res.topology == "microstrip"
    assert 45.0 <= res.z0_ohm <= 55.0
    assert res.within_tolerance is True
    assert 5.0 <= res.propagation_delay_ps_per_mm <= 6.8


def test_microstrip_out_of_tolerance_advises_width_direction():
    # Very narrow trace -> high Z0 -> should suggest wider trace
    res = calculate_microstrip_impedance(
        trace_width_mm=0.10,
        dielectric_height_mm=0.20,
        target_ohm=50.0,
        tolerance_pct=10.0,
    )
    assert res.z0_ohm > 65.0
    assert res.within_tolerance is False
    assert any("wider" in n for n in res.notes)


def test_stripline_impedance_bounds():
    res = calculate_stripline_impedance(
        trace_width_mm=0.18,
        plane_spacing_mm=0.50,
        copper_thickness_mm=0.035,
        er=4.4,
        target_ohm=50.0,
    )
    assert res.topology == "stripline"
    assert 45.0 <= res.z0_ohm <= 55.0
    assert res.within_tolerance is True
    assert res.effective_er == 4.4


def test_usb_90_ohm_differential_pair():
    res = calculate_differential_impedance(
        trace_width_mm=0.26,
        trace_spacing_mm=0.15,
        dielectric_height_mm=0.20,
        copper_thickness_mm=0.035,
        er=4.4,
        target_diff_ohm=90.0,
        tolerance_pct=10.0,
    )
    assert 81.0 <= res.z_diff_ohm <= 99.0
    assert res.within_tolerance is True
    assert pytest.approx(res.z_diff_ohm, abs=0.05) == 2.0 * res.z_odd_ohm


def test_i2c_pullup_fast_mode_and_infeasible_bus():
    ok = calculate_i2c_pullup(vdd_v=3.3, bus_capacitance_pf=100.0, mode="fast")
    assert ok.feasible is True
    assert ok.r_min_ohm < ok.r_max_ohm
    assert ok.recommended_e24_ohm is not None
    assert ok.r_min_ohm <= ok.recommended_e24_ohm <= ok.r_max_ohm

    bad = calculate_i2c_pullup(vdd_v=5.0, bus_capacitance_pf=450.0, mode="fast")
    assert bad.feasible is False
    assert len(bad.warnings) >= 1


def test_nearest_e24_resistor_selection():
    assert nearest_e24_resistor(4600.0, 1000.0, 10000.0) == 4700.0
    assert nearest_e24_resistor(500.0, 2000.0, 1000.0) is None


def test_audit_digital_bus_protocols():
    # Fast SPI trace exceeding critical length without termination
    spi = audit_digital_bus(
        protocol="spi",
        trace_length_mm=120.0,
        rise_time_ns=1.5,
        z0_ohm=50.0,
        driver_output_ohm=20.0,
        has_termination=False,
    )
    assert spi.needs_termination is True
    assert spi.recommended_series_ohm == 30.0
    assert any(f.code == "MISSING_SERIES_TERMINATION" for f in spi.findings)

    # Missing I2C pull-ups -> error
    i2c = audit_digital_bus(protocol="i2c", trace_length_mm=40.0, rise_time_ns=50.0, has_pullups=False)
    assert i2c.passed is False
    assert any(f.code == "MISSING_I2C_PULLUPS" for f in i2c.findings)

    # Missing CAN termination -> error
    can = audit_digital_bus(protocol="can", trace_length_mm=80.0, rise_time_ns=20.0, has_termination=False)
    assert can.passed is False
    assert any(f.code == "MISSING_CAN_TERMINATION" for f in can.findings)

    # USB skew violation + impedance mismatch
    usb = audit_digital_bus(
        protocol="usb",
        trace_length_mm=60.0,
        rise_time_ns=0.5,
        z0_ohm=110.0,
        diff_skew_mm=2.5,
    )
    assert usb.passed is False
    codes = {f.code for f in usb.findings}
    assert "USB_INTRAPAIR_SKEW" in codes
    assert "USB_IMPEDANCE_OUT_OF_SPEC" in codes

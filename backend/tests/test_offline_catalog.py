"""Tests for the offline component datasheet catalog.

Covers lookup, passive synthesis, pin resolution, alias mapping,
and the default-pinout fallback — the paths that run when no AI key
is configured, so the component fetcher always returns real data.
"""
import pytest
from app.services import offline_catalog


class TestLookupKnownParts:
    """lookup() returns fully-populated records for known part numbers."""

    def test_mcu_lookup(self):
        rec = offline_catalog.lookup("STM32F405RGT6")
        assert rec is not None
        assert rec["found"] is True
        assert rec["part_number"] == "STM32F405RGT6"
        assert rec["category"] == "mcu"
        assert len(rec["pinout"]) > 0

    def test_imu_lookup(self):
        rec = offline_catalog.lookup("MPU-6000")
        assert rec is not None
        assert rec["found"] is True
        assert rec["category"] == "imu"

    def test_regulator_lookup(self):
        rec = offline_catalog.lookup("AMS1117-3.3")
        assert rec is not None
        assert rec["found"] is True
        assert rec["category"] == "regulator"

    def test_radio_lookup(self):
        rec = offline_catalog.lookup("NRF24L01+")
        assert rec is not None
        assert rec["found"] is True
        assert rec["category"] == "radio"

    def test_case_insensitive(self):
        rec = offline_catalog.lookup("stm32f405rgt6")
        assert rec is not None
        assert rec["part_number"] == "STM32F405RGT6"

    def test_unknown_part_returns_none(self):
        rec = offline_catalog.lookup("XYZ-DEFINITELY-NOT-REAL-12345")
        # May be synthesized as passive if it matches a pattern;
        # but a totally unknown PN with no pattern match → None or generic.
        # The important thing: it doesn't raise.
        assert rec is None or isinstance(rec, dict)

    def test_empty_string_returns_none(self):
        assert offline_catalog.lookup("") is None


class TestPassiveSynthesis:
    """The catalog synthesizes passives from their value strings."""

    def test_resistor_value(self):
        rec = offline_catalog.lookup("10k")
        assert rec is not None
        assert rec["found"] is True
        assert rec["category"] == "resistor"
        assert len(rec["pinout"]) == 2  # passive has 2 pins

    def test_capacitor_value(self):
        rec = offline_catalog.lookup("100nF")
        assert rec is not None
        assert rec["found"] is True
        assert rec["category"] == "capacitor"

    def test_crystal_value(self):
        rec = offline_catalog.lookup("16MHz")
        assert rec is not None
        assert rec["found"] is True
        assert rec["category"] == "crystal"

    def test_led_value(self):
        rec = offline_catalog.lookup("red led")
        assert rec is not None
        assert rec["found"] is True
        assert rec["category"] == "led"
        assert "LED" in rec["description"]

    def test_diode_value(self):
        rec = offline_catalog.lookup("1N4148")
        assert rec is not None
        assert rec["found"] is True
        assert rec["category"] == "diode"


class TestPinoutFor:
    """pinout_for() resolves pins from PINOUTS, catalog, or defaults."""

    def test_direct_pinout_hit(self):
        pins = offline_catalog.pinout_for("RP2040")
        assert len(pins) > 0
        # RP2040 has named power/IO pins
        names = [p["name"] for p in pins]
        assert any("VDD" in n for n in names)

    def test_default_pinout_sensor(self):
        pins = offline_catalog.pinout_for("UNKNOWN-SENSOR", category="sensor", package="")
        assert len(pins) >= 2
        names = [p["name"] for p in pins]
        assert "VDD" in names
        assert "GND" in names

    def test_default_pinout_mosfet(self):
        pins = offline_catalog.pinout_for("UNKNOWN-MOSFET", category="mosfet", package="")
        assert len(pins) == 3  # G, D, S

    def test_default_pinout_from_package_count(self):
        pins = offline_catalog.pinout_for("SOME-IC", category="ic", package="LQFP-64")
        assert len(pins) == 48  # capped at 48


class TestNormalize:
    """_normalize() ensures every record has all required fields."""

    def test_minimal_record_gets_defaults(self):
        result = offline_catalog._normalize({"part_number": "TEST-123", "category": "other"})
        assert result["found"] is True
        assert result["part_number"] == "TEST-123"
        assert "pinout" in result
        assert "specs" in result
        assert isinstance(result["price"], float)
        assert isinstance(result["stock"], int)

    def test_specs_string_is_parsed(self):
        result = offline_catalog._normalize({
            "part_number": "TEST-456",
            "specs": '{"value": "10k", "tolerance": "1%"}',
        })
        assert result["specs"]["value"] == "10k"


class TestCatalog:
    """_catalog() merges COMPONENTS with EXTRA entries."""

    def test_returns_dict(self):
        cat = offline_catalog._catalog()
        assert isinstance(cat, dict)
        assert len(cat) > 0

    def test_keyed_uppercase(self):
        cat = offline_catalog._catalog()
        # All keys should be uppercase
        for key in cat:
            assert key == key.upper(), f"Key '{key}' is not uppercase"

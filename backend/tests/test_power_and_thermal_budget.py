"""Unit tests for power_and_thermal_budget service."""

import os
import sys
import unittest

# Ensure backend/ is importable regardless of working directory
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.services.power_and_thermal_budget import (
    analyze_power_rails,
    audit_decoupling_capacitors,
    estimate_thermal_margin,
    ipc2221_trace_width_mm,
    parse_capacitance_farads,
)


class TestPowerAndThermalBudget(unittest.TestCase):
    def test_ipc2221_trace_width_external_and_internal(self):
        ext = ipc2221_trace_width_mm(current_amps=2.0, temp_rise_c=10.0, copper_oz=1.0, external_layer=True)
        internal = ipc2221_trace_width_mm(current_amps=2.0, temp_rise_c=10.0, copper_oz=1.0, external_layer=False)
        # External 2A @ 10C rise, 1oz copper is ~0.78 mm (~30.6 mils)
        self.assertGreater(ext["width_mm"], 0.7)
        self.assertLess(ext["width_mm"], 0.9)
        # Internal trace must be significantly wider than external for same current
        self.assertGreater(internal["width_mm"], ext["width_mm"] * 2.0)
        self.assertGreater(ext["voltage_drop_100mm_v"], 0.0)

        with self.assertRaises(ValueError):
            ipc2221_trace_width_mm(current_amps=0.0)

    def test_estimate_thermal_margin_states(self):
        safe = estimate_thermal_margin(power_watts=0.5, r_theta_ja_c_per_w=60.0, ambient_c=25.0, max_junction_c=125.0)
        self.assertEqual(safe["status"], "safe")
        self.assertEqual(safe["junction_temp_c"], 55.0)

        warn = estimate_thermal_margin(power_watts=1.5, r_theta_ja_c_per_w=60.0, ambient_c=25.0, max_junction_c=125.0)
        self.assertEqual(warn["status"], "warning")
        self.assertEqual(warn["thermal_margin_c"], 10.0)

        crit = estimate_thermal_margin(power_watts=2.0, r_theta_ja_c_per_w=60.0, ambient_c=25.0, max_junction_c=125.0)
        self.assertEqual(crit["status"], "critical")

    def test_analyze_power_rails_ldo_buck_overload_and_unknown_rail(self):
        rails = [
            {"name": "3V3", "voltage_v": 3.3, "max_current_ma": 500, "regulator_type": "ldo", "input_voltage_v": 5.0},
            {"name": "5V", "voltage_v": 5.0, "max_current_ma": 1000, "regulator_type": "buck", "input_voltage_v": 12.0, "efficiency": 0.90},
        ]
        loads = [
            {"name": "ESP32", "rail": "3V3", "typical_ma": 160, "peak_ma": 420},
            {"name": "MPU6050", "rail": "3V3", "typical_ma": 4, "peak_ma": 5},
            {"name": "Servo", "rail": "5V", "typical_ma": 300, "peak_ma": 1200},
            {"name": "OrphanSensor", "rail": "1V8", "typical_ma": 10, "peak_ma": 15},
        ]
        report = analyze_power_rails(rails, loads)
        self.assertFalse(report["ok"])
        self.assertEqual(report["unknown_rail_loads"], ["OrphanSensor->1V8"])

        by_name = {r["name"]: r for r in report["rails"]}
        self.assertEqual(by_name["3V3"]["status"], "warning")  # 425/500 = 85%
        self.assertAlmostEqual(by_name["3V3"]["regulator_dissipation_w"], (5.0 - 3.3) * 0.425, places=3)
        self.assertEqual(by_name["5V"]["status"], "overload")  # 1200 > 1000
        self.assertGreater(by_name["5V"]["regulator_dissipation_w"], 0.6)

    def test_audit_decoupling_capacitors_and_parser(self):
        self.assertAlmostEqual(parse_capacitance_farads("100nF"), 1e-7)
        self.assertAlmostEqual(parse_capacitance_farads("0.1uF"), 1e-7)
        self.assertIsNone(parse_capacitance_farads("invalid"))

        components = [
            {"ref": "U1", "value": "ESP32-S3"},
            {"ref": "U2", "value": "MPU6050"},
            {"ref": "C1", "value": "100nF"},
            {"ref": "C2", "value": "10uF"},  # Bulk cap, not 10nF-1uF bypass
        ]
        nets = [
            {"name": "3V3", "pins": ["U1.VDD", "U2.VCC", "C1.1", "C2.1"]},
        ]
        audit = audit_decoupling_capacitors(components, nets)
        self.assertFalse(audit["ok"])
        self.assertEqual(audit["checked_ics"], 2)
        self.assertEqual(len(audit["findings"]), 1)
        self.assertIn("only 1 bypass capacitor", audit["findings"][0]["message"])


if __name__ == "__main__":
    unittest.main()

"""Unit tests for backend.services.drc_fab_readiness."""

from __future__ import annotations

import unittest

from backend.services.drc_fab_readiness import PcbDesignMetrics, audit_fab_readiness


class TestDrcFabReadiness(unittest.TestCase):
    def test_clean_jlcpcb_2layer_board_passes(self) -> None:
        design = PcbDesignMetrics(
            min_trace_mm=0.20,
            min_clearance_mm=0.20,
            min_via_drill_mm=0.35,
            min_via_pad_mm=0.70,
            edge_clearance_mm=0.50,
            silkscreen_width_mm=0.20,
            board_width_mm=80.0,
            board_height_mm=60.0,
        )
        report = audit_fab_readiness(design, "jlcpcb_2layer")
        self.assertEqual(report["status"], "fab_ready")
        self.assertEqual(report["readiness_score"], 100)
        self.assertEqual(report["error_count"], 0)
        self.assertAlmostEqual(report["annular_ring_mm"], 0.175, places=3)

    def test_tight_trace_and_via_triggers_advanced_upcharge(self) -> None:
        design = PcbDesignMetrics(
            min_trace_mm=0.10,
            min_clearance_mm=0.10,
            min_via_drill_mm=0.30,
            min_via_pad_mm=0.60,
            edge_clearance_mm=0.50,
            silkscreen_width_mm=0.20,
            board_width_mm=50.0,
            board_height_mm=50.0,
        )
        report = audit_fab_readiness(design, "jlcpcb_2layer")
        self.assertEqual(report["status"], "advanced_upcharge")
        self.assertEqual(report["error_count"], 2)

        # Same board passes JLCPCB 4-layer standard rules
        report_4l = audit_fab_readiness(design, "jlcpcb_4layer")
        self.assertEqual(report_4l["status"], "fab_ready")

    def test_broken_annular_ring_and_oversized_board_unmanufacturable(self) -> None:
        design = PcbDesignMetrics(
            min_trace_mm=0.05,
            min_clearance_mm=0.05,
            min_via_drill_mm=0.10,
            min_via_pad_mm=0.15,
            edge_clearance_mm=0.10,
            silkscreen_width_mm=0.08,
            board_width_mm=500.0,
            board_height_mm=100.0,
        )
        report = audit_fab_readiness(design, "oshpark_2layer")
        self.assertEqual(report["status"], "unmanufacturable")
        self.assertGreaterEqual(report["error_count"], 5)

        with self.assertRaises(ValueError):
            audit_fab_readiness(design, "unknown_fab")


if __name__ == "__main__":
    unittest.main()

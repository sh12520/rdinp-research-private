#!/usr/bin/env python3
"""Strict integer boundary tests for the V3-B0 A=9 timing envelope."""
import json
import unittest
from pathlib import Path

from analyze_rdinp_v3b0_timing_feasibility_envelope import (
    REGISTRY, build_envelope, strict_a9_envelope,
)


class StrictA9TimingEnvelopeTests(unittest.TestCase):
    def test_known_freshness_synthetic_point_has_9_2ms_margin(self):
        result = strict_a9_envelope(80_000_000, 100_000, 70_000_000)
        self.assertEqual(result["immutableDeadlineNs"], 720_000_000)
        self.assertEqual(result["worstA9CompletionBoundNs"], 710_800_000)
        self.assertEqual(result["strictMarginNs"], 9_200_000)
        self.assertTrue(result["strictA9ArithmeticPass"])

    def test_same_synthetic_latency_under_ordinary_rto(self):
        result = strict_a9_envelope(250_000_000, 100_000, 70_000_000)
        self.assertEqual(result["strictMarginNs"], 179_200_000)
        self.assertTrue(result["strictA9ArithmeticPass"])

    def test_freshness_l2_latch_budget_is_strictly_less_than_margin(self):
        self.assertEqual(strict_a9_envelope(80_000_000, 100_000, 79_199_999)["strictMarginNs"], 1)
        self.assertFalse(strict_a9_envelope(80_000_000, 100_000, 79_200_000)["strictA9ArithmeticPass"])
        self.assertEqual(strict_a9_envelope(80_000_000, 100_000, 79_200_000)["strictMarginNs"], 0)

    def test_maximum_integer_dispatch_bound_respects_strict_boundary(self):
        inside = strict_a9_envelope(80_000_000, 1_249_999, 70_000_000)
        equality = strict_a9_envelope(80_000_000, 1_250_000, 70_000_000)
        self.assertEqual(inside["strictMarginNs"], 8)
        self.assertTrue(inside["strictA9ArithmeticPass"])
        self.assertEqual(equality["strictMarginNs"], 0)
        self.assertFalse(equality["strictA9ArithmeticPass"])

    def test_maximum_integer_dispatch_for_both_candidate_rtos(self):
        ordinary = strict_a9_envelope(250_000_000, 22_499_999, 70_000_000)
        freshness = strict_a9_envelope(80_000_000, 1_249_999, 70_000_000)
        self.assertEqual(ordinary["strictMarginNs"], 8)
        self.assertEqual(freshness["strictMarginNs"], 8)
        self.assertEqual(ordinary["maximumIntegerDispatchLagNsForCompletionBound"], 22_499_999)
        self.assertEqual(freshness["maximumIntegerDispatchLagNsForCompletionBound"], 1_249_999)

    def test_no_nonnegative_completion_bound_when_dispatch_consumes_budget(self):
        result = strict_a9_envelope(80_000_000, 10_000_000, 0)
        self.assertEqual(result["strictMarginNs"], 0)
        self.assertIsNone(result["maximumIntegerCompletionBoundNsForDispatchLag"])
        self.assertFalse(result["strictA9ArithmeticPass"])

    def test_rejects_boolean_float_and_negative_inputs(self):
        for args in ((80_000_000, True, 1), (80_000_000, 1.5, 1),
                     (80_000_000, -1, 1), (0, 0, 0)):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    strict_a9_envelope(*args)

    def test_registry_sensitive_results_keep_d11_and_host_gates_blocked(self):
        registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
        result = build_envelope(registry)
        self.assertEqual(sum(row["operationFamilyCount"] for row in result["rtoProfileResults"]), 12)
        self.assertTrue(result["allHostBoundsUnproven"])
        self.assertFalse(result["qualificationEligible"])
        self.assertFalse(result["formalHostRunAllowed"])
        self.assertTrue(all(row["candidateEndpointStatus"] == "UNRESOLVED_D11"
                            for row in result["rtoProfileResults"]))

    def test_each_profile_sensitivity_row_is_conditional_not_a_host_gate(self):
        result = build_envelope(json.loads(REGISTRY.read_text(encoding="utf-8")))
        for profile in result["rtoProfileResults"]:
            self.assertEqual(profile["allFamilyProtocolDeadlineGates"], "BLOCKED_D11_AND_UNPROVEN_D_R")
            self.assertIsNone(profile["registeredDispatchBoundNs"])
            self.assertIsNone(profile["registeredCompletionBoundNs"])
            self.assertEqual(len(profile["sensitivityGrid"]), 36)


if __name__ == "__main__":
    unittest.main(verbosity=2)

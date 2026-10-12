#!/usr/bin/env python3
"""Synthetic boundary tests for the V3-B0 response timing endpoint audit."""
import unittest

from audit_rdinp_v3b0_terminal_latch_timing_endpoint import audit, strict_a9_margin_ns


class StrictA9EndpointArithmeticTests(unittest.TestCase):
    def test_semantic_profile_margin_is_9_2_ms(self):
        self.assertEqual(strict_a9_margin_ns(80_000_000, 100_000, 70_000_000, 9), 9_200_000)

    def test_terminal_latch_overhead_must_fit_remaining_margin(self):
        self.assertEqual(strict_a9_margin_ns(80_000_000, 100_000, 79_199_999, 9), 1)
        self.assertEqual(strict_a9_margin_ns(80_000_000, 100_000, 79_200_000, 9), 0)
        self.assertEqual(strict_a9_margin_ns(80_000_000, 100_000, 79_200_001, 9), -1)

    def test_strict_boundary_equality_does_not_pass(self):
        margin = strict_a9_margin_ns(80_000_000, 100_000, 79_200_000, 9)
        self.assertFalse(margin > 0)

    def test_non_integer_or_negative_values_are_rejected(self):
        with self.assertRaises(ValueError):
            strict_a9_margin_ns(80_000_000, 0.5, 70_000_000, 9)
        with self.assertRaises(ValueError):
            strict_a9_margin_ns(80_000_000, -1, 70_000_000, 9)


class SourceReconciliationTests(unittest.TestCase):
    def test_current_profile_has_semantic_but_no_latch_endpoint(self):
        result = audit()
        timing = result["candidateTiming"]
        self.assertEqual(timing["registeredResponseLatencyEndpoint"], "semanticDecisionMonoNs")
        self.assertIsNone(timing["terminalLatchBoundNs"])
        self.assertEqual(timing["terminalLatchEndpointStrictA9Gate"],
                         "NOT_EVALUABLE_NO_REGISTERED_LATCH_BOUND")

    def test_existing_d11_case_is_a_semantic_pass_but_l2_reject(self):
        result = audit()
        case = result["d11Counterexample"]
        self.assertEqual(case["policyB_semanticDecisionOutcome"], "ACCEPTED")
        self.assertEqual(case["policyB_semanticClaim"], "PASS")
        self.assertEqual(case["policyB_terminalLatchOutcome"], "NO_RESPONSE_ACCEPTED")

    def test_audit_preserves_open_and_synthetic_scope(self):
        result = audit()
        self.assertEqual(result["status"], "OPEN_D11_ENDPOINT_NOT_CLOSED")
        self.assertIn("no host measurement", result["scope"])
        self.assertTrue(all(result["checks"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)

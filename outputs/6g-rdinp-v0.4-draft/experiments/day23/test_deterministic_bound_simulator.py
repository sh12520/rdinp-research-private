from __future__ import annotations

import unittest

from deterministic_bound_simulator import (
    BoundProfile,
    boundary_cases,
    directional_bound_ms,
    enumerate_in_bound,
    evaluate_path,
)


class DeterministicBoundTests(unittest.TestCase):
    def setUp(self):
        self.profile = BoundProfile(2, 25, 20, 10, 1)

    def test_day21_default_ir_bound_is_82ms(self):
        self.assertEqual(82, directional_bound_ms(self.profile))

    def test_exact_bound_is_inclusive(self):
        row = boundary_cases(self.profile)[0]
        self.assertEqual("DELIVERED_AND_PROCESSED", row["outcome"])
        self.assertEqual(82, row["terminalTimeMs"])
        self.assertEqual(0, row["deadlineViolation"])

    def test_one_ms_short_is_rejected_before_send(self):
        row = boundary_cases(self.profile)[1]
        self.assertEqual("REJECTED_BEFORE_SEND", row["outcome"])
        self.assertEqual("INSUFFICIENT_TIME_BUDGET", row["reasonCode"])
        self.assertEqual(0, row["successClaim"])

    def test_b_losses_recover_b_plus_one_does_not_claim_success(self):
        exact, _, extra_loss, *_ = boundary_cases(self.profile)
        self.assertEqual(1, exact["successClaim"])
        self.assertEqual("ASSUMPTION_BOUND_EXCEEDED", extra_loss["reasonCode"])
        self.assertEqual("LOSS_BOUND_EXCEEDED", extra_loss["injectedViolationClass"])
        self.assertEqual(0, extra_loss["successClaim"])

    def test_each_component_violation_terminates_at_guard(self):
        for row in boundary_cases(self.profile)[2:]:
            self.assertEqual("TERMINATED_AT_GUARD", row["outcome"])
            self.assertEqual(82, row["terminalTimeMs"])
            self.assertEqual(0, row["deadlineViolation"])

    def test_every_in_bound_grid_case_completes_by_h(self):
        rows = list(enumerate_in_bound(self.profile))
        self.assertGreater(len(rows), 1)
        self.assertTrue(all(row["successClaim"] == 1 for row in rows))
        self.assertTrue(all(row["terminalTimeMs"] <= row["calculatedBoundMs"] for row in rows))

    def test_invalid_profile_is_rejected(self):
        with self.assertRaises(ValueError):
            directional_bound_ms(BoundProfile(-1, 25, 20, 10, 1))

    def test_unexpected_in_bound_timeout_is_impossible(self):
        for b in range(4):
            profile = BoundProfile(b, 5+b, 7+b, b, b)
            for row in enumerate_in_bound(profile):
                self.assertNotEqual("TIME_BUDGET_EXCEEDED", row["reasonCode"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

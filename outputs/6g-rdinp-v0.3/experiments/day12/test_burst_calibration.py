from __future__ import annotations

import random
import unittest

from run_burst_calibration import (
    REGIMES,
    evaluate_seed,
    ge_losses,
    loss_run_lengths,
    nearest_rank,
    stationary_loss_probability,
)


class BurstCalibrationTests(unittest.TestCase):
    def test_loss_run_extraction(self):
        self.assertEqual([2, 1, 3], loss_run_lengths([True, True, False, True, False, True, True, True]))

    def test_nearest_rank(self):
        self.assertEqual(4, nearest_rank([1, 2, 3, 4], 0.95))
        self.assertEqual(0, nearest_rank([], 0.95))

    def test_generator_is_reproducible(self):
        first = ge_losses(1000, random.Random(7), REGIMES["moderate"])
        second = ge_losses(1000, random.Random(7), REGIMES["moderate"])
        self.assertEqual(first, second)

    def test_stationary_loss_order_matches_regime_order(self):
        probabilities = [stationary_loss_probability(REGIMES[name]) for name in ("mild", "moderate", "severe")]
        self.assertLess(probabilities[0], probabilities[1])
        self.assertLess(probabilities[1], probabilities[2])

    def test_guard_margin_is_monotone_for_each_regime(self):
        for regime in REGIMES:
            rows = {row["strategy"]: row for row in evaluate_seed(regime, 30001)}
            self.assertGreaterEqual(rows["GE_MAX_PLUS_2"]["boundIR"], rows["GE_TRAIN_MAX"]["boundIR"])
            self.assertGreaterEqual(rows["GE_MAX_PLUS_2"]["boundRI"], rows["GE_TRAIN_MAX"]["boundRI"])
            self.assertLessEqual(rows["GE_MAX_PLUS_2"]["violationRate"], rows["GE_TRAIN_MAX"]["violationRate"])
            self.assertGreaterEqual(rows["GE_MAX_PLUS_2"]["declaredTransmissionBudget"], rows["GE_TRAIN_MAX"]["declaredTransmissionBudget"])

    def test_empirical_profiles_are_not_marked_deterministic(self):
        for row in evaluate_seed("mild", 30002):
            self.assertEqual("EMPIRICAL_PROBABILISTIC", row["assuranceClass"])
            self.assertFalse(row["eligibleForDeterministicAdmission"])


if __name__ == "__main__":
    unittest.main(verbosity=2)


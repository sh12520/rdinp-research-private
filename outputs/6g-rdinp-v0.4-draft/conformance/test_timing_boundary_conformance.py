from __future__ import annotations

import sys
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REFERENCE = ROOT / "reference"
DAY23 = ROOT / "experiments" / "day23"
sys.path.insert(0, str(REFERENCE))
sys.path.insert(0, str(DAY23))

from profile_lifecycle import calculate_directional_bound_ms  # noqa: E402
from deterministic_bound_simulator import (  # noqa: E402
    boundary_cases,
    directional_bound_ms,
)
from run_deterministic_bound_study import profiles  # noqa: E402


def guarantee_profile(profile):
    return {
        "maxConsecutiveLossesIR": profile.max_consecutive_losses,
        "maxConsecutiveLossesRI": profile.max_consecutive_losses,
        "retryIntervalMsIR": profile.retry_interval_ms,
        "retryIntervalMsRI": profile.retry_interval_ms,
        "maxOneWayDelayMsIR": profile.max_one_way_delay_ms,
        "maxOneWayDelayMsRI": profile.max_one_way_delay_ms,
        "maxReceiverProcessingTimeMsIR": profile.max_processing_ms,
        "maxReceiverProcessingTimeMsRI": profile.max_processing_ms,
        "maxClockSkewMs": profile.max_clock_skew_ms,
        "assuranceClass": "LOWER_LAYER_DETERMINISTIC",
        "eligibleForDeterministicAdmission": True,
        "validUntil": "2026-09-10T00:00:00Z",
    }


class TimingBoundaryConformanceTests(unittest.TestCase):
    def test_reference_formula_matches_all_324_profiles(self):
        for _, profile in profiles():
            expected = directional_bound_ms(profile)
            self.assertEqual(expected, calculate_directional_bound_ms(guarantee_profile(profile), "IR"))
            self.assertEqual(expected, calculate_directional_bound_ms(guarantee_profile(profile), "RI"))

    def test_equality_is_inclusive_and_h_minus_one_rejects(self):
        for _, profile in profiles():
            exact, short, *_ = boundary_cases(profile)
            self.assertEqual("DELIVERED_AND_PROCESSED", exact["outcome"])
            self.assertEqual(exact["calculatedBoundMs"], exact["terminalTimeMs"])
            self.assertEqual("REJECTED_BEFORE_SEND", short["outcome"])
            self.assertEqual("INSUFFICIENT_TIME_BUDGET", short["reasonCode"])

    def test_b_plus_one_loss_fails_closed_at_guard(self):
        for _, profile in profiles():
            row = boundary_cases(profile)[2]
            self.assertEqual("LOSS_BOUND_EXCEEDED", row["injectedViolationClass"])
            self.assertEqual("ASSUMPTION_BOUND_EXCEEDED", row["reasonCode"])
            self.assertEqual(0, row["successClaim"])
            self.assertEqual(row["guardMs"], row["terminalTimeMs"])

    def test_component_plus_one_cases_fail_closed_at_guard(self):
        for _, profile in profiles():
            for row in boundary_cases(profile)[3:]:
                self.assertEqual("ASSUMPTION_BOUND_EXCEEDED", row["reasonCode"])
                self.assertEqual(0, row["successClaim"])
                self.assertEqual(0, row["deadlineViolation"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

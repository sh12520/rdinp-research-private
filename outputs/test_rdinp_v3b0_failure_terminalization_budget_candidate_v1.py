#!/usr/bin/env python3
"""Arithmetic tests for a retry-wait-only failure-terminalization worksheet."""
import unittest

from analyze_rdinp_v3b0_failure_terminalization_budget_candidate_v1 import calculate


class FailureTerminalizationBudgetCandidateTests(unittest.TestCase):
    def test_synthetic_candidate_profile_keeps_local_only_retry_wait_components(self):
        profile = {
            "profileId": "synthetic",
            "profileClass": "SYNTHETIC_ONLY",
            "burstBoundPerDirection": 2,
            "maxAttempts": 9,
            "rtoNs": "80000000",
            "maxRetryDispatchLagNs": "100000",
        }
        result = calculate(profile)
        self.assertEqual("720000000", result["inputs"]["operationDeadlineBudgetNs"])
        self.assertEqual("160200000", result["retryWaitOnly"]["perLogicalDeliveryNs"])
        self.assertEqual("320400000", result["cases"]["R_AUTHORITATIVE_REJECT"]["retryWaitAndDispatchComponentNs"])
        self.assertEqual("399600000", result["cases"]["R_AUTHORITATIVE_REJECT"]["residualForAllUnmodeledTermsNs"])
        self.assertEqual("480600000", result["cases"]["I_ABORT_THEN_R_TERMINATE"]["retryWaitAndDispatchComponentNs"])
        self.assertEqual("239400000", result["cases"]["I_ABORT_THEN_R_TERMINATE"]["residualForAllUnmodeledTermsNs"])
        self.assertTrue(result["claimBoundary"]["notEvidenceOfDeterministicTermination"])
        self.assertFalse(result["claimBoundary"]["hostQualified"])

    def test_never_substitutes_success_response_bound_for_failure_path(self):
        profile = {
            "profileId": "synthetic",
            "profileClass": "SYNTHETIC_ONLY",
            "burstBoundPerDirection": 2,
            "maxAttempts": 9,
            "rtoNs": "80000000",
            "maxRetryDispatchLagNs": "100000",
            "maxSuccessfulResponseLatencyNs": "1",
        }
        baseline = calculate(profile)
        profile["maxSuccessfulResponseLatencyNs"] = "79999999"
        changed_rmax = calculate(profile)
        self.assertEqual(baseline["cases"], changed_rmax["cases"])

    def test_rejects_invalid_burst_and_retry_timing(self):
        profile = {
            "profileId": "synthetic",
            "profileClass": "SYNTHETIC_ONLY",
            "burstBoundPerDirection": True,
            "maxAttempts": 9,
            "rtoNs": "80000000",
            "maxRetryDispatchLagNs": "100000",
        }
        with self.assertRaises(ValueError):
            calculate(profile)
        profile["burstBoundPerDirection"] = 2
        profile["maxRetryDispatchLagNs"] = "-1"
        with self.assertRaises(ValueError):
            calculate(profile)


if __name__ == "__main__":
    unittest.main(verbosity=2)

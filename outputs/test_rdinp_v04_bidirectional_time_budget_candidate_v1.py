import importlib.util
from pathlib import Path
import unittest


CHECKER = Path(__file__).resolve().parent / (
    "rdinp-v04-bidirectional-time-budget-candidate-v1.py"
)
_SPEC = importlib.util.spec_from_file_location("bidirectional_time_budget", str(CHECKER))
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
evaluate_profile = _MODULE.evaluate_profile
minimum_attempts = _MODULE.minimum_attempts


class BidirectionalTimeBudgetCandidateTests(unittest.TestCase):
    def test_b2_b2_synthetic_candidate_has_92ms_arithmetic_slack(self):
        result = evaluate_profile(
            request_bound=2,
            response_bound=2,
            max_attempts=9,
            rto_ns=80000000,
            dispatch_lag_bound_ns=100000,
            response_completion_bound_ns=70000000,
            operation_deadline_ns=720000000,
        )
        self.assertEqual(9, result["minimumAttempts"])
        self.assertEqual(710800000, result["worstCaseCompletionGuardNs"])
        self.assertEqual(9200000, result["deadlineSlackNs"])
        self.assertTrue(result["perAttemptResponseBeforeRtoGate"])
        self.assertTrue(result["strictOperationDeadlineGate"])
        self.assertTrue(result["arithmeticCandidateFeasible"])

    def test_deadline_is_strict_and_equality_fails_closed(self):
        result = evaluate_profile(2, 2, 9, 80000000, 100000,
                                  70000000, 710800000)
        self.assertEqual(0, result["deadlineSlackNs"])
        self.assertFalse(result["strictOperationDeadlineGate"])
        self.assertFalse(result["arithmeticCandidateFeasible"])

    def test_one_nanosecond_after_guard_passes_deadline_gate(self):
        result = evaluate_profile(2, 2, 9, 80000000, 100000,
                                  70000000, 710800001)
        self.assertTrue(result["strictOperationDeadlineGate"])

    def test_insufficient_attempt_budget_fails_even_with_long_deadline(self):
        result = evaluate_profile(2, 2, 8, 80000000, 100000,
                                  70000000, 900000000)
        self.assertFalse(result["attemptBudgetGate"])
        self.assertFalse(result["arithmeticCandidateFeasible"])

    def test_completion_equal_to_rto_is_not_timely_for_a_retrying_profile(self):
        result = evaluate_profile(1, 0, 2, 80000000, 0,
                                  80000000, 200000000)
        self.assertFalse(result["perAttemptResponseBeforeRtoGate"])
        self.assertFalse(result["arithmeticCandidateFeasible"])

    def test_known_initial_loss_runs_can_reduce_the_required_attempts(self):
        self.assertEqual(9, minimum_attempts(2, 2))
        self.assertEqual(6, minimum_attempts(2, 2, 0, 1))
        self.assertEqual(1, minimum_attempts(2, 2, 2, 2))
        result = evaluate_profile(2, 2, 1, 80000000, 100000,
                                  70000000, 720000000, 0, 2, 2)
        self.assertEqual(1, result["minimumAttempts"])
        self.assertTrue(result["arithmeticCandidateFeasible"])

    def test_directional_single_loss_profile_reduces_to_b_plus_one(self):
        for bound in range(5):
            self.assertEqual(bound + 1, minimum_attempts(bound, 0))
            self.assertEqual(bound + 1, minimum_attempts(0, bound))

    def test_invalid_or_partial_initial_counters_fail_closed(self):
        for args in ((2, 2, True, 0), (2, 2, 0, 3), (2, 2, 0, None)):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    minimum_attempts(*args)
        with self.assertRaises(ValueError):
            evaluate_profile(2, 2, 9, 0, 1, 2, 3)


if __name__ == "__main__":
    unittest.main()

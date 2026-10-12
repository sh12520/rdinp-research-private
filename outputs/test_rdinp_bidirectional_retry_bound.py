import unittest

from check_rdinp_bidirectional_retry_bound import (
    audit_pair,
    failure_traces_after_attempts,
)


class RetryBoundTests(unittest.TestCase):
    def test_zero_loss_needs_one_attempt(self):
        self.assertEqual(1, audit_pair(0, 0)["minimumGuaranteedAttempts"])

    def test_one_sided_loss_needs_b_plus_one(self):
        for bound in range(4):
            self.assertEqual(bound + 1, audit_pair(bound, 0)["minimumGuaranteedAttempts"])
            self.assertEqual(bound + 1, audit_pair(0, bound)["minimumGuaranteedAttempts"])

    def test_both_directions_b1_have_legal_two_attempt_failure(self):
        result = audit_pair(1, 1)
        self.assertFalse(result["legacyBudgetGuaranteed"])
        self.assertEqual(4, result["minimumGuaranteedAttempts"])
        self.assertTrue(failure_traces_after_attempts(1, 1, 2))
        self.assertEqual(3, len(result["failureWitnessBeforeMinimum"]))

    def test_both_directions_b2_need_nine(self):
        result = audit_pair(2, 2)
        self.assertFalse(result["legacyBudgetGuaranteed"])
        self.assertEqual(9, result["minimumGuaranteedAttempts"])
        self.assertEqual(8, len(result["failureWitnessBeforeMinimum"]))
        self.assertEqual({}, failure_traces_after_attempts(2, 2, 9))

    def test_all_small_directional_pairs(self):
        for request_bound in range(4):
            for response_bound in range(4):
                result = audit_pair(request_bound, response_bound)
                self.assertEqual((request_bound + 1) * (response_bound + 1),
                                 result["minimumGuaranteedAttempts"])

    def test_bound_holds_for_every_legal_prior_loss_run(self):
        for request_bound in range(4):
            for response_bound in range(4):
                attempts = (request_bound + 1) * (response_bound + 1)
                for initial_request_run in range(request_bound + 1):
                    for initial_response_run in range(response_bound + 1):
                        with self.subTest(request_bound=request_bound,
                                          response_bound=response_bound,
                                          initial_request_run=initial_request_run,
                                          initial_response_run=initial_response_run):
                            self.assertEqual({}, failure_traces_after_attempts(
                                request_bound, response_bound, attempts,
                                initial_request_run, initial_response_run))

    def test_suppressed_response_breaks_bound_even_with_legal_loss_runs(self):
        self.assertEqual({}, failure_traces_after_attempts(2, 2, 9))
        failing = failure_traces_after_attempts(
            2, 2, 9, allow_response_suppression=True)
        self.assertTrue(failing)
        self.assertTrue(any("REQUEST_DELIVERED_NO_RESPONSE" in trace
                            for trace in failing.values()))
        self.assertIn((0, 0), failing)

    def test_invalid_inputs_fail_closed(self):
        for bad in (-1, 1.5, True):
            with self.assertRaises(ValueError):
                failure_traces_after_attempts(bad, 1, 2)
        with self.assertRaisesRegex(ValueError, "initial loss runs"):
            failure_traces_after_attempts(1, 1, 4, initial_request_run=2)
        with self.assertRaisesRegex(ValueError, "nonnegative integers"):
            failure_traces_after_attempts(1, 1, 4, initial_response_run=True)
        with self.assertRaisesRegex(ValueError, "response suppression flag"):
            failure_traces_after_attempts(1, 1, 4, allow_response_suppression=1)


if __name__ == "__main__":
    unittest.main()

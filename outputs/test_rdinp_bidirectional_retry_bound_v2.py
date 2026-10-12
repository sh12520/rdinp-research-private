import unittest

from check_rdinp_bidirectional_retry_bound import failure_traces_after_attempts
from check_rdinp_bidirectional_retry_bound_v2 import (
    audit_all_initial_states,
    load_v1,
    minimum_attempts_from_state,
)


class TightInitialStateBoundTests(unittest.TestCase):
    def test_every_legal_small_state_has_exact_minimum(self):
        result = audit_all_initial_states(load_v1(), max_bound=5)
        self.assertEqual(36, result["boundPairsChecked"])
        self.assertEqual(441, result["legalInitialCounterStatesChecked"])
        self.assertEqual(441, result["failureAtOneBelowMinimumWitnessesChecked"])
        self.assertEqual(441, result["noFailureAtStateSpecificMinimumChecks"])

    def test_zero_initial_runs_recover_global_product_bound(self):
        for request_bound in range(6):
            for response_bound in range(6):
                self.assertEqual(
                    (request_bound + 1) * (response_bound + 1),
                    minimum_attempts_from_state(request_bound, response_bound),
                )

    def test_nonzero_initial_runs_can_tighten_but_never_exceed_global_bound(self):
        samples = (
            (2, 2, 1, 2, 2),
            (2, 2, 0, 1, 6),
            (2, 2, 2, 0, 7),
            (1, 1, 1, 1, 1),
        )
        for request_bound, response_bound, request_run, response_run, expected in samples:
            with self.subTest(q0=request_run, r0=response_run):
                exact = minimum_attempts_from_state(
                    request_bound, response_bound, request_run, response_run
                )
                self.assertEqual(expected, exact)
                self.assertLessEqual(
                    exact, (request_bound + 1) * (response_bound + 1)
                )
                self.assertEqual({}, failure_traces_after_attempts(
                    request_bound, response_bound, exact,
                    request_run, response_run,
                ))

    def test_invalid_state_counters_fail_closed(self):
        for values in ((1, 1, 2, 0), (1, 1, 0, 2), (1, 1, True, 0),
                       (-1, 1, 0, 0)):
            with self.subTest(values=values):
                with self.assertRaises(ValueError):
                    minimum_attempts_from_state(*values)


if __name__ == "__main__":
    unittest.main()

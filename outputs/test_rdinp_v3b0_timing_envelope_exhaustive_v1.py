#!/usr/bin/env python3
"""Independent small-integer oracle for strict A=1..9 deadline bounds."""
import unittest

from analyze_rdinp_v3b0_timing_feasibility_envelope import strict_a9_envelope


class ExhaustiveStrictIntegerEnvelopeOracleTests(unittest.TestCase):
    def test_formula_and_integer_maxima_match_direct_deadline_oracle(self):
        checked = 0
        for rto_ns in range(1, 21):
            for attempts in range(1, 10):
                transitions = attempts - 1
                for dispatch_ns in range(rto_ns + 2):
                    for completion_ns in range(rto_ns + 2):
                        result = strict_a9_envelope(
                            rto_ns, dispatch_ns, completion_ns, attempts=attempts
                        )
                        direct_deadline_ns = attempts * rto_ns
                        direct_completion_ns = transitions * (rto_ns + dispatch_ns) + completion_ns
                        direct_pass = direct_completion_ns < direct_deadline_ns
                        direct_margin_ns = direct_deadline_ns - direct_completion_ns
                        self.assertEqual(result["immutableDeadlineNs"], direct_deadline_ns)
                        self.assertEqual(result["worstA9CompletionBoundNs"], direct_completion_ns)
                        self.assertEqual(result["strictMarginNs"], direct_margin_ns)
                        self.assertEqual(result["strictA9ArithmeticPass"], direct_pass)

                        expected_max_dispatch = None
                        if transitions > 0 and completion_ns < rto_ns:
                            expected_max_dispatch = (rto_ns - completion_ns - 1) // transitions
                        self.assertEqual(
                            result["maximumIntegerDispatchLagNsForCompletionBound"],
                            expected_max_dispatch,
                        )

                        expected_max_completion = rto_ns - transitions * dispatch_ns - 1
                        if expected_max_completion < 0:
                            expected_max_completion = None
                        self.assertEqual(
                            result["maximumIntegerCompletionBoundNsForDispatchLag"],
                            expected_max_completion,
                        )
                        checked += 1
        self.assertEqual(checked, sum(9 * (rto_ns + 2) ** 2 for rto_ns in range(1, 21)))


if __name__ == "__main__":
    unittest.main(verbosity=2)

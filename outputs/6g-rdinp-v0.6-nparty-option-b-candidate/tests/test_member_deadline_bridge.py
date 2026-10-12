"""Finite arithmetic checks; synthetic bounds are not clock qualification."""

import copy
import json
import unittest
from pathlib import Path

from member_deadline_bridge import (audit_local_deadline_bridge,
                                    outward_round_interval_ns)


PLAN = json.loads((Path(__file__).parents[1] /
                   "example-b2-three-member-plan.json").read_text(encoding="utf-8"))


class MemberDeadlineBridgeTests(unittest.TestCase):
    def test_current_example_lacks_margin_for_symmetric_hundred_ms_bound(self):
        result = audit_local_deadline_bridge(PLAN, -100, 100)
        self.assertEqual(1025, result["coordinatorTerminalGuardMs"])
        self.assertEqual(1100, result["coordinatorTerminalDeadlineMs"])
        self.assertEqual(1000, result["memberSafeCutoffMs"])
        self.assertEqual(75, result["availableCoordinatorMarginMs"])
        self.assertEqual(200, result["offsetIntervalWidthMs"])
        self.assertEqual(1226, result["minimumStrictCoordinatorDeadlineMs"])
        self.assertFalse(result["algebraicTimelySufficient"])
        self.assertFalse(result["formalClockQualification"])
        # At these exactly representable bounds, a delivery at guard is still
        # before the coordinator deadline, but member time exceeds its cutoff.
        self.assertLess(1025, 1100)
        self.assertGreaterEqual(1025 + 100, result["memberSafeCutoffMs"])

    def test_narrower_bound_passes_and_equality_does_not(self):
        narrow = audit_local_deadline_bridge(PLAN, -20, 20)
        self.assertTrue(narrow["algebraicTimelySufficient"])
        self.assertEqual(1080, narrow["memberSafeCutoffMs"])
        self.assertLess(1025 + 20, 1080)
        for terminal_deadline, expected in ((1225, False), (1226, True)):
            with self.subTest(deadline=terminal_deadline):
                plan = copy.deepcopy(PLAN)
                plan["terminalDeadlineMs"] = terminal_deadline
                result = audit_local_deadline_bridge(plan, -100, 100)
                self.assertEqual(expected, result["algebraicTimelySufficient"])

    def test_finite_safety_and_liveness_match_strict_inequality(self):
        for guard in range(1, 6):
            for deadline in range(guard + 1, 9):
                for lower in range(-2, 3):
                    for upper in range(lower, 3):
                        cutoff = deadline + lower
                        if cutoff <= 0:
                            continue
                        # Every integer-offset observation classified timely
                        # must precede the coordinator deadline.
                        for coordinator_time in range(0, deadline + 1):
                            for theta in range(lower, upper + 1):
                                member_time = coordinator_time + theta
                                if member_time < cutoff:
                                    self.assertLess(coordinator_time, deadline)
                        all_guaranteed_deliveries_timely = all(
                            coordinator_time + theta < cutoff
                            for coordinator_time in range(0, guard + 1)
                            for theta in range(lower, upper + 1))
                        self.assertEqual(guard + upper < cutoff,
                                         all_guaranteed_deliveries_timely)

    def test_outward_rounding_and_invalid_inputs(self):
        self.assertEqual((-1, 1), outward_round_interval_ns(-1, 1))
        self.assertEqual((-100, 100), outward_round_interval_ns(
            -100000000, 100000000))
        with self.assertRaisesRegex(ValueError, "invalid signed offset"):
            outward_round_interval_ns(2, 1)
        with self.assertRaisesRegex(ValueError, "invalid whole-run"):
            audit_local_deadline_bridge(PLAN, True, 0)
        invalid_plan = copy.deepcopy(PLAN)
        invalid_plan["maxWireDatagrams"] = 0
        with self.assertRaisesRegex(ValueError, "group timing plan invalid"):
            audit_local_deadline_bridge(invalid_plan, 0, 0)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import unittest

from concurrent_resource_simulator import (
    CAPACITY_LOWER_BOUND,
    METHOD_FULL,
    METHOD_MESSAGE,
    METHOD_NO_PENDING,
    METHODS,
    make_scenario_tape,
    run_scenario,
)


class ConcurrentResourceTests(unittest.TestCase):
    def test_common_tape_is_reproducible(self):
        self.assertEqual(make_scenario_tape(1, 8), make_scenario_tape(1, 8))

    def test_all_methods_return_required_metrics(self):
        tape = make_scenario_tape(2, 4)
        for method in METHODS:
            row = run_scenario(
                method=method, concurrency=4, change_probability=0.5,
                loss_probability=0.15, seed=2, tape=tape,
            )
            self.assertIn("capacityViolation", row)
            self.assertIn("feasibleUtilization", row)
            self.assertIn("safeUtilization", row)
            self.assertIn("pendingHoldUnitMs", row)
            self.assertIn("p95ConfirmedLatencyMs", row)

    def test_full_rdinp_never_exceeds_declared_lower_bound(self):
        for concurrency in (2, 4, 8, 16):
            for seed in range(100, 300):
                row = run_scenario(
                    method=METHOD_FULL, concurrency=concurrency,
                    change_probability=0.75, loss_probability=0.15, seed=seed,
                )
                self.assertEqual(0, row["lowerBoundViolated"])
                self.assertLessEqual(row["maximumProtectedAllocation"], CAPACITY_LOWER_BOUND)
                self.assertEqual(0, row["capacityViolation"])

    def test_constructed_message_baseline_can_oversell(self):
        observed = 0
        for seed in range(300, 600):
            row = run_scenario(
                method=METHOD_MESSAGE, concurrency=16,
                change_probability=0.75, loss_probability=0.05, seed=seed,
            )
            observed += int(row["capacityViolation"])
        self.assertGreater(observed, 0)

    def test_pending_preserves_more_inflight_commits_than_ablation(self):
        full_preserved = 0
        no_pending_preserved = 0
        races = 0
        for seed in range(600, 1000):
            tape = make_scenario_tape(seed, 8)
            full = run_scenario(
                method=METHOD_FULL, concurrency=8, change_probability=1.0,
                loss_probability=0.15, seed=seed, tape=tape,
            )
            ablated = run_scenario(
                method=METHOD_NO_PENDING, concurrency=8, change_probability=1.0,
                loss_probability=0.15, seed=seed, tape=tape,
            )
            races += full["inFlightRaceN"]
            full_preserved += full["inFlightPreservedN"]
            no_pending_preserved += ablated["inFlightPreservedN"]
        self.assertGreater(races, 0)
        self.assertGreater(full_preserved, no_pending_preserved)

    def test_only_full_protocol_pays_pending_state_cost(self):
        full_cost = 0
        ablated_cost = 0
        for seed in range(1200, 1300):
            tape = make_scenario_tape(seed, 8)
            full_cost += run_scenario(
                method=METHOD_FULL, concurrency=8, change_probability=1.0,
                loss_probability=0.15, seed=seed, tape=tape,
            )["pendingHoldUnitMs"]
            ablated_cost += run_scenario(
                method=METHOD_NO_PENDING, concurrency=8, change_probability=1.0,
                loss_probability=0.15, seed=seed, tape=tape,
            )["pendingHoldUnitMs"]
        self.assertGreater(full_cost, 0)
        self.assertEqual(0, ablated_cost)

    def test_change_never_exceeds_declared_drop(self):
        for seed in range(1000, 1100):
            tape = make_scenario_tape(seed, 4)
            self.assertGreaterEqual(tape.actual_drop, 0)
            self.assertLessEqual(tape.actual_drop, 25)


if __name__ == "__main__":
    unittest.main(verbosity=2)

from __future__ import annotations

import unittest

from multi_resource_simulator import (
    METHOD_ATOMIC,
    METHOD_EAGER,
    METHOD_ORDERED,
    METHOD_UNORDERED,
    RequestTape,
    ScenarioTape,
    make_scenario_tape,
    run_scenario,
)


def forced_cycle_tape(commit_success: bool = True) -> ScenarioTape:
    good = (0.9, 0.9, 0.9)
    bad = (0.0, 0.0, 0.0)
    commit = good if commit_success else bad
    return ScenarioTape(2, (
        RequestTape("n-00", 0, (60, 60), (0, 1), good, commit),
        RequestTape("n-01", 0, (60, 60), (1, 0), good, commit),
    ))


class MultiResourceSimulatorTests(unittest.TestCase):
    def test_eager_commit_creates_partial_bundle_without_scalar_oversell(self):
        result = run_scenario(method=METHOD_EAGER, concurrency=2, dimensions=2, loss_probability=.1, seed=1, tape=forced_cycle_tape())
        self.assertEqual(1, result["bundleAtomicityViolation"])
        self.assertEqual(2, result["partialCommitRequestCount"])
        self.assertEqual(0, result["scalarCapacityViolation"])

    def test_unordered_hold_and_wait_detects_cycle(self):
        result = run_scenario(method=METHOD_UNORDERED, concurrency=2, dimensions=2, loss_probability=.1, seed=1, tape=forced_cycle_tape())
        self.assertEqual(1, result["deadlockDetected"])
        self.assertEqual(0, result["bundleAtomicityViolation"])
        self.assertGreater(result["partialHoldUnitRounds"], 0)
        self.assertEqual([0, 0], result["tentativeVector"])

    def test_canonical_order_removes_cycle_but_not_partial_hold(self):
        result = run_scenario(method=METHOD_ORDERED, concurrency=2, dimensions=2, loss_probability=.1, seed=1, tape=forced_cycle_tape())
        self.assertEqual(0, result["deadlockDetected"])
        self.assertEqual(0, result["bundleAtomicityViolation"])
        self.assertGreater(result["partialHoldUnitRounds"], 0)

    def test_atomic_vector_is_all_or_nothing(self):
        result = run_scenario(method=METHOD_ATOMIC, concurrency=2, dimensions=2, loss_probability=.1, seed=1, tape=forced_cycle_tape())
        self.assertEqual(0, result["bundleAtomicityViolation"])
        self.assertEqual(0, result["deadlockDetected"])
        self.assertEqual(0, result["partialHoldUnitRounds"])
        self.assertEqual(1, result["completedBundles"])

    def test_failed_atomic_commit_releases_whole_bundle_at_deadline(self):
        result = run_scenario(method=METHOD_ATOMIC, concurrency=2, dimensions=2, loss_probability=.1, seed=1, tape=forced_cycle_tape(False))
        self.assertEqual(0, result["completedBundles"])
        self.assertEqual(0, result["partialHoldUnitRounds"])
        self.assertGreater(result["tentativeHoldUnitRounds"], 0)
        self.assertEqual([0, 0], result["tentativeVector"])
        self.assertEqual(1, result["terminalAllOrNothing"])

    def test_atomic_random_grid_preserves_invariants(self):
        for dimensions in (2, 3):
            for concurrency in (2, 8, 16):
                for seed in range(100):
                    tape = make_scenario_tape(seed, concurrency, dimensions)
                    result = run_scenario(method=METHOD_ATOMIC, concurrency=concurrency, dimensions=dimensions, loss_probability=.3, seed=seed, tape=tape)
                    self.assertEqual(0, result["bundleAtomicityViolation"])
                    self.assertEqual(0, result["deadlockDetected"])
                    self.assertEqual(0, result["scalarCapacityViolation"])
                    self.assertEqual([0] * dimensions, result["tentativeVector"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

from __future__ import annotations

import unittest

from burst_slack_simulator import (
    GEProfile,
    MAX_COMMIT_NETWORK_MS,
    POLICY_HOLD_DEADLINE,
    POLICY_IMMEDIATE,
    PROFILES,
    SLACKS_MS,
    make_randomness,
    materialize_channel,
    policies,
    run_trial,
)


class BurstSlackTests(unittest.TestCase):
    def test_policy_inventory_and_analytical_maximum(self) -> None:
        self.assertIn(POLICY_IMMEDIATE, policies())
        self.assertIn(POLICY_HOLD_DEADLINE, policies())
        self.assertEqual(65, MAX_COMMIT_NETWORK_MS)
        self.assertEqual(65, max(SLACKS_MS))

    def test_common_randomness_is_reproducible(self) -> None:
        tape = make_randomness(1)
        self.assertEqual(tape, make_randomness(1))
        self.assertEqual(
            materialize_channel(PROFILES[1], tape.initial_ir, tape.ir_attempts),
            materialize_channel(PROFILES[1], tape.initial_ir, tape.ir_attempts),
        )

    def test_65ms_preserves_every_delivered_valid_race(self) -> None:
        for profile in PROFILES:
            for seed in range(1000, 1400):
                row = run_trial(profile=profile, policy="slack-65ms", seed=seed)
                if row["raceEligible"]:
                    self.assertEqual(1, row["commitPreserved"])

    def test_immediate_release_never_preserves_race(self) -> None:
        observed = 0
        for seed in range(2000, 2400):
            row = run_trial(profile=PROFILES[1], policy=POLICY_IMMEDIATE, seed=seed)
            if row["raceEligible"]:
                observed += 1
                self.assertEqual(0, row["commitPreserved"])
        self.assertGreater(observed, 0)

    def test_more_slack_never_reduces_preservation_for_same_tape(self) -> None:
        for seed in range(3000, 3200):
            values = []
            for slack in SLACKS_MS:
                row = run_trial(profile=PROFILES[2], policy=f"slack-{slack}ms", seed=seed)
                if row["raceEligible"]:
                    values.append(row["commitPreserved"])
            self.assertEqual(values, sorted(values))


if __name__ == "__main__":
    unittest.main()

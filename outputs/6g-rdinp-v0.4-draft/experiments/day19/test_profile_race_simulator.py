from __future__ import annotations

import unittest

from profile_race_simulator import (
    DECLARED_BOUND_MS,
    METHOD_A2A,
    METHOD_FULL,
    METHOD_NO_PENDING,
    METHOD_RETRY,
    MessageTape,
    TrialTape,
    run_trial,
)


def deterministic_tape(*, revoked: bool = True, all_lost: bool = False) -> TrialTape:
    loss = (0.0, 0.0, 0.0) if all_lost else (1.0, 1.0, 1.0)
    messages = {name: MessageTape(loss, (20, 20, 20)) for name in ("PROPOSE", "OFFER", "COMMIT", "ACK")}
    return TrialTape(60, 50, 0.0 if revoked else 1.0, messages)


class ProfileRaceSimulatorTests(unittest.TestCase):
    def test_four_mechanisms_expose_expected_race_difference(self) -> None:
        tape = deterministic_tape()
        common = dict(seed=1, loss_probability=0.15, revoke_probability=1.0, deadline_ms=360, tape=tape)
        a2a = run_trial(method=METHOD_A2A, **common)
        retry = run_trial(method=METHOD_RETRY, **common)
        unsafe = run_trial(method=METHOD_NO_PENDING, **common)
        full = run_trial(method=METHOD_FULL, **common)
        self.assertEqual(1, a2a["oversold"])
        self.assertEqual(1, retry["oversold"])
        self.assertEqual(0, unsafe["oversold"])
        self.assertEqual(0, unsafe["inflightCommitPreserved"])
        self.assertEqual(0, full["oversold"])
        self.assertEqual(1, full["inflightCommitPreserved"])
        self.assertEqual("CONFIRMED", full["initiatorOutcome"])
        self.assertEqual(1, full["competitorBlocked"])

    def test_short_deadline_is_rejected_before_transmission(self) -> None:
        for method in (METHOD_NO_PENDING, METHOD_FULL):
            row = run_trial(
                method=method,
                seed=2,
                loss_probability=0.0,
                revoke_probability=0.0,
                deadline_ms=DECLARED_BOUND_MS - 1,
            )
            self.assertEqual("REJECTED_AT_ADMISSION", row["initiatorOutcome"])
            self.assertEqual(1, row["deterministicTermination"])
            self.assertEqual(0, row["physicalTransmissions"])

    def test_without_revoke_pending_ablation_matches_full_core_path(self) -> None:
        tape = deterministic_tape(revoked=False)
        common = dict(seed=3, loss_probability=0.0, revoke_probability=0.0, deadline_ms=360, tape=tape)
        unsafe = run_trial(method=METHOD_NO_PENDING, **common)
        full = run_trial(method=METHOD_FULL, **common)
        for key in ("deadlineSuccess", "oversold", "deterministicTermination", "resultInconsistent"):
            self.assertEqual(unsafe[key], full[key])

    def test_loss_bound_violation_is_explicit(self) -> None:
        tape = deterministic_tape(revoked=False, all_lost=True)
        row = run_trial(
            method=METHOD_FULL,
            seed=4,
            loss_probability=1.0,
            revoke_probability=0.0,
            deadline_ms=360,
            tape=tape,
        )
        self.assertEqual(1, row["assumptionViolated"])
        self.assertEqual("RECOVERY_REQUIRED", row["initiatorOutcome"])
        self.assertEqual(0, row["deterministicTermination"])


if __name__ == "__main__":
    unittest.main()

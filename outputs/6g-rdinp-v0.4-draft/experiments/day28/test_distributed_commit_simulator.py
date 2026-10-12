from __future__ import annotations

import unittest

from distributed_commit_simulator import (
    METHOD_CERTIFIED, METHOD_CLASSIC, METHOD_TIMEOUT, RecoveryProfile,
    boundary_scenarios, decision_path_bound_ms, evaluate,
)


class DistributedCommitSimulatorTests(unittest.TestCase):
    def setUp(self):
        self.profile = RecoveryProfile(3, 2, 20, 25, 10, 1, 2, 50)
        self.cases = {case.case_class: case for case in boundary_scenarios(self.profile)}

    def test_bound_includes_recovery_and_secure_path(self):
        self.assertEqual(129, decision_path_bound_ms(self.profile))

    def test_classic_2pc_blocks_after_logged_commit_crash(self):
        row = evaluate(METHOD_CLASSIC, self.profile, self.cases["crash-after-commit-log-before-broadcast"])
        self.assertEqual(1, row["blockedAtGuard"])
        self.assertEqual(0, row["terminalByGuard"])

    def test_local_timeout_can_conflict_with_durable_commit(self):
        row = evaluate(METHOD_TIMEOUT, self.profile, self.cases["crash-mid-broadcast"])
        self.assertEqual(1, row["agreementViolation"])
        self.assertEqual(1, row["durableDecisionConflict"])

    def test_certified_protocol_recovers_commit_and_abort(self):
        for name in ("crash-before-decision", "crash-after-prepare-before-log", "crash-after-commit-log-before-broadcast", "crash-mid-broadcast"):
            row = evaluate(METHOD_CERTIFIED, self.profile, self.cases[name])
            self.assertEqual(1, row["terminalByGuard"])
            self.assertEqual(0, row["agreementViolation"])
            self.assertEqual(0, row["durableDecisionConflict"])

    def test_short_budget_rejects_before_prepare(self):
        row = evaluate(METHOD_CERTIFIED, self.profile, self.cases["short-by-1ms"])
        self.assertEqual(0, row["admitted"])
        self.assertIn("REJECTED_BEFORE_PREPARE", row["participantStates"])

    def test_out_of_profile_or_tampered_certificate_fails_closed(self):
        for name in ("loss-B-plus-1", "delay-D-plus-1ms", "recovery-C-plus-1ms", "security-S-plus-1ms", "clock-2E-plus-1ms", "tampered-decision-certificate"):
            row = evaluate(METHOD_CERTIFIED, self.profile, self.cases[name])
            self.assertEqual(1, row["recoveryRequired"])
            self.assertEqual(0, row["falseCommit"])
            self.assertEqual(1, row["certifiedVerificationPassed"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

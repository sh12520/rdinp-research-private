from __future__ import annotations

import unittest

from secure_bound_simulator import (
    SecureBoundProfile,
    boundary_cases,
    component_scan,
    secure_bound_ms,
    transport_bound_ms,
)


class SecureBoundSimulatorTests(unittest.TestCase):
    def setUp(self):
        self.profile = SecureBoundProfile(2, 25, 20, 10, 1, 2, 4096)

    def test_two_timer_origins_are_distinct(self):
        self.assertEqual(82, transport_bound_ms(self.profile))
        self.assertEqual(84, secure_bound_ms(self.profile))

    def test_all_in_bound_component_cases_succeed(self):
        rows = list(component_scan(self.profile))
        self.assertTrue(rows)
        self.assertTrue(all(row["successClaim"] == 1 for row in rows))
        self.assertTrue(all(row["deadlineViolation"] == 0 for row in rows))

    def test_security_and_network_violations_fail_closed(self):
        rows = {row["caseClass"]: row for row in boundary_cases(self.profile)}
        for name in (
            "security-S-plus-1ms", "loss-B-plus-1", "delay-D-plus-1ms",
            "processing-P-plus-1ms", "clock-2E-plus-1ms",
        ):
            self.assertEqual("ASSUMPTION_BOUND_EXCEEDED", rows[name]["reasonCode"])
            self.assertEqual(0, rows[name]["successClaim"])
            self.assertEqual(rows[name]["guardMs"], rows[name]["terminalTimeMs"])

    def test_size_violation_rejects_before_canonicalization(self):
        row = {item["caseClass"]: item for item in boundary_cases(self.profile)}["size-M-plus-1B"]
        self.assertEqual("REJECTED_BEFORE_CANONICALIZATION", row["outcome"])
        self.assertEqual("MESSAGE_SIZE_LIMIT_EXCEEDED", row["reasonCode"])
        self.assertEqual(0, row["terminalTimeMs"])

    def test_legacy_guard_exposes_missing_security_budget(self):
        row = {item["caseClass"]: item for item in boundary_cases(self.profile)}["legacy-H-guard"]
        self.assertEqual(1, row["admitted"])
        self.assertEqual("TIME_BUDGET_EXCEEDED", row["reasonCode"])
        self.assertEqual(0, row["successClaim"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

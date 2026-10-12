import copy
import importlib.util
import json
import shutil
import subprocess
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).with_name("rdinp-v05-lease-expiry-scheduler-candidate-v1.py")
SPEC = importlib.util.spec_from_file_location("lease_scheduler_candidate", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
audit_release_schedule = MODULE.audit_release_schedule
NODE_SCRIPT = Path(__file__).with_name("rdinp-v05-lease-expiry-scheduler-candidate-v1.js")
NODE = shutil.which("node")


PLAN_PATH = (Path(__file__).parent / "6g-rdinp-v0.5-reliability-candidate" /
             "examples" / "b2-four-phase-shared-clock-candidate.json")


class LeaseExpirySchedulerCandidateTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))

    def audit(self, wakeup_ms, transaction_ms, anchor_ms=1200):
        return audit_release_schedule(self.plan, anchor_ms, wakeup_ms, transaction_ms)

    def test_exact_release_budget_boundary_is_consistent(self):
        result = self.audit(30, 20)
        self.assertTrue(result["arithmeticallyConsistent"], result["errors"])
        self.assertEqual(3300, result["lease_expires_server_monotonic_ms"])
        self.assertEqual(3350, result["release_deadline_server_monotonic_ms"])
        self.assertEqual(3350, result["worst_case_release_complete_server_monotonic_ms"])
        self.assertEqual(0, result["remaining_release_margin_ms"])

    def test_positive_margin_is_reported(self):
        result = self.audit(12, 20)
        self.assertTrue(result["arithmeticallyConsistent"], result["errors"])
        self.assertEqual(18, result["remaining_release_margin_ms"])

    def test_scheduler_delay_over_budget_fails_closed(self):
        result = self.audit(31, 20)
        self.assertFalse(result["arithmeticallyConsistent"])
        self.assertIn(
            "scheduler wakeup plus release transaction must fit resourceReleaseBudgetMs",
            result["errors"],
        )
        self.assertIsNone(result["remaining_release_margin_ms"])

    def test_release_transaction_alone_cannot_exceed_budget(self):
        result = self.audit(0, 51)
        self.assertFalse(result["arithmeticallyConsistent"])

    def test_declared_plan_deadline_must_match_lease_plus_budget(self):
        altered = copy.deepcopy(self.plan)
        altered["resourceReleaseDeadlineMs"] -= 1
        result = audit_release_schedule(altered, 1200, 30, 20)
        self.assertIn("plan release deadline must equal lease plus release budget",
                      result["errors"])

    def test_unbounded_or_non_integer_claims_are_rejected(self):
        result = audit_release_schedule(self.plan, True, 30, 20)
        self.assertIn("leaseAnchorMs must be a nonnegative safe integer",
                      result["errors"])

    def test_absolute_monotonic_deadline_overflow_is_rejected(self):
        result = audit_release_schedule(self.plan, 9007199254740991, 30, 20)
        self.assertTrue(any("exceeds the cross-runtime exact integer limit" in error
                            for error in result["errors"]))
        self.assertIsNone(result["lease_expires_server_monotonic_ms"])
        self.assertIsNone(result["release_deadline_server_monotonic_ms"])
        self.assertIsNone(result["worst_case_release_complete_server_monotonic_ms"])

    def test_result_never_claims_resource_or_host_qualification(self):
        result = self.audit(30, 20)
        self.assertEqual("OPEN", result["resourceLeaseProofStatus"])
        self.assertEqual("UNVERIFIED_INPUT", result["schedulerBoundEvidenceStatus"])
        self.assertEqual("SYNTHETIC_ONLY", result["qualificationStatus"])
        self.assertFalse(result["fullProtocolQualified"])

    @unittest.skipUnless(NODE, "Node.js is not installed")
    def test_node_and_python_match_on_release_budget_boundaries(self):
        for wakeup_ms, transaction_ms, anchor_ms in (
                (30, 20, 1200), (12, 20, 1200), (31, 20, 1200),
                (30, 20, 9007199254740991)):
            with self.subTest(wakeup=wakeup_ms, transaction=transaction_ms,
                              anchor=anchor_ms):
                python_result = self.audit(wakeup_ms, transaction_ms, anchor_ms)
                completed = subprocess.run(
                    [NODE, str(NODE_SCRIPT), str(self.plan["resourceLeaseMs"]),
                     str(self.plan["resourceReleaseBudgetMs"]),
                     str(self.plan["resourceReleaseDeadlineMs"]), str(anchor_ms),
                     str(wakeup_ms), str(transaction_ms)],
                    capture_output=True, check=False,
                )
                node_result = json.loads(completed.stdout.decode("utf-8"))
                self.assertEqual(python_result, node_result)
                self.assertEqual(0 if node_result["arithmeticallyConsistent"] else 1,
                                 completed.returncode)

    @unittest.skipUnless(NODE, "Node.js is not installed")
    def test_node_cli_rejects_noncanonical_and_unsafe_integer_arguments(self):
        for argument, expected_error in (
                ("01", "canonical nonnegative decimal integer"),
                ("9007199254740993", "cross-runtime exact integer limit")):
            args = [str(self.plan["resourceLeaseMs"]),
                    str(self.plan["resourceReleaseBudgetMs"]),
                    str(self.plan["resourceReleaseDeadlineMs"]), "1200", "30", "20"]
            args[0] = argument
            completed = subprocess.run([NODE, str(NODE_SCRIPT), *args],
                                       capture_output=True, check=False)
            node_result = json.loads(completed.stdout.decode("utf-8"))
            self.assertEqual(1, completed.returncode)
            self.assertTrue(any(expected_error in error for error in node_result["errors"]))


if __name__ == "__main__":
    unittest.main()

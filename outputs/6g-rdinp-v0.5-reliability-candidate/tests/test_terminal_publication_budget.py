import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from negotiation_phase_plan import validate_plan
from jcs_integer_profile import MAX_SAFE
from terminal_publication_budget import audit_terminal_publication_budget


ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / "examples" / "b2-four-phase-shared-clock-candidate.json"
BUDGET_PATH = ROOT / "examples" / "b2-terminal-publication-budget-synthetic.json"
CLI_PATH = ROOT / "terminal_publication_budget.py"


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) +
            "\n").encode("ascii")


def budget_for(plan_raw, reject_bound=10, commit_bound=10):
    return encode({
        "protocol": "6G-RDINP",
        "version": "0.5-terminal-publication-budget-candidate",
        "sourcePhasePlanSha256": hashlib.sha256(plan_raw).hexdigest(),
        "rejectTerminalPublishBoundMs": reject_bound,
        "commitTerminalPublishBoundMs": commit_bound,
        "publicationBoundsStatus": "OPEN",
        "qualificationStatus": "SYNTHETIC_ONLY",
    })


class TerminalPublicationBudgetTests(unittest.TestCase):
    def setUp(self):
        self.plan_raw = PLAN_PATH.read_bytes()

    def test_synthetic_bounds_check_strict_branch_slack_without_qualifying(self):
        result = audit_terminal_publication_budget(
            self.plan_raw, budget_for(self.plan_raw))
        self.assertTrue(result["arithmeticallyConsistent"], result["errors"])
        self.assertEqual(20, result["rejectStrictSlackMs"])
        self.assertEqual(40, result["commitStrictSlackMs"])
        self.assertEqual("OPEN", result["terminalPublicationProofStatus"])
        self.assertEqual("SYNTHETIC_ONLY", result["qualificationStatus"])
        self.assertFalse(result["fullProtocolQualified"])

    def test_zero_slack_is_rejected_for_both_terminal_branches(self):
        reject_budget = budget_for(self.plan_raw, reject_bound=30)
        result = audit_terminal_publication_budget(self.plan_raw, reject_budget)
        self.assertIn("reject terminal deadline must strictly exceed allocated phase budget plus terminal publication bound",
                      result["errors"])

        commit_budget = budget_for(self.plan_raw, commit_bound=50)
        result = audit_terminal_publication_budget(self.plan_raw, commit_budget)
        self.assertIn("commit terminal deadline must strictly exceed allocated phase budget plus terminal publication bound",
                      result["errors"])

    def test_hash_pin_is_for_exact_phase_plan_bytes(self):
        result = audit_terminal_publication_budget(
            self.plan_raw + b" ", budget_for(self.plan_raw))
        self.assertIn("publication budget does not bind exact phase-plan bytes",
                      result["errors"])

    def test_bound_must_be_nonnegative_integer_and_open(self):
        valid = json.loads(budget_for(self.plan_raw))
        for field, value in (("rejectTerminalPublishBoundMs", -1),
                             ("commitTerminalPublishBoundMs", True),
                             ("publicationBoundsStatus", "PROVEN"),
                             ("qualificationStatus", "HOST_QUALIFIED")):
            with self.subTest(field=field):
                altered = copy.deepcopy(valid)
                altered[field] = value
                result = audit_terminal_publication_budget(self.plan_raw,
                                                           encode(altered))
                self.assertTrue(any("publication budget schema" in error
                                    for error in result["errors"]))
                self.assertFalse(result["fullProtocolQualified"])

    def test_invalid_phase_plan_fails_before_claiming_arithmetic(self):
        plan = json.loads(self.plan_raw)
        plan["terminalDeadlineMs"] = 1950
        self.assertTrue(validate_plan(plan))
        altered_plan_raw = encode(plan)
        result = audit_terminal_publication_budget(
            altered_plan_raw, budget_for(altered_plan_raw))
        self.assertFalse(result["arithmeticallyConsistent"])
        self.assertIsNone(result["rejectStrictSlackMs"])
        self.assertFalse(result["fullProtocolQualified"])

    def test_publication_sum_over_safe_integer_limit_fails_closed(self):
        result = audit_terminal_publication_budget(
            self.plan_raw, budget_for(self.plan_raw, reject_bound=MAX_SAFE,
                                      commit_bound=MAX_SAFE))
        self.assertFalse(result["arithmeticallyConsistent"])
        self.assertIn("computed reject terminal budget exceeds the cross-runtime exact integer limit",
                      result["errors"])
        self.assertIn("computed commit terminal budget exceeds the cross-runtime exact integer limit",
                      result["errors"])
        self.assertIsNone(result["rejectStrictSlackMs"])
        self.assertIsNone(result["commitStrictSlackMs"])
        self.assertFalse(result["fullProtocolQualified"])

    def test_duplicate_json_keys_fail_closed(self):
        duplicate = budget_for(self.plan_raw).replace(
            b'"protocol":', b'"protocol":"shadow","protocol":', 1)
        result = audit_terminal_publication_budget(self.plan_raw, duplicate)
        self.assertFalse(result["arithmeticallyConsistent"])
        self.assertTrue(any("duplicate JSON key: protocol" in error
                            for error in result["errors"]))

    def test_cli_example_exits_zero_but_never_qualifies(self):
        completed = subprocess.run(
            [sys.executable, str(CLI_PATH), str(PLAN_PATH), str(BUDGET_PATH)],
            capture_output=True, text=True, timeout=10)
        self.assertEqual(0, completed.returncode, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertTrue(result["arithmeticallyConsistent"])
        self.assertEqual("OPEN", result["terminalPublicationProofStatus"])
        self.assertEqual("SYNTHETIC_ONLY", result["qualificationStatus"])
        self.assertFalse(result["fullProtocolQualified"])

    def test_cli_zero_slack_exits_nonzero_and_never_qualifies(self):
        invalid_budget = json.loads(BUDGET_PATH.read_text(encoding="utf-8"))
        invalid_budget["commitTerminalPublishBoundMs"] = 50
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid-budget.json"
            path.write_bytes(encode(invalid_budget))
            completed = subprocess.run(
                [sys.executable, str(CLI_PATH), str(PLAN_PATH), str(path)],
                capture_output=True, text=True, timeout=10)
        self.assertEqual(1, completed.returncode, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertFalse(result["arithmeticallyConsistent"])
        self.assertFalse(result["fullProtocolQualified"])


if __name__ == "__main__":
    unittest.main()

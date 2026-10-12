"""Cross-runtime candidate parity for V0.5 phase-plan arithmetic."""
import copy
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from negotiation_phase_plan import validate_plan as validate_python


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "b2-four-phase-shared-clock-candidate.json"
NODE_AUDITOR = ROOT / "tests" / "phase_plan_node_audit.js"
NODE = shutil.which("node")
MAX_SAFE = 9007199254740991


@unittest.skipUnless(NODE, "Node.js is not installed")
class NodePhasePlanParityTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def audit_node(self, raw):
        completed = subprocess.run(
            [NODE, str(NODE_AUDITOR)], input=raw, capture_output=True, check=False
        )
        try:
            result = json.loads(completed.stdout.decode("utf-8"))
        except Exception as exc:  # pragma: no cover - diagnostic on checker failure
            self.fail("Node auditor emitted invalid JSON: %s; stderr=%r" %
                      (exc, completed.stderr))
        self.assertEqual(0 if result["valid"] else 1, completed.returncode,
                         result["errors"])
        return result

    def encode(self, plan):
        return (json.dumps(plan, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")

    def test_example_and_heterogeneous_plan_match_python(self):
        raw = EXAMPLE.read_bytes()
        node_result = self.audit_node(raw)
        self.assertEqual([], validate_python(self.plan))
        self.assertTrue(node_result["valid"], node_result["errors"])
        self.assertFalse(node_result["fullProtocolQualified"])
        self.assertEqual(950, node_result["summary"]["rejectResponseGuardMs"])
        self.assertEqual(1910, node_result["summary"]["commitResponseGuardMs"])
        self.assertEqual(72, node_result["summary"]["expectedMaxWireDatagrams"])

        heterogeneous = copy.deepcopy(self.plan)
        phase_inputs = (
            (1, 2, 17, 13, 110, 5),
            (0, 3, 19, 7, 70, 4),
            (2, 0, 23, 11, 65, 6),
            (1, 1, 29, 9, 105, 0),
        )
        attempts = []
        for phase, (bq, br, retry, exchange, deadline, transition) in zip(
                heterogeneous["phases"], phase_inputs):
            phase["requestLossBurstBound"] = bq
            phase["responseLossBurstBound"] = br
            phase["maxAttempts"] = (bq + 1) * (br + 1)
            phase["retryIntervalMs"] = retry
            phase["cleanExchangeBudgetMs"] = exchange
            phase["completionGuardMs"] = (phase["maxAttempts"] - 1) * retry + exchange
            phase["phaseDeadlineMs"] = deadline
            phase["transitionBudgetMs"] = transition
            attempts.append(phase["maxAttempts"])
        heterogeneous["rejectTerminalDeadlineMs"] = 200
        heterogeneous["terminalDeadlineMs"] = 400
        heterogeneous["maxWireDatagrams"] = 2 * sum(attempts)
        heterogeneous["rejectMaxWireDatagrams"] = 2 * sum(attempts[:2])
        heterogeneous["resourceLeaseMs"] = 450
        heterogeneous["resourceReleaseBudgetMs"] = 10
        heterogeneous["resourceReleaseDeadlineMs"] = 460
        hetero_raw = self.encode(heterogeneous)
        node_hetero = self.audit_node(hetero_raw)
        self.assertEqual([], validate_python(heterogeneous))
        self.assertTrue(node_hetero["valid"], node_hetero["errors"])
        self.assertEqual([98, 64, 57, 96], node_hetero["summary"]["completionGuardsMs"])
        self.assertEqual(167, node_hetero["summary"]["rejectResponseGuardMs"])
        self.assertEqual(330, node_hetero["summary"]["commitResponseGuardMs"])
        self.assertEqual(365, node_hetero["summary"]["totalPhaseBudgetMs"])

    def test_python_and_node_both_reject_boundary_and_semantic_mutations(self):
        mutations = []

        deadline = copy.deepcopy(self.plan)
        deadline["terminalDeadlineMs"] = 1950  # equality is not a strict margin.
        mutations.append((deadline, "terminalDeadlineMs must strictly exceed"))

        attempts = copy.deepcopy(self.plan)
        attempts["phases"][2]["maxAttempts"] = 8
        mutations.append((attempts, "maxAttempts must equal the two-direction bound"))

        order = copy.deepcopy(self.plan)
        order["phases"][1]["phaseId"] = "COMMIT_INITIAL"
        mutations.append((order, "message family/order mismatch"))

        for candidate, expected_error in mutations:
            raw = self.encode(candidate)
            node_result = self.audit_node(raw)
            python_errors = validate_python(candidate)
            self.assertTrue(python_errors, "Python unexpectedly accepted mutation")
            self.assertFalse(node_result["valid"], node_result)
            self.assertTrue(any(expected_error in error for error in node_result["errors"]),
                            node_result["errors"])

    def test_safe_integer_derived_overflow_fails_in_both_runtimes(self):
        candidate = copy.deepcopy(self.plan)
        phase = candidate["phases"][0]
        phase["retryIntervalMs"] = MAX_SAFE
        phase["cleanExchangeBudgetMs"] = MAX_SAFE
        phase["completionGuardMs"] = MAX_SAFE
        phase["phaseDeadlineMs"] = MAX_SAFE
        raw = self.encode(candidate)
        node_result = self.audit_node(raw)
        python_errors = validate_python(candidate)
        self.assertTrue(any("computed completionGuardMs exceeds" in error
                            for error in python_errors), python_errors)
        self.assertFalse(node_result["valid"], node_result)
        self.assertTrue(any("computed completionGuardMs exceeds" in error
                            for error in node_result["errors"]), node_result["errors"])

    def test_duplicate_fractional_and_unsafe_integer_json_fail_closed(self):
        duplicate = b'{"planId":"first","planId":"second"}'
        duplicate_result = self.audit_node(duplicate)
        self.assertFalse(duplicate_result["valid"])
        self.assertIn("duplicate JSON key", duplicate_result["errors"][0])

        raw = self.encode(self.plan).decode("utf-8")
        fractional = re.sub(r'("retryIntervalMs":)50(?=[,}])', r'\g<1>50.0', raw, count=1)
        self.assertNotEqual(raw, fractional, "expected to mutate a 50 ms retry integer")
        fractional_result = self.audit_node(fractional.encode("utf-8"))
        self.assertFalse(fractional_result["valid"])
        self.assertIn("non-integer number spelling", fractional_result["errors"][0])

        unsafe = re.sub(r'("resourceLeaseMs":)2100(?=[,}])',
                        r'\g<1>9007199254740993', raw, count=1)
        self.assertNotEqual(raw, unsafe, "expected to mutate the lease value")
        unsafe_result = self.audit_node(unsafe.encode("utf-8"))
        self.assertFalse(unsafe_result["valid"])
        self.assertTrue(unsafe_result["errors"])


if __name__ == "__main__":
    unittest.main()

"""Synthetic arithmetic controls; no measured clock or network qualification."""

import base64
import json
import shutil
import subprocess
import unittest
from fractions import Fraction
from pathlib import Path

from lease_clock_rate import audit_lease_clock_rate

ROOT = Path(__file__).resolve().parent
PLAN_RAW = (ROOT.parent / "6g-rdinp-v0.5-reliability-candidate" /
            "examples/b2-four-phase-shared-clock-candidate.json").read_bytes()
EXAMPLE_RAW = (ROOT / "example-synthetic-zero-rate-error.json").read_bytes()


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


class LeaseClockRateTests(unittest.TestCase):
    def test_exact_rational_physical_time_model_agrees_with_integer_gate(self):
        plan = json.loads(PLAN_RAW)
        lease_ms = plan["resourceLeaseMs"]
        deadline_ms = plan["terminalDeadlineMs"]
        for client_slow in (0, 1, 1000, 50000, 999999):
            for server_fast in (0, 1, 1000, 50000, 999999):
                with self.subTest(client_slow=client_slow,
                                  server_fast=server_fast):
                    contract = json.loads(EXAMPLE_RAW)
                    contract["clientClockSlowPpm"] = client_slow
                    contract["serverClockFastPpm"] = server_fast
                    result = audit_lease_clock_rate(PLAN_RAW, encode(contract))
                    self.assertEqual([], result["errors"])
                    client_latest_deadline = Fraction(
                        deadline_ms * 1_000_000, 1_000_000 - client_slow)
                    server_earliest_expiry = Fraction(
                        lease_ms * 1_000_000, 1_000_000 + server_fast)
                    self.assertEqual(server_earliest_expiry > client_latest_deadline,
                                     result["arithmeticallySufficient"])
                    self.assertFalse(result["clockRateBoundsProven"])

    def node_audit(self, plan_raw, contract_raw):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js not installed")
        payload = {
            "planBase64": base64.b64encode(plan_raw).decode("ascii"),
            "contractBase64": base64.b64encode(contract_raw).decode("ascii"),
        }
        completed = subprocess.run(
            [node, str(ROOT / "verify_lease_clock_rate_node.js")],
            input=json.dumps(payload), capture_output=True, text=True, timeout=10)
        return completed.returncode, json.loads(completed.stdout)

    def test_node_python_exact_integer_parity_at_boundary_and_counterexample(self):
        for client_slow, server_fast in ((0, 0), (0, 50000),
                                         (0, 100000), (50000, 0),
                                         (1000, 1000)):
            with self.subTest(client_slow=client_slow, server_fast=server_fast):
                contract = json.loads(EXAMPLE_RAW)
                contract["clientClockSlowPpm"] = client_slow
                contract["serverClockFastPpm"] = server_fast
                raw = encode(contract)
                python = audit_lease_clock_rate(PLAN_RAW, raw)
                exit_code, node = self.node_audit(PLAN_RAW, raw)
                self.assertEqual(0, exit_code, node)
                self.assertEqual(python["arithmeticallySufficient"],
                                 node["arithmeticallySufficient"])
                self.assertEqual(str(python["strictInequalityLeft"]),
                                 node["strictInequalityLeft"])
                self.assertEqual(str(python["strictInequalityRight"]),
                                 node["strictInequalityRight"])
                self.assertFalse(node["sourcePlanSchemaValidated"])
                self.assertFalse(node["contractSchemaValidated"])
                self.assertFalse(node["hostQualified"])

    def test_node_rejects_duplicate_contract_key_and_wrong_plan_pin(self):
        duplicate = EXAMPLE_RAW.replace(
            b'"approved": false,', b'"approved": false, "approved": false,')
        exit_code, node = self.node_audit(PLAN_RAW, duplicate)
        self.assertEqual(1, exit_code)
        self.assertIn("duplicate JSON key", node["errors"][0])
        changed = json.loads(EXAMPLE_RAW)
        changed["sourcePhasePlanSha256"] = "0" * 64
        exit_code, node = self.node_audit(PLAN_RAW, encode(changed))
        self.assertEqual(1, exit_code)
        self.assertIn("exact phase plan bytes", node["errors"][0])

    def test_zero_rate_error_passes_only_candidate_arithmetic(self):
        result = audit_lease_clock_rate(PLAN_RAW, EXAMPLE_RAW)
        self.assertEqual([], result["errors"])
        self.assertTrue(result["arithmeticallySufficient"])
        self.assertTrue(result["sourcePlanSchemaValidated"])
        self.assertTrue(result["contractSchemaValidated"])
        self.assertFalse(result["clockRateBoundsProven"])
        self.assertFalse(result["crossHostTimingDomainQualified"])
        self.assertFalse(result["fullProtocolQualified"])

    def test_faster_server_clock_prevents_cross_host_extrapolation(self):
        contract = json.loads(EXAMPLE_RAW)
        contract["serverClockFastPpm"] = 100000
        result = audit_lease_clock_rate(PLAN_RAW, encode(contract))
        self.assertEqual([], result["errors"])
        self.assertFalse(result["arithmeticallySufficient"])
        self.assertLess(result["strictInequalityLeft"], result["strictInequalityRight"])
        self.assertEqual((2100, 2000),
                         (result["leaseMs"], result["clientTerminalDeadlineMs"]))

    def test_equality_is_not_sufficient_for_strict_lease_overlap(self):
        contract = json.loads(EXAMPLE_RAW)
        contract["serverClockFastPpm"] = 50000
        result = audit_lease_clock_rate(PLAN_RAW, encode(contract))
        self.assertEqual(result["strictInequalityLeft"],
                         result["strictInequalityRight"])
        self.assertFalse(result["arithmeticallySufficient"])

    def test_slow_client_clock_can_also_exhaust_margin(self):
        contract = json.loads(EXAMPLE_RAW)
        contract["clientClockSlowPpm"] = 50000
        result = audit_lease_clock_rate(PLAN_RAW, encode(contract))
        self.assertFalse(result["arithmeticallySufficient"])

    def test_bad_pin_extra_field_and_false_provenance_rejected(self):
        for mutate in (lambda item: item.update({"sourcePhasePlanSha256": "0" * 64}),
                       lambda item: item.update({"unexpected": True}),
                       lambda item: item.update({"clockRateBoundsProven": True}),
                       lambda item: item.update({"approved": True})):
            with self.subTest(mutate=mutate):
                contract = json.loads(EXAMPLE_RAW)
                mutate(contract)
                result = audit_lease_clock_rate(PLAN_RAW, encode(contract))
                self.assertFalse(result["arithmeticallySufficient"])
                self.assertTrue(result["errors"])

    def test_duplicate_json_key_rejected(self):
        duplicate = EXAMPLE_RAW.replace(b'"approved": false,',
                                        b'"approved": false, "approved": false,')
        result = audit_lease_clock_rate(PLAN_RAW, duplicate)
        self.assertIn("duplicate JSON key", result["errors"][0])


if __name__ == "__main__":
    unittest.main()

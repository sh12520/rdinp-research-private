"""Option-B preimage tests; these do not authorize wire or host claims."""

import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "timing-contract-b-candidate"))
from timing_contract import DOMAIN, audit, parse_json  # noqa: E402
from jcs_integer_profile import MAX_SAFE  # noqa: E402
from tests.test_negotiation_message_schema import message  # noqa: E402

try:
    from jsonschema import Draft202012Validator
except ImportError:
    Draft202012Validator = None


PLAN_RAW = (ROOT / "examples" / "b2-four-phase-shared-clock-candidate.json").read_bytes()
PROFILE_SHA = "a" * 64


def contract(plan_raw=PLAN_RAW):
    return {
        "protocol": "6G-RDINP", "version": "0.5-candidate",
        "contractKind": "TIMING_CONTRACT_B_CANDIDATE",
        "phasePlanSha256": hashlib.sha256(plan_raw).hexdigest(),
        "compositionProfileDigest": PROFILE_SHA,
        "timingDomain": "SHARED_MONOTONIC_CANDIDATE",
        "rejectTerminalPublishBudgetMs": 20,
        "commitTerminalPublishBudgetMs": 40,
        "qualificationStatus": "SYNTHETIC_ONLY",
    }


class TimingContractCandidateTests(unittest.TestCase):
    def test_valid_parameter_binding_and_message_digest(self):
        item = contract()
        result = audit(item, PLAN_RAW, PROFILE_SHA)
        self.assertTrue(result["valid"], result["errors"])
        self.assertFalse(result["qualified"])
        self.assertEqual("a4f319ed696f8ae94cc73bd64afc2f5f208f34ec26cd69f2e0b9626c12077713",
                         result["timingContractDigest"])
        self.assertNotEqual(hashlib.sha256(PLAN_RAW).hexdigest(), result["timingContractDigest"])
        self.assertTrue(DOMAIN.endswith(b"\x00"))
        request = message()
        request["phasePlanSha256"] = item["phasePlanSha256"]
        request["body"]["timingContractDigest"] = result["timingContractDigest"]
        self.assertTrue(audit(item, PLAN_RAW, PROFILE_SHA, request)["valid"])
        request["body"]["timingContractDigest"] = "0" * 64
        self.assertIn("message timing digest mismatch",
                      audit(item, PLAN_RAW, PROFILE_SHA, request)["errors"])

    def test_plan_raw_bytes_and_profile_are_exact(self):
        item = contract()
        self.assertIn("plan raw byte digest mismatch",
                      audit(item, PLAN_RAW + b" ", PROFILE_SHA)["errors"])
        self.assertIn("profile digest mismatch",
                      audit(item, PLAN_RAW, "b" * 64)["errors"])

    def test_terminal_publication_must_fit_strict_margins(self):
        item = contract()
        item["rejectTerminalPublishBudgetMs"] = 50  # 950 + 50 = deadline, not below it.
        self.assertIn("reject terminal publication exceeds strict deadline",
                      audit(item, PLAN_RAW, PROFILE_SHA)["errors"])
        item = contract()
        item["commitTerminalPublishBudgetMs"] = 90  # 1910 + 90 = deadline.
        self.assertIn("commit terminal publication exceeds strict deadline",
                      audit(item, PLAN_RAW, PROFILE_SHA)["errors"])

    def test_terminal_publication_sum_stays_within_safe_integer_range(self):
        item = contract()
        item["rejectTerminalPublishBudgetMs"] = MAX_SAFE
        item["commitTerminalPublishBudgetMs"] = MAX_SAFE
        result = audit(item, PLAN_RAW, PROFILE_SHA)
        self.assertFalse(result["valid"])
        self.assertIn("computed reject terminal budget exceeds the cross-runtime exact integer limit",
                      result["errors"])
        self.assertIn("computed commit terminal budget exceeds the cross-runtime exact integer limit",
                      result["errors"])
        self.assertFalse(result["qualified"])

    def test_composition_uses_each_phases_own_guards_and_transitions(self):
        plan = json.loads(PLAN_RAW.decode("utf-8"))
        phase_inputs = (
            (1, 2, 17, 13, 110, 5),
            (0, 3, 19, 7, 70, 4),
            (2, 0, 23, 11, 65, 6),
            (1, 1, 29, 9, 105, 0),
        )
        attempts = []
        for phase, (request_bound, response_bound, retry_ms, exchange_ms,
                    deadline_ms, transition_ms) in zip(plan["phases"], phase_inputs):
            phase["requestLossBurstBound"] = request_bound
            phase["responseLossBurstBound"] = response_bound
            phase["maxAttempts"] = (request_bound + 1) * (response_bound + 1)
            phase["retryIntervalMs"] = retry_ms
            phase["cleanExchangeBudgetMs"] = exchange_ms
            phase["completionGuardMs"] = ((phase["maxAttempts"] - 1) * retry_ms + exchange_ms)
            phase["phaseDeadlineMs"] = deadline_ms
            phase["transitionBudgetMs"] = transition_ms
            attempts.append(phase["maxAttempts"])
        plan["rejectTerminalDeadlineMs"] = 200
        plan["terminalDeadlineMs"] = 400
        plan["maxWireDatagrams"] = 2 * sum(attempts)
        plan["rejectMaxWireDatagrams"] = 2 * sum(attempts[:2])
        plan["resourceLeaseMs"] = 450
        plan["resourceReleaseBudgetMs"] = 10
        plan["resourceReleaseDeadlineMs"] = 460
        plan_raw = (json.dumps(plan, sort_keys=True, separators=(",", ":")) +
                    "\n").encode("utf-8")
        item = contract(plan_raw)
        result = audit(item, plan_raw, PROFILE_SHA)
        self.assertTrue(result["valid"], result["errors"])
        self.assertFalse(result["qualified"])

        # G=[98, 64, 57, 96]; Δ=[5, 4, 6, 0]. The strict totals are 187<200
        # for rejection and 370<400 for commit, without a shared-phase shortcut.
        item["rejectTerminalPublishBudgetMs"] = 33  # 167 + 33 == 200.
        self.assertIn("reject terminal publication exceeds strict deadline",
                      audit(item, plan_raw, PROFILE_SHA)["errors"])
        item = contract(plan_raw)
        item["commitTerminalPublishBudgetMs"] = 70  # 330 + 70 == 400.
        self.assertIn("commit terminal publication exceeds strict deadline",
                      audit(item, plan_raw, PROFILE_SHA)["errors"])

    def test_closed_fields_safe_integer_and_duplicate_key(self):
        item = contract()
        item["unknown"] = 1
        self.assertFalse(audit(item, PLAN_RAW, PROFILE_SHA)["valid"])
        item = contract()
        item["commitTerminalPublishBudgetMs"] = True
        self.assertFalse(audit(item, PLAN_RAW, PROFILE_SHA)["valid"])
        item["commitTerminalPublishBudgetMs"] = 9007199254740992
        self.assertFalse(audit(item, PLAN_RAW, PROFILE_SHA)["valid"])
        with self.assertRaises(ValueError):
            parse_json(b'{"a":1,"a":2}')

    def test_mutated_plan_arithmetic_rejected_even_when_digest_recomputed(self):
        changed = json.loads(PLAN_RAW.decode("utf-8"))
        changed["phases"][0]["maxAttempts"] = 8
        changed_raw = json.dumps(changed, separators=(",", ":")).encode("utf-8")
        item = contract()
        item["phasePlanSha256"] = hashlib.sha256(changed_raw).hexdigest()
        self.assertTrue(any("plan:" in error for error in
                            audit(item, changed_raw, PROFILE_SHA)["errors"]))

    @unittest.skipIf(Draft202012Validator is None, "jsonschema is not installed")
    def test_closed_schema_agrees_with_shape_examples(self):
        schema = json.loads((ROOT / "timing-contract-b-candidate" /
                             "timing-contract.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        self.assertEqual([], list(validator.iter_errors(contract())))
        changed = copy.deepcopy(contract())
        changed["rejectTerminalPublishBudgetMs"] = False
        self.assertTrue(list(validator.iter_errors(changed)))
        self.assertFalse(audit(changed, PLAN_RAW, PROFILE_SHA)["valid"])


if __name__ == "__main__":
    unittest.main()

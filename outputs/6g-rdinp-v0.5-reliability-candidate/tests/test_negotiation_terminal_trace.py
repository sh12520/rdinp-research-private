import copy
import json
import unittest
from pathlib import Path

from jcs_integer_profile import MAX_SAFE
from negotiation_terminal_trace import audit_bytes


ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "examples" / "b2-four-phase-shared-clock-candidate.json"
SCHEMA = ROOT / "negotiation-terminal-trace.schema.json"


def load_trace(name):
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


class TerminalTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan_raw = PLAN.read_bytes()

    def check(self, trace):
        return audit_bytes(self.plan_raw, encode(trace))

    def test_three_terminal_examples_have_local_consistency_only(self):
        for name in ("committed-synthetic-trace.json", "rejected-synthetic-trace.json",
                     "assumption-exceeded-synthetic-trace.json"):
            result = self.check(load_trace(name))
            self.assertEqual([], result["errors"], name)
            self.assertTrue(result["valid"])
            self.assertFalse(result["hostEvidenceQualified"])
            self.assertFalse(result["resourceEffectsIndependentlyVerified"])
            self.assertFalse(result["fullProtocolQualified"])

    def test_false_commit_without_receipt_replay_fails(self):
        trace = load_trace("committed-synthetic-trace.json")
        trace["phases"].pop()
        self.assertIn("commit requires four completed exchanges", self.check(trace)["errors"])

    def test_false_rejection_without_decision_replay_fails(self):
        trace = load_trace("rejected-synthetic-trace.json")
        trace["phases"].pop()
        self.assertIn("rejection requires both intent exchanges completed", self.check(trace)["errors"])

    def test_conflicting_decisions_or_receipts_fail(self):
        trace = load_trace("committed-synthetic-trace.json")
        trace["phases"][1]["responseDigest"] = "d" * 64
        self.assertIn("commit path requires one replay-confirmed offer", self.check(trace)["errors"])
        trace = load_trace("committed-synthetic-trace.json")
        trace["phases"][3]["responseDigest"] = "d" * 64
        self.assertIn("commit requires matching offer and receipt replays", self.check(trace)["errors"])

    def test_commit_must_bind_the_replay_confirmed_offer(self):
        trace = load_trace("committed-synthetic-trace.json")
        trace["phases"][2]["boundDecisionDigest"] = "d" * 64
        self.assertIn("phases[2] COMMIT does not bind the confirmed offer digest",
                      self.check(trace)["errors"])
        trace = load_trace("committed-synthetic-trace.json")
        trace["phases"][1]["responseDigest"] = "d" * 64
        self.assertIn("commit path requires one replay-confirmed offer",
                      self.check(trace)["errors"])

    def test_duplicate_resource_effect_and_unknown_as_rejection_fail(self):
        trace = load_trace("committed-synthetic-trace.json")
        trace["resourceEffects"]["commitCount"] = 2
        self.assertFalse(self.check(trace)["valid"])
        trace = load_trace("assumption-exceeded-synthetic-trace.json")
        trace["terminal"] = "RESOURCE_REJECTED"
        self.assertFalse(self.check(trace)["valid"])

    def test_resource_effects_cannot_reject_commit_or_release_same_reservation(self):
        trace = load_trace("committed-synthetic-trace.json")
        trace["resourceEffects"]["releaseCount"] = 1
        self.assertIn("one reservation cannot both commit and release",
                      self.check(trace)["errors"])
        trace = load_trace("committed-synthetic-trace.json")
        trace["resourceEffects"]["rejectCount"] = 1
        self.assertIn("one intent cannot both reject and change reserved resources",
                      self.check(trace)["errors"])
        trace = load_trace("committed-synthetic-trace.json")
        trace["resourceEffects"]["reserveCount"] = 0
        self.assertIn("commit or release requires a prior reservation",
                      self.check(trace)["errors"])

    def test_deadline_equality_is_not_success(self):
        trace = load_trace("committed-synthetic-trace.json")
        trace["terminalAtMs"] = 2000
        self.assertIn("commit terminal not strictly before overall deadline", self.check(trace)["errors"])
        trace = load_trace("rejected-synthetic-trace.json")
        trace["terminalAtMs"] = 1000
        self.assertIn("rejection terminal not strictly before reject deadline", self.check(trace)["errors"])

    def test_timeout_cannot_be_declared_before_phase_deadline(self):
        trace = load_trace("assumption-exceeded-synthetic-trace.json")
        trace["terminalAtMs"] = 479
        self.assertIn("assumption-bound timeout cannot precede phase deadline",
                      self.check(trace)["errors"])

    def test_safe_integer_fields_and_derived_deadlines_fail_closed(self):
        trace = load_trace("committed-synthetic-trace.json")
        trace["terminalAtMs"] = MAX_SAFE + 1
        self.assertIn("terminalAtMs must be a nonnegative cross-runtime safe integer",
                      self.check(trace)["errors"])

        trace = load_trace("committed-synthetic-trace.json")
        trace["phases"][0]["startMs"] = MAX_SAFE + 1
        self.assertTrue(self.check(trace)["errors"])

        trace = load_trace("committed-synthetic-trace.json")
        trace["phases"][0]["completedAtMs"] = MAX_SAFE + 1
        self.assertTrue(any("completedAtMs must be a nonnegative cross-runtime safe integer" in error
                            for error in self.check(trace)["errors"]))

        trace = load_trace("committed-synthetic-trace.json")
        trace["phases"][0].update({"startMs": MAX_SAFE - 100,
                                   "completedAtMs": MAX_SAFE - 50})
        self.assertTrue(any("derived phase deadline exceeds cross-runtime exact integer bound" in error
                            for error in self.check(trace)["errors"]))

        trace = load_trace("assumption-exceeded-synthetic-trace.json")
        trace["phases"][0]["startMs"] = MAX_SAFE - 100
        self.assertTrue(any("derived phase deadline exceeds cross-runtime exact integer bound" in error
                            for error in self.check(trace)["errors"]))

        trace = load_trace("committed-synthetic-trace.json")
        trace["phases"][0]["completedAtMs"] = MAX_SAFE
        trace["phases"][1]["startMs"] = MAX_SAFE
        self.assertTrue(any("derived transition deadline exceeds cross-runtime exact integer bound" in error
                            for error in self.check(trace)["errors"]))

    def test_response_must_link_to_sent_attempt(self):
        trace = load_trace("committed-synthetic-trace.json")
        trace["phases"][0]["responseToAttempt"] = 10
        self.assertIn("phases[0] responseToAttempt has no sent request", self.check(trace)["errors"])

    def test_exact_plan_bytes_are_pinned(self):
        trace = load_trace("committed-synthetic-trace.json")
        trace["sourcePlanSha256"] = "0" * 64
        self.assertIn("trace is not bound to exact plan bytes and identity", self.check(trace)["errors"])

    def test_commit_uncertainty_is_not_false_rejection(self):
        trace = load_trace("committed-synthetic-trace.json")
        trace["terminal"] = "RECOVERY_REQUIRED"
        trace["terminalAtMs"] = 1438
        trace["phases"] = trace["phases"][:3]
        trace["phases"][2].update({"completedAtMs": None, "responseToAttempt": None,
                                  "responseDigest": None, "resultKind": None})
        trace["resourceEffects"]["disposition"] = "UNKNOWN"
        self.assertTrue(self.check(trace)["valid"])
        trace["resourceEffects"]["disposition"] = "REJECTED"
        self.assertFalse(self.check(trace)["valid"])

    def test_incomplete_commit_cannot_terminate_before_its_request_phase_starts(self):
        for prefix_length in (3, 4):
            with self.subTest(prefix_length=prefix_length):
                trace = load_trace("committed-synthetic-trace.json")
                trace["terminal"] = "RECOVERY_REQUIRED"
                trace["phases"] = trace["phases"][:prefix_length]
                pending = trace["phases"][-1]
                trace["terminalAtMs"] = pending["startMs"] - 1
                pending.update({"completedAtMs": None, "responseToAttempt": None,
                                "responseDigest": None, "resultKind": None})
                trace["resourceEffects"]["disposition"] = "UNKNOWN"
                self.assertIn("terminal timestamp precedes incomplete phase start",
                              self.check(trace)["errors"])

    def test_ninth_request_cannot_complete_or_terminate_before_its_send_slot(self):
        complete = load_trace("committed-synthetic-trace.json")
        last = complete["phases"][-1]
        # start=1437, R=50, nine sends: the ninth scheduled slot is 1837.
        last["completedAtMs"] = 1836
        self.assertIn("successful completion precedes last registered request send",
                      self.check(complete)["errors"])

        pending = load_trace("committed-synthetic-trace.json")
        pending["terminal"] = "RECOVERY_REQUIRED"
        pending["terminalAtMs"] = 1836
        pending["resourceEffects"]["disposition"] = "UNKNOWN"
        pending["phases"][-1].update({
            "completedAtMs": None, "responseToAttempt": None,
            "responseDigest": None, "resultKind": None,
        })
        self.assertIn("terminal timestamp precedes last registered request send",
                      self.check(pending)["errors"])

    def test_confirmed_commit_cannot_be_relabelled_as_unknown_recovery(self):
        trace = load_trace("committed-synthetic-trace.json")
        trace["terminal"] = "RECOVERY_REQUIRED"
        trace["resourceEffects"]["disposition"] = "UNKNOWN"
        self.assertIn("matching completed commit receipts cannot be relabeled as recovery",
                      self.check(trace)["errors"])

    def test_conflicting_intent_decisions_require_recovery_not_rejection(self):
        trace = load_trace("rejected-synthetic-trace.json")
        trace["phases"][1]["responseDigest"] = "d" * 64
        trace["terminal"] = "RECOVERY_REQUIRED"
        trace["resourceEffects"] = {"reserveCount": 0, "rejectCount": 1,
                                    "commitCount": 0, "releaseCount": 0,
                                    "disposition": "UNKNOWN"}
        self.assertTrue(self.check(trace)["valid"])
        trace["terminal"] = "RESOURCE_REJECTED"
        self.assertIn("rejection requires two matching authoritative decisions",
                      self.check(trace)["errors"])

    def test_intent_conflict_cannot_claim_commit_or_late_termination(self):
        trace = load_trace("rejected-synthetic-trace.json")
        trace["phases"][1]["responseDigest"] = "d" * 64
        trace["terminal"] = "RECOVERY_REQUIRED"
        trace["resourceEffects"].update({"disposition": "UNKNOWN", "commitCount": 1})
        self.assertFalse(self.check(trace)["valid"])
        trace["resourceEffects"]["commitCount"] = 0
        trace["terminalAtMs"] = 1001
        self.assertIn("intent-conflict recovery exceeds intent-branch deadline",
                      self.check(trace)["errors"])

    def test_malformed_terminal_and_false_boolean_do_not_crash_or_pass(self):
        trace = load_trace("committed-synthetic-trace.json")
        trace["terminal"] = []
        self.assertIn("terminal unsupported", self.check(trace)["errors"])
        trace = load_trace("committed-synthetic-trace.json")
        trace["hostEvidenceQualified"] = 0
        self.assertFalse(self.check(trace)["valid"])

    def test_schema_positive_and_negative(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        validator = jsonschema.Draft202012Validator(schema)
        for name in ("committed-synthetic-trace.json", "rejected-synthetic-trace.json",
                     "assumption-exceeded-synthetic-trace.json"):
            self.assertEqual([], list(validator.iter_errors(load_trace(name))))
        for mutate in (
                lambda t: t.update({"terminalAtMs": MAX_SAFE + 1}),
                lambda t: t["phases"][0].update({"startMs": MAX_SAFE + 1}),
                lambda t: t["phases"][0].update({"completedAtMs": MAX_SAFE + 1}),
                lambda t: t["resourceEffects"].update({"reserveCount": 2})):
            altered = load_trace("committed-synthetic-trace.json")
            mutate(altered)
            self.assertTrue(list(validator.iter_errors(altered)))
        trace = load_trace("committed-synthetic-trace.json")
        for mutation in (lambda t: t.pop("resourceEffects"),
                         lambda t: t.update({"hostEvidenceQualified": True}),
                         lambda t: t["phases"][0].update({"extra": 1})):
            altered = copy.deepcopy(trace)
            mutation(altered)
            self.assertTrue(list(validator.iter_errors(altered)))

    def test_all_integer_schema_nodes_have_an_exact_upper_bound(self):
        for schema_path in ROOT.rglob("*.schema.json"):
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            stack = [("$", schema)]
            while stack:
                path, node = stack.pop()
                if isinstance(node, dict):
                    type_value = node.get("type")
                    integer_node = (type_value == "integer" or
                                    isinstance(type_value, list) and "integer" in type_value)
                    if integer_node and "const" not in node and "enum" not in node:
                        with self.subTest(schema=schema_path.relative_to(ROOT), path=path):
                            self.assertIs(type(node.get("maximum")), int)
                            self.assertLessEqual(node["maximum"], MAX_SAFE)
                    stack.extend((path + "." + str(key), value)
                                 for key, value in node.items())
                elif isinstance(node, list):
                    stack.extend((path + "[" + str(index) + "]", value)
                                 for index, value in enumerate(node))


if __name__ == "__main__":
    unittest.main()

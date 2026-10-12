import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from audit_fault_identity_chain_v2 import audit_chain
from test_audit_schedule_registry_v2 import encode, fixtures


def chain_fixture():
    schedule_raw, registry = fixtures()
    claim = registry["claims"][0]
    keys = [{field: claim[field] for field in
             ("claimId", "operationClassId", "runtimeStratumId",
              "faultStratumId", "claimMetric")}]
    keys[0]["independentBlockId"] = claim["independentBlockIds"][0]
    registry_raw = encode(registry)
    plan = {"planVersion": "rdinp-v3b0-d7-fault-identity-plan-v2-candidate",
            "planStatus": "CANDIDATE", "sourceRegistrySha256": hashlib.sha256(registry_raw).hexdigest(),
            "approved": False, "keys": keys}
    plan_raw = encode(plan)
    evaluation = {"evaluationVersion": "rdinp-v3b0-d7-fault-identity-evaluation-v2-candidate",
                  "evaluationStatus": "SYNTHETIC_ONLY",
                  "sourcePlanSha256": hashlib.sha256(plan_raw).hexdigest(),
                  "qualified": False,
                  "entries": [{**keys[0], "result": "SYNTHETIC_PASS"}]}
    return schedule_raw, registry_raw, plan, evaluation


def check(schedule_raw, registry_raw, plan, evaluation):
    return audit_chain(schedule_raw, registry_raw, encode(plan), encode(evaluation))


class FaultIdentityChainTests(unittest.TestCase):
    def test_cli_rejects_wrong_preregistration_bytes_even_when_identity_matches(self):
        source, registry_raw, plan, evaluation = chain_fixture()
        correct = b"synthetic preregistration candidate\n"
        registry = json.loads(registry_raw)
        registry["sourcePreregistrationSha256"] = hashlib.sha256(correct).hexdigest()
        registry_raw = encode(registry)
        plan["sourceRegistrySha256"] = hashlib.sha256(registry_raw).hexdigest()
        plan_raw = encode(plan)
        evaluation["sourcePlanSha256"] = hashlib.sha256(plan_raw).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / name for name in
                     ("schedule.json", "registry.json", "plan.json",
                      "evaluation.json", "preregistration.md")]
            for path, raw in zip(paths, (source, registry_raw, plan_raw,
                                         encode(evaluation), correct + b" ")):
                path.write_bytes(raw)
            command = [sys.executable, str(Path(__file__).with_name(
                "audit_fault_identity_chain_v2.py")), *(str(path) for path in paths[:4]),
                "--preregistration", str(paths[4])]
            completed = subprocess.run(command, capture_output=True, text=True, timeout=10)
            self.assertEqual(1, completed.returncode, completed.stderr)
            outcome = json.loads(completed.stdout)
            self.assertTrue(outcome["identityCompatible"])
            self.assertFalse(outcome["sourceBytesCompatible"])

    def test_raw_preregistration_binding_is_separate_from_key_coverage(self):
        source, registry_raw, plan, evaluation = chain_fixture()
        preregistration_raw = b"synthetic preregistration candidate\n"
        registry = json.loads(registry_raw)
        registry["sourcePreregistrationSha256"] = hashlib.sha256(
            preregistration_raw).hexdigest()
        registry_raw = encode(registry)
        plan["sourceRegistrySha256"] = hashlib.sha256(registry_raw).hexdigest()
        plan_raw = encode(plan)
        evaluation["sourcePlanSha256"] = hashlib.sha256(plan_raw).hexdigest()
        evaluation_raw = encode(evaluation)
        matching = audit_chain(source, registry_raw, plan_raw, evaluation_raw,
                               preregistration_raw=preregistration_raw)
        self.assertTrue(matching["identityCompatible"], matching["errors"])
        self.assertTrue(matching["sourceBytesCompatible"], matching["sourceErrors"])
        absent = audit_chain(source, registry_raw, plan_raw, evaluation_raw)
        self.assertTrue(absent["identityCompatible"])
        self.assertFalse(absent["sourceBytesCompatible"])
        changed = audit_chain(source, registry_raw, plan_raw, evaluation_raw,
                              preregistration_raw=preregistration_raw + b" ")
        self.assertTrue(changed["identityCompatible"])
        self.assertFalse(changed["sourceBytesCompatible"])
        self.assertIn("registry does not bind exact preregistration bytes",
                      changed["sourceErrors"])

    def test_exact_full_key_chain_and_no_qualification_claim(self):
        source, registry, plan, evaluation = chain_fixture()
        result = check(source, registry, plan, evaluation)
        self.assertTrue(result["identityCompatible"], result["errors"])
        self.assertEqual((1, 1, 1), (result["expectedKeys"], result["plannedKeys"],
                                      result["observedKeys"]))
        self.assertFalse(result["freezeReady"])
        self.assertFalse(result["hostQualified"])

    def test_fault_substitution_at_plan_or_evaluation_is_rejected(self):
        source, registry, plan, evaluation = chain_fixture()
        changed = copy.deepcopy(plan)
        changed["keys"][0]["faultStratumId"] = "B0-NO-LOSS"
        self.assertIn("registry-to-plan full identity multiset mismatch",
                      check(source, registry, changed, evaluation)["errors"])
        changed = copy.deepcopy(evaluation)
        changed["entries"][0]["faultStratumId"] = "B0-NO-LOSS"
        self.assertIn("plan-to-evaluation full identity multiset mismatch",
                      check(source, registry, plan, changed)["errors"])

    def test_every_plan_identity_field_is_checked_after_repinning_evaluation(self):
        replacements = {
            "claimId": "C2",
            "operationClassId": "candidate_received",
            "runtimeStratumId": "WINDOWS-LINUX-ALT",
            "faultStratumId": "B0-NO-LOSS",
            "claimMetric": "RETRY_DISPATCH_LAG",
            "independentBlockId": "BLOCK-2",
        }
        source, registry, plan, evaluation = chain_fixture()
        for field, replacement in replacements.items():
            with self.subTest(field=field):
                changed_plan = copy.deepcopy(plan)
                changed_plan["keys"][0][field] = replacement
                changed_plan_raw = encode(changed_plan)
                changed_evaluation = copy.deepcopy(evaluation)
                changed_evaluation["sourcePlanSha256"] = hashlib.sha256(
                    changed_plan_raw).hexdigest()
                result = audit_chain(source, registry, changed_plan_raw,
                                     encode(changed_evaluation))
                self.assertIn("registry-to-plan full identity multiset mismatch",
                              result["errors"])

    def test_every_evaluation_identity_field_is_checked_with_valid_source_pin(self):
        replacements = {
            "claimId": "C2",
            "operationClassId": "candidate_received",
            "runtimeStratumId": "WINDOWS-LINUX-ALT",
            "faultStratumId": "B0-NO-LOSS",
            "claimMetric": "RETRY_DISPATCH_LAG",
            "independentBlockId": "BLOCK-2",
        }
        source, registry, plan, evaluation = chain_fixture()
        for field, replacement in replacements.items():
            with self.subTest(field=field):
                changed_evaluation = copy.deepcopy(evaluation)
                changed_evaluation["entries"][0][field] = replacement
                result = check(source, registry, plan, changed_evaluation)
                self.assertIn("plan-to-evaluation full identity multiset mismatch",
                              result["errors"])

    def test_source_byte_pins_reject_reformatted_registry_and_plan(self):
        source, registry, plan, evaluation = chain_fixture()
        altered_registry = registry + b" "
        self.assertIn("plan does not bind exact registry bytes",
                      check(source, altered_registry, plan, evaluation)["errors"])
        plan_raw = encode(plan)
        result = audit_chain(source, registry, plan_raw + b" ", encode(evaluation))
        self.assertIn("evaluation does not bind exact plan bytes", result["errors"])

    def test_missing_extra_and_duplicate_evaluation_keys_fail_closed(self):
        source, registry, plan, evaluation = chain_fixture()
        registry_obj = json.loads(registry)
        registry_obj["claims"][0]["independentBlockIds"].append("BLOCK-2")
        registry_raw = encode(registry_obj)
        plan["sourceRegistrySha256"] = hashlib.sha256(registry_raw).hexdigest()
        self.assertIn("registry-to-plan full identity multiset mismatch",
                      check(source, registry_raw, plan, evaluation)["errors"])
        source, registry, plan, evaluation = chain_fixture()
        evaluation["entries"].append(copy.deepcopy(evaluation["entries"][0]))
        result = check(source, registry, plan, evaluation)
        self.assertIn("evaluation has duplicate full identity keys", result["errors"])
        self.assertIn("plan-to-evaluation full identity multiset mismatch", result["errors"])

    def test_closed_schema_rejects_lost_fault_field_and_approval(self):
        source, registry, plan, evaluation = chain_fixture()
        del plan["keys"][0]["faultStratumId"]
        self.assertTrue(any("plan schema" in item for item in
                            check(source, registry, plan, evaluation)["errors"]))
        source, registry, plan, evaluation = chain_fixture()
        evaluation["qualified"] = True
        self.assertTrue(any("evaluation schema" in item for item in
                            check(source, registry, plan, evaluation)["errors"]))


if __name__ == "__main__":
    unittest.main()

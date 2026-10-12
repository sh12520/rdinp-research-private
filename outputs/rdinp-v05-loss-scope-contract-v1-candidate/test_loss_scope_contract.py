import hashlib
import json
from pathlib import Path
import unittest

from loss_scope_contract import audit_loss_scope_contract


ROOT = Path(__file__).resolve().parent
PLAN_RAW = (ROOT.parent / "6g-rdinp-v0.5-reliability-candidate" /
            "examples/b2-four-phase-shared-clock-candidate.json").read_bytes()
EXAMPLE_RAW = (ROOT / "example-b2-loss-scope-candidate.json").read_bytes()


def encoded(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


class LossScopeContractTests(unittest.TestCase):
    def test_example_pins_plan_and_four_phase_identities_without_qualification(self):
        result = audit_loss_scope_contract(PLAN_RAW, EXAMPLE_RAW)
        self.assertTrue(result["compatible"], result["errors"])
        self.assertTrue(result["sourcePlanSchemaValidated"])
        self.assertTrue(result["lossScopeContractSchemaValidated"])
        self.assertEqual(hashlib.sha256(PLAN_RAW).hexdigest(),
                         result["sourcePhasePlanSha256"])
        self.assertFalse(result["hardBoundQualified"])
        self.assertFalse(result["networkDuplicationQualified"])
        self.assertFalse(result["fullProtocolQualified"])

    def test_pin_and_phase_parameter_mismatch_fail_closed(self):
        contract = json.loads(EXAMPLE_RAW)
        contract["sourcePhasePlanSha256"] = "0" * 64
        self.assertIn("exact source plan bytes",
                      audit_loss_scope_contract(PLAN_RAW, encoded(contract))["errors"][0])
        contract = json.loads(EXAMPLE_RAW)
        contract["phaseScopes"][0]["requestLossBurstBound"] = 1
        self.assertIn("differs from pinned plan",
                      audit_loss_scope_contract(PLAN_RAW, encoded(contract))["errors"][0])

    def test_rehashed_plan_change_is_not_hidden_by_hash_pin(self):
        plan = json.loads(PLAN_RAW)
        plan["phases"][0]["phaseId"] = "COMMIT_INITIAL"
        changed_plan = encoded(plan)
        contract = json.loads(EXAMPLE_RAW)
        contract["sourcePhasePlanSha256"] = hashlib.sha256(changed_plan).hexdigest()
        self.assertIn("source plan arithmetic invalid",
                      audit_loss_scope_contract(changed_plan, encoded(contract))["errors"][0])

    def test_operation_pairing_and_participant_identity_are_checked(self):
        contract = json.loads(EXAMPLE_RAW)
        contract["phaseScopes"][2]["operationId"] = contract["phaseScopes"][0]["operationId"]
        self.assertIn("operation identity pairing invalid",
                      audit_loss_scope_contract(PLAN_RAW, encoded(contract))["errors"][0])
        contract = json.loads(EXAMPLE_RAW)
        contract["responderId"] = contract["initiatorId"]
        self.assertIn("must differ",
                      audit_loss_scope_contract(PLAN_RAW, encoded(contract))["errors"][0])

    def test_closed_schema_blocks_approval_unknown_fields_and_policy_substitution(self):
        mutations = (
            lambda value: value.update({"approved": True}),
            lambda value: value.update({"hardBoundQualified": True}),
            lambda value: value.update({"unknown": "shadow"}),
            lambda value: value.update({"networkDuplicationPolicy": "NO_DUPLICATES"}),
            lambda value: value.update({"scopeRule": "GLOBAL_INTERFACE_LOSS_RUN"}),
        )
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                contract = json.loads(EXAMPLE_RAW)
                mutate(contract)
                result = audit_loss_scope_contract(PLAN_RAW, encoded(contract))
                self.assertFalse(result["compatible"])
                self.assertIn("loss-scope schema invalid", result["errors"][0])

    def test_duplicate_json_key_and_missing_phase_fail_closed(self):
        duplicate = EXAMPLE_RAW.replace(b'"recordStatus":',
                                        b'"recordStatus":"shadow","recordStatus":', 1)
        self.assertIn("duplicate JSON key",
                      audit_loss_scope_contract(PLAN_RAW, duplicate)["errors"][0])
        contract = json.loads(EXAMPLE_RAW)
        contract["phaseScopes"].pop()
        self.assertIn("loss-scope schema invalid",
                      audit_loss_scope_contract(PLAN_RAW, encoded(contract))["errors"][0])


if __name__ == "__main__":
    unittest.main()

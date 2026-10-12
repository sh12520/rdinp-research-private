import copy
import hashlib
import json
import unittest

from build_candidate_identity_chain_v2 import build_identity_chain
from test_audit_schedule_registry_v2 import encode, fixtures


class CandidateIdentityChainBuilderTests(unittest.TestCase):
    def test_builder_preserves_fault_key_and_marks_every_row_missing(self):
        schedule_raw, registry = fixtures()
        registry_raw = encode(registry)

        chain = build_identity_chain(schedule_raw, registry_raw)
        plan = json.loads(chain["planRaw"])
        evaluation = json.loads(chain["evaluationRaw"])
        self.assertTrue(chain["audit"]["identityCompatible"])
        self.assertEqual(hashlib.sha256(registry_raw).hexdigest(),
                         plan["sourceRegistrySha256"])
        self.assertEqual(hashlib.sha256(chain["planRaw"]).hexdigest(),
                         evaluation["sourcePlanSha256"])
        self.assertEqual(registry["claims"][0]["faultStratumId"],
                         plan["keys"][0]["faultStratumId"])
        self.assertEqual(plan["keys"][0], {key: evaluation["entries"][0][key]
                                            for key in plan["keys"][0]})
        self.assertEqual(["MISSING_EVIDENCE"],
                         [entry["result"] for entry in evaluation["entries"]])
        self.assertFalse(evaluation["qualified"])
        self.assertFalse(chain["audit"]["freezeReady"])
        self.assertFalse(chain["audit"]["hostQualified"])

    def test_each_declared_block_expands_to_one_full_identity_row(self):
        schedule_raw, registry = fixtures()
        registry = copy.deepcopy(registry)
        registry["claims"][0]["independentBlockIds"].extend(["BLOCK-Z", "BLOCK-A"])
        chain = build_identity_chain(schedule_raw, encode(registry))
        plan = json.loads(chain["planRaw"])
        evaluation = json.loads(chain["evaluationRaw"])

        self.assertEqual((3, 3, 3), (chain["audit"]["expectedKeys"],
                                     chain["audit"]["plannedKeys"],
                                     chain["audit"]["observedKeys"]))
        self.assertEqual(["BLOCK-1", "BLOCK-A", "BLOCK-Z"],
                         [key["independentBlockId"] for key in plan["keys"]])
        self.assertEqual([key["faultStratumId"] for key in plan["keys"]],
                         [entry["faultStratumId"] for entry in evaluation["entries"]])
        self.assertEqual(["MISSING_EVIDENCE"] * 3,
                         [entry["result"] for entry in evaluation["entries"]])

    def test_empty_block_list_cannot_collapse_claim_to_vacuous_chain(self):
        schedule_raw, registry = fixtures()
        registry = copy.deepcopy(registry)
        registry["claims"][0]["independentBlockIds"] = []

        with self.assertRaisesRegex(ValueError, "registry schema invalid"):
            build_identity_chain(schedule_raw, encode(registry))

    def test_schedule_mismatch_is_rejected_before_building_plan(self):
        schedule_raw, registry = fixtures()
        registry["claims"][0]["faultStratumId"] = "B0-NO-LOSS"
        with self.assertRaisesRegex(ValueError, "schedule/registry rejected"):
            build_identity_chain(schedule_raw, encode(registry))

    def test_duplicate_json_keys_are_rejected(self):
        schedule_raw, registry = fixtures()
        registry_raw = encode(registry).replace(
            b'"registryVersion":', b'"registryVersion":"shadow","registryVersion":', 1)
        with self.assertRaisesRegex(ValueError, "schedule/registry rejected"):
            build_identity_chain(schedule_raw, registry_raw)

    def test_optional_preregistration_source_pin_is_exact_bytes(self):
        schedule_raw, registry = fixtures()
        preregistration_raw = b"synthetic preregistration bytes\n"
        registry["sourcePreregistrationSha256"] = hashlib.sha256(
            preregistration_raw).hexdigest()
        registry_raw = encode(registry)
        chain = build_identity_chain(schedule_raw, registry_raw,
                                     preregistration_raw=preregistration_raw)
        self.assertTrue(chain["audit"]["sourceBytesCompatible"])
        with self.assertRaisesRegex(ValueError, "preregistration source bytes"):
            build_identity_chain(schedule_raw, registry_raw,
                                 preregistration_raw=preregistration_raw + b" ")


if __name__ == "__main__":
    unittest.main()

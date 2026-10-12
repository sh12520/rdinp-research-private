from __future__ import print_function

import copy
import hashlib
import json
import unittest

import aggregate_rdinp_v3b0_block_plan as aggregator
import build_rdinp_v3b0_operation_timing_block as block_builder
from jsonschema import Draft202012Validator


ZERO = "0" * 64
REGISTRY_SCHEMA_PATH = aggregator.Path(__file__).with_name("rdinp-v3b0-registered-claim-registry.schema.json")


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def claim_fixture():
    return {
            "claimId": "probe:linux:joint",
            "operationClassId": "probe",
            "runtimeStratumId": "linux-profile-1",
            "claimMetric": "JOINT_D_AND_RMAX",
            "initiator": "CLIENT",
            "rtoNs": "80000000",
            "maxRetryDispatchLagNs": "100000",
            "maxSuccessfulResponseLatencyNs": "70000000",
            "strictA9MarginNs": "9200000",
            "minimumRetryTransitions": 8,
            "allowedTerminalSemantics": ["RESPONSE_ACCEPTED"],
            "independentBlockIds": ["block-001", "block-002"],
    }


def registry_fixture(claims=None, status="FROZEN"):
    return {
        "$schema": aggregator.CLAIM_REGISTRY_SCHEMA,
        "registryVersion": aggregator.CLAIM_REGISTRY_VERSION,
        "registryStatus": status,
        "protocolVersion": aggregator.PROTOCOL_VERSION,
        "sourcePreregistrationSha256": "1" * 64,
        "claims": copy.deepcopy(claims if claims is not None else [claim_fixture()]),
    }


def plan_fixture():
    claims = [claim_fixture()]
    registry_raw = canonical(registry_fixture(claims))
    return {
        "$schema": aggregator.PLAN_SCHEMA,
        "planVersion": aggregator.PLAN_VERSION,
        "planStatus": "FROZEN",
        "protocolVersion": aggregator.PROTOCOL_VERSION,
        "preregistrationSha256": "1" * 64,
        "claimRegistrySha256": hashlib.sha256(registry_raw).hexdigest(),
        "timingProfileSha256": "2" * 64,
        "operationInventorySha256": "3" * 64,
        "claims": claims,
    }


def evaluation_fixture(claim_pass=True):
    claim = plan_fixture()["claims"][0]
    record = {
        "claimId": claim["claimId"],
        "runtimeStratumId": claim["runtimeStratumId"],
        "independentBlockId": "block-001",
        "operationClassId": claim["operationClassId"],
        "claimMetric": claim["claimMetric"],
        "initiator": claim["initiator"],
        "preregistrationSha256": plan_fixture()["preregistrationSha256"],
        "timingProfileSha256": "2" * 64,
        "operationInventorySha256": "3" * 64,
    }
    return {
        "plannedKey": {
            "claimId": claim["claimId"],
            "runtimeStratumId": claim["runtimeStratumId"],
            "independentBlockId": "block-001",
        },
        "evaluation": {
            "evaluable": True,
            "errors": [],
            "blockRecord": record,
            "blockEvaluation": {"evaluable": True, "claimPass": claim_pass,
                                "violations": [] if claim_pass else ["timing-cap-exceeded"]},
            "manifestVerification": {"valid": True, "manifestSha256": "4" * 64,
                                      "runIdentityMatched": True, "sourceBindingsMatched": True,
                                      "sourcePackageBindingIndependentlyResolved": False},
            "operationReduction": {},
            "endpointJoin": {},
            "rawEventContentCrossChecked": True,
            "claimInputSha256": aggregator.claim_input_sha256(claim),
            "claimRegistrySha256": plan_fixture()["claimRegistrySha256"],
            "hostEvidenceQualified": False,
            "scope": "synthetic-test-only",
        },
    }


def evaluation_bytes(rows):
    return b"".join(canonical(row) for row in rows)


def run_aggregate(plan, rows, registry=None, expected_registry_sha256=None):
    plan_raw = canonical(plan)
    rows_raw = evaluation_bytes(rows)
    registry_raw = canonical(registry if registry is not None else registry_fixture(plan["claims"]))
    expected_registry_sha256 = expected_registry_sha256 or hashlib.sha256(registry_raw).hexdigest()
    return aggregator.aggregate_bytes(plan_raw, hashlib.sha256(plan_raw).hexdigest(),
                                     rows_raw, hashlib.sha256(rows_raw).hexdigest(),
                                     registry_raw, expected_registry_sha256)


class PlannedBlockAggregatorTests(unittest.TestCase):
    def test_schema_and_exact_complete_plan_pass(self):
        schema = json.loads((aggregator.Path(__file__).with_name("rdinp-v3b0-operation-block-plan.schema.json")).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(plan_fixture())
        registry_schema = json.loads(REGISTRY_SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(registry_schema)
        Draft202012Validator(registry_schema).validate(registry_fixture())
        rows = [evaluation_fixture(), evaluation_fixture()]
        rows[1]["plannedKey"]["independentBlockId"] = "block-002"
        rows[1]["evaluation"]["blockRecord"]["independentBlockId"] = "block-002"
        result = run_aggregate(plan_fixture(), rows)
        self.assertTrue(result["valid"])
        self.assertTrue(result["analysisEligible"])
        self.assertTrue(result["allRegisteredBlockClaimsPass"])
        self.assertEqual(result["expectedKeyCount"], 2)
        self.assertEqual(result["outcomeCounts"]["PASS"], 2)
        self.assertTrue(result["claimRegistryContentMatched"])
        self.assertFalse(result["hostEvidenceQualified"])

    def test_builder_and_aggregator_claim_input_digest_match(self):
        claim = claim_fixture()
        self.assertEqual(block_builder._claim_input_sha256(claim),
                         aggregator.claim_input_sha256(claim))

    def test_builder_resolves_only_from_exact_pinned_frozen_registry(self):
        registry_raw = canonical(registry_fixture())
        registry_sha = hashlib.sha256(registry_raw).hexdigest()
        claim, observed_sha, source_prereg_sha, errors = block_builder.resolve_claim_from_registry(
            registry_raw, registry_sha, "probe:linux:joint"
        )
        self.assertEqual(errors, [])
        self.assertEqual(observed_sha, registry_sha)
        self.assertEqual(source_prereg_sha, "1" * 64)
        self.assertEqual(claim, claim_fixture())
        claim, unused_sha, unused_source, errors = block_builder.resolve_claim_from_registry(
            registry_raw, ZERO, "probe:linux:joint"
        )
        self.assertIsNone(claim)
        self.assertTrue(any("mismatch" in error for error in errors))
        draft_raw = canonical(registry_fixture(status="DRAFT"))
        claim, unused_sha, unused_source, errors = block_builder.resolve_claim_from_registry(
            draft_raw, hashlib.sha256(draft_raw).hexdigest(), "probe:linux:joint"
        )
        self.assertIsNone(claim)
        self.assertTrue(any("must be FROZEN" in error for error in errors))
        claim, unused_sha, unused_source, errors = block_builder.resolve_claim_from_registry(
            registry_raw, registry_sha, "not-registered"
        )
        self.assertIsNone(claim)
        self.assertTrue(any("exactly one" in error for error in errors))

    def test_terminal_semantic_policy_is_required_in_registry_claim(self):
        plan = plan_fixture()
        plan["claims"][0].pop("allowedTerminalSemantics")
        result = run_aggregate(plan, [evaluation_fixture()])
        self.assertFalse(result["valid"])
        self.assertTrue(any("exact closed claim property set" in error for error in result["errors"]))
        registry_schema = json.loads(REGISTRY_SCHEMA_PATH.read_text(encoding="utf-8"))
        invalid_registry = registry_fixture()
        invalid_registry["claims"][0].pop("allowedTerminalSemantics")
        self.assertGreater(len(list(Draft202012Validator(registry_schema).iter_errors(invalid_registry))), 0)

    def test_completely_missing_key_stays_in_denominator(self):
        result = run_aggregate(plan_fixture(), [evaluation_fixture()])
        self.assertEqual(result["expectedKeyCount"], 2)
        self.assertEqual(result["outcomeCounts"]["MISSING"], 1)
        self.assertFalse(result["analysisEligible"])
        self.assertFalse(result["allExpectedKeysAccountedExactlyOnce"])

    def test_duplicate_key_is_not_hidden_by_projection(self):
        result = run_aggregate(plan_fixture(), [evaluation_fixture(), evaluation_fixture()])
        self.assertEqual(result["outcomeCounts"]["DUPLICATE"], 1)
        self.assertFalse(result["analysisEligible"])

    def test_unexpected_key_fails_closed(self):
        row = evaluation_fixture()
        row["plannedKey"]["independentBlockId"] = "unregistered-block"
        result = run_aggregate(plan_fixture(), [row])
        self.assertFalse(result["valid"])
        self.assertEqual(result["unexpectedKeyCount"], 1)
        self.assertEqual(result["outcomeCounts"]["MISSING"], 2)

    def test_unknown_wrapper_or_builder_result_properties_fail_closed(self):
        wrapper = evaluation_fixture()
        wrapper["unregistered"] = True
        result = run_aggregate(plan_fixture(), [wrapper])
        self.assertFalse(result["valid"])
        wrapper = evaluation_fixture()
        wrapper["evaluation"]["unregistered"] = True
        result = run_aggregate(plan_fixture(), [wrapper])
        self.assertEqual(result["outcomeCounts"]["UNEVALUABLE"], 1)

    def test_evaluated_timing_violation_is_counted_not_dropped(self):
        row = evaluation_fixture(claim_pass=False)
        result = run_aggregate(plan_fixture(), [row])
        self.assertEqual(result["outcomeCounts"]["VIOLATION"], 1)
        self.assertEqual(result["outcomeCounts"]["MISSING"], 1)
        self.assertFalse(result["allRegisteredBlockClaimsPass"])

    def test_claim_binding_gap_is_not_misreported_as_pass(self):
        row = evaluation_fixture()
        row["evaluation"]["claimInputSha256"] = ZERO
        result = run_aggregate(plan_fixture(), [row])
        self.assertEqual(result["outcomeCounts"]["CLAIM_BINDING_MISSING"], 1)
        self.assertFalse(result["analysisEligible"])

    def test_claim_registry_binding_requires_builder_digest(self):
        row = evaluation_fixture()
        row["evaluation"]["claimRegistrySha256"] = ZERO
        result = run_aggregate(plan_fixture(), [row])
        self.assertEqual(result["outcomeCounts"]["CLAIM_BINDING_MISSING"], 1)
        self.assertFalse(result["analysisEligible"])

    def test_legacy_boolean_claim_attestation_is_rejected(self):
        row = evaluation_fixture()
        row["evaluation"].pop("claimInputSha256")
        row["evaluation"]["registeredClaimBoundToPreregistration"] = True
        result = run_aggregate(plan_fixture(), [row])
        self.assertEqual(result["outcomeCounts"]["UNEVALUABLE"], 1)
        self.assertFalse(result["analysisEligible"])

    def test_draft_registry_is_rejected_even_with_valid_hash(self):
        registry = registry_fixture(status="DRAFT")
        result = run_aggregate(plan_fixture(), [evaluation_fixture()], registry)
        self.assertFalse(result["valid"])
        self.assertTrue(any("must be FROZEN" in error for error in result["errors"]))
        self.assertFalse(result.get("analysisEligible", False))

    def test_registry_claim_mutation_does_not_match_frozen_plan(self):
        plan = plan_fixture()
        registry = registry_fixture()
        registry["claims"][0]["runtimeStratumId"] = "linux-profile-2"
        registry_raw = canonical(registry)
        plan["claimRegistrySha256"] = hashlib.sha256(registry_raw).hexdigest()
        result = run_aggregate(plan, [evaluation_fixture()], registry)
        self.assertFalse(result["valid"])
        self.assertTrue(any("do not exactly match" in error for error in result["errors"]))

    def test_registry_source_preregistration_digest_must_match_plan(self):
        plan = plan_fixture()
        registry = registry_fixture()
        registry["sourcePreregistrationSha256"] = "4" * 64
        registry_raw = canonical(registry)
        plan["claimRegistrySha256"] = hashlib.sha256(registry_raw).hexdigest()
        result = run_aggregate(plan, [evaluation_fixture()], registry)
        self.assertFalse(result["valid"])
        self.assertTrue(any("sourcePreregistrationSha256 does not match" in error
                            for error in result["errors"]))

    def test_external_registry_sha256_pin_is_required(self):
        plan = plan_fixture()
        rows = [evaluation_fixture()]
        result = run_aggregate(plan, rows, expected_registry_sha256=ZERO)
        self.assertFalse(result["valid"])
        self.assertTrue(any("claim registry exact-byte" in error for error in result["errors"]))

    def test_manifest_or_raw_content_gap_is_incomplete(self):
        for field, replacement in (("rawEventContentCrossChecked", False),
                                   ("manifestVerification", {"valid": False}),
                                   ("manifestVerification", {"valid": True, "manifestSha256": "4" * 64,
                                                             "runIdentityMatched": False,
                                                             "sourceBindingsMatched": True}),
                                   ("manifestVerification", {"valid": True, "manifestSha256": "4" * 64,
                                                             "runIdentityMatched": True,
                                                             "sourceBindingsMatched": False})):
            row = evaluation_fixture()
            row["evaluation"][field] = replacement
            result = run_aggregate(plan_fixture(), [row])
            self.assertEqual(result["outcomeCounts"]["EVIDENCE_INCOMPLETE"], 1)
            self.assertFalse(result["analysisEligible"])

    def test_block_identity_mismatch_is_not_pass(self):
        for field, value in (("timingProfileSha256", ZERO), ("independentBlockId", "block-002")):
            row = evaluation_fixture()
            row["evaluation"]["blockRecord"][field] = value
            result = run_aggregate(plan_fixture(), [row])
            self.assertEqual(result["outcomeCounts"]["IDENTITY_OR_BINDING_MISMATCH"], 1)
            self.assertFalse(result["analysisEligible"])

    def test_draft_plan_is_rejected(self):
        plan = plan_fixture()
        plan["planStatus"] = "DRAFT"
        result = run_aggregate(plan, [evaluation_fixture()])
        self.assertFalse(result["valid"])
        self.assertTrue(any("FROZEN" in error for error in result["errors"]))

    def test_d_claim_requires_at_least_one_preregistered_retry_transition(self):
        plan = plan_fixture()
        plan["claims"][0]["minimumRetryTransitions"] = 0
        result = run_aggregate(plan, [evaluation_fixture()])
        self.assertFalse(result["valid"])
        self.assertTrue(any("at least one retry transition" in error for error in result["errors"]))

    def test_strict_a9_margin_is_recomputed_not_trusted(self):
        plan = plan_fixture()
        plan["claims"][0]["strictA9MarginNs"] = "9200001"
        result = run_aggregate(plan, [evaluation_fixture()])
        self.assertFalse(result["valid"])
        self.assertTrue(any("strictA9MarginNs does not equal RTO-8D-Rmax" in error
                            for error in result["errors"]))
        plan["claims"][0]["rtoNs"] = "70799999"
        result = run_aggregate(plan, [evaluation_fixture()])
        self.assertFalse(result["valid"])
        self.assertTrue(any("strict A=9 feasibility" in error for error in result["errors"]))

    def test_malformed_enum_types_fail_closed_without_crashing(self):
        plan = plan_fixture()
        plan["claims"][0]["claimMetric"] = ["JOINT_D_AND_RMAX"]
        result = run_aggregate(plan, [evaluation_fixture()])
        self.assertFalse(result["valid"])

    def test_plan_and_evaluation_exact_byte_hashes_are_required(self):
        plan_raw = canonical(plan_fixture())
        rows_raw = evaluation_bytes([evaluation_fixture()])
        registry_raw = canonical(registry_fixture(plan_fixture()["claims"]))
        result = aggregator.aggregate_bytes(plan_raw, ZERO, rows_raw, hashlib.sha256(rows_raw).hexdigest(),
                                            registry_raw, hashlib.sha256(registry_raw).hexdigest())
        self.assertFalse(result["valid"])
        self.assertTrue(any("plan exact-byte" in error for error in result["errors"]))

    def test_duplicate_json_keys_and_blank_lines_fail_closed(self):
        plan_raw = b'{"x":1,"x":2}\n'
        registry_raw = canonical(registry_fixture(plan_fixture()["claims"]))
        result = aggregator.aggregate_bytes(plan_raw, hashlib.sha256(plan_raw).hexdigest(), b"{}\n",
                                            hashlib.sha256(b"{}\n").hexdigest(), registry_raw,
                                            hashlib.sha256(registry_raw).hexdigest())
        self.assertFalse(result["valid"])
        self.assertTrue(any("duplicate JSON key" in error for error in result["errors"]))
        plan_raw = canonical(plan_fixture())
        rows_raw = canonical(evaluation_fixture()) + b"\n" + canonical(evaluation_fixture())
        result = aggregator.aggregate_bytes(plan_raw, hashlib.sha256(plan_raw).hexdigest(), rows_raw,
                                            hashlib.sha256(rows_raw).hexdigest(), registry_raw,
                                            hashlib.sha256(registry_raw).hexdigest())
        self.assertFalse(result["valid"])
        self.assertTrue(any("blank evaluation line" in error for error in result["errors"]))

    def test_result_order_is_deterministic(self):
        plan = plan_fixture()
        rows = [evaluation_fixture()]
        first = run_aggregate(plan, rows)
        second = run_aggregate(copy.deepcopy(plan), copy.deepcopy(rows))
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()

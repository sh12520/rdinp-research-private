#!/usr/bin/env python3
"""Boundary tests for endpoint-typed V3-B0 timing profiles."""
import copy
import json
import unittest
from pathlib import Path

from validate_rdinp_v3b0_endpoint_typed_timing_profile import analyze


HERE = Path(__file__).resolve().parent
PROFILE_PATH = HERE / "rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-candidate-v2-20260924.json"
SCHEMA_PATH = HERE / "rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-v2.schema.json"


def fixture():
    with open(str(PROFILE_PATH), "r", encoding="utf-8") as stream:
        return json.load(stream)


def schema():
    with open(str(SCHEMA_PATH), "r", encoding="utf-8") as stream:
        return json.load(stream)


class EndpointTypedProfileTests(unittest.TestCase):
    def test_closed_schema_profile_is_valid_but_d11_blocks_completion_claim(self):
        result = analyze(fixture(), schema())
        self.assertTrue(result["schemaValid"])
        self.assertEqual(result["timing"]["semanticTimingClaimA9Gate"], "PASS")
        self.assertEqual(result["timing"]["semanticTimingClaimA9MarginNs"], 9_200_000)
        self.assertEqual(result["timing"]["protocolCompletionA9Gate"],
                         "BLOCKED_D11_ENDPOINT_UNRESOLVED")
        self.assertFalse(result["qualificationEligible"])
        self.assertFalse(result["formalHostRunAllowed"])

    def test_l2_requires_latch_latency_bound(self):
        profile = fixture()
        profile["protocolCompletionEndpoint"] = "TERMINAL_LATCH"
        result = analyze(profile, schema())
        self.assertEqual(result["timing"]["protocolCompletionA9Gate"],
                         "BLOCKED_NO_SEMANTIC_TO_LATCH_BOUND")
        self.assertIsNone(result["timing"]["protocolCompletionLatencyBoundNs"])

    def test_l2_bound_inside_margin_passes_arithmetic_only(self):
        profile = fixture()
        profile["protocolCompletionEndpoint"] = "TERMINAL_LATCH"
        profile["timingClaimEndpoint"] = "TERMINAL_LATCH"
        profile["maxSemanticToTerminalLatchLatencyNs"] = "9199999"
        result = analyze(profile, schema())
        self.assertEqual(result["timing"]["protocolCompletionA9MarginNs"], 1)
        self.assertEqual(result["timing"]["protocolCompletionA9Gate"], "PASS")
        self.assertTrue(result["timing"]["completionAndTimingClaimEndpointsAligned"])
        self.assertFalse(result["qualificationEligible"])

    def test_l2_equality_and_late_boundary_fail_strict_gate(self):
        for latch_ns, expected_margin in (("9200000", 0), ("9200001", -1)):
            with self.subTest(latch_ns=latch_ns):
                profile = fixture()
                profile["protocolCompletionEndpoint"] = "TERMINAL_LATCH"
                profile["maxSemanticToTerminalLatchLatencyNs"] = latch_ns
                result = analyze(profile, schema())
                self.assertEqual(result["timing"]["protocolCompletionA9MarginNs"], expected_margin)
                self.assertEqual(result["timing"]["protocolCompletionA9Gate"], "FAIL_STRICT_BOUND")

    def test_l1_semantic_endpoint_aligns_the_registered_semantic_claim(self):
        profile = fixture()
        profile["protocolCompletionEndpoint"] = "SEMANTIC_DECISION"
        result = analyze(profile, schema())
        self.assertEqual(result["timing"]["protocolCompletionA9Gate"], "PASS")
        self.assertTrue(result["timing"]["completionAndTimingClaimEndpointsAligned"])

    def test_separate_semantic_claim_does_not_imply_l2_completion(self):
        profile = fixture()
        profile["protocolCompletionEndpoint"] = "TERMINAL_LATCH"
        profile["maxSemanticToTerminalLatchLatencyNs"] = "1000000"
        result = analyze(profile, schema())
        self.assertEqual(result["timing"]["semanticTimingClaimA9Gate"], "PASS")
        self.assertEqual(result["timing"]["protocolCompletionA9Gate"], "PASS")
        self.assertFalse(result["timing"]["completionAndTimingClaimEndpointsAligned"])

    def test_schema_rejects_closed_object_mutation_and_qualification_promotion(self):
        profile = fixture()
        profile["unregisteredExtraField"] = True
        self.assertFalse(analyze(profile, schema())["schemaValid"])
        profile = fixture()
        profile["qualificationEligible"] = True
        self.assertFalse(analyze(profile, schema())["schemaValid"])

    def test_noncanonical_nanoseconds_are_rejected_by_schema(self):
        for value in ("080000000", "-1", "1.0", 80000000, True):
            with self.subTest(value=value):
                profile = copy.deepcopy(fixture())
                profile["rtoNs"] = value
                self.assertFalse(analyze(profile, schema())["schemaValid"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

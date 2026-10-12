"""Negative controls for exact-byte attempt linkage; no security qualification."""

import copy
import hashlib
import json
import unittest
from pathlib import Path

from negotiation_message import (audit_http_binding_bytes,
                                 audit_http_request_route_bytes, audit_pair_bytes,
                                 audit_arrival_response_mapping_bytes,
                                 audit_request_attempt_wire_history_bytes,
                                 compute_response_digest)
from tests.test_negotiation_message_schema import message


ROOT = Path(__file__).resolve().parents[1]
PLAN_RAW = (ROOT / "examples" / "b2-four-phase-shared-clock-candidate.json").read_bytes()
PLAN_SHA = hashlib.sha256(PLAN_RAW).hexdigest()


def encode(item):
    return json.dumps(item, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True).encode("utf-8")


def pair(kind, phase):
    response_kind = "INTENT_DECISION" if kind == "INTENT_REQUEST" else "COMMIT_RECEIPT"
    request = message(kind, phase)
    request["phasePlanSha256"] = PLAN_SHA
    if kind == "COMMIT_REQUEST":
        _, offer_raw = pair("INTENT_REQUEST", "INTENT_INITIAL")
        request["body"]["decisionDigest"] = json.loads(offer_raw)["body"]["decisionDigest"]
    request_raw = encode(request)
    response = message(response_kind, phase)
    response["messageId"] = "00000000-0000-4000-8000-000000000002"
    response["signature"]["nonce"] = "synthetic-response-nonce"
    response["phasePlanSha256"] = PLAN_SHA
    response["responseToAttempt"] = request["messageAttempt"]
    response["requestPayloadSha256"] = hashlib.sha256(request_raw).hexdigest()
    if kind == "COMMIT_REQUEST":
        response["body"]["decisionDigest"] = request["body"]["decisionDigest"]
    digest_field = "decisionDigest" if kind == "INTENT_REQUEST" else "receiptDigest"
    response["body"][digest_field] = compute_response_digest(response)
    return request_raw, encode(response)


def next_attempt(request_raw, number):
    request = json.loads(request_raw)
    request["messageAttempt"] = number
    request["messageId"] = "00000000-0000-4000-8000-%012d" % (number + 1)
    request["signature"]["nonce"] = "synthetic-attempt-%d" % number
    request["signature"]["value"] = "eyJhbGciOiJFZERTQSJ9..c3ludGhldGlj%d" % number
    return encode(request)


class PairAuditTests(unittest.TestCase):
    def test_schema_valid_response_with_false_stable_digest_is_rejected(self):
        for kind, phase, field in (("INTENT_REQUEST", "INTENT_INITIAL", "decisionDigest"),
                                   ("COMMIT_REQUEST", "COMMIT_INITIAL", "receiptDigest")):
            with self.subTest(kind=kind):
                request_raw, response_raw = pair(kind, phase)
                response = json.loads(response_raw)
                response["body"][field] = "0" * 64
                result = audit_pair_bytes(PLAN_RAW, request_raw, encode(response))
                self.assertFalse(result["valid"])
                self.assertFalse(result["responseDigestVerified"])
                self.assertIn("stable decision/receipt digest mismatch",
                              " ".join(result["errors"]))

    def test_ingress_route_gate_runs_without_a_response_and_never_authorizes_effects(self):
        for kind, phase, family in (
                ("INTENT_REQUEST", "INTENT_INITIAL", "intents"),
                ("INTENT_REQUEST", "INTENT_REPLAY", "intents"),
                ("COMMIT_REQUEST", "COMMIT_INITIAL", "commits"),
                ("COMMIT_REQUEST", "COMMIT_REPLAY", "commits")):
            with self.subTest(phase=phase):
                request_raw, _ = pair(kind, phase)
                valid = audit_http_request_route_bytes(PLAN_RAW, request_raw,
                                                       family, "neg-1", phase)
                self.assertTrue(valid["valid"], valid["errors"])
                self.assertTrue(valid["routeBindingVerified"])
                self.assertFalse(valid["signatureVerified"])
                self.assertFalse(valid["safeToApplyResourceEffect"])
                for changed in ((family, "neg-other", phase),
                                (family, "neg-1", "INTENT_REPLAY" if phase.endswith("INITIAL")
                                 else "COMMIT_INITIAL"),
                                ("commits" if family == "intents" else "intents",
                                 "neg-1", phase)):
                    denied = audit_http_request_route_bytes(PLAN_RAW, request_raw, *changed)
                    self.assertFalse(denied["valid"])
                    self.assertFalse(denied["routeBindingVerified"])
                    self.assertFalse(denied["safeToApplyResourceEffect"])

    def test_http_route_binding_accepts_only_matching_signed_identity_and_phase(self):
        for kind, phase, family in (
                ("INTENT_REQUEST", "INTENT_INITIAL", "intents"),
                ("INTENT_REQUEST", "INTENT_REPLAY", "intents"),
                ("COMMIT_REQUEST", "COMMIT_INITIAL", "commits"),
                ("COMMIT_REQUEST", "COMMIT_REPLAY", "commits")):
            with self.subTest(phase=phase):
                request_raw, response_raw = pair(kind, phase)
                bound = audit_http_binding_bytes(PLAN_RAW, request_raw, response_raw,
                                                 family, "neg-1", phase)
                self.assertTrue(bound["valid"], bound["errors"])
                self.assertTrue(bound["httpRouteBindingVerified"])
                self.assertFalse(bound["signatureVerified"])
                for changed in ((family, "neg-other", phase),
                                (family, "neg-1", "COMMIT_INITIAL" if family == "intents"
                                 else "INTENT_INITIAL"),
                                ("commits" if family == "intents" else "intents",
                                 "neg-1", phase),
                                ([], "neg-1", phase)):
                    unbound = audit_http_binding_bytes(
                        PLAN_RAW, request_raw, response_raw, *changed)
                    self.assertFalse(unbound["valid"])
                    self.assertFalse(unbound["httpRouteBindingVerified"])

    def test_all_four_valid_pair_shapes(self):
        for kind, phase in (("INTENT_REQUEST", "INTENT_INITIAL"),
                            ("INTENT_REQUEST", "INTENT_REPLAY"),
                            ("COMMIT_REQUEST", "COMMIT_INITIAL"),
                            ("COMMIT_REQUEST", "COMMIT_REPLAY")):
            with self.subTest(phase=phase):
                request_raw, response_raw = pair(kind, phase)
                result = audit_pair_bytes(PLAN_RAW, request_raw, response_raw)
                self.assertTrue(result["valid"], result["errors"])
                self.assertFalse(result["signatureVerified"])
                self.assertFalse(result["fullProtocolQualified"])

    def test_response_hash_binds_signed_logical_message_not_transport_serialization(self):
        request_raw, response_raw = pair("INTENT_REQUEST", "INTENT_INITIAL")
        request = json.loads(request_raw)
        pretty_request_raw = json.dumps(request, indent=2, sort_keys=True).encode("utf-8")
        self.assertTrue(audit_pair_bytes(PLAN_RAW, pretty_request_raw, response_raw)["valid"])
        request["body"]["requestedResources"]["cpuMilli"] += 1
        self.assertFalse(audit_pair_bytes(PLAN_RAW, encode(request), response_raw)["valid"])

    def test_wrong_attempt_identity_and_plan_are_rejected(self):
        request_raw, response_raw = pair("COMMIT_REQUEST", "COMMIT_INITIAL")
        response = json.loads(response_raw)
        response["responseToAttempt"] = 2
        self.assertFalse(audit_pair_bytes(PLAN_RAW, request_raw, encode(response))["valid"])
        request = json.loads(request_raw)
        request["phasePlanSha256"] = "b" * 64
        self.assertFalse(audit_pair_bytes(PLAN_RAW, encode(request), response_raw)["valid"])

    def test_plan_attempt_cap_not_only_schema_cap(self):
        request_raw, response_raw = pair("INTENT_REQUEST", "INTENT_INITIAL")
        request = json.loads(request_raw)
        request["messageAttempt"] = 10  # schema allows 289; B=2 plan allows 9
        request_raw = encode(request)
        response = json.loads(response_raw)
        response["responseToAttempt"] = 10
        response["requestPayloadSha256"] = hashlib.sha256(request_raw).hexdigest()
        result = audit_pair_bytes(PLAN_RAW, request_raw, encode(response))
        self.assertFalse(result["valid"])
        self.assertIn("attempt exceeds", " ".join(result["errors"]))

    def test_duplicate_json_key_is_rejected(self):
        request_raw, response_raw = pair("INTENT_REQUEST", "INTENT_INITIAL")
        response_raw = response_raw.replace(b'"protocol":"6G-RDINP",',
                                            b'"protocol":"6G-RDINP","protocol":"6G-RDINP",')
        result = audit_pair_bytes(PLAN_RAW, request_raw, response_raw)
        self.assertFalse(result["valid"])

    def test_nonce_reuse_and_same_agent_are_rejected(self):
        request_raw, response_raw = pair("INTENT_REQUEST", "INTENT_INITIAL")
        response = json.loads(response_raw)
        response["signature"]["nonce"] = json.loads(request_raw)["signature"]["nonce"]
        self.assertFalse(audit_pair_bytes(PLAN_RAW, request_raw, encode(response))["valid"])
        request = json.loads(request_raw)
        request["recipient"]["agentId"] = request["sender"]["agentId"]
        response = json.loads(response_raw)
        response["sender"]["agentId"] = request["sender"]["agentId"]
        modified_request = encode(request)
        response["requestPayloadSha256"] = hashlib.sha256(modified_request).hexdigest()
        self.assertFalse(audit_pair_bytes(PLAN_RAW, modified_request, encode(response))["valid"])

    def test_schema_valid_response_at_request_ingress_fails_closed(self):
        _, response_raw = pair("INTENT_REQUEST", "INTENT_INITIAL")
        result = audit_http_request_route_bytes(
            PLAN_RAW, response_raw, "intents", "neg-1", "INTENT_INITIAL")
        self.assertFalse(result["valid"])
        self.assertFalse(result["routeBindingVerified"])
        self.assertFalse(result["safeToApplyResourceEffect"])
        self.assertIn("requires a request message", " ".join(result["errors"]))

    def test_schema_valid_wrong_pair_families_return_rejection_not_exception(self):
        request_raw, response_raw = pair("INTENT_REQUEST", "INTENT_INITIAL")
        for first, second in ((response_raw, response_raw),
                              (request_raw, request_raw)):
            with self.subTest(first=first == response_raw):
                result = audit_pair_bytes(PLAN_RAW, first, second)
                self.assertFalse(result["valid"])
                self.assertFalse(result["fullProtocolQualified"])
                self.assertIn("requires a request followed by a response",
                              " ".join(result["errors"]))
                bound = audit_http_binding_bytes(
                    PLAN_RAW, first, second, "intents", "neg-1", "INTENT_INITIAL")
                self.assertFalse(bound["valid"])
                self.assertFalse(bound["httpRouteBindingVerified"])

    def test_complete_egress_attempt_bytes_and_fresh_identity(self):
        first, _ = pair("INTENT_REQUEST", "INTENT_INITIAL")
        second = next_attempt(first, 2)
        result = audit_request_attempt_wire_history_bytes(
            PLAN_RAW, [first, first, second, second])
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(4, result["observedRawMessages"])
        self.assertEqual(2, result["distinctAttempts"])
        self.assertEqual(hashlib.sha256(first).hexdigest(),
                         result["attemptWireSha256"]["1"])
        self.assertFalse(result["captureProvenanceVerified"])
        self.assertFalse(result["signatureVerified"])
        self.assertFalse(result["fullProtocolQualified"])

    def test_same_attempt_must_retransmit_identical_raw_bytes(self):
        first, _ = pair("INTENT_REQUEST", "INTENT_INITIAL")
        reserialized = json.dumps(json.loads(first), indent=2, sort_keys=True).encode("utf-8")
        self.assertNotEqual(first, reserialized)
        result = audit_request_attempt_wire_history_bytes(PLAN_RAW, [first, reserialized])
        self.assertFalse(result["valid"])
        self.assertIn("changes raw bytes", " ".join(result["errors"]))

    def test_attempt_history_rejects_identity_reuse_gap_and_wrong_family(self):
        first, response = pair("INTENT_REQUEST", "INTENT_INITIAL")
        second = json.loads(next_attempt(first, 2))
        for field in ("messageId", "nonce", "signature"):
            with self.subTest(field=field):
                changed = copy.deepcopy(second)
                old = json.loads(first)
                if field == "messageId":
                    changed["messageId"] = old["messageId"]
                elif field == "nonce":
                    changed["signature"]["nonce"] = old["signature"]["nonce"]
                else:
                    changed["signature"]["value"] = old["signature"]["value"]
                result = audit_request_attempt_wire_history_bytes(
                    PLAN_RAW, [first, encode(changed)])
                self.assertFalse(result["valid"])
                self.assertIn("reuses " + field, " ".join(result["errors"]))
        gap = audit_request_attempt_wire_history_bytes(
            PLAN_RAW, [first, next_attempt(first, 3)])
        self.assertFalse(gap["valid"])
        self.assertIn("gap", " ".join(gap["errors"]))
        wrong_family = audit_request_attempt_wire_history_bytes(PLAN_RAW, [response])
        self.assertFalse(wrong_family["valid"])
        self.assertIn("not a request message", " ".join(wrong_family["errors"]))

    def test_attempt_history_enforces_phase_bound_and_stable_body(self):
        first, _ = pair("COMMIT_REQUEST", "COMMIT_INITIAL")
        over_budget = audit_request_attempt_wire_history_bytes(
            PLAN_RAW, [first, next_attempt(first, 10)])
        self.assertFalse(over_budget["valid"])
        self.assertIn("exceeds bound phase attempt budget",
                      " ".join(over_budget["errors"]))
        changed = json.loads(next_attempt(first, 2))
        changed["body"]["fencingToken"] += 1
        changed_body = audit_request_attempt_wire_history_bytes(
            PLAN_RAW, [first, encode(changed)])
        self.assertFalse(changed_body["valid"])
        self.assertIn("changes stable logical request",
                      " ".join(changed_body["errors"]))

    def test_duplicate_attempt_still_consumes_request_datagram_budget(self):
        first, _ = pair("INTENT_REQUEST", "INTENT_INITIAL")
        result = audit_request_attempt_wire_history_bytes(PLAN_RAW, [first] * 10)
        self.assertFalse(result["valid"])
        self.assertEqual(10, result["observedRawMessages"])
        self.assertEqual(1, result["distinctAttempts"])
        self.assertIn("request datagrams exceed bound phase attempt budget",
                      " ".join(result["errors"]))

    def test_each_caller_supplied_valid_arrival_has_one_bound_response(self):
        for kind, phase in (("INTENT_REQUEST", "INTENT_INITIAL"),
                            ("INTENT_REQUEST", "INTENT_REPLAY"),
                            ("COMMIT_REQUEST", "COMMIT_INITIAL"),
                            ("COMMIT_REQUEST", "COMMIT_REPLAY")):
            with self.subTest(phase=phase):
                request, response = pair(kind, phase)
                result = audit_arrival_response_mapping_bytes(
                    PLAN_RAW, [(request, [response]), (request, [response])])
                self.assertTrue(result["valid"], result["errors"])
                self.assertEqual(2, result["observedArrivals"])
                self.assertEqual(2, result["observedResponses"])
                self.assertTrue(result["callerSuppliedMappingValid"])
                self.assertFalse(result["captureProvenanceVerified"])
                self.assertFalse(result["responseEgressVerified"])
                self.assertFalse(result["fullProtocolQualified"])

    def test_arrival_mapping_rejects_silent_dedupe_extra_and_wrong_reply(self):
        request, response = pair("INTENT_REQUEST", "INTENT_INITIAL")
        cases = (
            ([(request, [response]), (request, [])], "exactly one response"),
            ([(request, [response, response])], "exactly one response"),
            ([(request, [pair("INTENT_REQUEST", "INTENT_REPLAY")[1]])],
             "response phase does not match"),
        )
        for arrivals, expected_error in cases:
            with self.subTest(expected_error=expected_error):
                result = audit_arrival_response_mapping_bytes(PLAN_RAW, arrivals)
                self.assertFalse(result["valid"])
                self.assertIn(expected_error, " ".join(result["errors"]))

    def test_arrival_mapping_rejects_cross_phase_and_over_budget(self):
        first, reply = pair("INTENT_REQUEST", "INTENT_INITIAL")
        later, later_reply = pair("INTENT_REQUEST", "INTENT_REPLAY")
        mixed = audit_arrival_response_mapping_bytes(
            PLAN_RAW, [(first, [reply]), (later, [later_reply])])
        self.assertFalse(mixed["valid"])
        self.assertIn("changes the audited phase", " ".join(mixed["errors"]))
        excessive = audit_arrival_response_mapping_bytes(
            PLAN_RAW, [(first, [reply])] * 10)
        self.assertFalse(excessive["valid"])
        self.assertIn("exceeds bound phase datagram budget", " ".join(excessive["errors"]))


if __name__ == "__main__":
    unittest.main()

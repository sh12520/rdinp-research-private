"""Structural checks for the unfrozen V0.5 wire envelope.

These fixtures contain dummy signatures: passing here NEVER means a signature
was cryptographically verified or that a real host met a deadline.
"""

import copy
import json
import unittest
from pathlib import Path

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:
    Draft202012Validator = None


ROOT = Path(__file__).resolve().parents[1]
SHA = "a" * 64
PLAN_SHA = "c233570ab567d957255e8d4df0445393853386fa4def836f17940ed146db81eb"
MSG_ID = "00000000-0000-4000-8000-000000000001"


def message(kind="INTENT_REQUEST", phase=None):
    phase = phase or ("INTENT_INITIAL" if kind.startswith("INTENT") else "COMMIT_INITIAL")
    request = kind in ("INTENT_REQUEST", "COMMIT_REQUEST")
    item = {
        "protocol": "6G-RDINP", "version": "0.5-candidate",
        "messageType": kind, "messageId": MSG_ID,
        "negotiationId": "neg-1", "intentId": "intent-1",
        "requestId": "intent-request-1" if kind.startswith("INTENT") else "commit-request-1",
        "operationId": "intent-operation-1" if kind.startswith("INTENT") else "commit-operation-1",
        "phaseId": phase,
        "sender": {"agentId": "agent-c" if request else "agent-s",
                   "role": "INITIATOR" if request else "RESPONDER"},
        "recipient": {"agentId": "agent-s" if request else "agent-c",
                      "role": "RESPONDER" if request else "INITIATOR"},
        "createdAt": "2026-09-24T00:00:00Z",
        "compositionProfileDigest": SHA, "phasePlanSha256": PLAN_SHA,
        "signature": {
            "alg": "ES256", "canonicalization": "JCS-RFC8785",
            "format": "JWS-COMPACT-DETACHED", "kid": "synthetic-key",
            "nonce": "synthetic-nonce", "scope": "RDINP-COMPOSITION-V0.5-CANDIDATE",
            "value": "eyJhbGciOiJFZERTQSJ9..c3ludGhldGlj",
        },
    }
    if request:
        item["messageAttempt"] = 1
    else:
        item["responseToAttempt"] = 1
        item["requestPayloadSha256"] = SHA
    if kind == "INTENT_REQUEST":
        item["body"] = {"requestedResources": {"cpuMilli": 500, "bandwidthKbps": 1000},
                        "observedResourceEpoch": 1, "timingContractDigest": SHA}
    elif kind == "INTENT_DECISION":
        item["body"] = {"status": "RESOURCE_OFFER", "reason": "RESOURCE_RESERVED",
                        "resourceEpoch": 2, "decisionDigest": SHA,
                        "reservationId": "reservation-1", "fencingToken": 1,
                        "reservationExpiresAt": "2026-09-24T00:01:00Z"}
    elif kind == "COMMIT_REQUEST":
        item["body"] = {"reservationId": "reservation-1", "resourceEpoch": 2,
                        "fencingToken": 1, "decisionDigest": SHA}
    else:
        item["body"] = {"status": "RESOURCE_COMMITTED", "reason": "COMMIT_APPLIED",
                        "reservationId": "reservation-1", "acceptedResourceEpoch": 2,
                        "currentResourceEpoch": 2, "fencingToken": 1,
                        "decisionDigest": SHA, "receiptDigest": SHA}
    return item


@unittest.skipIf(Draft202012Validator is None, "jsonschema is not installed")
class MessageShapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads((ROOT / "negotiation-message.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema, format_checker=FormatChecker())

    def assert_valid(self, item):
        self.assertEqual([], list(self.validator.iter_errors(item)))

    def assert_invalid(self, item):
        self.assertTrue(list(self.validator.iter_errors(item)))

    def test_all_four_message_families_and_replay_phases(self):
        for kind, phase in (("INTENT_REQUEST", "INTENT_INITIAL"),
                            ("INTENT_DECISION", "INTENT_REPLAY"),
                            ("COMMIT_REQUEST", "COMMIT_INITIAL"),
                            ("COMMIT_RECEIPT", "COMMIT_REPLAY")):
            with self.subTest(kind=kind, phase=phase):
                self.assert_valid(message(kind, phase))

    def test_closed_envelope_and_body(self):
        item = message()
        item["unregistered"] = 1
        self.assert_invalid(item)
        item = message()
        item["body"]["unregistered"] = 1
        self.assert_invalid(item)

    def test_request_and_response_linkage_are_directional(self):
        item = message()
        item["responseToAttempt"] = 1
        self.assert_invalid(item)
        item = message("INTENT_DECISION")
        del item["requestPayloadSha256"]
        self.assert_invalid(item)
        item = message("COMMIT_RECEIPT")
        item["messageAttempt"] = 1
        self.assert_invalid(item)

    def test_wrong_role_phase_and_attempt_budget(self):
        item = message()
        item["sender"]["role"] = "RESPONDER"
        self.assert_invalid(item)
        self.assert_invalid(message("COMMIT_REQUEST", "INTENT_REPLAY"))
        item = message()
        item["messageAttempt"] = 290
        self.assert_invalid(item)

    def test_commit_and_signature_fields_required(self):
        item = message("COMMIT_REQUEST")
        del item["body"]["decisionDigest"]
        self.assert_invalid(item)
        item = message("COMMIT_RECEIPT")
        del item["body"]["receiptDigest"]
        self.assert_invalid(item)
        item = message()
        item["signature"]["scope"] = "RDINP-COMPOSITION-V0.4-DRAFT"
        self.assert_invalid(item)
        item = message()
        item["signature"]["alg"] = "Ed25519"
        self.assert_invalid(item)

    def test_reject_variant_is_structurally_valid(self):
        item = message("INTENT_DECISION")
        item["body"] = {"status": "RESOURCE_REJECTED", "reason": "RESOURCE_INFEASIBLE",
                        "resourceEpoch": 2, "decisionDigest": SHA}
        self.assert_valid(item)
        item["body"]["reason"] = "RESOURCE_EPOCH_CHANGED"
        self.assert_valid(item)

    def test_expired_non_application_receipt_is_closed_and_distinct_from_commit(self):
        item = message("COMMIT_RECEIPT")
        item["body"] = {"status": "COMMIT_NOT_APPLIED", "reason": "RESERVATION_EXPIRED",
                        "reservationId": "reservation-1", "resourceEpoch": 2,
                        "fencingToken": 1, "decisionDigest": SHA,
                        "commitApplied": False, "receiptDigest": SHA}
        self.assert_valid(item)
        for field, value in (("commitApplied", True), ("reason", "UNKNOWN_RESERVATION"),
                             ("acceptedResourceEpoch", 2)):
            changed = copy.deepcopy(item)
            changed["body"][field] = value
            self.assert_invalid(changed)

    def test_non_ijson_integer_is_rejected(self):
        item = message()
        item["body"]["requestedResources"]["cpuMilli"] = 9007199254740992
        self.assert_invalid(item)


if __name__ == "__main__":
    unittest.main()

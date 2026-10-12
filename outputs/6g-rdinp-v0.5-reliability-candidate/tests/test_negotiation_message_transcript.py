"""Synthetic full-transcript conformance negatives, not host qualification."""

import hashlib
import json
import unittest

from negotiation_message import (audit_complete_transcript_attempt_histories_bytes,
                                 audit_complete_transcript_bytes,
                                 compute_response_digest)
from tests.test_negotiation_message_pair import PLAN_RAW, encode, pair


PHASES = (("INTENT_REQUEST", "INTENT_INITIAL"),
          ("INTENT_REQUEST", "INTENT_REPLAY"),
          ("COMMIT_REQUEST", "COMMIT_INITIAL"),
          ("COMMIT_REQUEST", "COMMIT_REPLAY"))


def transcript(reject=False):
    result = []
    for index, (kind, phase) in enumerate(PHASES[:2 if reject else 4]):
        request_raw, response_raw = pair(kind, phase)
        request = json.loads(request_raw)
        response = json.loads(response_raw)
        request["messageId"] = "00000000-0000-4000-8000-%012d" % (index * 2 + 1)
        response["messageId"] = "00000000-0000-4000-8000-%012d" % (index * 2 + 2)
        request["signature"]["nonce"] = "synthetic-request-%d" % index
        response["signature"]["nonce"] = "synthetic-response-%d" % index
        if reject:
            response["body"] = {"status": "RESOURCE_REJECTED", "reason": "RESOURCE_INFEASIBLE",
                                "resourceEpoch": 2, "decisionDigest": "a" * 64}
            response["body"]["decisionDigest"] = compute_response_digest(response)
        request_raw = encode(request)
        response["requestPayloadSha256"] = hashlib.sha256(request_raw).hexdigest()
        result.append((request_raw, encode(response)))
    return result


def replace_message(pairs, index, which, item):
    clone = list(pairs)
    request_raw, response_raw = clone[index]
    if which == "request":
        request_raw = encode(item)
        response = json.loads(response_raw)
        response["requestPayloadSha256"] = hashlib.sha256(request_raw).hexdigest()
        response_raw = encode(response)
    else:
        response_raw = encode(item)
    clone[index] = (request_raw, response_raw)
    return clone


def transcript_with_second_attempt_selected(reject=False):
    chosen_pairs = []
    histories = []
    for index, (first_raw, response_raw) in enumerate(transcript(reject)):
        request = json.loads(first_raw)
        request["messageAttempt"] = 2
        request["messageId"] = "00000000-0000-4000-8000-%012d" % (index * 2 + 11)
        request["signature"]["nonce"] = "synthetic-retry-%d" % index
        request["signature"]["value"] = "eyJhbGciOiJFZERTQSJ9..c3ludGhldGljLTI%d" % index
        chosen_raw = encode(request)
        response = json.loads(response_raw)
        response["responseToAttempt"] = 2
        response["requestPayloadSha256"] = hashlib.sha256(chosen_raw).hexdigest()
        chosen_pairs.append((chosen_raw, encode(response)))
        histories.append([first_raw, chosen_raw])
    return chosen_pairs, histories


class TranscriptAuditTests(unittest.TestCase):
    def test_committed_and_rejected_shapes(self):
        for reject, expected in ((False, "RESOURCE_COMMITTED"),
                                 (True, "RESOURCE_REJECTED")):
            with self.subTest(reject=reject):
                result = audit_complete_transcript_bytes(PLAN_RAW, transcript(reject))
                self.assertTrue(result["valid"], result["errors"])
                self.assertEqual(expected, result["terminal"])
                self.assertFalse(result["signatureVerified"])
                self.assertFalse(result["fullProtocolQualified"])

    def test_wrong_phase_order_and_cross_phase_identity(self):
        pairs = transcript()
        self.assertFalse(audit_complete_transcript_bytes(PLAN_RAW,
                                                         [pairs[1], pairs[0], pairs[2], pairs[3]])["valid"])
        request = json.loads(pairs[1][0])
        request["operationId"] = "different-intent-operation"
        self.assertFalse(audit_complete_transcript_bytes(
            PLAN_RAW, replace_message(pairs, 1, "request", request))["valid"])

    def test_changed_decision_and_wrong_commit_binding(self):
        pairs = transcript()
        response = json.loads(pairs[1][1])
        response["body"]["decisionDigest"] = "b" * 64
        self.assertFalse(audit_complete_transcript_bytes(
            PLAN_RAW, replace_message(pairs, 1, "response", response))["valid"])
        request = json.loads(pairs[2][0])
        request["body"]["decisionDigest"] = "b" * 64
        self.assertFalse(audit_complete_transcript_bytes(
            PLAN_RAW, replace_message(pairs, 2, "request", request))["valid"])

    def test_duplicate_nonce_and_false_rejection_with_commit(self):
        pairs = transcript()
        request = json.loads(pairs[1][0])
        request["signature"]["nonce"] = json.loads(pairs[0][0])["signature"]["nonce"]
        self.assertFalse(audit_complete_transcript_bytes(
            PLAN_RAW, replace_message(pairs, 1, "request", request))["valid"])
        rejection = transcript(True)
        self.assertFalse(audit_complete_transcript_bytes(
            PLAN_RAW, rejection + pairs[2:])["valid"])

    def test_post_lease_non_application_cannot_masquerade_as_deadline_terminal(self):
        pairs = transcript()
        offer_digest = json.loads(pairs[0][1])["body"]["decisionDigest"]
        for index in (2, 3):
            response = json.loads(pairs[index][1])
            response["body"] = {"status": "COMMIT_NOT_APPLIED",
                "reason": "RESERVATION_EXPIRED", "reservationId": "reservation-1",
                "resourceEpoch": 2, "fencingToken": 1,
                "decisionDigest": offer_digest, "commitApplied": False,
                "receiptDigest": "b" * 64}
            response["body"]["receiptDigest"] = compute_response_digest(response)
            pairs = replace_message(pairs, index, "response", response)
        result = audit_complete_transcript_bytes(PLAN_RAW, pairs)
        self.assertFalse(result["valid"])
        self.assertIsNone(result["terminal"])
        self.assertTrue(any("recovery evidence" in error for error in result["errors"]))

    def test_terminal_pair_must_join_exact_sent_attempt_history(self):
        for reject, terminal in ((False, "RESOURCE_COMMITTED"),
                                 (True, "RESOURCE_REJECTED")):
            with self.subTest(reject=reject):
                pairs, histories = transcript_with_second_attempt_selected(reject)
                result = audit_complete_transcript_attempt_histories_bytes(
                    PLAN_RAW, pairs, histories)
                self.assertTrue(result["valid"], result["errors"])
                self.assertEqual(terminal, result["terminal"])
                self.assertTrue(result["attemptHistoryBindingVerified"])
                self.assertFalse(result["captureProvenanceVerified"])
                self.assertFalse(result["signatureVerified"])
                self.assertFalse(result["fullProtocolQualified"])

    def test_individually_valid_transcript_and_history_cannot_hide_missing_request(self):
        pairs, histories = transcript_with_second_attempt_selected()
        self.assertTrue(audit_complete_transcript_bytes(PLAN_RAW, pairs)["valid"])
        omitted = [list(items) for items in histories]
        omitted[2] = omitted[2][:1]
        result = audit_complete_transcript_attempt_histories_bytes(
            PLAN_RAW, pairs, omitted)
        self.assertFalse(result["valid"])
        self.assertIsNone(result["terminal"])
        self.assertIn("omits the exact terminal-pair request bytes",
                      " ".join(result["errors"]))

        reserialized = [list(items) for items in histories]
        reserialized[2][1] = json.dumps(
            json.loads(reserialized[2][1]), indent=2, sort_keys=True).encode("utf-8")
        result = audit_complete_transcript_attempt_histories_bytes(
            PLAN_RAW, pairs, reserialized)
        self.assertFalse(result["valid"])
        self.assertIn("omits the exact terminal-pair request bytes",
                      " ".join(result["errors"]))

    def test_attempt_history_count_must_match_transcript_phases(self):
        pairs, histories = transcript_with_second_attempt_selected()
        result = audit_complete_transcript_attempt_histories_bytes(
            PLAN_RAW, pairs, histories[:3])
        self.assertFalse(result["valid"])
        self.assertIn("one request attempt history", " ".join(result["errors"]))


if __name__ == "__main__":
    unittest.main()

"""Synthetic cross-artifact binding; neither host nor signature qualification."""

import copy
import hashlib
import json
import unittest

from negotiation_trace_transcript import (audit_complete_trace_transcript_bytes,
                                          audit_trace_transcript_attempt_histories_bytes)
from negotiation_terminal_trace import audit_bytes as audit_trace_bytes
from negotiation_message import audit_complete_transcript_bytes, compute_response_digest
from tests.test_negotiation_message_pair import PLAN_RAW, encode
from tests.test_negotiation_message_transcript import transcript
from tests.test_negotiation_terminal_trace import load_trace


def bound_inputs(reject=False):
    pairs = transcript(reject)
    trace = load_trace("rejected-synthetic-trace.json" if reject else
                       "committed-synthetic-trace.json")
    for phase, (request_raw, response_raw) in zip(trace["phases"], pairs):
        request, response = json.loads(request_raw), json.loads(response_raw)
        phase["requestAttemptsSent"] = request["messageAttempt"]
        phase["responseToAttempt"] = request["messageAttempt"]
        digest_field = ("decisionDigest" if response["messageType"] == "INTENT_DECISION"
                        else "receiptDigest")
        phase["responseDigest"] = response["body"][digest_field]
        if request["messageType"] == "COMMIT_REQUEST":
            phase["boundDecisionDigest"] = request["body"]["decisionDigest"]
    return trace, pairs


def bound_conflicting_intent_recovery_inputs():
    pairs = transcript(True)
    request_raw, response_raw = pairs[1]
    response = json.loads(response_raw)
    response["body"]["reason"] = "RESOURCE_EPOCH_CHANGED"
    response["body"]["decisionDigest"] = compute_response_digest(response)
    pairs[1] = (request_raw, encode(response))
    trace = load_trace("rejected-synthetic-trace.json")
    trace["terminal"] = "RECOVERY_REQUIRED"
    trace["resourceEffects"] = {"reserveCount": 0, "rejectCount": 0,
                                "commitCount": 0, "releaseCount": 0,
                                "disposition": "UNKNOWN"}
    for phase, (request_raw, response_raw) in zip(trace["phases"], pairs):
        request, response = json.loads(request_raw), json.loads(response_raw)
        phase["requestAttemptsSent"] = request["messageAttempt"]
        phase["responseToAttempt"] = request["messageAttempt"]
        phase["responseDigest"] = response["body"]["decisionDigest"]
        phase["resultKind"] = "REJECT"
    return trace, pairs


def bound_unconfirmed_commit_recovery_inputs():
    trace, complete_pairs = bound_inputs()
    trace["terminal"] = "RECOVERY_REQUIRED"
    trace["phases"] = trace["phases"][:3]
    trace["phases"][2].update({"completedAtMs": None, "responseToAttempt": None,
                               "responseDigest": None, "resultKind": None})
    trace["resourceEffects"] = {"reserveCount": 1, "rejectCount": 0,
                                "commitCount": 0, "releaseCount": 0,
                                "disposition": "UNKNOWN"}
    partial_pairs = list(complete_pairs[:2]) + [(complete_pairs[2][0], None)]
    return trace, partial_pairs


def bound_unconfirmed_commit_replay_recovery_inputs():
    trace, complete_pairs = bound_inputs()
    trace["terminal"] = "RECOVERY_REQUIRED"
    trace["phases"][3].update({"completedAtMs": None, "responseToAttempt": None,
                               "responseDigest": None, "resultKind": None})
    trace["resourceEffects"] = {"reserveCount": 1, "rejectCount": 0,
                                "commitCount": 0, "releaseCount": 0,
                                "disposition": "UNKNOWN"}
    partial_pairs = list(complete_pairs[:3]) + [(complete_pairs[3][0], None)]
    return trace, partial_pairs


class TraceTranscriptBindingTests(unittest.TestCase):
    def check(self, trace, pairs):
        return audit_complete_trace_transcript_bytes(PLAN_RAW, encode(trace), pairs)

    def check_histories(self, trace, pairs, histories):
        return audit_trace_transcript_attempt_histories_bytes(
            PLAN_RAW, encode(trace), pairs, histories)

    def test_both_complete_branches_bind_but_do_not_qualify_host(self):
        for reject in (False, True):
            with self.subTest(reject=reject):
                trace, pairs = bound_inputs(reject)
                result = self.check(trace, pairs)
                self.assertTrue(result["valid"], result["errors"])
                self.assertTrue(result["traceMessageBindingVerified"])
                self.assertFalse(result["signatureVerified"])
                self.assertFalse(result["deadlineIndependentlyVerified"])
                self.assertFalse(result["resourceEffectsIndependentlyVerified"])
                self.assertFalse(result["fullProtocolQualified"])

    def test_conflicting_completed_intent_decisions_bind_as_recovery_only(self):
        trace, pairs = bound_conflicting_intent_recovery_inputs()
        result = self.check(trace, pairs)
        self.assertTrue(result["valid"], result["errors"])
        self.assertTrue(result["traceMessageBindingVerified"])
        self.assertFalse(result["resourceEffectsIndependentlyVerified"])
        self.assertFalse(result["fullProtocolQualified"])

        changed = copy.deepcopy(trace)
        changed["phases"][1]["responseDigest"] = "f" * 64
        self.assertFalse(self.check(changed, pairs)["valid"])

        request_raw, response_raw = pairs[1]
        request, response = json.loads(request_raw), json.loads(response_raw)
        request["requestId"] = "different-replay-request"
        response["requestId"] = request["requestId"]
        response["body"]["decisionDigest"] = compute_response_digest(response)
        request_raw = encode(request)
        response["requestPayloadSha256"] = hashlib.sha256(request_raw).hexdigest()
        altered_pairs = list(pairs)
        altered_pairs[1] = (request_raw, encode(response))
        self.assertFalse(self.check(trace, altered_pairs)["valid"])

    def test_outstanding_commit_request_binds_unknown_effect_recovery(self):
        trace, pairs = bound_unconfirmed_commit_recovery_inputs()
        result = self.check(trace, pairs)
        self.assertTrue(result["valid"], result["errors"])
        self.assertTrue(result["traceMessageBindingVerified"])
        self.assertFalse(result["signatureVerified"])
        self.assertFalse(result["resourceEffectsIndependentlyVerified"])
        self.assertFalse(result["fullProtocolQualified"])

        pending = json.loads(pairs[2][0])
        pending["body"]["decisionDigest"] = "f" * 64
        altered = list(pairs)
        altered[2] = (encode(pending), None)
        self.assertFalse(self.check(trace, altered)["valid"])

        malformed = list(pairs)
        malformed[2] = (None, None)
        self.assertFalse(self.check(trace, malformed)["valid"])

        changed_trace = copy.deepcopy(trace)
        changed_trace["phases"][2]["requestAttemptsSent"] += 1
        histories = [[request_raw] for request_raw, _ in pairs]
        self.assertFalse(self.check_histories(changed_trace, pairs, histories)["valid"])

        replay_trace, replay_pairs = bound_unconfirmed_commit_replay_recovery_inputs()
        replay_result = self.check(replay_trace, replay_pairs)
        self.assertTrue(replay_result["valid"], replay_result["errors"])
        self.assertTrue(replay_result["traceMessageBindingVerified"])
        self.assertFalse(replay_result["resourceEffectsIndependentlyVerified"])
        self.assertFalse(replay_result["fullProtocolQualified"])

        altered_request = json.loads(replay_pairs[-1][0])
        altered_request["requestId"] = "different-commit-replay-request"
        altered = list(replay_pairs)
        altered[-1] = (encode(altered_request), None)
        self.assertFalse(self.check(replay_trace, altered)["valid"])

        changed_trace = copy.deepcopy(replay_trace)
        changed_trace["phases"][3]["boundDecisionDigest"] = "f" * 64
        self.assertFalse(self.check(changed_trace, replay_pairs)["valid"])

    def test_pending_commit_transcript_rejects_terminal_before_phase_start(self):
        for build in (bound_unconfirmed_commit_recovery_inputs,
                      bound_unconfirmed_commit_replay_recovery_inputs):
            with self.subTest(branch=build.__name__):
                trace, pairs = build()
                self.assertTrue(self.check(trace, pairs)["valid"])
                trace["terminalAtMs"] = trace["phases"][-1]["startMs"] - 1
                result = self.check(trace, pairs)
                self.assertFalse(result["valid"])
                self.assertIn("terminal timestamp precedes incomplete phase start",
                              " ".join(result["errors"]))

    def test_trace_digest_and_attempt_cannot_be_handwritten(self):
        trace, pairs = bound_inputs()
        trace["phases"][2]["responseDigest"] = "a" * 64
        trace["phases"][3]["responseDigest"] = "a" * 64
        self.assertFalse(self.check(trace, pairs)["valid"])
        trace, pairs = bound_inputs()
        trace["phases"][0]["responseToAttempt"] += 1
        trace["phases"][0]["requestAttemptsSent"] += 1
        self.assertFalse(self.check(trace, pairs)["valid"])

    def test_valid_artifacts_with_different_terminal_or_phase_count_fail(self):
        trace, pairs = bound_inputs()
        other = copy.deepcopy(trace)
        other["terminal"] = "RECOVERY_REQUIRED"
        other["resourceEffects"]["disposition"] = "UNKNOWN"
        other["phases"] = other["phases"][:3]
        other["phases"][2].update({"completedAtMs": None, "responseToAttempt": None,
                                    "responseDigest": None, "resultKind": None})
        self.assertTrue(audit_trace_bytes(PLAN_RAW, encode(other))["valid"])
        self.assertTrue(audit_complete_transcript_bytes(PLAN_RAW, pairs)["valid"])
        self.assertFalse(self.check(other, pairs)["valid"])
        other = copy.deepcopy(trace)
        other["phases"][0]["responseDigest"] = "b" * 64
        other["phases"][1]["responseDigest"] = "b" * 64
        other["phases"][2]["boundDecisionDigest"] = "b" * 64
        other["phases"][3]["boundDecisionDigest"] = "b" * 64
        self.assertTrue(audit_trace_bytes(PLAN_RAW, encode(other))["valid"])
        self.assertFalse(self.check(other, pairs)["valid"])

    def test_histories_join_completed_and_recovery_terminal_branches(self):
        for build in (bound_inputs,
                      lambda: bound_inputs(True),
                      bound_conflicting_intent_recovery_inputs,
                      bound_unconfirmed_commit_recovery_inputs,
                      bound_unconfirmed_commit_replay_recovery_inputs):
            with self.subTest(branch=build.__name__):
                trace, pairs = build()
                histories = [[request_raw] for request_raw, _ in pairs]
                result = self.check_histories(trace, pairs, histories)
                self.assertTrue(result["valid"], result["errors"])
                self.assertEqual(trace["terminal"], result["terminal"])
                self.assertTrue(result["traceMessageBindingVerified"])
                self.assertTrue(result["attemptHistoryBindingVerified"])
                self.assertFalse(result["captureProvenanceVerified"])
                self.assertFalse(result["deadlineIndependentlyVerified"])
                self.assertFalse(result["resourceEffectsIndependentlyVerified"])

    def test_pending_commit_request_must_exist_as_exact_history_bytes(self):
        trace, pairs = bound_unconfirmed_commit_recovery_inputs()
        histories = [[request_raw] for request_raw, _ in pairs]
        changed = json.loads(pairs[-1][0])
        changed["messageId"] = "00000000-0000-4000-8000-000000000091"
        changed["signature"]["nonce"] = "different-pending-nonce"
        changed["signature"]["value"] = "eyJhbGciOiJFZERTQSJ9..ZGlmZmVyZW50"
        histories[-1] = [encode(changed)]
        result = self.check_histories(trace, pairs, histories)
        self.assertFalse(result["valid"])
        self.assertIn("omits the exact trace request bytes", " ".join(result["errors"]))

    def test_trace_attempt_count_must_equal_distinct_history_attempts(self):
        trace, pairs = bound_inputs()
        histories = [[request_raw] for request_raw, _ in pairs]
        later = json.loads(pairs[0][0])
        later["messageAttempt"] = 2
        later["messageId"] = "00000000-0000-4000-8000-000000000091"
        later["signature"]["nonce"] = "later-attempt-nonce"
        later["signature"]["value"] = "eyJhbGciOiJFZERTQSJ9..bGF0ZXItYXR0ZW1wdA"
        histories[0].append(encode(later))
        result = self.check_histories(trace, pairs, histories)
        self.assertFalse(result["valid"])
        self.assertIn("request datagram count differs from trace",
                      " ".join(result["errors"]))

    def test_duplicate_raw_send_is_counted_even_without_new_attempt_id(self):
        trace, pairs = bound_inputs(True)
        histories = [[request_raw] for request_raw, _ in pairs]
        histories[0].append(histories[0][0])
        result = self.check_histories(trace, pairs, histories)
        self.assertFalse(result["valid"])
        self.assertIn("request datagram count differs from trace",
                      " ".join(result["errors"]))

    def test_pending_commit_duplicate_send_binds_to_total_datagram_count(self):
        for build in (bound_unconfirmed_commit_recovery_inputs,
                      bound_unconfirmed_commit_replay_recovery_inputs):
            with self.subTest(branch=build.__name__):
                trace, pairs = build()
                histories = [[request_raw] for request_raw, _ in pairs]
                histories[-1].append(histories[-1][0])
                trace["phases"][-1]["requestAttemptsSent"] = 2
                result = self.check_histories(trace, pairs, histories)
                self.assertTrue(result["valid"], result["errors"])
                self.assertTrue(result["attemptHistoryBindingVerified"])
                self.assertFalse(result["captureProvenanceVerified"])

                wrong_count = copy.deepcopy(trace)
                wrong_count["phases"][-1]["requestAttemptsSent"] = 3
                result = self.check_histories(wrong_count, pairs, histories)
                self.assertFalse(result["valid"])
                self.assertIn("request datagram count differs from trace",
                              " ".join(result["errors"]))

    def test_nine_recorded_sends_cannot_finish_before_ninth_schedule_slot(self):
        for build in (bound_inputs, bound_unconfirmed_commit_recovery_inputs):
            with self.subTest(branch=build.__name__):
                trace, pairs = build()
                histories = [[request_raw] for request_raw, _ in pairs]
                histories[-1] *= 9
                last = trace["phases"][-1]
                last["requestAttemptsSent"] = 9
                last_send_slot = last["startMs"] + 8 * 50
                if last["completedAtMs"] is None:
                    trace["terminalAtMs"] = last_send_slot - 1
                else:
                    last["completedAtMs"] = last_send_slot - 1
                result = self.check_histories(trace, pairs, histories)
                self.assertFalse(result["valid"])
                self.assertIn("last registered request send", " ".join(result["errors"]))

    def test_pending_commit_pair_must_select_final_egress_attempt(self):
        trace, pairs = bound_unconfirmed_commit_recovery_inputs()
        histories = [[request_raw] for request_raw, _ in pairs]
        later = json.loads(pairs[-1][0])
        later["messageAttempt"] = 2
        later["messageId"] = "00000000-0000-4000-8000-000000000091"
        later["signature"]["nonce"] = "later-pending-commit-nonce"
        later["signature"]["value"] = "eyJhbGciOiJFZERTQSJ9..bGF0ZXItcGVuZGluZw"
        histories[-1].append(encode(later))
        trace["phases"][-1]["requestAttemptsSent"] = 2
        result = self.check_histories(trace, pairs, histories)
        self.assertFalse(result["valid"])
        self.assertIn("outstanding COMMIT is not final egress bytes",
                      " ".join(result["errors"]))

    def test_nonselected_attempt_cannot_reuse_cross_phase_identity(self):
        trace, pairs = bound_inputs()
        histories = [[request_raw] for request_raw, _ in pairs]
        later = json.loads(pairs[0][0])
        later["messageAttempt"] = 2
        later["messageId"] = json.loads(pairs[1][0])["messageId"]
        later["signature"]["nonce"] = "later-attempt-nonce"
        later["signature"]["value"] = "eyJhbGciOiJFZERTQSJ9..bGF0ZXItYXR0ZW1wdA"
        histories[0].append(encode(later))
        trace["phases"][0]["requestAttemptsSent"] = 2
        result = self.check_histories(trace, pairs, histories)
        self.assertFalse(result["valid"])
        self.assertIn("reuses a cross-phase messageId or nonce",
                      " ".join(result["errors"]))


if __name__ == "__main__":
    unittest.main()

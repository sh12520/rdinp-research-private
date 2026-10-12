#!/usr/bin/env python3
"""Synthetic endpoint-binding and L1/L2 evaluator tests; no host claims."""
import copy
import hashlib
import json
import unittest

import evaluate_rdinp_v3b0_operation_timing_block_v3 as evaluator
import verify_rdinp_v3b0_timing_event_ledger as ledger_verifier


RUN_ID = "SYNTHETIC-RUN"
BLOCK_ID = "SYNTHETIC-BLOCK-1"
OPERATION_ID = "SYNTHETIC-OP-1"
REQUEST_ONE = "a" * 64
REQUEST_TWO = "b" * 64
RESPONSE_TWO = "c" * 64
INVENTORY_SHA = "d" * 64
PREREG_SHA = "e" * 64


def event(event_type, at):
    return {
        "schemaVersion": "rdinp-v3b0-operation-timing-ledger-event-v2",
        "canonicalizationId": "RDINP-CJSON-1",
        "eventType": event_type,
        "eventMonoNs": str(at),
        "studyRunId": RUN_ID,
        "attemptOrdinal": 1,
        "independentBlockId": BLOCK_ID,
        "runtimeStratumId": "SYNTHETIC-STRATUM",
        "operationClassId": "probe",
        "initiator": "CLIENT",
        "endpointRole": "CLIENT",
        "logicalOperationId": OPERATION_ID,
        "localClockDomainId": "SYNTHETIC-CLIENT-MONOTONIC",
        "messageType": None,
        "messageAttempt": None,
        "responseToAttempt": None,
        "payloadBytes": None,
        "payloadSha256": None,
        "requestPayloadSha256": None,
        "sendtoCallStartMonoNs": None,
        "sendtoReturnMonoNs": None,
        "sendErrorCode": None,
        "timeoutDeadlineMonoNs": None,
        "timeoutCallbackMonoNs": None,
        "recvfromReturnMonoNs": None,
        "semanticDecisionMonoNs": None,
        "accepted": None,
        "terminalState": None,
        "terminalSemantic": None,
    }


def valid_rows(terminal_ns=150102000):
    one = event("DATAGRAM_SEND_SUCCEEDED", 1000)
    one.update({"messageType": "B0_PROBE_REQUEST", "messageAttempt": 1,
                "payloadBytes": 200, "payloadSha256": REQUEST_ONE,
                "requestPayloadSha256": REQUEST_ONE,
                "sendtoCallStartMonoNs": "900", "sendtoReturnMonoNs": "1000"})
    timeout = event("RTO_EXPIRED", 80002000)
    timeout.update({"messageType": "B0_PROBE_REQUEST", "messageAttempt": 1,
                    "timeoutDeadlineMonoNs": "80001000", "timeoutCallbackMonoNs": "80002000"})
    two = event("DATAGRAM_SEND_SUCCEEDED", 80101000)
    two.update({"messageType": "B0_PROBE_REQUEST", "messageAttempt": 2,
                "payloadBytes": 200, "payloadSha256": REQUEST_TWO,
                "requestPayloadSha256": REQUEST_TWO,
                "sendtoCallStartMonoNs": "80002000", "sendtoReturnMonoNs": "80101000"})
    response = event("DATAGRAM_RECEIVE_PROCESSED", 150101000)
    response.update({"messageType": "B0_PROBE_RESPONSE", "messageAttempt": 2,
                     "responseToAttempt": 2, "payloadBytes": 250,
                     "payloadSha256": RESPONSE_TWO, "requestPayloadSha256": REQUEST_TWO,
                     "recvfromReturnMonoNs": "150100000",
                     "semanticDecisionMonoNs": "150101000", "accepted": True})
    terminal = event("OPERATION_TERMINAL", terminal_ns)
    terminal.update({"terminalState": "COMPLETED", "terminalSemantic": "RESPONSE_ACCEPTED"})
    return [one, timeout, two, response, terminal]


def encode_rows(rows):
    previous = ledger_verifier.ZERO_HASH
    encoded = []
    normalized = []
    for index, original in enumerate(rows):
        row = copy.deepcopy(original)
        row["recordIndex"] = index
        row["previousRecordSha256"] = previous
        row["recordSha256"] = hashlib.sha256(ledger_verifier.canonical_bytes(row)).hexdigest()
        previous = row["recordSha256"]
        normalized.append(row)
        encoded.append(ledger_verifier.canonical_bytes(row))
    return b"\n".join(encoded) + b"\n", normalized


def make_case(protocol_endpoint="SEMANTIC_DECISION", claim_endpoint="SEMANTIC_DECISION",
              q_bound=None, terminal_ns=150102000, failed=False):
    source_rows = valid_rows(terminal_ns)
    if failed:
        source_rows.pop(3)  # no accepted response exists on the failed path
        source_rows[-1]["terminalState"] = "FAILED"
        source_rows[-1]["terminalSemantic"] = "ASSUMPTION_BOUND_EXCEEDED"
        source_rows[-1]["eventMonoNs"] = str(terminal_ns)
    raw, rows = encode_rows(source_rows)
    profile = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "profileClass": "SYNTHETIC_ONLY",
        "qualificationEligible": False,
        "formalHostRunAllowed": False,
        "rtoNs": "80000000",
        "maxAttempts": 9,
        "maxRetryDispatchLagNs": "100000",
        "protocolCompletionEndpoint": protocol_endpoint,
        "timingClaimEndpoint": claim_endpoint,
        "maxSemanticResponseLatencyNs": "70000000",
        "maxSemanticToTerminalLatchLatencyNs": None if q_bound is None else str(q_bound),
    }
    profile_raw = json.dumps(profile, sort_keys=True, separators=(",", ":")).encode("utf-8")
    profile_sha = hashlib.sha256(profile_raw).hexdigest()
    rmax = 70000000 if claim_endpoint == "SEMANTIC_DECISION" else (
        None if q_bound is None else 70000000 + q_bound
    )
    claim = {
        "claimId": "probe.synthetic.joint",
        "operationClassId": "probe",
        "runtimeStratumId": "SYNTHETIC-STRATUM",
        "initiator": "CLIENT",
        "claimMetric": "JOINT_D_AND_RMAX",
        "rtoNs": "80000000",
        "maxRetryDispatchLagNs": "100000",
        "maxSuccessfulResponseLatencyNs": str(rmax if rmax is not None else 70000000),
        "minimumRetryTransitions": 1,
        "allowedTerminalSemantics": (["ASSUMPTION_BOUND_EXCEEDED"] if failed
                                      else ["RESPONSE_ACCEPTED"]),
        "independentBlockIds": [BLOCK_ID],
    }
    client_ids = ["%s:%s" % (row["recordIndex"], row["recordSha256"]) for row in rows]
    terminal = rows[-1]
    record = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "recordType": "OPERATION_TIMING_BLOCK",
        "recordVersion": "rdinp-v3b0-operation-timing-block-v3",
        "protocolVersion": "v3b0q-qualification-v3",
        "studyRunId": RUN_ID,
        "attemptOrdinal": 1,
        "independentBlockId": BLOCK_ID,
        "runtimeStratumId": "SYNTHETIC-STRATUM",
        "claimId": claim["claimId"],
        "operationClassId": "probe",
        "initiator": "CLIENT",
        "logicalOperationId": OPERATION_ID,
        "claimMetric": claim["claimMetric"],
        "protocolCompletionEndpoint": protocol_endpoint,
        "timingClaimEndpoint": claim_endpoint,
        "timingProfileSha256": profile_sha,
        "preregistrationSha256": PREREG_SHA,
        "operationInventorySha256": INVENTORY_SHA,
        "initiatorClockDomainId": "SYNTHETIC-CLIENT-MONOTONIC",
        "operationStartMonoNs": "1000",
        "operationDeadlineMonoNs": "720001000",
        "sourceReferences": [
            {"role": "CLIENT_EVENT_LOG", "path": "client.jsonl",
             "sha256": hashlib.sha256(raw).hexdigest(), "recordIds": client_ids},
            {"role": "SERVER_EVENT_LOG", "path": "server.jsonl",
             "sha256": "f" * 64, "recordIds": ["s-req-1", "s-req-2", "s-response-2"]},
        ],
        "sendAttempts": [
            {"messageAttempt": 1, "sendtoReturnMonoNs": "1000",
             "initiatorEventRecordId": client_ids[0], "initiatorEventSequence": 0,
             "requestPayloadSha256": REQUEST_ONE, "peerRequestEventRecordId": "s-req-1"},
            {"messageAttempt": 2, "sendtoReturnMonoNs": "80101000",
             "initiatorEventRecordId": client_ids[2], "initiatorEventSequence": 2,
             "requestPayloadSha256": REQUEST_TWO, "peerRequestEventRecordId": "s-req-2"},
        ],
        "failureCode": "ASSUMPTION_BOUND_EXCEEDED" if failed else None,
        "acceptedResponse": None if failed else {
            "responseToAttempt": 2,
            "receiveMonoNs": "150100000",
            "semanticDecisionMonoNs": "150101000",
            "initiatorEventRecordId": client_ids[3],
            "initiatorEventSequence": 3,
            "peerResponseEventRecordId": "s-response-2",
            "requestPayloadSha256": REQUEST_TWO,
            "responsePayloadSha256": RESPONSE_TWO,
            "identityMatched": True,
            "semanticValidated": True,
        },
        "terminalEvent": {
            "eventType": "OPERATION_TERMINAL",
            "eventRecordId": client_ids[-1],
            "eventSequence": terminal["recordIndex"],
            "terminalEventMonoNs": terminal["eventMonoNs"],
            "terminalState": terminal["terminalState"],
            "terminalSemantic": terminal["terminalSemantic"],
        },
    }
    result = evaluator.evaluate_endpoint_aware_block_v3(
        record, raw, profile_raw, claim, profile_sha, PREREG_SHA, INVENTORY_SHA,
        hashlib.sha256(raw).hexdigest()
    )
    return record, profile, claim, raw, profile_sha, result


class EndpointAwareBlockV3EvaluatorTests(unittest.TestCase):
    def test_l1_uses_semantic_decision_and_returns_only_candidate_pass(self):
        record, profile, claim, raw, profile_sha, result = make_case()
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertEqual("PASS_ARITHMETIC_AND_SYNTHETIC_OBSERVATION", result["protocolDeadlineGate"])
        self.assertEqual("PASS_ARITHMETIC_AND_SYNTHETIC_OBSERVATION", result["timingClaimGate"])
        self.assertEqual("70000000", result["metrics"]["selectedProtocolCompletionLatencyNs"])
        self.assertEqual("9200000", result["metrics"]["protocolA9ArithmeticMarginNs"])
        self.assertFalse(result["protocolQualificationEligible"])
        self.assertFalse(result["hostEvidenceQualified"])

    def test_l2_uses_terminal_event_and_includes_registered_latch_bound(self):
        record, profile, claim, raw, profile_sha, result = make_case(
            "TERMINAL_LATCH", "TERMINAL_LATCH", q_bound=1000
        )
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertEqual("PASS_ARITHMETIC_AND_SYNTHETIC_OBSERVATION", result["protocolDeadlineGate"])
        self.assertEqual("70001000", result["metrics"]["selectedProtocolCompletionLatencyNs"])
        self.assertEqual("1000", result["metrics"]["semanticToTerminalLatchLatencyNs"])
        self.assertEqual("9199000", result["metrics"]["protocolA9ArithmeticMarginNs"])

    def test_unresolved_d11_never_promotes_semantic_claim_to_protocol_pass(self):
        record, profile, claim, raw, profile_sha, result = make_case(
            "UNRESOLVED_D11", "SEMANTIC_DECISION"
        )
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertEqual("BLOCKED_D11_ENDPOINT_UNRESOLVED", result["protocolDeadlineGate"])
        self.assertEqual("PASS_ARITHMETIC_AND_SYNTHETIC_OBSERVATION", result["timingClaimGate"])
        self.assertFalse(result["protocolQualificationEligible"])
        self.assertEqual("DIAGNOSTIC_ONLY_PROTOCOL_ENDPOINT_BLOCKED", result["status"])

    def test_l2_without_registered_semantic_to_latch_bound_stays_blocked(self):
        record, profile, claim, raw, profile_sha, result = make_case(
            "TERMINAL_LATCH", "TERMINAL_LATCH", q_bound=None
        )
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertEqual("BLOCKED_NO_ENDPOINT_BOUND", result["protocolDeadlineGate"])
        self.assertEqual("BLOCKED_NO_ENDPOINT_BOUND", result["timingClaimGate"])

    def test_l2_terminal_exactly_at_attempt_cutoff_fails_strict_comparison(self):
        record, profile, claim, raw, profile_sha, result = make_case(
            "TERMINAL_LATCH", "TERMINAL_LATCH", q_bound=1000,
            terminal_ns=160101000
        )
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertEqual("FAIL_STRICT_ATTEMPT_OR_OPERATION_CUTOFF",
                         result["protocolDeadlineGate"])
        self.assertEqual("FAIL_STRICT_ATTEMPT_OR_OPERATION_CUTOFF",
                         result["timingClaimGate"])

    def test_failed_terminal_before_deadline_is_separate_from_success_latency(self):
        record, profile, claim, raw, profile_sha, result = make_case(
            terminal_ns=200000000, failed=True
        )
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertEqual("PASS_SYNTHETIC_TERMINAL_BEFORE_DEADLINE",
                         result["terminalOutcomeDeadlineGate"])
        self.assertEqual("FAIL_NO_COMPLETED_MATCHED_RESPONSE", result["timingClaimGate"])
        self.assertEqual("FAILED", result["metrics"]["terminalOutcomeState"])
        self.assertEqual("199999000", result["metrics"]["terminalOutcomeLatencyNs"])
        self.assertEqual("520001000", result["metrics"]["terminalOutcomeDeadlineMarginNs"])
        self.assertFalse(result["protocolQualificationEligible"])
        self.assertFalse(result["hostEvidenceQualified"])

    def test_failed_terminal_at_or_after_deadline_does_not_pass(self):
        for at_ns, expected in (
                (720001000, "FAIL_TERMINAL_AT_DEADLINE"),
                (720001001, "FAIL_TERMINAL_AFTER_DEADLINE")):
            record, profile, claim, raw, profile_sha, result = make_case(
                terminal_ns=at_ns, failed=True
            )
            self.assertTrue(result["evaluable"], result["errors"])
            self.assertEqual(expected, result["terminalOutcomeDeadlineGate"])
            self.assertFalse(result["protocolQualificationEligible"])

    def test_terminal_reference_must_match_raw_event_bytes_exactly(self):
        record, profile, claim, raw, profile_sha, unused_result = make_case()
        record["terminalEvent"]["terminalEventMonoNs"] = "150102001"
        result = evaluator.evaluate_endpoint_aware_block_v3(
            record, raw, json.dumps(profile, sort_keys=True, separators=(",", ":")).encode("utf-8"),
            claim, profile_sha, PREREG_SHA, INVENTORY_SHA, hashlib.sha256(raw).hexdigest()
        )
        self.assertFalse(result["evaluable"])
        self.assertIn("terminalEvent reference does not exactly match", result["errors"][0])

    def test_block_must_reference_every_initiator_event_for_the_operation(self):
        record, profile, claim, raw, profile_sha, unused_result = make_case()
        record["sourceReferences"][0]["recordIds"].pop()
        result = evaluator.evaluate_endpoint_aware_block_v3(
            record, raw, json.dumps(profile, sort_keys=True, separators=(",", ":")).encode("utf-8"),
            claim, profile_sha, PREREG_SHA, INVENTORY_SHA, hashlib.sha256(raw).hexdigest()
        )
        self.assertFalse(result["evaluable"])
        self.assertIn("do not exactly cover", result["errors"][0])

    def test_raw_ledger_hash_pin_is_required(self):
        record, profile, claim, raw, profile_sha, unused_result = make_case()
        result = evaluator.evaluate_endpoint_aware_block_v3(
            record, raw, json.dumps(profile, sort_keys=True, separators=(",", ":")).encode("utf-8"),
            claim, profile_sha, PREREG_SHA, INVENTORY_SHA, "0" * 64
        )
        self.assertFalse(result["evaluable"])
        self.assertIn("ledger bytes differ", result["errors"][0])

    def test_endpoint_policy_must_match_hash_bound_profile(self):
        record, profile, claim, raw, profile_sha, unused_result = make_case()
        record["protocolCompletionEndpoint"] = "TERMINAL_LATCH"
        result = evaluator.evaluate_endpoint_aware_block_v3(
            record, raw, json.dumps(profile, sort_keys=True, separators=(",", ":")).encode("utf-8"),
            claim, profile_sha, PREREG_SHA, INVENTORY_SHA, hashlib.sha256(raw).hexdigest()
        )
        self.assertFalse(result["evaluable"])
        self.assertIn("protocol endpoint differs", result["errors"][0])

    def test_l2_requires_terminal_semantic_timestamp_not_before_semantic_decision(self):
        record, profile, claim, raw, profile_sha, unused_result = make_case(
            "TERMINAL_LATCH", "TERMINAL_LATCH", q_bound=1000, terminal_ns=150100999
        )
        result = evaluator.evaluate_endpoint_aware_block_v3(
            record, raw, json.dumps(profile, sort_keys=True, separators=(",", ":")).encode("utf-8"),
            claim, profile_sha, PREREG_SHA, INVENTORY_SHA, hashlib.sha256(raw).hexdigest()
        )
        self.assertFalse(result["evaluable"])
        self.assertIn("initiator event ledger invalid", result["errors"][0])


if __name__ == "__main__":
    unittest.main(verbosity=2)

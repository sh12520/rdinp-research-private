#!/usr/bin/env python3
"""Synthetic-only tests for the one-endpoint V3-B0 operation reducer."""
from __future__ import print_function

import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path

import reduce_rdinp_v3b0_operation_timing_ledger as reducer
import verify_rdinp_v3b0_timing_event_ledger as ledger_verifier


ROOT = Path(__file__).resolve().parent
OUTPUT_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-operation-ledger-reducer-check-v2-20260924.json"
OP_ID = "SYNTHETIC-OP-1"
DIGEST_ONE = "a" * 64
DIGEST_TWO = "b" * 64
RESPONSE_DIGEST = "c" * 64
PROFILE = {"rtoNs": "80000000", "maxAttempts": 9,
           "maxRetryDispatchLagNs": "100000", "maxSuccessfulResponseLatencyNs": "70000000"}


def base(event_type, event_ns):
    return {
        "schemaVersion": "rdinp-v3b0-operation-timing-ledger-event-v2",
        "canonicalizationId": "RDINP-CJSON-1", "eventType": event_type,
        "eventMonoNs": str(event_ns), "studyRunId": "SYNTHETIC-RUN",
        "attemptOrdinal": 1, "independentBlockId": "SYNTHETIC-BLOCK",
        "runtimeStratumId": "SYNTHETIC-ONLY", "operationClassId": "probe",
        "initiator": "CLIENT", "endpointRole": "CLIENT",
        "logicalOperationId": OP_ID, "localClockDomainId": "SYNTHETIC-MONO",
        "messageType": None, "messageAttempt": None, "responseToAttempt": None,
        "payloadBytes": None, "payloadSha256": None, "requestPayloadSha256": None,
        "sendtoCallStartMonoNs": None, "sendtoReturnMonoNs": None, "sendErrorCode": None,
        "timeoutDeadlineMonoNs": None, "timeoutCallbackMonoNs": None,
        "recvfromReturnMonoNs": None, "semanticDecisionMonoNs": None,
        "accepted": None, "terminalState": None, "terminalSemantic": None,
    }


def send(attempt, call_start, returned, request_digest):
    row = base("DATAGRAM_SEND_SUCCEEDED", returned)
    row.update({"messageType": "B0_PROBE_REQUEST", "messageAttempt": attempt,
                "payloadBytes": 200, "payloadSha256": request_digest,
                "requestPayloadSha256": request_digest,
                "sendtoCallStartMonoNs": str(call_start), "sendtoReturnMonoNs": str(returned)})
    return row


def timeout(attempt, deadline, callback):
    row = base("RTO_EXPIRED", callback)
    row.update({"messageType": "B0_PROBE_REQUEST", "messageAttempt": attempt,
                "timeoutDeadlineMonoNs": str(deadline), "timeoutCallbackMonoNs": str(callback)})
    return row


def response(response_to, receive, decision, request_digest, accepted=True):
    row = base("DATAGRAM_RECEIVE_PROCESSED", decision)
    row.update({"messageType": "B0_PROBE_RESPONSE", "messageAttempt": response_to,
                "responseToAttempt": response_to, "payloadBytes": 250,
                "payloadSha256": RESPONSE_DIGEST, "requestPayloadSha256": request_digest,
                "recvfromReturnMonoNs": str(receive), "semanticDecisionMonoNs": str(decision),
                "accepted": accepted})
    return row


def terminal(at, state="COMPLETED"):
    row = base("OPERATION_TERMINAL", at)
    row.update({"terminalState": state,
                "terminalSemantic": "RESPONSE_ACCEPTED" if state == "COMPLETED" else "DEADLINE_EXCEEDED"})
    return row


def encode(rows):
    previous = ledger_verifier.ZERO_HASH
    lines = []
    for index, original in enumerate(rows):
        row = copy.deepcopy(original)
        row["recordIndex"] = index
        row["previousRecordSha256"] = previous
        row["recordSha256"] = hashlib.sha256(ledger_verifier.canonical_bytes(row)).hexdigest()
        previous = row["recordSha256"]
        lines.append(ledger_verifier.canonical_bytes(row))
    return b"\n".join(lines) + b"\n"


def valid_rows():
    return [send(1, 900, 1000, DIGEST_ONE),
            timeout(1, 80001000, 80002000),
            send(2, 80002000, 80101000, DIGEST_TWO),
            response(2, 150100000, 150101000, DIGEST_TWO),
            terminal(150102000)]


class OperationLedgerReducerTests(unittest.TestCase):
    def reduce(self, rows):
        return reducer.reduce_operation_ledger(encode(rows), OP_ID, PROFILE)

    def test_valid_retry_and_semantic_response_reduce_to_local_metrics(self):
        result = self.reduce(valid_rows())
        self.assertTrue(result["evaluable"], result["errors"])
        operation = result["reducedOperation"]
        self.assertEqual("100000", operation["retryTransitions"][0]["retryDispatchLagNs"])
        self.assertEqual("70000000", operation["acceptedResponse"]["semanticResponseLatencyNs"])
        self.assertEqual("150102000", operation["terminal"]["terminalLatchMonoNs"])
        self.assertEqual("70001000", operation["terminal"]["candidateTerminalResponseLatencyNs"])
        self.assertEqual("1000", operation["terminal"]["candidateTerminalSemanticToLatchNs"])
        self.assertFalse(operation["terminal"]["candidateTerminalResponseWithinRmax"])
        self.assertEqual("BEFORE", operation["terminal"]["candidateTerminalVsOperationDeadline"])
        self.assertTrue(result["rawEventContentCrossChecked"])
        self.assertFalse(result["crossEndpointJoinVerified"])
        self.assertFalse(result["hostEvidenceQualified"])

    def test_terminal_latch_at_or_after_deadline_is_reported_not_policy_selected(self):
        rows = valid_rows()
        deadline = 1000 + 9 * int(PROFILE["rtoNs"])
        rows[-1]["eventMonoNs"] = str(deadline)
        result = self.reduce(rows)
        self.assertTrue(result["evaluable"], result["errors"])
        terminal_result = result["reducedOperation"]["terminal"]
        self.assertEqual("AT", terminal_result["candidateTerminalVsOperationDeadline"])
        self.assertEqual(str(deadline), terminal_result["terminalLatchMonoNs"])
        self.assertFalse(any("terminal" in item for item in result["violations"]))

    def test_terminal_latch_cannot_precede_semantic_acceptance(self):
        rows = valid_rows()
        rows[-1]["eventMonoNs"] = "150100999"
        result = self.reduce(rows)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("eventMonoNs decreases within this endpoint ledger" in item
                            for item in result["errors"]))

    def test_deadline_must_be_anchored_to_prior_send_return_plus_rto(self):
        rows = valid_rows()
        rows[1]["timeoutDeadlineMonoNs"] = "80001001"
        rows[1]["timeoutCallbackMonoNs"] = "80002000"
        rows[1]["eventMonoNs"] = "80002000"
        result = self.reduce(rows)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("prior sendto return plus registered RTO" in item for item in result["errors"]))

    def test_retry_requires_explicit_prior_rto_expired_event(self):
        rows = valid_rows()
        rows.pop(1)
        result = self.reduce(rows)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("no RTO_EXPIRED" in item for item in result["errors"]))

    def test_next_send_must_not_start_before_timeout_callback(self):
        rows = valid_rows()
        rows[2]["sendtoCallStartMonoNs"] = "80001999"
        result = self.reduce(rows)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("before the RTO callback" in item for item in result["errors"]))

    def test_retry_dispatch_over_profile_cap_is_a_violation(self):
        rows = valid_rows()
        rows[2]["sendtoCallStartMonoNs"] = "80002000"
        rows[2]["sendtoReturnMonoNs"] = "80102001"
        rows[2]["eventMonoNs"] = "80102001"
        rows[3]["recvfromReturnMonoNs"] = "150102000"
        rows[3]["semanticDecisionMonoNs"] = "150102001"
        rows[3]["eventMonoNs"] = rows[3]["semanticDecisionMonoNs"]
        rows[4]["eventMonoNs"] = "150103001"
        result = self.reduce(rows)
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertTrue(any("dispatch lag exceeded" in item for item in result["violations"]))

    def test_response_received_before_cutoff_but_semantically_accepted_at_cutoff_fails(self):
        rows = valid_rows()
        rows[3]["recvfromReturnMonoNs"] = "160000000"
        rows[3]["semanticDecisionMonoNs"] = "160101000"
        rows[3]["eventMonoNs"] = "160101000"
        rows[4]["eventMonoNs"] = "160103000"
        result = self.reduce(rows)
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertTrue(any("semantic response decision is at or after" in item for item in result["violations"]))

    def test_response_to_unsent_attempt_fails_closed(self):
        rows = valid_rows()
        rows[3]["responseToAttempt"] = 9
        rows[3]["messageAttempt"] = 9
        result = self.reduce(rows)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("unsent request attempt" in item for item in result["errors"]))

    def test_request_digest_must_match_response_reference(self):
        rows = valid_rows()
        rows[3]["requestPayloadSha256"] = "d" * 64
        result = self.reduce(rows)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("digest differs" in item for item in result["errors"]))

    def test_duplicate_accepted_responses_fail(self):
        rows = valid_rows()
        duplicate = copy.deepcopy(rows[3])
        duplicate["eventMonoNs"] = "150102001"
        duplicate["recvfromReturnMonoNs"] = "150102001"
        duplicate["semanticDecisionMonoNs"] = "150102001"
        rows.insert(4, duplicate)
        rows[-1]["eventMonoNs"] = "150104000"
        result = self.reduce(rows)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("more than one semantically accepted" in item for item in result["errors"]))

    def test_operation_identity_cannot_change_inside_a_logical_operation(self):
        rows = valid_rows()
        rows[2]["runtimeStratumId"] = "OTHER-STRATUM"
        result = self.reduce(rows)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("change identity field" in item for item in result["errors"]))

    def test_missing_terminal_and_failed_send_are_not_silently_ignored(self):
        rows = valid_rows()[:-1]
        failed = base("DATAGRAM_SEND_FAILED", 150102500)
        failed.update({"messageType": "B0_PROBE_REQUEST", "messageAttempt": 3,
                       "payloadBytes": 200, "payloadSha256": "e" * 64,
                       "requestPayloadSha256": "e" * 64, "sendtoCallStartMonoNs": "150102400",
                       "sendErrorCode": "ENETUNREACH"})
        rows.append(failed)
        result = self.reduce(rows)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("exactly one terminal" in item for item in result["errors"]))
        self.assertTrue(any("sendto calls failed" in item for item in result["errors"]))

    def test_invalid_hash_chain_is_never_reduced(self):
        raw = encode(valid_rows()).replace(b"RESPONSE_ACCEPTED", b"RESPONSE_REJECTED")
        result = reducer.reduce_operation_ledger(raw, OP_ID, PROFILE)
        self.assertFalse(result["evaluable"])
        self.assertIsNone(result["reducedOperation"])
        self.assertFalse(result["hostEvidenceQualified"])


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(OUTPUT_PATH))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite %s" % output)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(OperationLedgerReducerTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)
    schema_path = ROOT / "rdinp-v3b0-operation-timing-ledger-event-candidate.schema.json"
    snapshot = {
        "study": "RDINP V3-B0 one-endpoint operation timing reducer candidate",
        "version": "operation-ledger-reducer-check-v2",
        "status": "PASS" if not failures else "FAIL", "valid": not failures,
        "testsRun": result.testsRun, "failureCount": len(result.failures),
        "errorCount": len(result.errors), "failures": failures,
        "scope": "Synthetic endpoint ledgers only; validates local retry/RTO linkage and derives D/semantic response R plus descriptive terminal-latch candidate latency/deadline relation; no peer/PCAP join, preregistration binding, or host qualification.",
        "rawEventContentCrossChecked": not failures,
        "terminalLatchCandidateDerived": not failures,
        "crossEndpointJoinVerified": False, "hostEvidenceQualified": False,
        "inputs": {
            "schemaSha256": hashlib.sha256(schema_path.read_bytes()).hexdigest(),
            "parserSha256": hashlib.sha256(Path(ledger_verifier.__file__).read_bytes()).hexdigest(),
            "reducerSha256": hashlib.sha256(Path(reducer.__file__).read_bytes()).hexdigest(),
            "testSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        },
        "runtime": {"pythonVersion": sys.version.split()[0], "schemaDraft": "2020-12"},
    }
    output.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"valid": snapshot["valid"], "testsRun": snapshot["testsRun"],
                      "failureCount": snapshot["failureCount"], "errorCount": snapshot["errorCount"],
                      "crossEndpointJoinVerified": False, "hostEvidenceQualified": False,
                      "result": str(output)}, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Synthetic-only shape tests for the V3-B0 endpoint timing ledger event draft."""
from __future__ import print_function

import hashlib
import json
import sys
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "rdinp-v3b0-operation-timing-ledger-event-candidate.schema.json"
OUTPUT_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-timing-ledger-event-schema-check-v3-20260924.json"
ZERO = "0" * 64
HASH = "a" * 64


def base_event(event_type):
    return {
        "schemaVersion": "rdinp-v3b0-operation-timing-ledger-event-v2",
        "canonicalizationId": "RDINP-CJSON-1",
        "recordIndex": 1,
        "previousRecordSha256": ZERO,
        "recordSha256": HASH,
        "eventType": event_type,
        "eventMonoNs": "80101000",
        "studyRunId": "SYNTHETIC-RUN",
        "attemptOrdinal": 1,
        "independentBlockId": "SYNTHETIC-BLOCK-1",
        "runtimeStratumId": "SYNTHETIC-ONLY",
        "operationClassId": "probe",
        "initiator": "CLIENT",
        "endpointRole": "CLIENT",
        "logicalOperationId": "SYNTHETIC-OP-1",
        "localClockDomainId": "SYNTHETIC-CLIENT-MONOTONIC",
        "messageType": "B0_PROBE_REQUEST",
        "messageAttempt": 2,
        "responseToAttempt": None,
        "payloadBytes": 300,
        "payloadSha256": HASH,
        "requestPayloadSha256": HASH,
        "sendtoCallStartMonoNs": "80061000",
        "sendtoReturnMonoNs": "80101000",
        "sendErrorCode": None,
        "timeoutDeadlineMonoNs": None,
        "timeoutCallbackMonoNs": None,
        "recvfromReturnMonoNs": None,
        "semanticDecisionMonoNs": None,
        "accepted": None,
        "terminalState": None,
        "terminalSemantic": None,
    }


class OperationLedgerEventSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema)

    def test_send_success_record_is_closed_and_valid(self):
        self.assertTrue(self.validator.is_valid(base_event("DATAGRAM_SEND_SUCCEEDED")))

    def test_send_success_requires_call_start_and_return_anchor(self):
        event = base_event("DATAGRAM_SEND_SUCCEEDED")
        event["sendtoReturnMonoNs"] = None
        self.assertFalse(self.validator.is_valid(event))

    def test_send_failure_is_recorded_without_fabricating_a_return_timestamp(self):
        event = base_event("DATAGRAM_SEND_FAILED")
        event.update({"sendtoReturnMonoNs": None, "sendErrorCode": "ENETUNREACH"})
        self.assertTrue(self.validator.is_valid(event))
        event["sendErrorCode"] = None
        self.assertFalse(self.validator.is_valid(event))

    def test_receive_record_requires_both_receive_and_semantic_times(self):
        event = base_event("DATAGRAM_RECEIVE_PROCESSED")
        event.update({
            "sendtoCallStartMonoNs": None, "sendtoReturnMonoNs": None,
            "sendErrorCode": None, "timeoutDeadlineMonoNs": None, "timeoutCallbackMonoNs": None,
            "recvfromReturnMonoNs": "90000000", "semanticDecisionMonoNs": "90100000",
            "accepted": True,
        })
        self.assertTrue(self.validator.is_valid(event))
        event["semanticDecisionMonoNs"] = None
        self.assertFalse(self.validator.is_valid(event))

    def test_rto_expired_event_shape_requires_deadline_and_callback(self):
        event = base_event("RTO_EXPIRED")
        event.update({
            "eventMonoNs": "80002000",
            "messageType": "B0_PROBE_REQUEST", "responseToAttempt": None,
            "payloadBytes": None, "payloadSha256": None, "requestPayloadSha256": None,
            "sendtoCallStartMonoNs": None, "sendtoReturnMonoNs": None, "sendErrorCode": None,
            "timeoutDeadlineMonoNs": "80001000", "timeoutCallbackMonoNs": "80002000",
        })
        self.assertTrue(self.validator.is_valid(event))
        event["timeoutCallbackMonoNs"] = None
        self.assertFalse(self.validator.is_valid(event))

    def test_terminal_record_carries_a_terminal_semantic(self):
        event = base_event("OPERATION_TERMINAL")
        event.update({
            "messageType": None, "messageAttempt": None, "responseToAttempt": None,
            "payloadBytes": None, "payloadSha256": None, "requestPayloadSha256": None,
            "sendtoCallStartMonoNs": None, "sendtoReturnMonoNs": None,
            "sendErrorCode": None, "timeoutDeadlineMonoNs": None, "timeoutCallbackMonoNs": None,
            "recvfromReturnMonoNs": None, "semanticDecisionMonoNs": None,
            "accepted": None, "terminalState": "FAILED", "terminalSemantic": "DEADLINE_EXCEEDED",
        })
        self.assertTrue(self.validator.is_valid(event))
        event["terminalSemantic"] = None
        self.assertFalse(self.validator.is_valid(event))

    def test_unknown_event_property_is_rejected(self):
        event = base_event("DATAGRAM_SEND_SUCCEEDED")
        event["sendtoReturnWallNs"] = "1790000000000000000"
        self.assertFalse(self.validator.is_valid(event))

    def test_noncanonical_digest_and_decimal_are_rejected(self):
        event = base_event("DATAGRAM_SEND_SUCCEEDED")
        event["payloadSha256"] = "A" * 64
        self.assertFalse(self.validator.is_valid(event))
        event["payloadSha256"] = HASH
        event["sendtoReturnMonoNs"] = "080101000"
        self.assertFalse(self.validator.is_valid(event))

    def test_receive_cannot_claim_send_timestamps(self):
        event = base_event("DATAGRAM_RECEIVE_PROCESSED")
        event.update({"recvfromReturnMonoNs": "90000000", "semanticDecisionMonoNs": "90100000", "accepted": True})
        self.assertFalse(self.validator.is_valid(event))

    def test_send_attempt_identity_is_bounded(self):
        event = base_event("DATAGRAM_SEND_SUCCEEDED")
        event["messageAttempt"] = 10
        self.assertFalse(self.validator.is_valid(event))


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    if OUTPUT_PATH.exists():
        raise SystemExit("refusing to overwrite %s" % OUTPUT_PATH)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(OperationLedgerEventSchemaTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)
    snapshot = {
        "study": "RDINP V3-B0 endpoint operation timing ledger event schema candidate",
        "version": "timing-ledger-event-schema-check-v3",
        "status": "PASS" if not failures else "FAIL",
        "valid": not failures,
        "testsRun": result.testsRun,
        "failureCount": len(result.failures),
        "errorCount": len(result.errors),
        "failures": failures,
        "scope": "Synthetic schema fixtures only; does not verify ledger hash chains, timestamp sampling placement, cross-endpoint joins, or host qualification.",
        "ledgerHashChainVerified": False,
        "timestampSamplingPlacementVerified": False,
        "crossEndpointJoinVerified": False,
        "hostEvidenceQualified": False,
        "inputs": {
            "schemaSha256": sha256_file(SCHEMA_PATH),
            "testSha256": sha256_file(Path(__file__).resolve()),
        },
        "runtime": {"pythonVersion": sys.version.split()[0], "schemaDraft": "2020-12"},
    }
    OUTPUT_PATH.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"valid": snapshot["valid"], "testsRun": snapshot["testsRun"],
                      "failureCount": snapshot["failureCount"], "errorCount": snapshot["errorCount"],
                      "ledgerHashChainVerified": False, "crossEndpointJoinVerified": False,
                      "hostEvidenceQualified": False, "result": str(OUTPUT_PATH)}, sort_keys=True))
    return 0 if snapshot["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())

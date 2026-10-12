#!/usr/bin/env python3
"""Synthetic-only tests for candidate endpoint timing ledger parsing."""
from __future__ import print_function

import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path

import verify_rdinp_v3b0_timing_event_ledger as ledger_verifier


ROOT = Path(__file__).resolve().parent
OUTPUT_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-timing-ledger-verifier-check-v3-20260924.json"
ZERO = "0" * 64
PAYLOAD_SHA = "a" * 64


def row_base(event_type, event_mono):
    return {
        "schemaVersion": "rdinp-v3b0-operation-timing-ledger-event-v2",
        "canonicalizationId": "RDINP-CJSON-1",
        "eventType": event_type,
        "eventMonoNs": str(event_mono),
        "studyRunId": "SYNTHETIC-RUN",
        "attemptOrdinal": 1,
        "independentBlockId": "SYNTHETIC-BLOCK-1",
        "runtimeStratumId": "SYNTHETIC-ONLY",
        "operationClassId": "probe",
        "initiator": "CLIENT",
        "endpointRole": "CLIENT",
        "logicalOperationId": "SYNTHETIC-OP-1",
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


def valid_rows():
    send = row_base("DATAGRAM_SEND_SUCCEEDED", 1000)
    send.update({
        "messageType": "B0_PROBE_REQUEST", "messageAttempt": 1,
        "payloadBytes": 200, "payloadSha256": PAYLOAD_SHA,
        "requestPayloadSha256": PAYLOAD_SHA,
        "sendtoCallStartMonoNs": "900", "sendtoReturnMonoNs": "1000",
    })
    response = row_base("DATAGRAM_RECEIVE_PROCESSED", 71001000)
    response.update({
        "messageType": "B0_PROBE_RESPONSE", "messageAttempt": 1, "responseToAttempt": 1,
        "payloadBytes": 250, "payloadSha256": "b" * 64,
        "requestPayloadSha256": PAYLOAD_SHA,
        "recvfromReturnMonoNs": "71000000", "semanticDecisionMonoNs": "71000500",
        "accepted": True,
    })
    terminal = row_base("OPERATION_TERMINAL", 71002000)
    terminal.update({"terminalState": "COMPLETED", "terminalSemantic": "RESPONSE_ACCEPTED"})
    return [send, response, terminal]


def encode_chain(rows):
    output = []
    previous = ZERO
    for index, original in enumerate(rows):
        item = copy.deepcopy(original)
        item.setdefault("recordIndex", index)
        item.setdefault("previousRecordSha256", previous)
        preimage = ledger_verifier.canonical_bytes(item)
        digest = hashlib.sha256(preimage).hexdigest()
        item["recordSha256"] = digest
        output.append(ledger_verifier.canonical_bytes(item))
        previous = digest
    return b"\n".join(output) + b"\n"


class TimingEventLedgerTests(unittest.TestCase):
    def test_valid_canonical_hash_chained_ledger_passes_but_does_not_qualify_host(self):
        result = ledger_verifier.verify_event_ledger_bytes(encode_chain(valid_rows()))
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(3, result["recordCount"])
        self.assertTrue(result["ledgerHashChainVerified"])
        self.assertTrue(result["canonicalBytesVerified"])
        self.assertTrue(result["eventSchemaValidated"])
        self.assertTrue(result["timestampOrderInternallyConsistent"])
        self.assertFalse(result["timestampSamplingPlacementVerified"])
        self.assertFalse(result["crossEndpointJoinVerified"])
        self.assertFalse(result["hostEvidenceQualified"])

    def test_mutated_record_content_breaks_hash(self):
        data = encode_chain(valid_rows()).replace(b"RESPONSE_ACCEPTED", b"RESPONSE_REJECTED")
        result = ledger_verifier.verify_event_ledger_bytes(data)
        self.assertFalse(result["valid"])
        self.assertTrue(any("recordSha256 mismatch" in error for error in result["errors"]))

    def test_duplicate_json_keys_are_rejected(self):
        result = ledger_verifier.verify_event_ledger_bytes(b'{"eventType":"x","eventType":"y"}\n')
        self.assertFalse(result["valid"])
        self.assertTrue(any("duplicate JSON key" in error for error in result["errors"]))

    def test_noncanonical_whitespace_is_rejected(self):
        raw = encode_chain(valid_rows())
        result = ledger_verifier.verify_event_ledger_bytes(b" " + raw)
        self.assertFalse(result["valid"])
        self.assertTrue(result["ledgerHashChainVerified"])
        self.assertFalse(result["canonicalBytesVerified"])
        self.assertTrue(any("not RDINP-CJSON-1 canonical" in error for error in result["errors"]))

    def test_missing_final_lf_is_rejected(self):
        raw = encode_chain(valid_rows())[:-1]
        result = ledger_verifier.verify_event_ledger_bytes(raw)
        self.assertFalse(result["valid"])
        self.assertTrue(result["ledgerHashChainVerified"])
        self.assertFalse(result["canonicalBytesVerified"])
        self.assertTrue(any("must end with one LF" in error for error in result["errors"]))

    def test_event_time_decrease_is_rejected(self):
        rows = valid_rows()
        rows[1]["eventMonoNs"] = "999"
        result = ledger_verifier.verify_event_ledger_bytes(encode_chain(rows))
        self.assertFalse(result["valid"])
        self.assertTrue(result["ledgerHashChainVerified"])
        self.assertFalse(result["timestampOrderInternallyConsistent"])
        self.assertTrue(any("eventMonoNs decreases" in error for error in result["errors"]))

    def test_send_event_anchor_must_equal_success_return_sample(self):
        rows = valid_rows()
        rows[0]["eventMonoNs"] = "1001"
        result = ledger_verifier.verify_event_ledger_bytes(encode_chain(rows))
        self.assertFalse(result["valid"])
        self.assertTrue(result["ledgerHashChainVerified"])
        self.assertFalse(result["timestampOrderInternallyConsistent"])
        self.assertTrue(any("must equal the captured sendtoReturnMonoNs" in error for error in result["errors"]))

    def test_send_call_start_cannot_follow_success_return(self):
        rows = valid_rows()
        rows[0]["sendtoCallStartMonoNs"] = "1001"
        result = ledger_verifier.verify_event_ledger_bytes(encode_chain(rows))
        self.assertFalse(result["valid"])
        self.assertTrue(any("call start follows successful return" in error for error in result["errors"]))

    def test_semantic_decision_cannot_precede_receive(self):
        rows = valid_rows()
        rows[1]["semanticDecisionMonoNs"] = "70999999"
        rows[1]["eventMonoNs"] = "71001000"
        result = ledger_verifier.verify_event_ledger_bytes(encode_chain(rows))
        self.assertFalse(result["valid"])
        self.assertTrue(any("semantic decision precedes recvfrom" in error for error in result["errors"]))

    def test_rto_callback_must_not_precede_registered_deadline(self):
        send = valid_rows()[0]
        timeout = row_base("RTO_EXPIRED", 80002000)
        timeout.update({
            "messageType": "B0_PROBE_REQUEST", "messageAttempt": 1,
            "timeoutDeadlineMonoNs": "80001000", "timeoutCallbackMonoNs": "80002000",
        })
        result = ledger_verifier.verify_event_ledger_bytes(encode_chain([send, timeout]))
        self.assertTrue(result["valid"], result["errors"])
        timeout["timeoutCallbackMonoNs"] = "80000999"
        timeout["eventMonoNs"] = "80000999"
        result = ledger_verifier.verify_event_ledger_bytes(encode_chain([send, timeout]))
        self.assertFalse(result["valid"])
        self.assertTrue(any("timeout callback precedes" in error for error in result["errors"]))

    def test_record_index_and_previous_hash_are_contiguous(self):
        raw_rows = valid_rows()
        raw_rows[1]["recordIndex"] = 9
        data = encode_chain(raw_rows)
        result = ledger_verifier.verify_event_ledger_bytes(data)
        self.assertFalse(result["valid"])
        self.assertTrue(any("recordIndex is not contiguous" in error for error in result["errors"]))


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    if OUTPUT_PATH.exists():
        raise SystemExit("refusing to overwrite %s" % OUTPUT_PATH)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TimingEventLedgerTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)
    snapshot = {
        "study": "RDINP V3-B0 endpoint timing raw ledger verifier candidate",
        "version": "timing-ledger-verifier-check-v3",
        "status": "PASS" if not failures else "FAIL",
        "valid": not failures,
        "testsRun": result.testsRun,
        "failureCount": len(result.failures),
        "errorCount": len(result.errors),
        "failures": failures,
        "scope": "Synthetic JSONL fixtures only; verifies canonical bytes, schema, chain, and local timestamp ordering. Does not prove real sampling placement or join endpoints/PCAP.",
        "ledgerHashChainVerified": not failures,
        "canonicalBytesVerified": not failures,
        "eventSchemaValidated": not failures,
        "timestampOrderInternallyConsistent": not failures,
        "timestampSamplingPlacementVerified": False,
        "crossEndpointJoinVerified": False,
        "hostEvidenceQualified": False,
        "inputs": {
            "schemaSha256": sha256_file(ledger_verifier.SCHEMA_PATH),
            "verifierSha256": sha256_file(Path(ledger_verifier.__file__).resolve()),
            "testSha256": sha256_file(Path(__file__).resolve()),
        },
        "runtime": {"pythonVersion": sys.version.split()[0], "schemaDraft": "2020-12"},
    }
    OUTPUT_PATH.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"valid": snapshot["valid"], "testsRun": snapshot["testsRun"],
                      "failureCount": snapshot["failureCount"], "errorCount": snapshot["errorCount"],
                      "ledgerHashChainVerified": snapshot["ledgerHashChainVerified"],
                      "crossEndpointJoinVerified": False, "hostEvidenceQualified": False,
                      "result": str(OUTPUT_PATH)}, sort_keys=True))
    return 0 if snapshot["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())

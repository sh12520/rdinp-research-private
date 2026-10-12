#!/usr/bin/env python3
"""Synthetic-only tests for exact endpoint identity/content pairing."""
from __future__ import print_function

import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path

import join_rdinp_v3b0_endpoint_operation_ledgers as joiner
import verify_rdinp_v3b0_timing_event_ledger as ledger_verifier


ROOT = Path(__file__).resolve().parent
OUTPUT_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-endpoint-operation-join-check-v4-20260924.json"
INVENTORY = json.loads((ROOT / "rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json").read_text(encoding="utf-8"))
OP_ID = "SYNTHETIC-JOIN-OP"
REQUEST_DIGEST = "a" * 64
RESPONSE_DIGEST = "b" * 64


def base(role, clock, event_type, event_ns):
    return {
        "schemaVersion": "rdinp-v3b0-operation-timing-ledger-event-v2",
        "canonicalizationId": "RDINP-CJSON-1", "eventType": event_type,
        "eventMonoNs": str(event_ns), "studyRunId": "SYNTHETIC-RUN",
        "attemptOrdinal": 1, "independentBlockId": "SYNTHETIC-BLOCK",
        "runtimeStratumId": "SYNTHETIC-ONLY", "operationClassId": "probe",
        "initiator": "CLIENT", "endpointRole": role,
        "logicalOperationId": OP_ID, "localClockDomainId": clock,
        "messageType": None, "messageAttempt": None, "responseToAttempt": None,
        "payloadBytes": None, "payloadSha256": None, "requestPayloadSha256": None,
        "sendtoCallStartMonoNs": None, "sendtoReturnMonoNs": None, "sendErrorCode": None,
        "timeoutDeadlineMonoNs": None, "timeoutCallbackMonoNs": None,
        "recvfromReturnMonoNs": None, "semanticDecisionMonoNs": None,
        "accepted": None, "terminalState": None, "terminalSemantic": None,
    }


def client_rows():
    sent = base("CLIENT", "CLIENT-MONOTONIC", "DATAGRAM_SEND_SUCCEEDED", 1000)
    sent.update({"messageType": "B0_PROBE_REQUEST", "messageAttempt": 1,
                 "payloadBytes": 200, "payloadSha256": REQUEST_DIGEST,
                 "requestPayloadSha256": REQUEST_DIGEST,
                 "sendtoCallStartMonoNs": "900", "sendtoReturnMonoNs": "1000"})
    received = base("CLIENT", "CLIENT-MONOTONIC", "DATAGRAM_RECEIVE_PROCESSED", 5000)
    received.update({"messageType": "B0_PROBE_RESPONSE", "messageAttempt": 1,
                     "responseToAttempt": 1, "payloadBytes": 220,
                     "payloadSha256": RESPONSE_DIGEST, "requestPayloadSha256": REQUEST_DIGEST,
                     "recvfromReturnMonoNs": "4900", "semanticDecisionMonoNs": "4950", "accepted": True})
    terminal = base("CLIENT", "CLIENT-MONOTONIC", "OPERATION_TERMINAL", 5100)
    terminal.update({"terminalState": "COMPLETED", "terminalSemantic": "RESPONSE_ACCEPTED"})
    return [sent, received, terminal]


def server_rows():
    received = base("SERVER", "SERVER-MONOTONIC", "DATAGRAM_RECEIVE_PROCESSED", 7000000000)
    received.update({"messageType": "B0_PROBE_REQUEST", "messageAttempt": 1,
                     "payloadBytes": 200, "payloadSha256": REQUEST_DIGEST,
                     "requestPayloadSha256": REQUEST_DIGEST,
                     "recvfromReturnMonoNs": "6999999900", "semanticDecisionMonoNs": "6999999950",
                     "accepted": True})
    sent = base("SERVER", "SERVER-MONOTONIC", "DATAGRAM_SEND_SUCCEEDED", 7000001000)
    sent.update({"messageType": "B0_PROBE_RESPONSE", "messageAttempt": 1,
                 "responseToAttempt": 1, "payloadBytes": 220,
                 "payloadSha256": RESPONSE_DIGEST, "requestPayloadSha256": REQUEST_DIGEST,
                 "sendtoCallStartMonoNs": "7000000900", "sendtoReturnMonoNs": "7000001000"})
    terminal = base("SERVER", "SERVER-MONOTONIC", "OPERATION_TERMINAL", 7000002000)
    terminal.update({"terminalState": "COMPLETED", "terminalSemantic": "RESPONSE_SENT"})
    return [received, sent, terminal]


def encode(rows):
    previous = ledger_verifier.ZERO_HASH
    output = []
    for index, original in enumerate(rows):
        row = copy.deepcopy(original)
        row["recordIndex"] = index
        row["previousRecordSha256"] = previous
        row["recordSha256"] = hashlib.sha256(ledger_verifier.canonical_bytes(row)).hexdigest()
        previous = row["recordSha256"]
        output.append(ledger_verifier.canonical_bytes(row))
    return b"\n".join(output) + b"\n"


class EndpointOperationJoinTests(unittest.TestCase):
    def join(self, clients=None, servers=None):
        return joiner.join_endpoint_ledgers(encode(client_rows() if clients is None else clients),
                                            encode(server_rows() if servers is None else servers),
                                            OP_ID, INVENTORY, "probe")

    def test_exact_request_and_response_pairs_join_without_clock_subtraction(self):
        result = self.join()
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertTrue(result["endpointRecordPairingComplete"])
        self.assertEqual(2, len(result["matchedPairs"]))
        client_event_ids = ledger_verifier.verify_event_ledger_bytes(encode(client_rows()))["eventIds"]
        server_event_ids = ledger_verifier.verify_event_ledger_bytes(encode(server_rows()))["eventIds"]
        request_pair = next(pair for pair in result["matchedPairs"]
                            if pair["pairType"] == "REQUEST_SEND_TO_PEER_RECEIVE")
        self.assertEqual(client_event_ids[0], request_pair["initiatorEventRecordId"])
        self.assertEqual(server_event_ids[0], request_pair["peerEventRecordId"])
        response_pair = next(pair for pair in result["matchedPairs"]
                             if pair["pairType"] == "RESPONSE_SEND_TO_INITIATOR_RECEIVE")
        self.assertEqual(client_event_ids[1], response_pair["initiatorEventRecordId"])
        self.assertEqual(server_event_ids[1], response_pair["peerEventRecordId"])
        self.assertFalse(result["crossHostMonotonicSubtractionPerformed"])
        self.assertFalse(result["lossAttributionVerified"])
        self.assertFalse(result["hostEvidenceQualified"])

    def test_missing_peer_ingress_is_reported_cause_unknown_not_as_network_loss(self):
        servers = server_rows()
        servers.pop(0)
        result = self.join(servers=servers)
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertFalse(result["endpointRecordPairingComplete"])
        self.assertTrue(any(item["kind"] == "NO_COUNTERPART_RECORD_CAUSE_UNKNOWN"
                            for item in result["unmatchedRecordsCauseUnresolved"]))
        self.assertFalse(result["lossAttributionVerified"])

    def test_same_attempt_with_different_request_digest_is_a_conflict(self):
        servers = server_rows()
        servers[0]["payloadSha256"] = "c" * 64
        servers[0]["requestPayloadSha256"] = "c" * 64
        result = self.join(servers=servers)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any(item["kind"] == "REQUEST_DIGEST_CONFLICT" for item in result["pairingConflicts"]))

    def test_response_payload_substitution_is_a_conflict(self):
        clients = client_rows()
        clients[1]["payloadSha256"] = "d" * 64
        result = self.join(clients=clients)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any(item["kind"] == "RESPONSE_DIGEST_CONFLICT" for item in result["pairingConflicts"]))

    def test_response_must_remain_bound_to_request_digest(self):
        servers = server_rows()
        servers[1]["requestPayloadSha256"] = "e" * 64
        result = self.join(servers=servers)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any(item["kind"] in ("RESPONSE_REQUEST_DIGEST_CONFLICT", "RESPONSE_NOT_BOUND_TO_REQUEST_DIGEST")
                            for item in result["pairingConflicts"]))

    def test_response_request_binding_is_checked_even_if_response_is_unmatched(self):
        clients = client_rows()
        clients.pop(1)
        servers = server_rows()
        servers[1]["requestPayloadSha256"] = "e" * 64
        result = self.join(clients=clients, servers=servers)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any(item["kind"] == "RESPONSE_NOT_BOUND_TO_REQUEST_DIGEST"
                            for item in result["pairingConflicts"]))

    def test_duplicate_identical_identity_is_ambiguous_not_deduplicated(self):
        clients = client_rows()
        duplicate = copy.deepcopy(clients[0])
        duplicate["eventMonoNs"] = "1001"
        duplicate["sendtoCallStartMonoNs"] = "901"
        duplicate["sendtoReturnMonoNs"] = "1001"
        clients.insert(1, duplicate)
        # Keep following local timestamps monotone.
        clients[2]["eventMonoNs"] = "5000"
        clients[2]["recvfromReturnMonoNs"] = "4900"
        clients[2]["semanticDecisionMonoNs"] = "4950"
        clients[3]["eventMonoNs"] = "5100"
        result = self.join(clients=clients)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any(item["kind"] == "AMBIGUOUS_DUPLICATE_IDENTITY" for item in result["pairingConflicts"]))

    def test_shared_run_identity_must_match(self):
        servers = server_rows()
        servers[1]["independentBlockId"] = "OTHER-BLOCK"
        result = self.join(servers=servers)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("shared identity" in item for item in result["errors"]))

    def test_wrong_endpoint_role_is_rejected(self):
        clients = client_rows()
        for row in clients:
            row["endpointRole"] = "SERVER"
        result = self.join(clients=clients)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("wrong endpointRole" in item for item in result["errors"]))

    def test_cross_endpoint_clock_domain_labels_must_be_distinct(self):
        servers = server_rows()
        for row in servers:
            row["localClockDomainId"] = "CLIENT-MONOTONIC"
        result = self.join(servers=servers)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("distinct local clock-domain" in item for item in result["errors"]))

    def test_unmatched_peer_only_response_is_cause_unknown(self):
        clients = client_rows()
        clients.pop(1)
        clients[1]["eventMonoNs"] = "5100"
        servers = server_rows()
        result = self.join(clients=clients, servers=servers)
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertFalse(result["endpointRecordPairingComplete"])
        self.assertTrue(any(item["kind"] == "NO_COUNTERPART_RECORD_CAUSE_UNKNOWN" and
                            item["pairType"] == "RESPONSE_SEND_TO_INITIATOR_RECEIVE"
                            for item in result["unmatchedRecordsCauseUnresolved"]))

    def test_terminal_only_ledgers_do_not_pass_vacuously(self):
        clients = [client_rows()[-1]]
        servers = [server_rows()[-1]]
        result = self.join(clients=clients, servers=servers)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("no successful request send" in item for item in result["errors"]))


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(OUTPUT_PATH))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite %s" % output)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(EndpointOperationJoinTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)
    snapshot = {
        "study": "RDINP V3-B0 exact endpoint operation identity/content join candidate",
        "version": "endpoint-operation-join-check-v1",
        "status": "PASS" if not failures else "FAIL", "valid": not failures,
        "testsRun": result.testsRun, "failureCount": len(result.failures),
        "errorCount": len(result.errors), "failures": failures,
        "scope": "Synthetic ledgers only; exact identity/content pairing, cause-unknown unmatched packets; no network loss attribution, clock subtraction, PCAP/relay join, or host qualification.",
        "crossEndpointIdentityContentJoinVerified": not failures,
        "lossAttributionVerified": False, "hostEvidenceQualified": False,
        "inputs": {
            "schemaSha256": hashlib.sha256((ROOT / "rdinp-v3b0-operation-timing-ledger-event-candidate.schema.json").read_bytes()).hexdigest(),
            "parserSha256": hashlib.sha256(Path(ledger_verifier.__file__).read_bytes()).hexdigest(),
            "joinerSha256": hashlib.sha256(Path(joiner.__file__).read_bytes()).hexdigest(),
            "testSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "inventorySha256": hashlib.sha256((ROOT / "rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json").read_bytes()).hexdigest(),
        },
        "runtime": {"pythonVersion": sys.version.split()[0], "schemaDraft": "2020-12"},
    }
    output.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"valid": snapshot["valid"], "testsRun": snapshot["testsRun"],
                      "failureCount": snapshot["failureCount"], "errorCount": snapshot["errorCount"],
                      "lossAttributionVerified": False, "hostEvidenceQualified": False,
                      "result": str(output)}, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())

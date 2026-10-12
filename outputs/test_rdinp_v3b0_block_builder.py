#!/usr/bin/env python3
"""Synthetic-only end-to-end tests for raw-ledger-to-block construction."""
from __future__ import print_function

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import build_rdinp_v3b0_operation_timing_block as builder
import join_rdinp_v3b0_endpoint_operation_ledgers as endpoint_joiner
import reduce_rdinp_v3b0_operation_timing_ledger as operation_reducer
import verify_rdinp_v3b0_timing_evidence_manifest as manifest_verifier
import verify_rdinp_v3b0_timing_event_ledger as ledger_verifier


ROOT = Path(__file__).resolve().parent
OUTPUT_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-block-builder-check-v2-20260924.json"
OP_ID = "SYNTHETIC-BUILDER-OP"
REQ1 = "a" * 64
REQ2 = "b" * 64
RESP = "c" * 64
PROFILE = json.loads(builder.PROFILE_PATH.read_text(encoding="utf-8"))
INVENTORY = json.loads(builder.INVENTORY_PATH.read_text(encoding="utf-8"))


def base(role, clock, event_type, time_ns):
    return {
        "schemaVersion": "rdinp-v3b0-operation-timing-ledger-event-v2",
        "canonicalizationId": "RDINP-CJSON-1", "eventType": event_type,
        "eventMonoNs": str(time_ns), "studyRunId": "SYNTHETIC-BUILDER-RUN",
        "attemptOrdinal": 1, "independentBlockId": "SYNTHETIC-BLOCK-1",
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
    send_one = base("CLIENT", "CLIENT-MONOTONIC", "DATAGRAM_SEND_SUCCEEDED", 1000)
    send_one.update({"messageType": "B0_PROBE_REQUEST", "messageAttempt": 1,
                    "payloadBytes": 200, "payloadSha256": REQ1,
                    "requestPayloadSha256": REQ1,
                    "sendtoCallStartMonoNs": "900", "sendtoReturnMonoNs": "1000"})
    timeout = base("CLIENT", "CLIENT-MONOTONIC", "RTO_EXPIRED", 80002000)
    timeout.update({"messageType": "B0_PROBE_REQUEST", "messageAttempt": 1,
                    "timeoutDeadlineMonoNs": "80001000", "timeoutCallbackMonoNs": "80002000"})
    send_two = base("CLIENT", "CLIENT-MONOTONIC", "DATAGRAM_SEND_SUCCEEDED", 80101000)
    send_two.update({"messageType": "B0_PROBE_REQUEST", "messageAttempt": 2,
                     "payloadBytes": 200, "payloadSha256": REQ2,
                     "requestPayloadSha256": REQ2,
                     "sendtoCallStartMonoNs": "80002000", "sendtoReturnMonoNs": "80101000"})
    response = base("CLIENT", "CLIENT-MONOTONIC", "DATAGRAM_RECEIVE_PROCESSED", 150101000)
    response.update({"messageType": "B0_PROBE_RESPONSE", "messageAttempt": 1,
                     "responseToAttempt": 2, "payloadBytes": 220,
                     "payloadSha256": RESP, "requestPayloadSha256": REQ2,
                     "recvfromReturnMonoNs": "150100000", "semanticDecisionMonoNs": "150101000",
                     "accepted": True})
    terminal = base("CLIENT", "CLIENT-MONOTONIC", "OPERATION_TERMINAL", 150102000)
    terminal.update({"terminalState": "COMPLETED", "terminalSemantic": "RESPONSE_ACCEPTED"})
    return [send_one, timeout, send_two, response, terminal]


def server_rows():
    request_one = base("SERVER", "SERVER-MONOTONIC", "DATAGRAM_RECEIVE_PROCESSED", 100000)
    request_one.update({"messageType": "B0_PROBE_REQUEST", "messageAttempt": 1,
                        "payloadBytes": 200, "payloadSha256": REQ1,
                        "requestPayloadSha256": REQ1,
                        "recvfromReturnMonoNs": "99900", "semanticDecisionMonoNs": "99950",
                        "accepted": True})
    request_two = base("SERVER", "SERVER-MONOTONIC", "DATAGRAM_RECEIVE_PROCESSED", 200000)
    request_two.update({"messageType": "B0_PROBE_REQUEST", "messageAttempt": 2,
                        "payloadBytes": 200, "payloadSha256": REQ2,
                        "requestPayloadSha256": REQ2,
                        "recvfromReturnMonoNs": "199900", "semanticDecisionMonoNs": "199950",
                        "accepted": True})
    response = base("SERVER", "SERVER-MONOTONIC", "DATAGRAM_SEND_SUCCEEDED", 300000)
    response.update({"messageType": "B0_PROBE_RESPONSE", "messageAttempt": 1,
                     "responseToAttempt": 2, "payloadBytes": 220,
                     "payloadSha256": RESP, "requestPayloadSha256": REQ2,
                     "sendtoCallStartMonoNs": "299900", "sendtoReturnMonoNs": "300000"})
    terminal = base("SERVER", "SERVER-MONOTONIC", "OPERATION_TERMINAL", 301000)
    terminal.update({"terminalState": "COMPLETED", "terminalSemantic": "RESPONSE_SENT"})
    return [request_one, request_two, response, terminal]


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


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class RawLedgerBlockBuilderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rdinp-v3b0-block-builder-")
        self.root = Path(self.temp.name)
        self.client_raw = encode(client_rows())
        self.server_raw = encode(server_rows())
        (self.root / "client.jsonl").write_bytes(self.client_raw)
        (self.root / "server.jsonl").write_bytes(self.server_raw)
        self.claim = {
            "claimId": "probe:SYNTHETIC-ONLY:joint", "operationClassId": "probe",
            "runtimeStratumId": "SYNTHETIC-ONLY", "initiator": "CLIENT",
            "claimMetric": "JOINT_D_AND_RMAX", "rtoNs": PROFILE["rtoNs"],
            "maxRetryDispatchLagNs": PROFILE["maxRetryDispatchLagNs"],
            "maxSuccessfulResponseLatencyNs": PROFILE["maxSuccessfulResponseLatencyNs"],
            "minimumRetryTransitions": 1, "allowedTerminalSemantics": ["RESPONSE_ACCEPTED"],
        }
        self.write_manifest()

    def tearDown(self):
        self.temp.cleanup()

    def write_manifest(self, study_run_id="SYNTHETIC-BUILDER-RUN", source_bindings=None):
        files = []
        for name, role in (("client.jsonl", "client_event_log"), ("server.jsonl", "server_event_log")):
            raw = (self.root / name).read_bytes()
            files.append({"path": name, "role": role, "bytes": len(raw), "sha256": sha(raw)})
        source_bindings = source_bindings or {
            "sourcePackageSha256": "f" * 64,
            "preregistrationSha256": builder.block_verifier.sha256_file(builder.PREREGISTRATION_PATH),
            "timingProfileSha256": builder.block_verifier.sha256_file(builder.PROFILE_PATH),
            "timingProfileSchemaSha256": builder.block_verifier.sha256_file(builder.PROFILE_SCHEMA_PATH),
            "operationInventorySha256": builder.block_verifier.sha256_file(builder.INVENTORY_PATH),
        }
        document = {
            "$schema": manifest_verifier.MANIFEST_SCHEMA,
            "manifestVersion": manifest_verifier.MANIFEST_VERSION,
            "study": manifest_verifier.STUDY,
            "protocolVersion": manifest_verifier.PROTOCOL_VERSION,
            "studyRunId": study_run_id, "attemptOrdinal": 1,
            "createdAtUtc": "2026-09-24T00:00:00Z",
            "sourceBindings": source_bindings, "files": sorted(files, key=lambda item: item["path"]),
        }
        raw = (json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        (self.root / manifest_verifier.MANIFEST_NAME).write_bytes(raw)
        self.manifest_sha = sha(raw)

    def build(self):
        return builder.build_block_from_ledgers(
            self.root, self.manifest_sha, "client.jsonl", "server.jsonl", OP_ID,
            self.claim, PROFILE, INVENTORY
        )

    def registered_claim(self):
        strict_margin = (int(PROFILE["rtoNs"]) -
                         8 * int(PROFILE["maxRetryDispatchLagNs"]) -
                         int(PROFILE["maxSuccessfulResponseLatencyNs"]))
        return dict(self.claim, strictA9MarginNs=str(strict_margin),
                    independentBlockIds=["SYNTHETIC-BLOCK-1"])

    def registered_claim_registry(self, source_preregistration_sha=None):
        return {
            "$schema": builder.claim_registry_verifier.CLAIM_REGISTRY_SCHEMA,
            "registryVersion": builder.claim_registry_verifier.CLAIM_REGISTRY_VERSION,
            "registryStatus": "FROZEN",
            "protocolVersion": builder.claim_registry_verifier.PROTOCOL_VERSION,
            "sourcePreregistrationSha256": source_preregistration_sha or
                builder.block_verifier.sha256_file(builder.PREREGISTRATION_PATH),
            "claims": [self.registered_claim()],
        }

    def test_verified_raw_ledgers_produce_recomputed_v2_block(self):
        result = self.build()
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertTrue(result["rawEventContentCrossChecked"])
        self.assertEqual(builder._claim_input_sha256(self.claim), result["claimInputSha256"])
        self.assertIsNone(result["claimRegistrySha256"])
        self.assertFalse(result["hostEvidenceQualified"])
        self.assertTrue(result["blockEvaluation"]["claimPass"], result["blockEvaluation"]["violations"])
        self.assertEqual("100000", result["blockEvaluation"]["metrics"]["observedRetryDispatchLagNs"])
        self.assertEqual("70000000", result["blockEvaluation"]["metrics"]["observedSuccessfulResponseLatencyNs"])
        self.assertEqual("rdinp-v3b0-operation-timing-block-v2", result["blockRecord"]["recordVersion"])

    def test_registered_builder_resolves_claim_and_binds_both_digests(self):
        registry = self.registered_claim_registry()
        registry_raw = (json.dumps(registry, ensure_ascii=False, sort_keys=True,
                                   separators=(",", ":")) + "\n").encode("utf-8")
        registry_sha = sha(registry_raw)
        result = builder.build_block_from_registered_registry(
            self.root, self.manifest_sha, "client.jsonl", "server.jsonl", OP_ID,
            registry_raw, registry_sha, self.claim["claimId"], PROFILE, INVENTORY
        )
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertEqual(builder._claim_input_sha256(self.registered_claim()), result["claimInputSha256"])
        self.assertEqual(registry_sha, result["claimRegistrySha256"])
        self.assertTrue(result["blockEvaluation"]["claimPass"])

    def test_registered_builder_rejects_wrong_source_preregistration_digest(self):
        registry = self.registered_claim_registry("0" * 64)
        registry_raw = (json.dumps(registry, ensure_ascii=False, sort_keys=True,
                                   separators=(",", ":")) + "\n").encode("utf-8")
        result = builder.build_block_from_registered_registry(
            self.root, self.manifest_sha, "client.jsonl", "server.jsonl", OP_ID,
            registry_raw, sha(registry_raw), self.claim["claimId"], PROFILE, INVENTORY
        )
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("source preregistration" in error for error in result["errors"]))

    def test_manifest_run_identity_must_match_ledgers(self):
        self.write_manifest(study_run_id="OTHER-RUN")
        result = self.build()
        self.assertFalse(result["evaluable"])
        self.assertIn("manifest studyRunId differs", result["errors"][0])

    def test_manifest_must_bind_current_profile_digest(self):
        bindings = {
            "sourcePackageSha256": "f" * 64,
            "preregistrationSha256": builder.block_verifier.sha256_file(builder.PREREGISTRATION_PATH),
            "timingProfileSha256": "0" * 64,
            "timingProfileSchemaSha256": builder.block_verifier.sha256_file(builder.PROFILE_SCHEMA_PATH),
            "operationInventorySha256": builder.block_verifier.sha256_file(builder.INVENTORY_PATH),
        }
        self.write_manifest(source_bindings=bindings)
        result = self.build()
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("timingProfileSha256" in item for item in result["errors"]))

    def test_unmatched_peer_request_does_not_create_a_block(self):
        rows = server_rows()
        rows.pop(0)
        self.server_raw = encode(rows)
        (self.root / "server.jsonl").write_bytes(self.server_raw)
        self.write_manifest()
        result = self.build()
        self.assertFalse(result["evaluable"])
        self.assertIsNone(result["blockRecord"])
        self.assertFalse(result["endpointJoin"]["endpointRecordPairingComplete"])

    def test_rto_anchor_mismatch_in_raw_ledger_does_not_create_a_block(self):
        rows = client_rows()
        rows[1]["timeoutDeadlineMonoNs"] = "80001001"
        self.client_raw = encode(rows)
        (self.root / "client.jsonl").write_bytes(self.client_raw)
        self.write_manifest()
        result = self.build()
        self.assertFalse(result["evaluable"])
        self.assertIsNone(result["blockRecord"])
        self.assertIn("registered RTO", result["errors"][0])

    def test_manifest_detects_raw_ledger_byte_change(self):
        (self.root / "client.jsonl").write_bytes(self.client_raw + b" ")
        result = self.build()
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("manifest" in item for item in result["errors"]))


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(OUTPUT_PATH))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite %s" % output)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(RawLedgerBlockBuilderTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)
    snapshot = {
        "study": "RDINP V3-B0 manifest-bound raw-ledger-to-block builder candidate",
        "version": "block-builder-check-v1",
        "status": "PASS" if not failures else "FAIL", "valid": not failures,
        "testsRun": result.testsRun, "failureCount": len(result.failures),
        "errorCount": len(result.errors), "failures": failures,
        "scope": "Synthetic evidence only; binds ledger bytes to manifest, derives one local block through parser/reducer/joiner, then recomputes block metrics. Does not bind claim body to preregistration or qualify host/network.",
        "rawEventContentCrossChecked": not failures,
        "registeredClaimBoundToPreregistration": False,
        "hostEvidenceQualified": False,
        "inputs": {
            "blockSchemaSha256": sha(builder.BLOCK_SCHEMA_PATH.read_bytes()),
            "blockVerifierSha256": sha(Path(builder.block_verifier.__file__).read_bytes()),
            "eventParserSha256": sha(Path(ledger_verifier.__file__).read_bytes()),
            "operationReducerSha256": sha(Path(operation_reducer.__file__).read_bytes()),
            "endpointJoinerSha256": sha(Path(endpoint_joiner.__file__).read_bytes()),
            "builderSha256": sha(Path(builder.__file__).read_bytes()),
            "testSha256": sha(Path(__file__).read_bytes()),
            "profileSha256": sha(builder.PROFILE_PATH.read_bytes()),
            "profileSchemaSha256": sha(builder.PROFILE_SCHEMA_PATH.read_bytes()),
            "inventorySha256": sha(builder.INVENTORY_PATH.read_bytes()),
            "preregistrationSha256": sha(builder.PREREGISTRATION_PATH.read_bytes()),
            "manifestVerifierSha256": sha(Path(manifest_verifier.__file__).read_bytes()),
        },
        "runtime": {"pythonVersion": sys.version.split()[0], "schemaDraft": "2020-12"},
    }
    output.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"valid": snapshot["valid"], "testsRun": snapshot["testsRun"],
                      "failureCount": snapshot["failureCount"], "errorCount": snapshot["errorCount"],
                      "hostEvidenceQualified": False, "result": str(output)}, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())

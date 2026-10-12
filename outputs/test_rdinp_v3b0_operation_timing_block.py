#!/usr/bin/env python3
"""Synthetic-only tests for the V3-B0 per-block D/Rmax evidence candidate."""
from __future__ import print_function

import sys
sys.dont_write_bytecode = True

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

import verify_rdinp_v3b0_operation_timing_block as timing_block
import verify_rdinp_v3b0_timing_evidence_manifest as manifest_verifier


ROOT = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "rdinp-v3b0-operation-timing-block-evidence.schema.json"
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-operation-timing-block-check-v4-20260924.json"
SYNTHETIC_CLIENT = b'{"fixture":"synthetic client only"}\n'
SYNTHETIC_SERVER = b'{"fixture":"synthetic server only"}\n'


def sha(data):
    return hashlib.sha256(data).hexdigest()


class TimingBlockTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rdinp-v3b0-timing-block-")
        self.root = Path(self.temp.name)
        self.profile = timing_block.load_json(timing_block.PROFILE_PATH)
        self.inventory = timing_block.load_json(timing_block.INVENTORY_PATH)
        self.profile_sha = timing_block.sha256_file(timing_block.PROFILE_PATH)
        self.prereg_sha = timing_block.sha256_file(timing_block.PREREG_PATH)
        self.inventory_sha = timing_block.sha256_file(timing_block.INVENTORY_PATH)
        (self.root / "client-events.jsonl").write_bytes(SYNTHETIC_CLIENT)
        (self.root / "server-events.jsonl").write_bytes(SYNTHETIC_SERVER)
        manifest = {
            "$schema": manifest_verifier.MANIFEST_SCHEMA,
            "manifestVersion": manifest_verifier.MANIFEST_VERSION,
            "study": manifest_verifier.STUDY,
            "protocolVersion": manifest_verifier.PROTOCOL_VERSION,
            "studyRunId": "SYNTHETIC-RUN-ONLY",
            "attemptOrdinal": 1,
            "createdAtUtc": "2026-09-24T00:00:00Z",
            "sourceBindings": dict((key, "a" * 64) for key in manifest_verifier.SOURCE_BINDING_KEYS),
            "files": [
                {"path": "client-events.jsonl", "role": "client_event_log",
                 "bytes": len(SYNTHETIC_CLIENT), "sha256": sha(SYNTHETIC_CLIENT)},
                {"path": "server-events.jsonl", "role": "server_event_log",
                 "bytes": len(SYNTHETIC_SERVER), "sha256": sha(SYNTHETIC_SERVER)},
            ],
        }
        raw_manifest = (json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        (self.root / manifest_verifier.MANIFEST_NAME).write_bytes(raw_manifest)
        self.manifest_sha = sha(raw_manifest)
        self.manifest_index, self.manifest_check, errors = timing_block._manifest_index_from_verified_root(
            self.root, self.manifest_sha
        )
        self.assertEqual([], errors)
        self.claim = {
            "claimId": "probe:SYNTHETIC_STRATUM_ONLY:joint",
            "operationClassId": "probe",
            "runtimeStratumId": "SYNTHETIC_STRATUM_ONLY",
            "initiator": "CLIENT",
            "claimMetric": "JOINT_D_AND_RMAX",
            "rtoNs": self.profile["rtoNs"],
            "maxRetryDispatchLagNs": self.profile["maxRetryDispatchLagNs"],
            "maxSuccessfulResponseLatencyNs": self.profile["maxSuccessfulResponseLatencyNs"],
            "minimumRetryTransitions": 1,
            "allowedTerminalSemantics": ["RESPONSE_ACCEPTED"],
        }
        self.record = self.success_record()

    def tearDown(self):
        self.temp.cleanup()

    def success_record(self):
        request_one = "1" * 64
        request_two = "2" * 64
        response_two = "3" * 64
        return {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "recordType": "OPERATION_TIMING_BLOCK",
            "recordVersion": "rdinp-v3b0-operation-timing-block-v2",
            "protocolVersion": "v3b0q-qualification-v3",
            "studyRunId": "SYNTHETIC-RUN-ONLY",
            "attemptOrdinal": 1,
            "independentBlockId": "SYNTHETIC-BLOCK-001",
            "runtimeStratumId": self.claim["runtimeStratumId"],
            "claimId": self.claim["claimId"],
            "operationClassId": "probe",
            "initiator": "CLIENT",
            "logicalOperationId": "SYNTHETIC-OP-001",
            "claimMetric": "JOINT_D_AND_RMAX",
            "timingProfileSha256": self.profile_sha,
            "preregistrationSha256": self.prereg_sha,
            "operationInventorySha256": self.inventory_sha,
            "initiatorClockDomainId": "SYNTHETIC-CLIENT-MONOTONIC",
            "operationStartMonoNs": "1000",
            "operationDeadlineMonoNs": "720001000",
            "sourceReferences": [
                {"role": "CLIENT_EVENT_LOG", "path": "client-events.jsonl",
                 "sha256": sha(SYNTHETIC_CLIENT), "recordIds": ["c-send-1", "c-send-2", "c-rx-2"]},
                {"role": "SERVER_EVENT_LOG", "path": "server-events.jsonl",
                 "sha256": sha(SYNTHETIC_SERVER), "recordIds": ["s-rx-1", "s-rx-2", "s-send-2"]},
            ],
            "sendAttempts": [
                {"messageAttempt": 1, "sendtoReturnMonoNs": "1000",
                 "initiatorEventRecordId": "c-send-1", "initiatorEventSequence": 1,
                 "requestPayloadSha256": request_one, "peerRequestEventRecordId": "s-rx-1"},
                {"messageAttempt": 2, "sendtoReturnMonoNs": "80101000",
                 "initiatorEventRecordId": "c-send-2", "initiatorEventSequence": 2,
                 "requestPayloadSha256": request_two, "peerRequestEventRecordId": "s-rx-2"},
            ],
            "terminalState": "COMPLETED",
            "terminalSemantic": "RESPONSE_ACCEPTED",
            "failureCode": None,
            "acceptedResponse": {
                "responseToAttempt": 2,
                "receiveMonoNs": "150101000",
                "semanticDecisionMonoNs": "150101000",
                "initiatorEventRecordId": "c-rx-2",
                "initiatorEventSequence": 3,
                "peerResponseEventRecordId": "s-send-2",
                "requestPayloadSha256": request_two,
                "responsePayloadSha256": response_two,
                "identityMatched": True,
                "semanticValidated": True,
            },
        }

    def evaluate(self, record=None, claim=None):
        return timing_block.evaluate_block(
            record or self.record, claim or self.claim, self.profile, self.inventory,
            self.manifest_index, self.profile_sha, self.prereg_sha, self.inventory_sha
        )

    def test_schema_and_exact_boundary_fixture_pass_but_do_not_qualify_host(self):
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        self.assertTrue(Draft202012Validator(schema).is_valid(self.record))
        result = self.evaluate()
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertTrue(result["claimPass"], result["violations"])
        self.assertEqual("100000", result["metrics"]["observedRetryDispatchLagNs"])
        self.assertEqual("70000000", result["metrics"]["observedSuccessfulResponseLatencyNs"])
        self.assertFalse(result["registeredClaimBoundToPreregistration"])
        self.assertFalse(result["rawEventContentCrossChecked"])
        self.assertFalse(result["hostEvidenceQualified"])

    def test_dispatch_lag_one_ns_over_cap_is_a_violation(self):
        record = copy.deepcopy(self.record)
        record["sendAttempts"][1]["sendtoReturnMonoNs"] = "80101001"
        record["acceptedResponse"]["semanticDecisionMonoNs"] = "150101001"
        result = self.evaluate(record)
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertFalse(result["claimPass"])
        self.assertIn("retry dispatch lag exceeded the registered cap", result["violations"])

    def test_successful_response_latency_one_ns_over_cap_is_a_violation(self):
        record = copy.deepcopy(self.record)
        record["acceptedResponse"]["semanticDecisionMonoNs"] = "150101001"
        result = self.evaluate(record)
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertFalse(result["claimPass"])
        self.assertIn("successful-response latency exceeded the registered Rmax cap", result["violations"])

    def test_response_at_attempt_rto_deadline_is_rejected_strictly(self):
        record = copy.deepcopy(self.record)
        record["acceptedResponse"]["semanticDecisionMonoNs"] = "160101000"
        result = self.evaluate(record)
        self.assertFalse(result["claimPass"])
        self.assertIn("response was accepted at or after the strict attempt/deadline cutoff", result["violations"])

    def test_joint_claim_without_a_retry_is_a_violation_not_zero_lag(self):
        record = copy.deepcopy(self.record)
        record["sendAttempts"] = record["sendAttempts"][:1]
        record["acceptedResponse"].update({
            "responseToAttempt": 1,
            "receiveMonoNs": "50001000",
            "semanticDecisionMonoNs": "50001000",
            "initiatorEventRecordId": "c-rx-1",
            "initiatorEventSequence": 2,
            "peerResponseEventRecordId": "s-send-1",
            "requestPayloadSha256": record["sendAttempts"][0]["requestPayloadSha256"],
        })
        record["sourceReferences"][0]["recordIds"].append("c-rx-1")
        record["sourceReferences"][1]["recordIds"].append("s-send-1")
        result = self.evaluate(record)
        self.assertFalse(result["claimPass"])
        self.assertIn("observed retry transitions are fewer than the preregistered per-block minimum", result["violations"])
        self.assertIsNone(result["metrics"]["observedRetryDispatchLagNs"])

    def test_worst_case_retry_transition_requirement_is_preregistered(self):
        claim = copy.deepcopy(self.claim)
        claim["minimumRetryTransitions"] = 8
        result = self.evaluate(claim=claim)
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertFalse(result["claimPass"])
        self.assertIn("observed retry transitions are fewer than the preregistered per-block minimum", result["violations"])

    def test_response_received_in_time_but_accepted_after_cutoff_is_a_violation(self):
        record = copy.deepcopy(self.record)
        record["acceptedResponse"]["receiveMonoNs"] = "159000000"
        record["acceptedResponse"]["semanticDecisionMonoNs"] = "160101000"
        result = self.evaluate(record)
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertFalse(result["claimPass"])
        self.assertIn("response was accepted at or after the strict attempt/deadline cutoff", result["violations"])

    def test_immutable_deadline_mismatch_is_not_evaluable(self):
        record = copy.deepcopy(self.record)
        record["operationDeadlineMonoNs"] = "720001001"
        result = self.evaluate(record)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("immutable start+A*RTO" in error for error in result["errors"]))
        self.assertTrue(result["countAsViolation"])

    def test_payload_substitution_for_matched_response_is_rejected(self):
        record = copy.deepcopy(self.record)
        record["acceptedResponse"]["requestPayloadSha256"] = "f" * 64
        result = self.evaluate(record)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("request digest" in error for error in result["errors"]))

    def test_peer_request_and_response_event_ids_must_resolve(self):
        record = copy.deepcopy(self.record)
        record["acceptedResponse"]["peerResponseEventRecordId"] = "not-in-ledger"
        result = self.evaluate(record)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("peer response event ID" in error for error in result["errors"]))

    def test_manifest_digest_mismatch_prevents_evaluation(self):
        manifest = dict(self.manifest_index)
        manifest["client-events.jsonl"] = dict(manifest["client-events.jsonl"], sha256="0" * 64)
        result = timing_block.evaluate_block(
            self.record, self.claim, self.profile, self.inventory, manifest,
            self.profile_sha, self.prereg_sha, self.inventory_sha
        )
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("digest differs from manifest" in error for error in result["errors"]))

    def test_initiator_must_match_transfer_chunk_direction(self):
        record = copy.deepcopy(self.record)
        claim = copy.deepcopy(self.claim)
        record["operationClassId"] = "transfer_chunk"
        claim["operationClassId"] = "transfer_chunk"
        result = self.evaluate(record, claim)
        self.assertFalse(result["evaluable"])
        self.assertTrue(any("initiator does not match operation inventory" in error for error in result["errors"]))

    def test_failed_terminal_is_counted_as_violation(self):
        record = copy.deepcopy(self.record)
        record["terminalState"] = "FAILED"
        record["terminalSemantic"] = "DEADLINE_EXCEEDED"
        record["failureCode"] = "DEADLINE_EXCEEDED"
        record["acceptedResponse"] = None
        result = self.evaluate(record)
        self.assertTrue(result["evaluable"], result["errors"])
        self.assertFalse(result["claimPass"])
        self.assertTrue(result["countAsViolation"])

    def test_retry_sequence_gap_is_unevaluable_and_counted(self):
        record = copy.deepcopy(self.record)
        record["sendAttempts"][1]["messageAttempt"] = 3
        result = self.evaluate(record)
        self.assertFalse(result["evaluable"])
        self.assertTrue(result["countAsViolation"])


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite %s" % output)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TimingBlockTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    snapshot = {
        "study": "RDINP V3-B0 per-operation timing block evidence candidate",
        "version": "operation-timing-block-check-v4",
        "status": "PASS" if not failures else "FAIL",
        "valid": not failures,
        "testsRun": result.testsRun,
        "failureCount": len(result.failures),
        "errorCount": len(result.errors),
        "failures": failures,
        "scope": "Synthetic fixtures only: closed block schema, D/Rmax/deadline recomputation, identity/digest checks, and manifest-file reference binding. Does not parse raw ledger contents or qualify a host.",
        "registeredClaimBoundToPreregistration": False,
        "rawEventContentCrossChecked": False,
        "hostEvidenceQualified": False,
        "inputs": {
            "schemaSha256": sha256_file(SCHEMA_PATH),
            "checkerSha256": sha256_file(ROOT / "verify_rdinp_v3b0_operation_timing_block.py"),
            "testSha256": sha256_file(Path(__file__).resolve()),
            "timingProfileSha256": sha256_file(timing_block.PROFILE_PATH),
            "operationInventorySha256": sha256_file(timing_block.INVENTORY_PATH),
            "preregistrationSha256": sha256_file(timing_block.PREREG_PATH),
            "manifestVerifierSha256": sha256_file(ROOT / "verify_rdinp_v3b0_timing_evidence_manifest.py"),
        },
        "runtime": {"pythonVersion": sys.version.split()[0], "schemaDraft": "2020-12"},
    }
    output.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"valid": snapshot["valid"], "testsRun": snapshot["testsRun"],
                      "failureCount": snapshot["failureCount"], "errorCount": snapshot["errorCount"],
                      "rawEventContentCrossChecked": False, "hostEvidenceQualified": False,
                      "result": str(output)}, sort_keys=True))
    return 0 if snapshot["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())

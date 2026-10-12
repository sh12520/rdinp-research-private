#!/usr/bin/env python3
"""Synthetic closed-schema tests for endpoint-aware operation timing block v3."""
import copy
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "rdinp-v3b0-operation-timing-block-evidence-v3.schema.json"


def valid_record():
    sha_request = "a" * 64
    sha_response = "b" * 64
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "recordType": "OPERATION_TIMING_BLOCK",
        "recordVersion": "rdinp-v3b0-operation-timing-block-v3",
        "protocolVersion": "v3b0q-qualification-v3",
        "studyRunId": "SYNTHETIC-RUN",
        "attemptOrdinal": 1,
        "independentBlockId": "SYNTHETIC-BLOCK-1",
        "runtimeStratumId": "SYNTHETIC-STRATUM",
        "claimId": "probe.synthetic.joint",
        "operationClassId": "probe",
        "initiator": "CLIENT",
        "logicalOperationId": "OP-001",
        "claimMetric": "JOINT_D_AND_RMAX",
        "protocolCompletionEndpoint": "UNRESOLVED_D11",
        "timingClaimEndpoint": "SEMANTIC_DECISION",
        "timingProfileSha256": "c" * 64,
        "preregistrationSha256": "d" * 64,
        "operationInventorySha256": "e" * 64,
        "initiatorClockDomainId": "CLIENT-MONOTONIC-1",
        "operationStartMonoNs": "1000",
        "operationDeadlineMonoNs": "720001000",
        "sourceReferences": [
            {"role": "CLIENT_EVENT_LOG", "path": "client.jsonl", "sha256": "1" * 64,
             "recordIds": ["c-send-1", "c-rx-1", "c-terminal-1"]},
            {"role": "SERVER_EVENT_LOG", "path": "server.jsonl", "sha256": "2" * 64,
             "recordIds": ["s-rx-1", "s-send-1"]},
        ],
        "sendAttempts": [
            {"messageAttempt": 1, "sendtoReturnMonoNs": "1000",
             "initiatorEventRecordId": "c-send-1", "initiatorEventSequence": 1,
             "requestPayloadSha256": sha_request, "peerRequestEventRecordId": "s-rx-1"},
        ],
        "failureCode": None,
        "acceptedResponse": {
            "responseToAttempt": 1,
            "receiveMonoNs": "1500",
            "semanticDecisionMonoNs": "1600",
            "initiatorEventRecordId": "c-rx-1",
            "initiatorEventSequence": 2,
            "peerResponseEventRecordId": "s-send-1",
            "requestPayloadSha256": sha_request,
            "responsePayloadSha256": sha_response,
            "identityMatched": True,
            "semanticValidated": True,
        },
        "terminalEvent": {
            "eventType": "OPERATION_TERMINAL",
            "eventRecordId": "c-terminal-1",
            "eventSequence": 3,
            "terminalEventMonoNs": "1700",
            "terminalState": "COMPLETED",
            "terminalSemantic": "RESPONSE_ACCEPTED",
        },
    }


class EndpointAwareTimingBlockSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema)

    def test_d11_unresolved_is_representable_but_not_a_qualification_result(self):
        record = valid_record()
        self.assertTrue(self.validator.is_valid(record))
        self.assertEqual(record["protocolCompletionEndpoint"], "UNRESOLVED_D11")
        self.assertNotIn("hostEvidenceQualified", record)

    def test_l1_and_l2_endpoint_values_are_closed_enums(self):
        for protocol_endpoint in ("SEMANTIC_DECISION", "TERMINAL_LATCH"):
            for claim_endpoint in ("SEMANTIC_DECISION", "TERMINAL_LATCH"):
                record = valid_record()
                record["protocolCompletionEndpoint"] = protocol_endpoint
                record["timingClaimEndpoint"] = claim_endpoint
                self.assertTrue(self.validator.is_valid(record))
        record = valid_record()
        record["protocolCompletionEndpoint"] = "WALL_CLOCK_LOG_TIME"
        self.assertFalse(self.validator.is_valid(record))

    def test_terminal_event_is_required(self):
        record = valid_record()
        del record["terminalEvent"]
        self.assertFalse(self.validator.is_valid(record))

    def test_terminal_event_must_name_operation_terminal(self):
        record = valid_record()
        record["terminalEvent"]["eventType"] = "DATAGRAM_RECEIVE_PROCESSED"
        self.assertFalse(self.validator.is_valid(record))

    def test_terminal_event_requires_stable_id_sequence_and_time(self):
        for field in ("eventRecordId", "eventSequence", "terminalEventMonoNs"):
            record = valid_record()
            del record["terminalEvent"][field]
            self.assertFalse(self.validator.is_valid(record), field)

    def test_terminal_state_drives_completion_and_failure_shape(self):
        completed_without_response = valid_record()
        completed_without_response["acceptedResponse"] = None
        self.assertFalse(self.validator.is_valid(completed_without_response))

        failed = valid_record()
        failed["terminalEvent"]["terminalState"] = "FAILED"
        failed["terminalEvent"]["terminalSemantic"] = "DEADLINE_EXCEEDED"
        failed["failureCode"] = "DEADLINE_EXCEEDED"
        failed["acceptedResponse"] = None
        self.assertTrue(self.validator.is_valid(failed))

        failed_with_response = copy.deepcopy(failed)
        failed_with_response["acceptedResponse"] = valid_record()["acceptedResponse"]
        self.assertFalse(self.validator.is_valid(failed_with_response))

    def test_decimal_nanoseconds_are_canonical_strings(self):
        for invalid in (1700, "01700", "1.7e3", "-1"):
            record = valid_record()
            record["terminalEvent"]["terminalEventMonoNs"] = invalid
            self.assertFalse(self.validator.is_valid(record), repr(invalid))

    def test_closed_terminal_event_rejects_unbound_extra_properties(self):
        record = valid_record()
        record["terminalEvent"]["terminalLatchMonoNs"] = "1700"
        self.assertFalse(self.validator.is_valid(record))

    def test_record_does_not_duplicate_terminal_state_outside_its_event(self):
        record = valid_record()
        record["terminalState"] = "COMPLETED"
        self.assertFalse(self.validator.is_valid(record))


if __name__ == "__main__":
    unittest.main(verbosity=2)

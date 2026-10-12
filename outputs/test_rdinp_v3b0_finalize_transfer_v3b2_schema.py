#!/usr/bin/env python3
"""Schema contract tests for the unfrozen v3b2 finalize-transfer candidate."""
import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
SCHEMA_PATH = HERE / "rdinp-v3b0-finalize-transfer-v3b2.schema.json"
BASE = {
    "protocol": "6G-RDINP",
    "version": "clock-implementation-qualification-v3b2",
    "studyRunId": "run1",
    "trialId": "trial1",
    "probeId": "probe1",
    "transferId": "0123456789abcdef0123456789abcdef",
    "copyOrdinal": 1,
}
SAMPLE = {
    "sequence": 1,
    "attempt": 1,
    "clientSendWallNs": "1",
    "clientSendMonotonicNs": "2",
    "serverReceiveWallNs": "3",
    "serverReceiveMonotonicNs": "4",
    "serverSendWallNs": "5",
    "serverSendMonotonicNs": "6",
    "clientReceiveWallNs": "7",
    "clientReceiveMonotonicNs": "8",
    "requestPayloadSha256": "a" * 64,
    "responsePayloadSha256": "b" * 64,
}


def message(message_type, response=False, **fields):
    result = dict(BASE)
    result["type"] = message_type
    if response:
        result["causedByRequestCopyOrdinal"] = 1
    result.update(fields)
    return result


class SchemaDefinitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema)

    def test_schema_is_valid_draft_2020_12_and_message_objects_are_closed(self):
        begin = message(
            "B0_FINALIZE_BEGIN",
            challengeNonce="c" * 64,
            clientBootId="boot1",
            expectedSampleCount=25,
            sampleTranscriptSha256="d" * 64,
            issuedClientWallNs="1",
            issuedClientMonotonicNs="2",
        )
        self.assertTrue(self.validator.is_valid(begin))
        self.assertFalse(self.validator.is_valid(dict(begin, unknownField=True)))

    def test_all_ten_message_types_have_schema_vectors(self):
        vectors = [
            message("B0_FINALIZE_BEGIN", challengeNonce="c" * 64, clientBootId="boot1", expectedSampleCount=25, sampleTranscriptSha256="d" * 64, issuedClientWallNs="1", issuedClientMonotonicNs="2"),
            message("B0_FINALIZE_BEGIN_ACK", True, accepted=True, reasonCode="ACCEPTED", expectedSampleCount=25),
            message("B0_FINALIZE_SAMPLE", sampleIndex=1, sample=SAMPLE),
            message("B0_FINALIZE_SAMPLE_ACK", True, accepted=True, reasonCode="ACCEPTED", sampleIndex=1),
            message("B0_FINALIZE_COMMIT", expectedSampleCount=25, sampleTranscriptSha256="d" * 64),
            message("B0_FINALIZE_COMMIT_ACK", True, accepted=False, reasonCode="MISSING_SAMPLES", missingSampleIndexes=[2]),
            message("B0_CERTIFICATE_GET", certificateSha256="e" * 64, chunkIndex=0),
            message("B0_CERTIFICATE_CHUNK", True, certificateSha256="e" * 64, chunkIndex=0, chunkCount=1, chunkDataBase64="YWJj"),
            message("B0_FINALIZE_ABORT", failedPhase="SAMPLE_BATCH", reasonCode="PHASE_DEADLINE", failureDigest="f" * 64),
            message("B0_FINALIZE_ABORT_ACK", True, accepted=True, reasonCode="ABORTED", terminalState="ABORTED", stateDigest="0" * 64),
            message("B0_FINALIZE_ABORT_ACK", True, accepted=False, reasonCode="ALREADY_ABORTED", terminalState="ABORTED", stateDigest="0" * 64),
        ]
        for vector in vectors:
            with self.subTest(type=vector["type"]):
                self.assertTrue(self.validator.is_valid(vector), list(self.validator.iter_errors(vector)))

    def test_copy_ordinal_is_bounded_and_shared_terminal_status_is_consistent(self):
        valid_abort = message("B0_FINALIZE_ABORT_ACK", True, accepted=True, reasonCode="ABORTED", terminalState="ABORTED", stateDigest="0" * 64)
        self.assertFalse(self.validator.is_valid(dict(valid_abort, terminalState="COMMITTED")))
        self.assertFalse(self.validator.is_valid(dict(valid_abort, copyOrdinal=4)))
        self.assertTrue(self.validator.is_valid(dict(valid_abort, copyOrdinal=3)))

    def test_commit_success_requires_certificate_and_failure_forbids_it(self):
        success = message("B0_FINALIZE_COMMIT_ACK", True, accepted=True, reasonCode="CANDIDATE_READY", missingSampleIndexes=[], certificateId="cert1", certificateSha256="e" * 64, certificatePayloadBytes=1000, certificateChunkBytes=384, certificateChunkCount=3)
        self.assertTrue(self.validator.is_valid(success))
        self.assertFalse(self.validator.is_valid(dict(success, accepted=False)))
        self.assertFalse(self.validator.is_valid(dict(success, certificateChunkCount=172)))

    def test_certificate_chunk_success_and_error_are_distinct_closed_shapes(self):
        success = message("B0_CERTIFICATE_CHUNK", True,
                          certificateSha256="e" * 64, chunkIndex=0,
                          chunkCount=1, chunkDataBase64="YWJj")
        failure = message("B0_CERTIFICATE_CHUNK", True,
                          certificateSha256="e" * 64, chunkIndex=0,
                          errorCode="TRANSFER_NOT_OPEN")
        self.assertTrue(self.validator.is_valid(success))
        self.assertTrue(self.validator.is_valid(failure))
        self.assertFalse(self.validator.is_valid(dict(failure, chunkDataBase64="YWJj", chunkCount=1)))
        self.assertFalse(self.validator.is_valid(dict(success, errorCode="TRANSFER_NOT_OPEN")))

    def test_sample_ack_acceptance_matches_reason_code(self):
        accepted = message("B0_FINALIZE_SAMPLE_ACK", True,
                           accepted=True, reasonCode="IDENTICAL_REPLAY", sampleIndex=1)
        rejected = message("B0_FINALIZE_SAMPLE_ACK", True,
                           accepted=False, reasonCode="SAMPLE_COLLISION", sampleIndex=1)
        self.assertTrue(self.validator.is_valid(accepted))
        self.assertTrue(self.validator.is_valid(rejected))
        self.assertFalse(self.validator.is_valid(dict(accepted, reasonCode="SAMPLE_COLLISION")))
        self.assertFalse(self.validator.is_valid(dict(rejected, reasonCode="ACCEPTED")))

    def test_abort_ack_reason_code_binds_exact_terminal_state(self):
        pairs = {
            "COMMITTED_TOO_LATE": "COMMITTED",
            "ALREADY_ABORTED": "ABORTED",
            "ALREADY_REJECTED": "REJECTED",
            "TRANSFER_EXPIRED": "EXPIRED",
            "UNKNOWN_TRANSFER": "UNKNOWN",
        }
        for reason, state in pairs.items():
            valid = message("B0_FINALIZE_ABORT_ACK", True, accepted=False,
                            reasonCode=reason, terminalState=state, stateDigest="0" * 64)
            invalid_state = "ABORTED" if state != "ABORTED" else "COMMITTED"
            invalid = dict(valid, terminalState=invalid_state)
            with self.subTest(reason=reason):
                self.assertTrue(self.validator.is_valid(valid))
                self.assertFalse(self.validator.is_valid(invalid))


if __name__ == "__main__":
    unittest.main(verbosity=2)

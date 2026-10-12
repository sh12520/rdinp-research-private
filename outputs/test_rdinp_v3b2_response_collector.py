#!/usr/bin/env python3
"""Offline acceptance tests for one-of-three v3b2 response collection."""
import copy
import unittest

from rdinp_v3b2_datagram_endpoint import load_wire_validator
from rdinp_v3b2_finalize_transfer_reference import canonical_json_bytes, encode_wire_response
from rdinp_v3b2_response_collector import LogicalResponseCollector, response_validation_error
from analyze_rdinp_v3b2_finalize_transfer_burst_deadline_model import legal_loss_words


def begin_request():
    return {
        "protocol": "6G-RDINP",
        "version": "clock-implementation-qualification-v3b2",
        "type": "B0_FINALIZE_BEGIN",
        "studyRunId": "run1",
        "trialId": "trial1",
        "probeId": "probe1",
        "transferId": "1" * 32,
        "copyOrdinal": 1,
        "challengeNonce": "c" * 64,
        "clientBootId": "client-boot-1",
        "expectedSampleCount": 25,
        "sampleTranscriptSha256": "d" * 64,
        "issuedClientWallNs": "9000",
        "issuedClientMonotonicNs": "9100",
    }


def begin_ack(request, accepted=True, response_copy=1, caused_by=3):
    outcome = {
        "accepted": accepted,
        "reasonCode": "ACCEPTED" if accepted else "RESOURCE_LIMIT",
        "expectedSampleCount": 25,
    }
    return canonical_json_bytes(encode_wire_response(
        request, "B0_FINALIZE_BEGIN_ACK", outcome,
        ack_copy_ordinal=response_copy,
        caused_by_request_copy_ordinal=caused_by,
    ))


def sample_request():
    sample = {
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
    request = dict(begin_request(), type="B0_FINALIZE_SAMPLE", sampleIndex=1, sample=sample)
    for field in ("challengeNonce", "clientBootId", "expectedSampleCount",
                  "sampleTranscriptSha256", "issuedClientWallNs", "issuedClientMonotonicNs"):
        request.pop(field)
    return request


class LogicalResponseCollectorTests(unittest.TestCase):
    def setUp(self):
        self.request = begin_request()
        self.validator = load_wire_validator()
        self.collector = LogicalResponseCollector(self.request, self.validator)

    def test_one_valid_ack_copy_completes_without_waiting_for_three(self):
        result = self.collector.process_datagram(begin_ack(self.request, response_copy=2, caused_by=3))
        self.assertEqual(result["status"], "LOGICAL_RESPONSE_OBSERVED")
        self.assertTrue(self.collector.complete)
        self.assertEqual(self.collector.seen_copy_ordinals, (2,))
        self.assertEqual(self.collector.accepted_response["causedByRequestCopyOrdinal"], 3)

    def test_runtime_collector_completes_for_every_legal_b2_response_loss_word(self):
        words = legal_loss_words(3, 2)
        self.assertEqual(len(words), 7)
        for word in words:
            collector = LogicalResponseCollector(self.request, self.validator)
            for ordinal, marker in enumerate(word, 1):
                if marker == "D":
                    collector.process_datagram(begin_ack(
                        self.request, response_copy=ordinal, caused_by=3))
            self.assertTrue(collector.complete, "collector failed for legal loss word %r" % word)

    def test_additional_physical_copies_are_deduplicated(self):
        first = self.collector.process_datagram(begin_ack(self.request, response_copy=1))
        self.assertEqual(first["status"], "LOGICAL_RESPONSE_OBSERVED")
        for ordinal in (2, 3):
            result = self.collector.process_datagram(begin_ack(self.request, response_copy=ordinal))
            self.assertEqual(result["status"], "DUPLICATE_RESPONSE_COPY")
        self.assertEqual(self.collector.seen_copy_ordinals, (1, 2, 3))
        self.assertTrue(self.collector.complete)

    def test_semantically_conflicting_valid_copy_invalidates_collector(self):
        self.assertEqual(self.collector.process_datagram(begin_ack(self.request))["status"],
                         "LOGICAL_RESPONSE_OBSERVED")
        result = self.collector.process_datagram(begin_ack(
            self.request, accepted=False, response_copy=2))
        self.assertEqual(result["status"], "CONFLICTING_COPY")
        self.assertTrue(self.collector.conflicted)
        self.assertFalse(self.collector.complete)

    def test_wrong_operation_identity_is_not_counted(self):
        payload = canonical_json_bytes({
            "protocol": self.request["protocol"],
            "version": self.request["version"],
            "type": "B0_FINALIZE_BEGIN_ACK",
            "studyRunId": self.request["studyRunId"],
            "trialId": self.request["trialId"],
            "probeId": self.request["probeId"],
            "transferId": "2" * 32,
            "copyOrdinal": 1,
            "causedByRequestCopyOrdinal": 1,
            "accepted": True,
            "reasonCode": "ACCEPTED",
            "expectedSampleCount": 25,
        })
        result = self.collector.process_datagram(payload)
        self.assertEqual(result["status"], "NOT_FOR_OPERATION")
        self.assertFalse(self.collector.complete)

    def test_sample_index_and_certificate_chunk_index_are_bound(self):
        sample = sample_request()
        sample_collector = LogicalResponseCollector(sample, self.validator)
        sample_ack = encode_wire_response(
            sample, "B0_FINALIZE_SAMPLE_ACK",
            {"accepted": True, "reasonCode": "ACCEPTED", "sampleIndex": 2},
            ack_copy_ordinal=1, caused_by_request_copy_ordinal=1,
        )
        self.assertEqual(
            sample_collector.process_datagram(canonical_json_bytes(sample_ack))["status"],
            "NOT_FOR_OPERATION",
        )
        self.assertFalse(sample_collector.complete)

        get_chunk = dict(begin_request(), type="B0_CERTIFICATE_GET",
                         certificateSha256="e" * 64, chunkIndex=0)
        for field in ("challengeNonce", "clientBootId", "expectedSampleCount",
                      "sampleTranscriptSha256", "issuedClientWallNs", "issuedClientMonotonicNs"):
            get_chunk.pop(field)
        chunk_collector = LogicalResponseCollector(get_chunk, self.validator)
        chunk_response = encode_wire_response(
            get_chunk, "B0_CERTIFICATE_CHUNK",
            {"accepted": True, "reasonCode": "CHUNK_READY",
             "certificateSha256": get_chunk["certificateSha256"],
             "chunkIndex": 1, "chunkCount": 2, "chunkDataBase64": "eA=="},
            ack_copy_ordinal=3, caused_by_request_copy_ordinal=2,
        )
        self.assertEqual(
            chunk_collector.process_datagram(canonical_json_bytes(chunk_response))["status"],
            "NOT_FOR_OPERATION",
        )
        self.assertFalse(chunk_collector.complete)

    def test_noncanonical_and_oversized_responses_are_dropped(self):
        valid = begin_ack(self.request)
        self.assertEqual(self.collector.process_datagram(valid + b" ")["reason"],
                         "NONCANONICAL_JSON")
        self.assertEqual(self.collector.process_datagram(b"x" * 1001)["reason"],
                         "DATAGRAM_TOO_LARGE")
        self.assertFalse(self.collector.complete)

    def test_schema_invalid_response_is_not_counted(self):
        invalid = {
            "protocol": self.request["protocol"],
            "version": self.request["version"],
            "type": "B0_FINALIZE_BEGIN_ACK",
            "studyRunId": self.request["studyRunId"],
            "trialId": self.request["trialId"],
            "probeId": self.request["probeId"],
            "transferId": self.request["transferId"],
            "copyOrdinal": 1,
            "causedByRequestCopyOrdinal": 1,
            "accepted": True,
            "reasonCode": "RESOURCE_LIMIT",
            "expectedSampleCount": 25,
        }
        result = self.collector.process_datagram(canonical_json_bytes(invalid))
        self.assertTrue(result["reason"].startswith("SCHEMA_INVALID:"))
        self.assertFalse(self.collector.complete)

    def test_fast_response_validator_matches_full_schema_on_branch_and_boundary_corpus(self):
        common = {
            "protocol": self.request["protocol"],
            "version": self.request["version"],
            "studyRunId": self.request["studyRunId"],
            "trialId": self.request["trialId"],
            "probeId": self.request["probeId"],
            "transferId": self.request["transferId"],
            "copyOrdinal": 1,
            "causedByRequestCopyOrdinal": 2,
        }

        def message(message_type, **body):
            return dict(common, type=message_type, **body)

        responses = [
            message("B0_FINALIZE_BEGIN_ACK", accepted=True, reasonCode="ACCEPTED",
                    expectedSampleCount=25),
            message("B0_FINALIZE_BEGIN_ACK", accepted=False, reasonCode="RESOURCE_LIMIT",
                    expectedSampleCount=25),
            message("B0_FINALIZE_SAMPLE_ACK", accepted=True, reasonCode="ACCEPTED",
                    sampleIndex=1),
            message("B0_FINALIZE_SAMPLE_ACK", accepted=False, reasonCode="SAMPLE_COLLISION",
                    sampleIndex=1),
            message("B0_FINALIZE_COMMIT_ACK", accepted=True, reasonCode="CANDIDATE_READY",
                    missingSampleIndexes=[], certificateId="sha256:" + "a" * 64,
                    certificateSha256="a" * 64, certificatePayloadBytes=65536,
                    certificateChunkBytes=384, certificateChunkCount=171),
            message("B0_FINALIZE_COMMIT_ACK", accepted=False, reasonCode="MISSING_SAMPLES",
                    missingSampleIndexes=[1, 25]),
            message("B0_CERTIFICATE_CHUNK", certificateSha256="a" * 64, chunkIndex=0,
                    chunkCount=171, chunkDataBase64="eA=="),
            message("B0_CERTIFICATE_CHUNK", certificateSha256="a" * 64, chunkIndex=0,
                    errorCode="TRANSFER_NOT_OPEN"),
            message("B0_FINALIZE_ABORT_ACK", accepted=True, reasonCode="ABORTED",
                    terminalState="ABORTED", stateDigest="b" * 64),
            message("B0_FINALIZE_ABORT_ACK", accepted=False, reasonCode="COMMITTED_TOO_LATE",
                    terminalState="COMMITTED", stateDigest="b" * 64),
        ]
        cases = [copy.deepcopy(item) for item in responses]
        for response in responses:
            for field in response:
                candidate = copy.deepcopy(response)
                candidate[field] = None
                cases.append(candidate)
                candidate = copy.deepcopy(response)
                del candidate[field]
                cases.append(candidate)
            candidate = copy.deepcopy(response)
            candidate["unregisteredField"] = True
            cases.append(candidate)
        extra_mutations = [
            (0, "accepted", 1), (0, "reasonCode", "RESOURCE_LIMIT"),
            (1, "accepted", True), (1, "reasonCode", "ACCEPTED"),
            (2, "sampleIndex", 0), (2, "sampleIndex", 26),
            (3, "sampleIndex", True), (4, "missingSampleIndexes", [1, 1]),
            (4, "certificateChunkCount", 172), (4, "certificateId", "bad"),
            (5, "certificateSha256", "A" * 64), (5, "certificateChunkCount", 1),
            (6, "chunkIndex", 171), (6, "chunkDataBase64", "***="),
            (7, "errorCode", "UNKNOWN"), (8, "terminalState", "COMMITTED"),
            (9, "reasonCode", "ALREADY_ABORTED"), (9, "terminalState", "UNKNOWN"),
        ]
        for index, field, value in extra_mutations:
            candidate = copy.deepcopy(responses[index])
            candidate[field] = value
            cases.append(candidate)

        mismatches = []
        for index, candidate in enumerate(cases):
            full_schema_accepts = self.validator.is_valid(candidate)
            fast_accepts = response_validation_error(candidate) is None
            if full_schema_accepts != fast_accepts:
                mismatches.append((index, full_schema_accepts, fast_accepts, candidate))
        self.assertGreater(len(cases), 200)
        self.assertEqual(mismatches, [])


if __name__ == "__main__":
    unittest.main()

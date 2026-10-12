#!/usr/bin/env python3
"""Offline wire-boundary tests for the v3b2 datagram endpoint adapter."""
import base64
import hashlib
import json
import unittest

from jsonschema import ValidationError

from rdinp_v3b2_datagram_endpoint import DatagramEndpoint
from rdinp_v3b2_datagram_endpoint import request_validation_error
from rdinp_v3b2_finalize_transfer_reference import (
    TransferLedger,
    canonical_json_bytes,
    sample_transcript_digest,
)


TRANSFER_ID = "1" * 32
CERTIFICATE = b'{"candidate":true,"blob":"' + (b"x" * 800) + b'"}'


def make_samples():
    samples = []
    for sequence in range(1, 26):
        samples.append({
            "sequence": sequence,
            "attempt": 1,
            "clientSendWallNs": str(1000 + sequence),
            "clientSendMonotonicNs": str(2000 + sequence),
            "serverReceiveWallNs": str(3000 + sequence),
            "serverReceiveMonotonicNs": str(4000 + sequence),
            "serverSendWallNs": str(5000 + sequence),
            "serverSendMonotonicNs": str(6000 + sequence),
            "clientReceiveWallNs": str(7000 + sequence),
            "clientReceiveMonotonicNs": str(8000 + sequence),
            "requestPayloadSha256": "a" * 64,
            "responsePayloadSha256": "b" * 64,
        })
    return samples


def base_message(message_type, copy_ordinal=1):
    return {
        "protocol": "6G-RDINP",
        "version": "clock-implementation-qualification-v3b2",
        "type": message_type,
        "studyRunId": "run1",
        "trialId": "trial1",
        "probeId": "probe1",
        "transferId": TRANSFER_ID,
        "copyOrdinal": copy_ordinal,
    }


class DatagramEndpointTests(unittest.TestCase):
    def setUp(self):
        self.samples = make_samples()
        self.transcript_sha = sample_transcript_digest(self.samples)
        ledger = TransferLedger(
            lease_duration_ns=5_000_000_000,
            certificate_builder=lambda transfer, samples, digest: CERTIFICATE,
            semantic_validator=lambda samples: len(samples) == 25,
        )
        self.endpoint = DatagramEndpoint(ledger)

    def make_begin(self, copy_ordinal=1):
        message = base_message("B0_FINALIZE_BEGIN", copy_ordinal)
        message.update({
            "challengeNonce": "c" * 64,
            "clientBootId": "client-boot-1",
            "expectedSampleCount": 25,
            "sampleTranscriptSha256": self.transcript_sha,
            "issuedClientWallNs": "9000",
            "issuedClientMonotonicNs": "9100",
        })
        return message

    def send_triplicate(self, message, now_ns):
        responses = []
        for ordinal in (1, 2, 3):
            copy = dict(message)
            copy["copyOrdinal"] = ordinal
            result = self.endpoint.process_datagram(canonical_json_bytes(copy), now_ns)
            if ordinal == 1:
                self.assertEqual(result["status"], "RESPONDED")
                self.assertEqual(len(result["responsePayloads"]), 3)
            else:
                self.assertEqual(result["status"], "DUPLICATE_SUPPRESSED")
                self.assertEqual(result["responsePayloads"], ())
            responses.extend(result["responsePayloads"])
        return responses

    def assert_response_group(self, payloads, request_copy=1):
        self.assertEqual(len(payloads), 3)
        decoded = []
        for ordinal, payload in enumerate(payloads, 1):
            self.assertLessEqual(len(payload), 1000)
            message = json.loads(payload.decode("utf-8"))
            self.endpoint.full_validator.validate(message)
            self.assertEqual(canonical_json_bytes(message), payload)
            self.assertEqual(message["copyOrdinal"], ordinal)
            self.assertEqual(message["causedByRequestCopyOrdinal"], request_copy)
            decoded.append(message)
        return decoded

    def valid_request_corpus(self):
        begin = self.make_begin()
        sample = base_message("B0_FINALIZE_SAMPLE")
        sample.update({"sampleIndex": 1, "sample": self.samples[0]})
        commit = base_message("B0_FINALIZE_COMMIT")
        commit.update({"expectedSampleCount": 25,
                       "sampleTranscriptSha256": self.transcript_sha})
        get_chunk = base_message("B0_CERTIFICATE_GET")
        get_chunk.update({"certificateSha256": "e" * 64, "chunkIndex": 0})
        abort = base_message("B0_FINALIZE_ABORT")
        abort.update({"failedPhase": "COMMIT", "reasonCode": "PHASE_DEADLINE",
                      "failureDigest": "f" * 64})
        return {"begin": begin, "sample": sample, "commit": commit,
                "get_chunk": get_chunk, "abort": abort}

    def test_full_transfer_is_canonical_bounded_and_deduplicates_copy_groups(self):
        requests = 0
        responses = 0

        begin_responses = self.send_triplicate(self.make_begin(), 100)
        requests += 3
        responses += len(begin_responses)
        begin_acks = self.assert_response_group(begin_responses)
        self.assertEqual(begin_acks[0]["type"], "B0_FINALIZE_BEGIN_ACK")

        for index, sample in enumerate(self.samples, 1):
            request = base_message("B0_FINALIZE_SAMPLE")
            request.update({"sampleIndex": index, "sample": sample})
            sample_responses = self.send_triplicate(request, 100 + index)
            requests += 3
            responses += len(sample_responses)
            sample_acks = self.assert_response_group(sample_responses)
            self.assertEqual(sample_acks[0]["type"], "B0_FINALIZE_SAMPLE_ACK")
            self.assertEqual(sample_acks[0]["sampleIndex"], index)

        commit = base_message("B0_FINALIZE_COMMIT")
        commit.update({"expectedSampleCount": 25,
                       "sampleTranscriptSha256": self.transcript_sha})
        commit_responses = self.send_triplicate(commit, 200)
        requests += 3
        responses += len(commit_responses)
        commit_acks = self.assert_response_group(commit_responses)
        commit_ack = commit_acks[0]
        self.assertEqual(commit_ack["type"], "B0_FINALIZE_COMMIT_ACK")
        self.assertTrue(commit_ack["accepted"])
        self.assertEqual(commit_ack["certificateChunkCount"], 3)

        chunks = []
        for index in range(commit_ack["certificateChunkCount"]):
            request = base_message("B0_CERTIFICATE_GET")
            chunk_index = float(index) if index == 0 else index
            request.update({"certificateSha256": commit_ack["certificateSha256"],
                            "chunkIndex": chunk_index})
            chunk_responses = self.send_triplicate(request, 300 + index)
            requests += 3
            responses += len(chunk_responses)
            chunk_acks = self.assert_response_group(chunk_responses)
            self.assertEqual(chunk_acks[0]["type"], "B0_CERTIFICATE_CHUNK")
            chunks.append(base64.b64decode(chunk_acks[0]["chunkDataBase64"], validate=True))

        assembled = b"".join(chunks)
        self.assertEqual(assembled, CERTIFICATE)
        self.assertEqual(hashlib.sha256(assembled).hexdigest(), commit_ack["certificateSha256"])
        self.assertEqual(requests, 90)
        self.assertEqual(responses, 90)
        self.assertEqual(len(self.endpoint._handled_digests), 30)

    def test_oversized_payload_is_dropped_before_json_or_state_mutation(self):
        result = self.endpoint.process_datagram(b"x" * 1001, 100)
        self.assertEqual(result["status"], "DROPPED")
        self.assertEqual(result["reason"], "DATAGRAM_TOO_LARGE")
        self.assertEqual(self.endpoint.ledger.transfers, {})

    def test_noncanonical_json_and_duplicate_keys_are_dropped(self):
        valid = canonical_json_bytes(self.make_begin())
        result = self.endpoint.process_datagram(valid + b" ", 100)
        self.assertEqual(result["reason"], "NONCANONICAL_JSON")
        result = self.endpoint.process_datagram(b'{"x":1,"x":1}', 100)
        self.assertEqual(result["reason"], "NONCANONICAL_JSON")
        self.assertEqual(self.endpoint.ledger.transfers, {})

    def test_schema_invalid_request_does_not_mutate_ledger(self):
        invalid = self.make_begin()
        del invalid["expectedSampleCount"]
        result = self.endpoint.process_datagram(canonical_json_bytes(invalid), 100)
        self.assertTrue(result["reason"].startswith("SCHEMA_INVALID:"))
        self.assertEqual(self.endpoint.ledger.transfers, {})

    def test_fast_request_validator_matches_full_schema_on_valid_and_negative_corpus(self):
        valid = self.valid_request_corpus()
        cases = list(valid.items())
        mutations = [
            ("begin", "protocol", "not-rdinp"),
            ("begin", "version", "v0"),
            ("begin", "copyOrdinal", True),
            ("begin", "copyOrdinal", 4),
            ("begin", "studyRunId", "非法"),
            ("begin", "trialId", "t" * 33),
            ("begin", "transferId", "g" * 32),
            ("begin", "challengeNonce", "A" * 64),
            ("begin", "expectedSampleCount", True),
            ("begin", "issuedClientWallNs", "1x"),
            ("sample", "sampleIndex", 0),
            ("sample", "sampleIndex", True),
            ("sample", "sample.sequence", True),
            ("sample", "sample.attempt", 10),
            ("sample", "sample.clientSendWallNs", ""),
            ("sample", "sample.requestPayloadSha256", "A" * 64),
            ("commit", "expectedSampleCount", 24),
            ("commit", "sampleTranscriptSha256", "z" * 64),
            ("get_chunk", "chunkIndex", 171),
            ("get_chunk", "certificateSha256", "z" * 64),
            ("abort", "failedPhase", "UNKNOWN"),
            ("abort", "reasonCode", {"not": "hashable"}),
            ("abort", "failureDigest", "short"),
        ]
        for kind, field, value in mutations:
            mutated = dict(valid[kind])
            if "." in field:
                parent, child = field.split(".", 1)
                mutated[parent] = dict(mutated[parent])
                mutated[parent][child] = value
            else:
                mutated[field] = value
            cases.append((kind + "/" + field, mutated))
        cases.extend((
            ("begin/missing-required", {k: v for k, v in valid["begin"].items()
                                        if k != "expectedSampleCount"}),
            ("sample/extra-nested", dict(valid["sample"], sample=dict(
                valid["sample"]["sample"], unexpected=True))),
            ("commit/extra-root", dict(valid["commit"], unexpected=True)),
            ("get/wrong-type", dict(valid["get_chunk"], type="B0_FINALIZE_BEGIN")),
        ))
        integral_float_cases = [
            ("begin/integer-float-count", "begin", "expectedSampleCount", 25.0),
            ("begin/integer-float-copy", "begin", "copyOrdinal", 1.0),
            ("sample/integer-float-index", "sample", "sampleIndex", 1.0),
            ("sample/integer-float-sequence", "sample", "sample.sequence", 1.0),
            ("sample/integer-float-attempt", "sample", "sample.attempt", 1.0),
            ("commit/integer-float-count", "commit", "expectedSampleCount", 25.0),
            ("get/integer-float-index", "get_chunk", "chunkIndex", 0.0),
        ]
        for label, kind, field, value in integral_float_cases:
            mutated = dict(valid[kind])
            if "." in field:
                parent, child = field.split(".", 1)
                mutated[parent] = dict(mutated[parent])
                mutated[parent][child] = value
            else:
                mutated[field] = value
            cases.append((label, mutated))
        for label, message in cases:
            with self.subTest(case=label):
                try:
                    self.endpoint.full_validator.validate(message)
                    schema_valid = True
                except ValidationError:
                    schema_valid = False
                fast_valid = request_validation_error(message) is None
                self.assertEqual(fast_valid, schema_valid)

    def test_fast_request_validator_matches_schema_boundary_mutation_matrix(self):
        candidates = (
            None, True, False, 0, -1, 1.0, 25.0, 171.0, 1.5,
            "", "x" * 65, "A" * 64, "1\n", [], {},
        )
        comparisons = 0
        for kind, original in self.valid_request_corpus().items():
            for field in tuple(original):
                for value in candidates:
                    mutated = dict(original)
                    mutated[field] = value
                    try:
                        self.endpoint.full_validator.validate(mutated)
                        schema_valid = True
                    except ValidationError:
                        schema_valid = False
                    fast_valid = request_validation_error(mutated) is None
                    self.assertEqual(fast_valid, schema_valid,
                                     "%s.%s=%r" % (kind, field, value))
                    comparisons += 1
            if kind == "sample":
                for field in tuple(original["sample"]):
                    for value in candidates:
                        mutated = dict(original)
                        mutated["sample"] = dict(original["sample"])
                        mutated["sample"][field] = value
                        try:
                            self.endpoint.full_validator.validate(mutated)
                            schema_valid = True
                        except ValidationError:
                            schema_valid = False
                        fast_valid = request_validation_error(mutated) is None
                        self.assertEqual(fast_valid, schema_valid,
                                         "%s.sample.%s=%r" % (kind, field, value))
                        comparisons += 1
        self.assertGreaterEqual(comparisons, 400)

    def test_integral_json_numbers_are_accepted_and_copy_ordinal_is_normalized(self):
        begin = self.make_begin(copy_ordinal=1.0)
        begin["expectedSampleCount"] = 25.0
        result = self.endpoint.process_datagram(canonical_json_bytes(begin), 100)
        self.assertEqual(result["status"], "RESPONDED")
        acks = self.assert_response_group(result["responsePayloads"], request_copy=1)
        self.assertIs(type(acks[0]["causedByRequestCopyOrdinal"]), int)

        sample = base_message("B0_FINALIZE_SAMPLE", copy_ordinal=1.0)
        sample.update({"sampleIndex": 1.0, "sample": dict(self.samples[0], sequence=1.0, attempt=1.0)})
        sample_result = self.endpoint.process_datagram(canonical_json_bytes(sample), 101)
        self.assertEqual(sample_result["status"], "RESPONDED")
        self.assertTrue(json.loads(sample_result["responsePayloads"][0].decode("utf-8"))["accepted"])

    def test_first_arriving_copy_controls_ack_causality(self):
        first = self.endpoint.process_datagram(
            canonical_json_bytes(self.make_begin(copy_ordinal=3)), 100)
        self.assertEqual(first["status"], "RESPONDED")
        acks = self.assert_response_group(first["responsePayloads"], request_copy=3)
        self.assertEqual([ack["causedByRequestCopyOrdinal"] for ack in acks], [3, 3, 3])
        for ordinal in (1, 2):
            replay = self.endpoint.process_datagram(
                canonical_json_bytes(self.make_begin(copy_ordinal=ordinal)), 101 + ordinal)
            self.assertEqual(replay["status"], "DUPLICATE_SUPPRESSED")
            self.assertEqual(replay["responsePayloads"], ())

    def test_valid_response_type_received_as_input_is_not_dispatched(self):
        begin_payloads = self.send_triplicate(self.make_begin(), 100)
        result = self.endpoint.process_datagram(begin_payloads[0], 101)
        self.assertEqual(result["reason"], "NOT_A_REQUEST_MESSAGE")
        self.assertEqual(len(self.endpoint.ledger.transfers), 1)

    def test_abort_ack_group_reports_terminal_state(self):
        begin_payloads = self.send_triplicate(self.make_begin(), 100)
        self.assert_response_group(begin_payloads)
        abort = base_message("B0_FINALIZE_ABORT")
        abort.update({"failedPhase": "SAMPLE_BATCH",
                     "reasonCode": "LOCAL_RESOURCE_ADMISSION_FAILED",
                     "failureDigest": "d" * 64})
        responses = self.send_triplicate(abort, 101)
        acks = self.assert_response_group(responses)
        self.assertEqual(acks[0]["type"], "B0_FINALIZE_ABORT_ACK")
        self.assertTrue(acks[0]["accepted"])
        self.assertEqual(acks[0]["terminalState"], "ABORTED")

    def test_request_dedup_capacity_fails_closed_without_sample_mutation(self):
        ledger = TransferLedger(lease_duration_ns=5_000_000_000)
        endpoint = DatagramEndpoint(ledger, max_cached_request_digests=1)
        endpoint.process_datagram(canonical_json_bytes(self.make_begin()), 100)
        sample_request = base_message("B0_FINALIZE_SAMPLE")
        sample_request.update({"sampleIndex": 1, "sample": self.samples[0]})
        result = endpoint.process_datagram(canonical_json_bytes(sample_request), 101)
        self.assertEqual(result["reason"], "REQUEST_DEDUP_CAPACITY_EXHAUSTED")
        self.assertEqual(ledger.snapshot(TRANSFER_ID, 101)["sampleCount"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

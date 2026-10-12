#!/usr/bin/env python3
"""Socketless end-to-end v3b2 transfer under legal request/response losses."""
import base64
import unittest

from rdinp_v3b2_datagram_endpoint import DatagramEndpoint, load_wire_validator
from rdinp_v3b2_finalize_transfer_reference import (
    TransferLedger,
    canonical_json_bytes,
    sample_transcript_digest,
    sha256_hex,
)
from rdinp_v3b2_response_collector import LogicalResponseCollector


MAX_CERTIFICATE = bytes(byte % 256 for byte in range(65536))
REQUEST_LOSS_WORD = "LDD"  # delivered, then a duplicate delivered; ends on D
RESPONSE_LOSS_WORD = "LDL"  # only response copy 2 delivered; boundary run is L,L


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


class SocketlessBurstFlowTests(unittest.TestCase):
    def test_maximum_certificate_transfer_completes_with_one_ack_copy_per_operation(self):
        samples = make_samples()
        transcript_digest = sample_transcript_digest(samples)
        ledger = TransferLedger(
            lease_duration_ns=5_000_000_000,
            certificate_builder=lambda transfer, submitted, digest: MAX_CERTIFICATE,
            semantic_validator=lambda submitted: len(submitted) == 25,
        )
        endpoint = DatagramEndpoint(ledger)
        validator = load_wire_validator()
        request_offered = 0
        request_dropped = 0
        request_delivered = 0
        response_offered = 0
        response_dropped = 0
        response_delivered = 0
        now_ns = 100

        def base(message_type):
            return {
                "protocol": "6G-RDINP",
                "version": "clock-implementation-qualification-v3b2",
                "type": message_type,
                "studyRunId": "flow-run1",
                "trialId": "flow-trial1",
                "probeId": "flow-probe1",
                "transferId": "1" * 32,
                "copyOrdinal": 1,
            }

        def transact(request):
            nonlocal request_offered, request_dropped, request_delivered
            nonlocal response_offered, response_dropped, response_delivered, now_ns
            collector = LogicalResponseCollector(request, validator)
            response_payloads = None
            for ordinal, marker in enumerate(REQUEST_LOSS_WORD, 1):
                request_offered += 1
                if marker == "L":
                    request_dropped += 1
                    continue
                request_delivered += 1
                datagram = dict(request, copyOrdinal=ordinal)
                result = endpoint.process_datagram(canonical_json_bytes(datagram), now_ns)
                now_ns += 1
                if result["status"] == "RESPONDED":
                    self.assertIsNone(response_payloads)
                    response_payloads = result["responsePayloads"]
                    self.assertEqual(len(response_payloads), 3)
                elif result["status"] == "DUPLICATE_SUPPRESSED":
                    self.assertEqual(result["responsePayloads"], ())
                else:
                    self.fail("unexpected server result: %r" % result)
            self.assertIsNotNone(response_payloads)

            for payload, marker in zip(response_payloads, RESPONSE_LOSS_WORD):
                response_offered += 1
                if marker == "L":
                    response_dropped += 1
                    continue
                response_delivered += 1
                result = collector.process_datagram(payload)
                self.assertEqual(result["status"], "LOGICAL_RESPONSE_OBSERVED")
            self.assertTrue(collector.complete)
            return collector.accepted_response

        begin = base("B0_FINALIZE_BEGIN")
        begin.update({
            "challengeNonce": "c" * 64,
            "clientBootId": "flow-client-boot",
            "expectedSampleCount": 25,
            "sampleTranscriptSha256": transcript_digest,
            "issuedClientWallNs": "9000",
            "issuedClientMonotonicNs": "9100",
        })
        begin_ack = transact(begin)
        self.assertTrue(begin_ack["accepted"])

        for index, sample in enumerate(samples, 1):
            request = base("B0_FINALIZE_SAMPLE")
            request.update({"sampleIndex": index, "sample": sample})
            sample_ack = transact(request)
            self.assertTrue(sample_ack["accepted"])
            self.assertEqual(sample_ack["sampleIndex"], index)

        commit = base("B0_FINALIZE_COMMIT")
        commit.update({"expectedSampleCount": 25,
                       "sampleTranscriptSha256": transcript_digest})
        commit_ack = transact(commit)
        self.assertTrue(commit_ack["accepted"])
        self.assertEqual(commit_ack["certificatePayloadBytes"], 65536)
        self.assertEqual(commit_ack["certificateChunkCount"], 171)

        chunks = []
        for index in range(commit_ack["certificateChunkCount"]):
            request = base("B0_CERTIFICATE_GET")
            request.update({"certificateSha256": commit_ack["certificateSha256"],
                            "chunkIndex": index})
            chunk = transact(request)
            self.assertEqual(chunk["type"], "B0_CERTIFICATE_CHUNK")
            self.assertEqual(chunk["chunkIndex"], index)
            chunks.append(base64.b64decode(chunk["chunkDataBase64"], validate=True))

        certificate = b"".join(chunks)
        self.assertEqual(certificate, MAX_CERTIFICATE)
        self.assertEqual(sha256_hex(certificate), commit_ack["certificateSha256"])
        self.assertEqual(ledger.snapshot("1" * 32, now_ns)["state"], "COMMITTED")

        logical_operations = 1 + 25 + 1 + 171
        self.assertEqual(request_offered, logical_operations * 3)
        self.assertEqual(request_delivered, logical_operations * 2)
        self.assertEqual(request_dropped, logical_operations)
        self.assertEqual(response_offered, logical_operations * 3)
        self.assertEqual(response_delivered, logical_operations)
        self.assertEqual(response_dropped, logical_operations * 2)
        self.assertEqual(request_offered + response_offered, 1188)
        self.assertEqual(len(endpoint._handled_digests), logical_operations)


if __name__ == "__main__":
    unittest.main()

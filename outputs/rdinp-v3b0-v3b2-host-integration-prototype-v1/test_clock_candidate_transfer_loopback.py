#!/usr/bin/env python3
"""Local-only integration of the real V3-B0 candidate builder and v3b2 transfer.

The probe transcript below is deterministic synthetic fixture data with valid
legacy request/response hashes; only the finalize-transfer datagrams traverse
localhost UDP. An in-process relay drops copy ordinals 1 and 2 in both
directions. This is a software integration test, not a cross-host, loss,
timing, PMTU, PCAP, or qualification experiment.
"""
from __future__ import print_function

import base64
import hashlib
import json
import select
import socket
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from clock_math import canonical_bytes, sha256_document
from rdinp_v3b2_finalize_transfer_reference import (
    CHUNK_BYTES,
    MAX_CERTIFICATE_BYTES,
    MAX_CERTIFICATE_CHUNKS,
    TransferLedger,
    canonical_json_bytes as transfer_canonical_json_bytes,
    sample_transcript_digest,
)
from rdinp_v3b2_finalize_client import (
    FinalizeTransferError,
    V3B2FinalizeClient,
)
from rdinp_v3b2_server_router import V3B2FinalizeRouter
from rdinp_v3b2_server_bridge import V3B2LegacyServerBridge
from rdinp_v3b2_datagram_endpoint import (
    DatagramEndpoint,
    MAX_CACHED_REQUEST_DIGESTS,
    load_wire_validator,
    request_validation_error,
)
from rdinp_v3b2_response_collector import response_validation_error
from rdinp_v3b2_udp_phase_client import (
    BoundedUdpPhaseClient,
    PhaseDeadlineError,
    PhaseResponseError,
    CANDIDATE_LOGICAL_OPERATION_INVENTORY,
    FROZEN_V8_LOGICAL_OPERATION_INVENTORY,
    POST_REASSEMBLY_ABORT_RESERVE,
    REQUIRED_MAX_REGISTERED_OPERATIONS,
)


ROOT = Path(__file__).resolve().parent
MAX_WIRE_BYTES = 1000
LOCAL_ONLY_DEADLINE_SECONDS = 10.0
SOCKET_BUFFER_BYTES = 2 * 1024 * 1024
LEGACY_PROTOCOL = "6G-RDINP"
LEGACY_VERSION = "clock-implementation-qualification-v3b0"


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _make_probe_fixture(study_run_id, trial_id, probe_id, nonce):
    """Build internally consistent legacy probe records for issuer binding."""
    base_mono = time.monotonic_ns() - 500000000
    base_wall = time.time_ns() - 500000000
    samples = []
    probe_responses = {}
    for sequence in range(1, 26):
        client_send_mono = base_mono + sequence * 5000000
        client_send_wall = base_wall + sequence * 5000000
        server_receive_mono = client_send_mono + 1000000
        server_send_mono = server_receive_mono + 100000
        client_receive_mono = server_send_mono + 1000000
        server_receive_wall = base_wall + (server_receive_mono - base_mono)
        server_send_wall = base_wall + (server_send_mono - base_mono)
        client_receive_wall = base_wall + (client_receive_mono - base_mono)
        request = {
            "protocol": LEGACY_PROTOCOL,
            "version": LEGACY_VERSION,
            "type": "B0_PROBE_REQUEST",
            "studyRunId": study_run_id,
            "trialId": trial_id,
            "probeId": probe_id,
            "challengeNonce": nonce,
            "sequence": sequence,
            "attempt": 1,
            "clientSendWallNs": str(client_send_wall),
            "clientSendMonotonicNs": str(client_send_mono),
        }
        request_wire = canonical_bytes(request)
        request_digest = _sha(request_wire)
        response = {
            "protocol": LEGACY_PROTOCOL,
            "version": LEGACY_VERSION,
            "type": "B0_PROBE_RESPONSE",
            "studyRunId": study_run_id,
            "trialId": trial_id,
            "probeId": probe_id,
            "challengeNonce": nonce,
            "sequence": sequence,
            "attempt": 1,
            "clientSendWallNs": str(client_send_wall),
            "clientSendMonotonicNs": str(client_send_mono),
            "serverReceiveWallNs": str(server_receive_wall),
            "serverReceiveMonotonicNs": str(server_receive_mono),
            "serverSendWallNs": str(server_send_wall),
            "serverSendMonotonicNs": str(server_send_mono),
            "requestPayloadSha256": request_digest,
        }
        response_wire = canonical_bytes(response)
        sample = {
            "sequence": sequence,
            "attempt": 1,
            "clientSendWallNs": str(client_send_wall),
            "clientSendMonotonicNs": str(client_send_mono),
            "serverReceiveWallNs": str(server_receive_wall),
            "serverReceiveMonotonicNs": str(server_receive_mono),
            "serverSendWallNs": str(server_send_wall),
            "serverSendMonotonicNs": str(server_send_mono),
            "clientReceiveWallNs": str(client_receive_wall),
            "clientReceiveMonotonicNs": str(client_receive_mono),
            "requestPayloadSha256": request_digest,
            "responsePayloadSha256": _sha(response_wire),
        }
        samples.append(sample)
        probe_responses[(sequence, 1)] = {
            "requestDigest": request_digest,
            "request": request,
            "response": response,
            "wire": response_wire,
        }
    return samples, probe_responses


class _LocalUdpServer(threading.Thread):
    def __init__(self, bridge):
        threading.Thread.__init__(self, name="candidate-transfer-loopback-server")
        self.daemon = True
        self.bridge = bridge
        self.router = bridge.router
        self.stop_event = threading.Event()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, SOCKET_BUFFER_BYTES)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, SOCKET_BUFFER_BYTES)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.setblocking(False)
        self.address = self.sock.getsockname()
        self.request_datagrams = 0
        self.response_datagrams = 0
        self.max_request_bytes = 0
        self.max_response_bytes = 0
        self.errors = []
        self.bridge_events = []

    def run(self):
        while not self.stop_event.is_set():
            try:
                readable, _, _ = select.select([self.sock], [], [], 0.05)
                if not readable:
                    continue
                payload, peer = self.sock.recvfrom(65535)
                self.request_datagrams += 1
                self.max_request_bytes = max(self.max_request_bytes, len(payload))
                if len(payload) > MAX_WIRE_BYTES:
                    self.errors.append("oversized-request:%d" % len(payload))
                    continue
                try:
                    message = json.loads(payload.decode("utf-8"))
                except (UnicodeDecodeError, ValueError, TypeError):
                    self.errors.append("server-invalid-json")
                    continue
                def record(event, payload=None, peer=None, **fields):
                    self.bridge_events.append({
                        "event": event,
                        "payloadBytes": len(payload) if payload is not None else None,
                        "peer": peer,
                        **fields
                    })

                result = self.bridge.dispatch(
                    payload, message, peer, self.sock, record, time.monotonic_ns())
                if result is None:
                    self.errors.append("server-unroutable-message")
                    continue
                for response in result["responsePayloads"]:
                    self.max_response_bytes = max(self.max_response_bytes, len(response))
                    if len(response) > MAX_WIRE_BYTES:
                        self.errors.append("oversized-response:%d" % len(response))
                        continue
                    self.response_datagrams += 1
            except Exception as exc:
                if not self.stop_event.is_set():
                    self.errors.append("server:" + repr(exc))
                    return


class _LocalB2Relay(threading.Thread):
    """Test-only deterministic copy filter; never leaves localhost."""
    def __init__(self, server_address):
        threading.Thread.__init__(self, name="candidate-transfer-loopback-relay")
        self.daemon = True
        self.server_address = server_address
        self.stop_event = threading.Event()
        self.client_side = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.client_side.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, SOCKET_BUFFER_BYTES)
        self.client_side.bind(("127.0.0.1", 0))
        self.client_side.setblocking(False)
        self.upstream = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.upstream.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, SOCKET_BUFFER_BYTES)
        self.upstream.bind(("127.0.0.1", 0))
        self.upstream.setblocking(False)
        self.address = self.client_side.getsockname()
        self.client_address = None
        self.drop_ordinals = frozenset((1, 2))
        self.drop_response_types = frozenset()
        self.counts = {"requestIngress": 0, "requestDropped": 0,
                       "requestForwarded": 0, "responseIngress": 0,
                       "responseDropped": 0, "responseForwarded": 0}
        self.max_forwarded_request_bytes = 0
        self.max_forwarded_response_bytes = 0
        self.errors = []

    @staticmethod
    def _decode(payload):
        try:
            value = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, TypeError):
            return None
        return value if isinstance(value, dict) else None

    def run(self):
        while not self.stop_event.is_set():
            try:
                readable, _, _ = select.select(
                    [self.client_side, self.upstream], [], [], 0.05)
                for current in readable:
                    payload, peer = current.recvfrom(65535)
                    message = self._decode(payload)
                    if message is None:
                        self.errors.append("invalid-json")
                        continue
                    if current is self.client_side:
                        self.client_address = peer
                        self.counts["requestIngress"] += 1
                        if message.get("copyOrdinal") in self.drop_ordinals:
                            self.counts["requestDropped"] += 1
                            continue
                        if len(payload) > MAX_WIRE_BYTES:
                            self.errors.append("oversized-forwarded-request")
                            continue
                        self.max_forwarded_request_bytes = max(
                            self.max_forwarded_request_bytes, len(payload))
                        self.upstream.sendto(payload, self.server_address)
                        self.counts["requestForwarded"] += 1
                    else:
                        self.counts["responseIngress"] += 1
                        if (message.get("type") in self.drop_response_types or
                                message.get("copyOrdinal") in self.drop_ordinals):
                            self.counts["responseDropped"] += 1
                            continue
                        if self.client_address is None:
                            self.errors.append("response-before-client")
                            continue
                        if len(payload) > MAX_WIRE_BYTES:
                            self.errors.append("oversized-forwarded-response")
                            continue
                        self.max_forwarded_response_bytes = max(
                            self.max_forwarded_response_bytes, len(payload))
                        self.client_side.sendto(payload, self.client_address)
                        self.counts["responseForwarded"] += 1
            except Exception as exc:
                if not self.stop_event.is_set():
                    self.errors.append("relay:" + repr(exc))
                    return


class MaximumWireShapeTests(unittest.TestCase):
    def test_floating_point_integer_token_is_rejected_before_state_change(self):
        ledger = TransferLedger(lease_duration_ns=5_000_000_000)
        endpoint = DatagramEndpoint(ledger)
        begin = {
            "protocol": LEGACY_PROTOCOL,
            "version": "clock-implementation-qualification-v3b2",
            "type": "B0_FINALIZE_BEGIN",
            "studyRunId": "run-float-test",
            "trialId": "trial-float-test",
            "probeId": "run-float-test:trial-float-test",
            "transferId": "f" * 32,
            "copyOrdinal": 1.0,
            "challengeNonce": "a" * 64,
            "clientBootId": "boot-float-test",
            "expectedSampleCount": 25,
            "sampleTranscriptSha256": "b" * 64,
            "issuedClientWallNs": "1",
            "issuedClientMonotonicNs": "1",
        }
        with self.assertRaisesRegex(TypeError, "floating-point values are forbidden"):
            transfer_canonical_json_bytes({"nested": [1.0]})

        # Simulate a canonical-looking cross-runtime wire encoding. The JSON
        # Schema regards 1.0 as an integer-valued number, but this profile
        # requires an integer token and the receive path must reject it before
        # opening a ledger transfer.
        payload = json.dumps(
            begin, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False).encode("utf-8")
        result = endpoint.process_datagram(payload, now_ns=1)
        self.assertEqual(result["status"], "DROPPED")
        self.assertEqual(result["reason"], "JSON_NOT_CANONICALIZABLE")
        self.assertEqual(ledger.transfers, {})

    def test_maximum_sample_request_and_certificate_chunk_fit_wire_cap(self):
        validator = load_wire_validator()
        identity = {
            "protocol": LEGACY_PROTOCOL,
            "version": "clock-implementation-qualification-v3b2",
            "studyRunId": "R" * 40,
            "trialId": "T" * 32,
            "probeId": "P" * 73,
            "transferId": "f" * 32,
            "copyOrdinal": 3,
        }
        maximum_sample = {
            "sequence": 25,
            "attempt": 9,
            "clientSendWallNs": "9" * 20,
            "clientSendMonotonicNs": "9" * 20,
            "serverReceiveWallNs": "9" * 20,
            "serverReceiveMonotonicNs": "9" * 20,
            "serverSendWallNs": "9" * 20,
            "serverSendMonotonicNs": "9" * 20,
            "clientReceiveWallNs": "9" * 20,
            "clientReceiveMonotonicNs": "9" * 20,
            "requestPayloadSha256": "a" * 64,
            "responsePayloadSha256": "b" * 64,
        }
        sample_request = dict(identity)
        sample_request.update({
            "type": "B0_FINALIZE_SAMPLE",
            "sampleIndex": 25,
            "sample": maximum_sample,
        })
        chunk_response = {
            "protocol": LEGACY_PROTOCOL,
            "version": "clock-implementation-qualification-v3b2",
            "type": "B0_CERTIFICATE_CHUNK",
            "studyRunId": identity["studyRunId"],
            "trialId": identity["trialId"],
            "probeId": identity["probeId"],
            "transferId": identity["transferId"],
            "copyOrdinal": 3,
            "causedByRequestCopyOrdinal": 3,
            "certificateSha256": "c" * 64,
            "chunkIndex": MAX_CERTIFICATE_CHUNKS - 1,
            "chunkCount": MAX_CERTIFICATE_CHUNKS,
            "chunkDataBase64": "A" * (4 * ((CHUNK_BYTES + 2) // 3)),
        }
        commit_response = {
            "protocol": LEGACY_PROTOCOL,
            "version": "clock-implementation-qualification-v3b2",
            "type": "B0_FINALIZE_COMMIT_ACK",
            "studyRunId": identity["studyRunId"],
            "trialId": identity["trialId"],
            "probeId": identity["probeId"],
            "transferId": identity["transferId"],
            "copyOrdinal": 3,
            "causedByRequestCopyOrdinal": 3,
            "accepted": True,
            "reasonCode": "CANDIDATE_READY",
            "missingSampleIndexes": [],
            "certificateId": "sha256:" + "c" * 64,
            "certificateSha256": "c" * 64,
            "certificatePayloadBytes": MAX_CERTIFICATE_BYTES,
            "certificateChunkBytes": CHUNK_BYTES,
            "certificateChunkCount": MAX_CERTIFICATE_CHUNKS,
        }

        cases = (
            ("max-sample-request", sample_request, request_validation_error),
            ("max-commit-response", commit_response, response_validation_error),
            ("max-certificate-chunk-response", chunk_response, response_validation_error),
        )
        measured = {}
        for label, document, fast_validator in cases:
            with self.subTest(case=label):
                payload = canonical_bytes(document)
                measured[label] = len(payload)
                self.assertIsNone(fast_validator(document))
                self.assertTrue(validator.is_valid(document))
                self.assertLessEqual(len(payload), MAX_WIRE_BYTES)
        self.assertEqual(measured["max-certificate-chunk-response"], 997)
        self.assertGreater(measured["max-certificate-chunk-response"],
                           measured["max-sample-request"])

        oversized_chunk_response = dict(chunk_response)
        oversized_chunk_response["chunkIndex"] = MAX_CERTIFICATE_CHUNKS
        self.assertIsNotNone(response_validation_error(oversized_chunk_response))
        oversized_commit_response = dict(commit_response)
        oversized_commit_response["certificateChunkCount"] = MAX_CERTIFICATE_CHUNKS + 1
        self.assertIsNotNone(response_validation_error(oversized_commit_response))

    def test_full_maximum_certificate_reassembles_in_wire_bounded_chunks(self):
        validator = load_wire_validator()
        certificate_bytes = bytes(range(256)) * (MAX_CERTIFICATE_BYTES // 256)
        self.assertEqual(len(certificate_bytes), MAX_CERTIFICATE_BYTES)
        parts = [certificate_bytes[offset:offset + CHUNK_BYTES]
                 for offset in range(0, len(certificate_bytes), CHUNK_BYTES)]
        self.assertEqual(len(parts), MAX_CERTIFICATE_CHUNKS)

        template = {
            "protocol": LEGACY_PROTOCOL,
            "version": "clock-implementation-qualification-v3b2",
            "type": "B0_CERTIFICATE_CHUNK",
            "studyRunId": "R" * 40,
            "trialId": "T" * 32,
            "probeId": "P" * 73,
            "transferId": "f" * 32,
            "copyOrdinal": 3,
            "causedByRequestCopyOrdinal": 3,
            "certificateSha256": "c" * 64,
            "chunkCount": MAX_CERTIFICATE_CHUNKS,
        }
        recovered = []
        maximum_wire_bytes = 0
        for index, part in enumerate(parts):
            response = dict(template)
            response.update({
                "chunkIndex": index,
                "chunkDataBase64": base64.b64encode(part).decode("ascii"),
            })
            payload = canonical_bytes(response)
            maximum_wire_bytes = max(maximum_wire_bytes, len(payload))
            self.assertLessEqual(len(payload), MAX_WIRE_BYTES)
            self.assertIsNone(response_validation_error(response))
            self.assertTrue(validator.is_valid(response))
            recovered.append(base64.b64decode(response["chunkDataBase64"], validate=True))

        self.assertEqual(b"".join(recovered), certificate_bytes)
        self.assertEqual(maximum_wire_bytes, 997)


class ClockCandidateTransferLoopbackTests(unittest.TestCase):
    def setUp(self):
        plan = json.loads((ROOT / "qualification-plan.json").read_text(encoding="utf-8"))
        # The legacy B0 host constructs probeId as runId + ':' + trialId;
        # exercise that cross-version identity at realistic upper-bound size.
        self.study_run_id = "R" * 40
        self.trial_id = "V3B2Q-NO_LOSS-R1"
        self.probe_id = self.study_run_id + ":" + self.trial_id
        self.nonce = "c" * 64
        self.client_boot_id = "loopback-client-boot"
        self.state = {
            "studyRunId": self.study_run_id,
            "trialId": self.trial_id,
            "probeId": self.probe_id,
            "challengeNonce": self.nonce,
            "challengeRequestId": "loopback-challenge-1",
            "clientId": "loopback-client",
            "clientBootId": self.client_boot_id,
            "trialPlan": {"sampleTarget": 25},
            "probeResponses": {},
        }
        self.samples, self.state["probeResponses"] = _make_probe_fixture(
            self.study_run_id, self.trial_id, self.probe_id, self.nonce)
        self.phase_timings = []
        self.bridge = V3B2LegacyServerBridge(
            plan=plan,
            server_id="loopback-server",
            server_boot_id="loopback-server-boot",
        )
        self.bridge.register_probe_context(self.study_run_id, self.trial_id, self.state)
        self.issuer = self.bridge.issuer
        self.server = _LocalUdpServer(self.bridge)
        self.relay = _LocalB2Relay(self.server.address)
        self.client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.client.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, SOCKET_BUFFER_BYTES)
        self.client.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, SOCKET_BUFFER_BYTES)
        self.client.bind(("127.0.0.1", 0))
        self.phase_client = BoundedUdpPhaseClient(
            self.client, self.relay.address, max_wire_payload_bytes=MAX_WIRE_BYTES)
        self.server.start()
        self.relay.start()

    def tearDown(self):
        self.client.close()
        self.server.stop_event.set()
        self.relay.stop_event.set()
        self.server.join(timeout=1.0)
        self.relay.join(timeout=1.0)
        self.server.sock.close()
        self.relay.client_side.close()
        self.relay.upstream.close()

    def _logical_exchange(self, request):
        return self._phase_exchange([request])[(request["type"], request.get("sampleIndex"),
                                                request.get("chunkIndex"))]

    def _phase_exchange(self, requests):
        phase_started = time.monotonic_ns()
        try:
            full_responses = self.phase_client.run_phase(
                requests,
                deadline_monotonic=time.monotonic() + LOCAL_ONLY_DEADLINE_SECONDS,
                phase=requests[0]["type"],
            )
        except (RuntimeError, ValueError) as exc:
            self.fail("phase client failed closed: %s" % exc)
        accepted = {}
        for request in requests:
            key = (request["type"], request.get("sampleIndex"), request.get("chunkIndex"))
            full_key = (
                request["protocol"], request["version"], request["studyRunId"],
                request["trialId"], request["probeId"], request["transferId"],
                request["type"], request.get("sampleIndex"), request.get("chunkIndex"),
            )
            response = full_responses[full_key]
            if response.get("type") != "B0_CERTIFICATE_CHUNK":
                self.assertTrue(response.get("accepted"), "%s rejected: %r" % (key, response))
            else:
                self.assertNotIn("errorCode", response)
            accepted[key] = response
        self.phase_timings.append({
            "requestType": requests[0]["type"],
            "logicalOperations": len(requests),
            "localElapsedNs": time.monotonic_ns() - phase_started,
        })
        return accepted

    def _base_identity(self):
        return {
            "protocol": "6G-RDINP",
            "version": "clock-implementation-qualification-v3b2",
            "studyRunId": self.study_run_id,
            "trialId": self.trial_id,
            "probeId": self.probe_id,
            "transferId": uuid.uuid4().hex,
        }

    def test_actual_candidate_is_issued_via_chunked_finalize_transfer(self):
        self._run_candidate_transfer()

    def test_candidate_transfer_deduplicates_all_three_ack_copies_without_loss(self):
        self.relay.drop_ordinals = frozenset()
        self._run_candidate_transfer()

    def _run_candidate_transfer(self):
        identity = self._base_identity()
        transcript = sample_transcript_digest(self.samples)
        begin = dict(identity)
        begin.update({
            "type": "B0_FINALIZE_BEGIN",
            "copyOrdinal": 1,
            "challengeNonce": self.nonce,
            "clientBootId": self.client_boot_id,
            "expectedSampleCount": 25,
            "sampleTranscriptSha256": transcript,
            "issuedClientWallNs": str(time.time_ns()),
            "issuedClientMonotonicNs": str(time.monotonic_ns()),
        })
        begin_ack = self._logical_exchange(begin)
        self.assertTrue(begin_ack["accepted"], begin_ack)
        self.assertEqual(begin_ack["type"], "B0_FINALIZE_BEGIN_ACK")

        sample_requests = []
        for index, sample in enumerate(self.samples, 1):
            request = dict(identity)
            request.update({"type": "B0_FINALIZE_SAMPLE", "copyOrdinal": 1,
                            "sampleIndex": index, "sample": sample})
            sample_requests.append(request)
        sample_responses = self._phase_exchange(sample_requests)
        self.assertEqual(len(sample_responses), 25)
        for index in range(1, 26):
            ack = sample_responses[("B0_FINALIZE_SAMPLE", index, None)]
            self.assertTrue(ack["accepted"], ack)
            self.assertEqual(ack["sampleIndex"], index)

        commit = dict(identity)
        commit.update({"type": "B0_FINALIZE_COMMIT", "copyOrdinal": 1,
                       "expectedSampleCount": 25,
                       "sampleTranscriptSha256": transcript})
        commit_ack = self._logical_exchange(commit)
        self.assertTrue(commit_ack["accepted"], commit_ack)
        chunk_count = commit_ack["certificateChunkCount"]
        self.assertEqual(commit_ack["certificateChunkBytes"], CHUNK_BYTES)
        self.assertGreaterEqual(chunk_count, 1)
        self.assertLessEqual(chunk_count, MAX_CERTIFICATE_CHUNKS)

        chunk_requests = []
        for index in range(chunk_count):
            request = dict(identity)
            request.update({"type": "B0_CERTIFICATE_GET", "copyOrdinal": 1,
                            "certificateSha256": commit_ack["certificateSha256"],
                            "chunkIndex": index})
            chunk_requests.append(request)
        chunk_responses = self._phase_exchange(chunk_requests)
        chunks = []
        for index in range(chunk_count):
            response = chunk_responses[("B0_CERTIFICATE_GET", None, index)]
            self.assertEqual(response["type"], "B0_CERTIFICATE_CHUNK")
            self.assertEqual(response["chunkIndex"], index)
            self.assertEqual(response["chunkCount"], chunk_count)
            chunks.append(base64.b64decode(response["chunkDataBase64"], validate=True))

        certificate_bytes = b"".join(chunks)
        self.assertEqual(len(certificate_bytes), commit_ack["certificatePayloadBytes"])
        self.assertEqual(_sha(certificate_bytes), commit_ack["certificateSha256"])
        certificate = json.loads(certificate_bytes.decode("utf-8"))
        self.assertEqual(canonical_bytes(certificate), certificate_bytes)
        self.assertEqual(sha256_document(certificate), commit_ack["certificateSha256"])
        self.assertTrue(certificate["qualificationCandidate"])
        self.assertFalse(certificate["formalQualification"])
        self.assertEqual(certificate["sampleCount"], 25)
        self.assertEqual(certificate["sampleTranscriptSha256"], sha256_document(self.samples))
        self.assertEqual(self.state["certificateSha256"], commit_ack["certificateSha256"])

        logical_operations = 27 + chunk_count
        dropped_ordinals = len(self.relay.drop_ordinals)
        count_deadline = time.monotonic() + 1.0
        while (self.relay.counts["responseIngress"] < 3 * logical_operations or
               self.relay.counts["responseForwarded"] <
               (3 - dropped_ordinals) * logical_operations):
            self.assertLess(time.monotonic(), count_deadline,
                            "local relay did not finish its ACK groups")
            time.sleep(0.001)
        self.phase_client.drain_ready(time.monotonic() + 0.1, "LOCAL_DUPLICATE_DRAIN")
        self.assertEqual(self.relay.counts["requestIngress"], 3 * logical_operations)
        self.assertEqual(self.relay.counts["requestDropped"], dropped_ordinals * logical_operations)
        self.assertEqual(self.relay.counts["requestForwarded"], (3 - dropped_ordinals) * logical_operations)
        self.assertEqual(self.server.request_datagrams, (3 - dropped_ordinals) * logical_operations)
        self.assertEqual(self.server.response_datagrams, 3 * logical_operations)
        request_events = [item for item in self.server.bridge_events
                          if item["event"] == "SERVER_V3B2_FINALIZE_REQUEST"]
        response_events = [item for item in self.server.bridge_events
                           if item["event"] == "SERVER_V3B2_FINALIZE_RESPONSE"]
        dispositions = [item for item in self.server.bridge_events
                        if item["event"] == "SERVER_V3B2_FINALIZE_DISPOSITION"]
        self.assertEqual(len(request_events), self.server.request_datagrams)
        self.assertEqual(len(response_events), 3 * logical_operations)
        self.assertEqual(len(dispositions), self.server.request_datagrams)
        response_groups = {}
        for item in response_events:
            key = (item["transferId"], item["messageType"],
                   item.get("sampleIndex"), item.get("chunkIndex"))
            response_groups.setdefault(key, []).append(item["responseCopyOrdinal"])
            self.assertLessEqual(item["payloadBytes"], MAX_WIRE_BYTES)
        self.assertEqual(len(response_groups), logical_operations)
        self.assertTrue(all(sorted(ordinals) == [1, 2, 3]
                            for ordinals in response_groups.values()))
        status_counts = {}
        for item in dispositions:
            status_counts[item["status"]] = status_counts.get(item["status"], 0) + 1
        self.assertEqual(status_counts.get("RESPONDED"), logical_operations)
        self.assertEqual(status_counts.get("DUPLICATE_SUPPRESSED", 0),
                         (2 - dropped_ordinals) * logical_operations)
        self.assertEqual(self.relay.counts["responseIngress"], 3 * logical_operations)
        self.assertEqual(self.relay.counts["responseDropped"], dropped_ordinals * logical_operations)
        self.assertEqual(self.relay.counts["responseForwarded"], (3 - dropped_ordinals) * logical_operations)
        if dropped_ordinals == 0:
            self.assertEqual(self.phase_client.duplicate_response_copies,
                             2 * logical_operations)
        else:
            self.assertEqual(self.phase_client.duplicate_response_copies, 0)
        self.assertLessEqual(self.server.max_request_bytes, MAX_WIRE_BYTES)
        self.assertLessEqual(self.server.max_response_bytes, MAX_WIRE_BYTES)
        self.assertLessEqual(self.relay.max_forwarded_request_bytes, MAX_WIRE_BYTES)
        self.assertLessEqual(self.relay.max_forwarded_response_bytes, MAX_WIRE_BYTES)
        self.assertFalse(self.server.errors, self.server.errors)
        self.assertFalse(self.relay.errors, self.relay.errors)
        snapshot = self.issuer.ledger.snapshot(identity["transferId"], time.monotonic_ns())
        self.assertEqual(snapshot["state"], "COMMITTED")
        self.assertEqual(snapshot["sampleCount"], 25)
        print("LOCAL_LOOPBACK_DIAGNOSTICS_ONLY=" + json.dumps({
            "phaseTimings": self.phase_timings,
            "certificatePayloadBytes": len(certificate_bytes),
            "certificateChunkCount": chunk_count,
            "maxWirePayloadBytes": max(
                self.server.max_request_bytes,
                self.server.max_response_bytes,
                self.relay.max_forwarded_request_bytes,
                self.relay.max_forwarded_response_bytes),
            "claim": "software loopback smoke only; not a network deadline or WCET result",
        }, sort_keys=True))

    def test_probe_evidence_substitution_is_rejected_before_certificate_build(self):
        identity = self._base_identity()
        altered_samples = [dict(sample) for sample in self.samples]
        altered_samples[12]["serverSendWallNs"] = str(
            int(altered_samples[12]["serverSendWallNs"]) + 1)
        transcript = sample_transcript_digest(altered_samples)
        begin = dict(identity)
        begin.update({
            "type": "B0_FINALIZE_BEGIN",
            "copyOrdinal": 1,
            "challengeNonce": self.nonce,
            "clientBootId": self.client_boot_id,
            "expectedSampleCount": 25,
            "sampleTranscriptSha256": transcript,
            "issuedClientWallNs": str(time.time_ns()),
            "issuedClientMonotonicNs": str(time.monotonic_ns()),
        })
        now_ns = time.monotonic_ns()
        self.assertTrue(self.issuer.ledger.begin(begin, now_ns)["accepted"])
        for index, sample in enumerate(altered_samples, 1):
            request = dict(identity)
            request.update({"type": "B0_FINALIZE_SAMPLE", "copyOrdinal": 1,
                            "sampleIndex": index, "sample": sample})
            self.assertTrue(self.issuer.ledger.add_sample(request, now_ns)["accepted"])
        commit = dict(identity)
        commit.update({"type": "B0_FINALIZE_COMMIT", "copyOrdinal": 1,
                       "expectedSampleCount": 25,
                       "sampleTranscriptSha256": transcript})
        outcome = self.issuer.ledger.commit(commit, now_ns)
        self.assertFalse(outcome["accepted"])
        self.assertEqual(outcome["reasonCode"], "SAMPLE_SEMANTIC_REJECTED")
        self.assertNotIn("certificate", self.state)
        snapshot = self.issuer.ledger.snapshot(identity["transferId"], now_ns)
        self.assertEqual(snapshot["state"], "REJECTED")

    def test_expired_phase_deadline_does_not_send_or_retry(self):
        identity = self._base_identity()
        request = dict(identity)
        request.update({
            "type": "B0_FINALIZE_BEGIN",
            "copyOrdinal": 1,
            "challengeNonce": self.nonce,
            "clientBootId": self.client_boot_id,
            "expectedSampleCount": 25,
            "sampleTranscriptSha256": sample_transcript_digest(self.samples),
            "issuedClientWallNs": str(time.time_ns()),
            "issuedClientMonotonicNs": str(time.monotonic_ns()),
        })
        sent_before = self.phase_client.sent_datagrams
        with self.assertRaises(PhaseDeadlineError):
            self.phase_client.run_phase(
                [request], time.monotonic() - 0.001, "EXPIRED_BEFORE_SEND")
        self.assertEqual(self.phase_client.sent_datagrams, sent_before)

    def test_server_router_leaves_legacy_v3b0_messages_on_legacy_path(self):
        legacy_message = {
            "protocol": LEGACY_PROTOCOL,
            "version": LEGACY_VERSION,
            "type": "B0_FINALIZE_REQUEST",
            "studyRunId": self.study_run_id,
            "trialId": self.trial_id,
            "probeId": self.probe_id,
        }
        sent = []
        routed = self.server.router.dispatch(
            canonical_bytes(legacy_message), legacy_message,
            ("127.0.0.1", 50000),
            lambda payload, peer: sent.append((payload, peer)),
            time.monotonic_ns(),
        )
        self.assertIsNone(routed)
        self.assertEqual(sent, [])

    def test_bridge_binds_legacy_state_run_and_trial_identifiers(self):
        state = dict(self.state)
        state.pop("studyRunId")
        state.pop("trialId")
        state["probeId"] = "other-run:other-trial"
        self.bridge.register_probe_context("other-run", "other-trial", state)
        self.assertEqual(state["studyRunId"], "other-run")
        self.assertEqual(state["trialId"], "other-trial")
        with self.assertRaisesRegex(ValueError, "trialId collision"):
            self.bridge.register_probe_context("other-run", "conflicting-trial", state)

    def test_client_emits_copy_level_hash_ledger_events(self):
        events = []
        self.phase_client.event_callback = events.append
        identity = self._base_identity()
        begin = dict(identity)
        begin.update({
            "type": "B0_FINALIZE_BEGIN",
            "copyOrdinal": 1,
            "challengeNonce": self.nonce,
            "clientBootId": self.client_boot_id,
            "expectedSampleCount": 25,
            "sampleTranscriptSha256": sample_transcript_digest(self.samples),
            "issuedClientWallNs": str(time.time_ns()),
            "issuedClientMonotonicNs": str(time.monotonic_ns()),
        })
        ack = self._logical_exchange(begin)
        self.assertTrue(ack["accepted"])
        requests = [item for item in events
                    if item["event"] == "CLIENT_V3B2_REQUEST_COPY_SENT"]
        responses = [item for item in events
                     if item["event"] == "CLIENT_V3B2_RESPONSE_RECEIVED"]
        self.assertEqual([item["requestCopyOrdinal"] for item in requests], [1, 2, 3])
        self.assertEqual(len(responses), 1)
        self.assertEqual(responses[0]["responseCopyOrdinal"], 3)
        for item in requests + responses:
            self.assertEqual(len(item["payloadSha256"]), 64)
            self.assertGreater(item["payloadBytes"], 0)

    def test_late_ack_copies_are_demultiplexed_and_source_bound(self):
        identity = self._base_identity()
        begin = dict(identity)
        begin.update({
            "type": "B0_FINALIZE_BEGIN",
            "copyOrdinal": 1,
            "challengeNonce": self.nonce,
            "clientBootId": self.client_boot_id,
            "expectedSampleCount": 25,
            "sampleTranscriptSha256": sample_transcript_digest(self.samples),
            "issuedClientWallNs": str(time.time_ns()),
            "issuedClientMonotonicNs": str(time.monotonic_ns()),
        })
        accepted = self._logical_exchange(begin)
        self.assertTrue(accepted["accepted"], accepted)

        late_ack = dict(accepted)
        late_ack["copyOrdinal"] = 2
        payload = canonical_bytes(late_ack)
        before = self.phase_client.duplicate_response_copies
        self.assertTrue(self.phase_client.route_background_datagram(
            payload, self.relay.address, "LEGACY_LIFECYCLE_WAIT"))
        self.assertEqual(self.phase_client.duplicate_response_copies, before + 1)

        late_ack["copyOrdinal"] = 3
        with self.assertRaises(PhaseResponseError):
            self.phase_client.route_background_datagram(
                canonical_bytes(late_ack), ("127.0.0.1", self.relay.address[1] + 1),
                "WRONG_SOURCE")
        # Non-v3b2 legacy payloads are the host receive loop's responsibility,
        # even when their protocol-specific payload exceeds the v3b2 ceiling.
        self.assertFalse(self.phase_client.route_background_datagram(
            b"x" * (MAX_WIRE_BYTES + 1), self.relay.address,
            "OVERSIZED_NON_JSON_BACKGROUND_DATAGRAM"))
        oversized_v3b2 = dict(late_ack)
        oversized_v3b2["padding"] = "x" * MAX_WIRE_BYTES
        with self.assertRaisesRegex(PhaseResponseError, "DATAGRAM_TOO_LARGE"):
            self.phase_client.route_background_datagram(
                canonical_bytes(oversized_v3b2), self.relay.address,
                "OVERSIZED_REGISTERED_V3B2_DATAGRAM")

        legacy_ack = dict(late_ack)
        legacy_ack.update({"version": LEGACY_VERSION, "type": "B0_CONSUME_ACK"})
        legacy_ack["padding"] = "x" * MAX_WIRE_BYTES
        self.assertFalse(self.phase_client.route_background_datagram(
            canonical_bytes(legacy_ack), self.relay.address, "LEGACY_LIFECYCLE_WAIT"))

    def test_finalize_orchestrator_runs_all_phases_and_checks_candidate(self):
        plan = json.loads((ROOT / "qualification-plan.json").read_text(encoding="utf-8"))
        issued_wall = time.time_ns()
        issued_mono = time.monotonic_ns()
        result = V3B2FinalizeClient(self.phase_client, plan).finalize(
            study_run_id=self.study_run_id,
            trial_id=self.trial_id,
            probe_id=self.probe_id,
            challenge_request_id=self.state["challengeRequestId"],
            challenge_nonce=self.nonce,
            client_id=self.state["clientId"],
            client_boot_id=self.client_boot_id,
            server_id="loopback-server",
            server_boot_id="loopback-server-boot",
            samples=self.samples,
            issued_client_wall_ns=issued_wall,
            issued_client_monotonic_ns=issued_mono,
            trial_deadline_monotonic=time.monotonic() + 10.0,
            transfer_id="a" * 32,
        )
        self.assertEqual(result["transferId"], "a" * 32)
        self.assertEqual(result["certificateBytes"], 2303)
        self.assertEqual(result["certificateChunkCount"], 7)
        self.assertEqual(result["logicalOperationCount"], 34)
        self.assertEqual(result["physicalRequestDatagrams"], 102)
        self.assertEqual(result["transferLeaseNs"], 5000000000)
        self.assertLessEqual(result["transferElapsedNs"], result["transferLeaseNs"])
        self.assertEqual(set(result["phaseElapsedNs"]),
                         {"BEGIN", "SAMPLE_BATCH", "COMMIT", "CERTIFICATE_GET"})
        self.assertTrue(result["certificate"]["qualificationCandidate"])
        self.assertFalse(result["certificate"]["formalQualification"])

    def test_post_commit_local_validation_failure_reports_committed_too_late(self):
        plan = json.loads((ROOT / "qualification-plan.json").read_text(encoding="utf-8"))
        with self.assertRaises(FinalizeTransferError) as caught:
            V3B2FinalizeClient(self.phase_client, plan).finalize(
                study_run_id=self.study_run_id,
                trial_id=self.trial_id,
                probe_id=self.probe_id,
                challenge_request_id=self.state["challengeRequestId"],
                challenge_nonce=self.nonce,
                client_id=self.state["clientId"],
                client_boot_id=self.client_boot_id,
                server_id="incorrect-server-id",
                server_boot_id="loopback-server-boot",
                samples=self.samples,
                issued_client_wall_ns=time.time_ns(),
                issued_client_monotonic_ns=time.monotonic_ns(),
                trial_deadline_monotonic=time.monotonic() + 10.0,
                transfer_id="b" * 32,
            )
        error = caught.exception
        self.assertEqual(error.phase, "LOCAL_VALIDATION")
        self.assertEqual(error.reason_code, "SEMANTIC_REJECTED")
        self.assertIsNotNone(error.abort_response)
        self.assertEqual(error.abort_response["reasonCode"], "COMMITTED_TOO_LATE")
        self.assertEqual(error.abort_response["terminalState"], "COMMITTED")
        self.assertEqual(error.diagnostics["transferId"], "b" * 32)
        self.assertEqual(error.diagnostics["commitOutcome"], "ACKNOWLEDGED_COMMITTED")
        self.assertTrue(error.diagnostics["commitAccepted"])
        self.assertEqual(error.diagnostics["registeredLogicalOperations"], 35)
        self.assertEqual(error.diagnostics["physicalRequestDatagrams"], 105)
        self.assertIn("CERTIFICATE_GET", error.diagnostics["completedPhaseElapsedNs"])

    def test_lost_commit_ack_is_unknown_but_abort_reports_committed(self):
        plan = json.loads((ROOT / "qualification-plan.json").read_text(encoding="utf-8"))
        transfer_id = "e" * 32
        self.relay.drop_response_types = frozenset(("B0_FINALIZE_COMMIT_ACK",))
        with self.assertRaises(FinalizeTransferError) as caught:
            V3B2FinalizeClient(self.phase_client, plan).finalize(
                study_run_id=self.study_run_id,
                trial_id=self.trial_id,
                probe_id=self.probe_id,
                challenge_request_id=self.state["challengeRequestId"],
                challenge_nonce=self.nonce,
                client_id=self.state["clientId"],
                client_boot_id=self.client_boot_id,
                server_id="loopback-server",
                server_boot_id="loopback-server-boot",
                samples=self.samples,
                issued_client_wall_ns=time.time_ns(),
                issued_client_monotonic_ns=time.monotonic_ns(),
                trial_deadline_monotonic=time.monotonic() + 10.0,
                transfer_id=transfer_id,
            )
        error = caught.exception
        self.assertEqual(error.phase, "COMMIT")
        self.assertEqual(error.reason_code, "PHASE_DEADLINE")
        self.assertEqual(error.diagnostics["transferId"], transfer_id)
        self.assertEqual(error.diagnostics["commitOutcome"], "OUTCOME_UNKNOWN")
        self.assertIsNone(error.diagnostics["commitAccepted"])
        self.assertEqual(error.diagnostics["registeredLogicalOperations"], 28)
        self.assertEqual(error.diagnostics["physicalRequestDatagrams"], 84)
        self.assertEqual(error.diagnostics["responseDatagramsReceived"], 27)
        self.assertIsNotNone(error.abort_response)
        self.assertFalse(error.abort_response["accepted"])
        self.assertEqual(error.abort_response["reasonCode"], "COMMITTED_TOO_LATE")
        self.assertEqual(error.abort_response["terminalState"], "COMMITTED")
        self.assertEqual(self.relay.counts["responseIngress"], 84)
        self.assertEqual(self.relay.counts["responseDropped"], 57)
        self.assertEqual(self.relay.counts["responseForwarded"], 27)
        self.assertEqual(self.issuer.ledger.snapshot(transfer_id, time.monotonic_ns())["state"],
                         "COMMITTED")

    def test_lost_sample_acks_abort_before_commit(self):
        plan = json.loads((ROOT / "qualification-plan.json").read_text(encoding="utf-8"))
        transfer_id = "f" * 32
        self.relay.drop_response_types = frozenset(("B0_FINALIZE_SAMPLE_ACK",))
        with self.assertRaises(FinalizeTransferError) as caught:
            V3B2FinalizeClient(self.phase_client, plan).finalize(
                study_run_id=self.study_run_id,
                trial_id=self.trial_id,
                probe_id=self.probe_id,
                challenge_request_id=self.state["challengeRequestId"],
                challenge_nonce=self.nonce,
                client_id=self.state["clientId"],
                client_boot_id=self.client_boot_id,
                server_id="loopback-server",
                server_boot_id="loopback-server-boot",
                samples=self.samples,
                issued_client_wall_ns=time.time_ns(),
                issued_client_monotonic_ns=time.monotonic_ns(),
                trial_deadline_monotonic=time.monotonic() + 10.0,
                transfer_id=transfer_id,
            )
        error = caught.exception
        self.assertEqual(error.phase, "SAMPLE_BATCH")
        self.assertEqual(error.reason_code, "PHASE_DEADLINE")
        self.assertEqual(error.diagnostics["commitOutcome"], "NOT_ATTEMPTED")
        self.assertIsNone(error.diagnostics["commitAccepted"])
        self.assertEqual(error.diagnostics["registeredLogicalOperations"], 27)
        self.assertEqual(error.diagnostics["physicalRequestDatagrams"], 81)
        self.assertEqual(error.diagnostics["responseDatagramsReceived"], 2)
        self.assertIsNotNone(error.abort_response)
        self.assertTrue(error.abort_response["accepted"])
        self.assertEqual(error.abort_response["terminalState"], "ABORTED")
        snapshot = self.issuer.ledger.snapshot(transfer_id, time.monotonic_ns())
        self.assertEqual(snapshot["state"], "ABORTED")
        self.assertEqual(snapshot["sampleCount"], 25)

    def test_pre_expired_finalize_failure_records_no_commit_or_send(self):
        plan = json.loads((ROOT / "qualification-plan.json").read_text(encoding="utf-8"))
        sent_before = self.phase_client.sent_datagrams
        received_before = self.phase_client.received_datagrams
        with self.assertRaises(FinalizeTransferError) as caught:
            V3B2FinalizeClient(self.phase_client, plan).finalize(
                study_run_id=self.study_run_id,
                trial_id=self.trial_id,
                probe_id=self.probe_id,
                challenge_request_id=self.state["challengeRequestId"],
                challenge_nonce=self.nonce,
                client_id=self.state["clientId"],
                client_boot_id=self.client_boot_id,
                server_id="loopback-server",
                server_boot_id="loopback-server-boot",
                samples=self.samples,
                issued_client_wall_ns=time.time_ns(),
                issued_client_monotonic_ns=time.monotonic_ns(),
                trial_deadline_monotonic=time.monotonic() - 1.0,
                transfer_id="c" * 32,
            )
        diagnostics = caught.exception.diagnostics
        self.assertEqual(caught.exception.phase, "BEGIN")
        self.assertEqual(diagnostics["commitOutcome"], "NOT_ATTEMPTED")
        self.assertIsNone(diagnostics["commitAccepted"])
        self.assertEqual(diagnostics["registeredLogicalOperations"], 0)
        self.assertEqual(diagnostics["physicalRequestDatagrams"], 0)
        self.assertEqual(diagnostics["responseDatagramsReceived"], 0)
        self.assertEqual(self.phase_client.sent_datagrams, sent_before)
        self.assertEqual(self.phase_client.received_datagrams, received_before)

    def test_phase_response_failure_preserves_exact_phase_and_only_aborts(self):
        plan = json.loads((ROOT / "qualification-plan.json").read_text(encoding="utf-8"))
        transfer_id = "d" * 32
        original_run_phase = self.phase_client.run_phase
        observed_phases = []

        def reject_begin(requests, deadline_monotonic, phase):
            observed_phases.append(phase)
            if phase == "BEGIN":
                raise PhaseResponseError("synthetic BEGIN response violation")
            return original_run_phase(requests, deadline_monotonic, phase)

        with patch.object(self.phase_client, "run_phase", side_effect=reject_begin):
            with self.assertRaises(FinalizeTransferError) as caught:
                V3B2FinalizeClient(self.phase_client, plan).finalize(
                    study_run_id=self.study_run_id,
                    trial_id=self.trial_id,
                    probe_id=self.probe_id,
                    challenge_request_id=self.state["challengeRequestId"],
                    challenge_nonce=self.nonce,
                    client_id=self.state["clientId"],
                    client_boot_id=self.client_boot_id,
                    server_id="loopback-server",
                    server_boot_id="loopback-server-boot",
                    samples=self.samples,
                    issued_client_wall_ns=time.time_ns(),
                    issued_client_monotonic_ns=time.monotonic_ns(),
                    trial_deadline_monotonic=time.monotonic() + 10.0,
                    transfer_id=transfer_id,
                )
        error = caught.exception
        self.assertEqual(observed_phases, ["BEGIN", "ABORT"])
        self.assertEqual(error.phase, "BEGIN")
        self.assertEqual(error.reason_code, "INVALID_RESPONSE")
        self.assertEqual(error.diagnostics["commitOutcome"], "NOT_ATTEMPTED")
        self.assertEqual(error.diagnostics["registeredLogicalOperations"], 1)
        self.assertEqual(error.diagnostics["physicalRequestDatagrams"], 3)
        self.assertEqual(error.abort_response["terminalState"], "UNKNOWN")

    def test_preregistered_begin_then_abort_sends_no_samples(self):
        plan = json.loads((ROOT / "qualification-plan.json").read_text(encoding="utf-8"))
        before = dict(self.relay.counts)
        result = V3B2FinalizeClient(self.phase_client, plan).abort_after_begin(
            study_run_id=self.study_run_id,
            trial_id=self.trial_id,
            probe_id=self.probe_id,
            challenge_nonce=self.nonce,
            client_boot_id=self.client_boot_id,
            samples=self.samples,
            issued_client_wall_ns=time.time_ns(),
            issued_client_monotonic_ns=time.monotonic_ns(),
            trial_deadline_monotonic=time.monotonic() + 10.0,
            transfer_id="d" * 32,
        )
        self.assertTrue(result["beginAccepted"])
        self.assertTrue(result["abortConfirmed"])
        self.assertEqual(result["logicalOperationCount"], 2)
        self.assertEqual(result["physicalRequestDatagrams"], 6)
        self.assertEqual(result["transferLeaseNs"], 5000000000)
        self.assertLessEqual(result["transferElapsedNs"], result["transferLeaseNs"])
        self.assertEqual(result["abortResponse"]["terminalState"], "ABORTED")
        self.assertEqual(self.relay.counts["requestIngress"] - before["requestIngress"], 6)
        self.assertEqual(self.server.request_datagrams, 2)
        self.assertEqual(self.server.response_datagrams, 6)
        self.assertEqual(self.issuer.ledger.snapshot("d" * 32, time.monotonic_ns())["state"],
                         "ABORTED")

    def test_malformed_sample_input_is_rejected_before_begin(self):
        plan = json.loads((ROOT / "qualification-plan.json").read_text(encoding="utf-8"))
        bad_samples = [dict(sample) for sample in self.samples]
        bad_samples[7]["unexpectedField"] = "reject-before-network"
        sent_before = self.phase_client.sent_datagrams
        with self.assertRaisesRegex(ValueError, "invalid sample 8 input"):
            V3B2FinalizeClient(self.phase_client, plan).finalize(
                study_run_id=self.study_run_id,
                trial_id=self.trial_id,
                probe_id=self.probe_id,
                challenge_request_id=self.state["challengeRequestId"],
                challenge_nonce=self.nonce,
                client_id=self.state["clientId"],
                client_boot_id=self.client_boot_id,
                server_id="loopback-server",
                server_boot_id="loopback-server-boot",
                samples=bad_samples,
                issued_client_wall_ns=time.time_ns(),
                issued_client_monotonic_ns=time.monotonic_ns(),
                trial_deadline_monotonic=time.monotonic() + 10.0,
                transfer_id="e" * 32,
            )
        self.assertEqual(self.phase_client.sent_datagrams, sent_before)
        self.assertEqual(self.server.request_datagrams, 0)

    def test_phase_and_lease_budgets_are_preregistered_constants(self):
        plan = json.loads((ROOT / "qualification-plan.json").read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ValueError, "fixed by the preregistered profile"):
            V3B2FinalizeClient(self.phase_client, plan, transfer_lease_seconds=6.0)
        with self.assertRaisesRegex(ValueError, "invalid phase timeout"):
            V3B2FinalizeClient(self.phase_client, plan,
                               phase_timeout_ms={"SAMPLE_BATCH": 801})

    def test_registry_budget_reserves_post_reassembly_abort(self):
        frozen_inventory = 12 * (27 + 171) + 3 * 2
        candidate_inventory = 12 * (27 + MAX_CERTIFICATE_CHUNKS) + 3 * 2
        self.assertEqual(frozen_inventory, FROZEN_V8_LOGICAL_OPERATION_INVENTORY)
        self.assertEqual(candidate_inventory, CANDIDATE_LOGICAL_OPERATION_INVENTORY)
        self.assertEqual(candidate_inventory, 2574)
        max_digest_inventory = 15 * (27 + MAX_CERTIFICATE_CHUNKS + 1)
        self.assertEqual(max_digest_inventory, 3225)
        self.assertGreaterEqual(MAX_CACHED_REQUEST_DIGESTS, max_digest_inventory)
        self.assertEqual(POST_REASSEMBLY_ABORT_RESERVE, 1)
        self.assertEqual(REQUIRED_MAX_REGISTERED_OPERATIONS, candidate_inventory + 1)
        self.assertEqual(self.phase_client.max_registered_operations,
                         REQUIRED_MAX_REGISTERED_OPERATIONS)

    def test_emergency_abort_has_one_slot_at_full_candidate_inventory(self):
        class TimeoutSocket(object):
            def __init__(self):
                self.sent = []

            def sendto(self, payload, peer):
                self.sent.append((payload, peer))

            def settimeout(self, _timeout):
                pass

            def recvfrom(self, _size):
                raise socket.timeout()

        request = {
            "protocol": "6G-RDINP",
            "version": "clock-implementation-qualification-v3b2",
            "type": "B0_FINALIZE_ABORT",
            "studyRunId": "capacity-run",
            "trialId": "capacity-trial",
            "probeId": "capacity-probe",
            "transferId": "f" * 32,
            "failedPhase": "LOCAL_VALIDATION",
            "reasonCode": "DIGEST_MISMATCH",
            "failureDigest": "a" * 64,
        }

        old_cap_socket = TimeoutSocket()
        old_cap = BoundedUdpPhaseClient(
            old_cap_socket, ("127.0.0.1", 9),
            max_registered_operations=CANDIDATE_LOGICAL_OPERATION_INVENTORY)
        old_cap._collectors.update({index: None for index in range(
            CANDIDATE_LOGICAL_OPERATION_INVENTORY)})
        with self.assertRaisesRegex(PhaseResponseError, "registry capacity"):
            old_cap.run_phase([request], time.monotonic() + 0.5, "ABORT")
        self.assertEqual(old_cap_socket.sent, [])

        reserved_socket = TimeoutSocket()
        reserved_cap = BoundedUdpPhaseClient(
            reserved_socket, ("127.0.0.1", 9),
            max_registered_operations=REQUIRED_MAX_REGISTERED_OPERATIONS)
        reserved_cap._collectors.update({index: None for index in range(
            CANDIDATE_LOGICAL_OPERATION_INVENTORY)})
        with self.assertRaises(PhaseDeadlineError):
            reserved_cap.run_phase([request], time.monotonic() + 0.5, "ABORT")
        self.assertEqual(len(reserved_socket.sent), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)

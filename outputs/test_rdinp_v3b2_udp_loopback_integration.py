#!/usr/bin/env python3
"""Local-only UDP integration smoke for the v3b2 transfer endpoint/collector.

This test binds only to 127.0.0.1. Its in-process relay deterministically drops
copy ordinals 1 and 2 in each direction and forwards ordinal 3. It is not a
network-loss, PMTU, PCAP, WCET, or cross-host qualification test.
"""
from __future__ import print_function

import base64
import collections
import hashlib
import json
import select
import socket
import threading
import time
import unittest
import uuid

from rdinp_v3b2_datagram_endpoint import (
    DatagramEndpoint,
    REQUEST_RESPONSE_TYPES,
    load_wire_validator,
)
from rdinp_v3b2_finalize_transfer_reference import (
    TransferLedger,
    canonical_json_bytes,
    sample_transcript_digest,
)
from rdinp_v3b2_response_collector import LogicalResponseCollector


MAX_WIRE_PAYLOAD_BYTES = 1000
# This is an integration-smoke watchdog, not a measurement of any protocol
# deadline. It deliberately allows slow Python/schema-validation runtimes to
# exercise the complete localhost socket path without making a timing claim.
LOCAL_SMOKE_TIMEOUT_SECONDS = 10.0
LOCAL_SOCKET_BUFFER_BYTES = 2 * 1024 * 1024
LOCAL_RESPONSE_DRAIN_INTERVAL = 8
RESPONSE_TO_REQUEST = dict(
    (response_type, request_type)
    for request_type, response_type in REQUEST_RESPONSE_TYPES.items()
)


def _monotonic_ns():
    return int(time.monotonic() * 1000000000)


def _sample(index):
    seed = ("sample-%02d-" % index).encode("ascii")
    return {
        "sequence": index,
        "attempt": 1,
        "clientSendWallNs": str(1000000000000 + index),
        "clientSendMonotonicNs": str(2000000000000 + index),
        "serverReceiveWallNs": str(3000000000000 + index),
        "serverReceiveMonotonicNs": str(4000000000000 + index),
        "serverSendWallNs": str(5000000000000 + index),
        "serverSendMonotonicNs": str(6000000000000 + index),
        "clientReceiveWallNs": str(7000000000000 + index),
        "clientReceiveMonotonicNs": str(8000000000000 + index),
        "requestPayloadSha256": hashlib.sha256(seed + b"request").hexdigest(),
        "responsePayloadSha256": hashlib.sha256(seed + b"response").hexdigest(),
    }


class _UdpTransferServer(threading.Thread):
    def __init__(self, endpoint):
        threading.Thread.__init__(self, name="v3b2-loopback-server")
        self.daemon = True
        self.endpoint = endpoint
        self.stop_event = threading.Event()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF,
                             LOCAL_SOCKET_BUFFER_BYTES)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF,
                             LOCAL_SOCKET_BUFFER_BYTES)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.setblocking(False)
        self.address = self.sock.getsockname()
        self.counts = collections.Counter()
        self.maximum_request_bytes = 0
        self.maximum_response_bytes = 0
        self.errors = []

    def run(self):
        while not self.stop_event.is_set():
            try:
                readable, _, _ = select.select([self.sock], [], [], 0.05)
            except (OSError, ValueError) as exc:
                if not self.stop_event.is_set():
                    self.errors.append("server-select:" + str(exc))
                return
            if not readable:
                continue
            try:
                payload, peer = self.sock.recvfrom(65535)
                self.counts["requestDatagrams"] += 1
                self.maximum_request_bytes = max(self.maximum_request_bytes, len(payload))
                if len(payload) > MAX_WIRE_PAYLOAD_BYTES:
                    self.errors.append("oversized-request:%d" % len(payload))
                    continue
                result = self.endpoint.process_datagram(payload, _monotonic_ns())
                self.counts[result["status"]] += 1
                for response in result["responsePayloads"]:
                    self.maximum_response_bytes = max(
                        self.maximum_response_bytes, len(response))
                    if len(response) > MAX_WIRE_PAYLOAD_BYTES:
                        self.errors.append("oversized-response:%d" % len(response))
                        continue
                    self.sock.sendto(response, peer)
                    self.counts["responseDatagrams"] += 1
            except Exception as exc:
                self.errors.append("server-handler:" + repr(exc))


class _B2LoopbackRelay(threading.Thread):
    """Loopback-only deterministic first-two-copy dropper in both directions."""

    def __init__(self, server_address):
        threading.Thread.__init__(self, name="v3b2-loopback-b2-relay")
        self.daemon = True
        self.server_address = server_address
        self.stop_event = threading.Event()
        self.client_facing = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.client_facing.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF,
                                      LOCAL_SOCKET_BUFFER_BYTES)
        self.client_facing.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF,
                                      LOCAL_SOCKET_BUFFER_BYTES)
        self.client_facing.bind(("127.0.0.1", 0))
        self.client_facing.setblocking(False)
        self.upstream = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.upstream.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF,
                                 LOCAL_SOCKET_BUFFER_BYTES)
        self.upstream.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF,
                                 LOCAL_SOCKET_BUFFER_BYTES)
        self.upstream.bind(("127.0.0.1", 0))
        self.upstream.setblocking(False)
        self.address = self.client_facing.getsockname()
        self.client_address = None
        self.counts = collections.Counter()
        self.maximum_forwarded_request_bytes = 0
        self.maximum_forwarded_response_bytes = 0
        self.errors = []

    @staticmethod
    def _decode(payload):
        try:
            message = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, TypeError):
            return None
        return message if isinstance(message, dict) else None

    def _client_to_server(self):
        payload, peer = self.client_facing.recvfrom(65535)
        self.client_address = peer
        self.counts["requestIngress"] += 1
        message = self._decode(payload)
        if message is None:
            self.errors.append("relay-invalid-request-json")
            return
        if message.get("copyOrdinal") != 3:
            self.counts["requestDropped"] += 1
            return
        if len(payload) > MAX_WIRE_PAYLOAD_BYTES:
            self.errors.append("relay-oversized-request:%d" % len(payload))
            return
        self.maximum_forwarded_request_bytes = max(
            self.maximum_forwarded_request_bytes, len(payload))
        self.upstream.sendto(payload, self.server_address)
        self.counts["requestForwarded"] += 1

    def _server_to_client(self):
        payload, _ = self.upstream.recvfrom(65535)
        self.counts["responseIngress"] += 1
        message = self._decode(payload)
        if message is None:
            self.errors.append("relay-invalid-response-json")
            return
        if message.get("copyOrdinal") != 3:
            self.counts["responseDropped"] += 1
            return
        if self.client_address is None:
            self.errors.append("relay-response-before-client")
            return
        if len(payload) > MAX_WIRE_PAYLOAD_BYTES:
            self.errors.append("relay-oversized-response:%d" % len(payload))
            return
        self.maximum_forwarded_response_bytes = max(
            self.maximum_forwarded_response_bytes, len(payload))
        self.client_facing.sendto(payload, self.client_address)
        self.counts["responseForwarded"] += 1

    def run(self):
        while not self.stop_event.is_set():
            sockets = [self.client_facing, self.upstream]
            try:
                readable, _, _ = select.select(sockets, [], [], 0.05)
            except (OSError, ValueError) as exc:
                if not self.stop_event.is_set():
                    self.errors.append("relay-select:" + str(exc))
                return
            for current in readable:
                try:
                    if current is self.client_facing:
                        self._client_to_server()
                    else:
                        self._server_to_client()
                except Exception as exc:
                    self.errors.append("relay-handler:" + repr(exc))


class UdpLoopbackIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.validator = load_wire_validator()
        self.ledger = TransferLedger(
            lease_duration_ns=5000000000,
            certificate_builder=lambda transfer, samples, digest: b"C" * 65536,
            semantic_validator=lambda samples: (
                len(samples) == 25 and
                all(sample.get("sequence") == index
                    for index, sample in enumerate(samples, 1))),
        )
        self.endpoint = DatagramEndpoint(
            self.ledger,
            validator=self.validator,
            max_wire_payload_bytes=MAX_WIRE_PAYLOAD_BYTES,
            max_cached_request_digests=4000,
        )
        self.server = _UdpTransferServer(self.endpoint)
        self.relay = _B2LoopbackRelay(self.server.address)
        self.client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.client.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF,
                               LOCAL_SOCKET_BUFFER_BYTES)
        self.client.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF,
                               LOCAL_SOCKET_BUFFER_BYTES)
        self.client.bind(("127.0.0.1", 0))
        self.server.start()
        self.relay.start()

    def tearDown(self):
        self.client.close()
        self.relay.stop_event.set()
        self.server.stop_event.set()
        self.relay.join(timeout=1.0)
        self.server.join(timeout=1.0)
        for sock in (self.relay.client_facing, self.relay.upstream, self.server.sock):
            sock.close()

    @staticmethod
    def _response_key(response):
        request_type = RESPONSE_TO_REQUEST.get(response.get("type"))
        if request_type == "B0_FINALIZE_SAMPLE":
            return request_type, response.get("sampleIndex")
        if request_type == "B0_CERTIFICATE_GET":
            return request_type, response.get("chunkIndex")
        return request_type, None

    def _accept_response(self, phase, pending, payload):
        response = json.loads(payload.decode("utf-8"))
        key = self._response_key(response)
        collector = pending.get(key)
        if collector is None:
            self.fail("%s phase received an unregistered response key %r" % (phase, key))
        result = collector.process_datagram(payload)
        self.assertEqual(
            result["status"], "LOGICAL_RESPONSE_OBSERVED",
            "%s response rejected: %r" % (phase, result))

    def _drain_ready_responses(self, phase, pending):
        received = 0
        self.client.setblocking(False)
        try:
            while True:
                try:
                    payload, _ = self.client.recvfrom(65535)
                except BlockingIOError:
                    break
                self._accept_response(phase, pending, payload)
                received += 1
        finally:
            self.client.setblocking(True)
        return received

    def _run_phase(self, phase, keyed_requests):
        self.assertTrue(keyed_requests)
        pending = {}
        for key, request in keyed_requests:
            self.assertNotIn(key, pending)
            pending[key] = LogicalResponseCollector(
                request, validator=self.validator,
                max_wire_payload_bytes=MAX_WIRE_PAYLOAD_BYTES)

        send_count = 0
        response_count = 0
        # Send the whole logical phase under one absolute deadline. Periodic
        # nonblocking reads service arrivals while later operations are still
        # being sent; they do not wait for a response or start a new deadline.
        # Explicit socket buffers prevent this smoke from collapsing into an
        # accidental localhost receive-queue overflow test.
        deadline = time.monotonic() + LOCAL_SMOKE_TIMEOUT_SECONDS
        for operation_index, (_, request) in enumerate(keyed_requests, 1):
            for ordinal in (1, 2, 3):
                if time.monotonic() >= deadline:
                    self.fail("%s local watchdog expired while sending phase batch" % phase)
                physical_copy = dict(request)
                physical_copy["copyOrdinal"] = ordinal
                payload = canonical_json_bytes(physical_copy)
                self.assertLessEqual(len(payload), MAX_WIRE_PAYLOAD_BYTES)
                self.client.sendto(payload, self.relay.address)
                send_count += 1
            if operation_index % LOCAL_RESPONSE_DRAIN_INTERVAL == 0:
                response_count += self._drain_ready_responses(phase, pending)

        while not all(collector.complete for collector in pending.values()):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                incomplete = [key for key, collector in pending.items()
                              if not collector.complete]
                self.fail("%s local watchdog; incomplete=%r" % (phase, incomplete[:5]))
            self.client.settimeout(remaining)
            try:
                payload, _ = self.client.recvfrom(65535)
            except socket.timeout:
                completed = sum(c.complete for c in pending.values())
                self.fail("%s local watchdog timed out with %d/%d complete" %
                          (phase, completed, len(pending)))
            self._accept_response(phase, pending, payload)
            response_count += 1

        self.assertEqual(response_count, len(pending))
        accepted = {}
        for key, collector in pending.items():
            response = collector.accepted_response
            self.assertIsNotNone(response)
            if phase == "CERTIFICATE_GET":
                self.assertEqual(response.get("chunkIndex"), key[1])
                self.assertEqual(response.get("chunkCount"), 171)
                self.assertIn("chunkDataBase64", response)
                self.assertNotIn("errorCode", response)
            else:
                self.assertTrue(response.get("accepted"), "%s rejected %r" % (phase, key))
            accepted[key] = response
        return accepted, send_count, response_count

    def test_max_certificate_transfer_over_udp_with_b2_copy_drop(self):
        """One run sends 1,188 transfers across UDP and survives modeled B=2 loss."""
        identity = {
            "protocol": "6G-RDINP",
            "version": "clock-implementation-qualification-v3b2",
            "studyRunId": "loopback-run-1",
            "trialId": "loopback-trial-1",
            "probeId": "loopback-probe-1",
            "transferId": uuid.uuid4().hex,
        }
        samples = [_sample(index) for index in range(1, 26)]
        transcript = sample_transcript_digest(samples)
        begin = dict(identity)
        begin.update({
            "type": "B0_FINALIZE_BEGIN",
            "copyOrdinal": 1,
            "challengeNonce": "c" * 64,
            "clientBootId": "loopback-client-boot",
            "expectedSampleCount": 25,
            "sampleTranscriptSha256": transcript,
            "issuedClientWallNs": str(9000000000000),
            "issuedClientMonotonicNs": str(_monotonic_ns()),
        })
        phase_send_count = 0
        phase_response_count = 0

        accepted, sent, received = self._run_phase(
            "BEGIN", [((begin["type"], None), begin)])
        phase_send_count += sent
        phase_response_count += received
        self.assertEqual(accepted[("B0_FINALIZE_BEGIN", None)]["expectedSampleCount"], 25)

        sample_requests = []
        for index, sample in enumerate(samples, 1):
            request = dict(identity)
            request.update({
                "type": "B0_FINALIZE_SAMPLE",
                "copyOrdinal": 1,
                "sampleIndex": index,
                "sample": sample,
            })
            sample_requests.append((("B0_FINALIZE_SAMPLE", index), request))
        accepted, sent, received = self._run_phase("SAMPLE_BATCH", sample_requests)
        phase_send_count += sent
        phase_response_count += received
        self.assertEqual(len(accepted), 25)

        commit = dict(identity)
        commit.update({
            "type": "B0_FINALIZE_COMMIT",
            "copyOrdinal": 1,
            "expectedSampleCount": 25,
            "sampleTranscriptSha256": transcript,
        })
        accepted, sent, received = self._run_phase(
            "COMMIT", [((commit["type"], None), commit)])
        phase_send_count += sent
        phase_response_count += received
        commit_ack = accepted[("B0_FINALIZE_COMMIT", None)]
        self.assertEqual(commit_ack["certificatePayloadBytes"], 65536)
        self.assertEqual(commit_ack["certificateChunkBytes"], 384)
        self.assertEqual(commit_ack["certificateChunkCount"], 171)

        chunk_requests = []
        for index in range(commit_ack["certificateChunkCount"]):
            request = dict(identity)
            request.update({
                "type": "B0_CERTIFICATE_GET",
                "copyOrdinal": 1,
                "certificateSha256": commit_ack["certificateSha256"],
                "chunkIndex": index,
            })
            chunk_requests.append((("B0_CERTIFICATE_GET", index), request))
        accepted, sent, received = self._run_phase("CERTIFICATE_GET", chunk_requests)
        phase_send_count += sent
        phase_response_count += received
        self.assertEqual(len(accepted), 171)

        certificate = b"".join(
            base64.b64decode(
                accepted[("B0_CERTIFICATE_GET", index)]["chunkDataBase64"],
                validate=True)
            for index in range(171)
        )
        self.assertEqual(len(certificate), 65536)
        self.assertEqual(
            hashlib.sha256(certificate).hexdigest(),
            commit_ack["certificateSha256"])
        self.assertEqual(phase_send_count, 594)
        self.assertEqual(phase_response_count, 198)

        # The shaper sends only ordinal 3 on each direction: two contiguous
        # copies are dropped, and the third is delivered, for all 198 ops.
        self.assertEqual(self.relay.counts["requestIngress"], 594)
        self.assertEqual(self.relay.counts["requestDropped"], 396)
        self.assertEqual(self.relay.counts["requestForwarded"], 198)
        self.assertEqual(self.server.counts["requestDatagrams"], 198)
        self.assertEqual(self.server.counts["RESPONDED"], 198)
        self.assertEqual(self.server.counts["responseDatagrams"], 594)
        self.assertEqual(self.relay.counts["responseIngress"], 594)
        self.assertEqual(self.relay.counts["responseDropped"], 396)
        self.assertEqual(self.relay.counts["responseForwarded"], 198)
        self.assertGreater(self.server.maximum_request_bytes, 0)
        self.assertLessEqual(self.server.maximum_request_bytes, MAX_WIRE_PAYLOAD_BYTES)
        self.assertLessEqual(self.server.maximum_response_bytes, MAX_WIRE_PAYLOAD_BYTES)
        self.assertLessEqual(self.relay.maximum_forwarded_request_bytes,
                             MAX_WIRE_PAYLOAD_BYTES)
        self.assertLessEqual(self.relay.maximum_forwarded_response_bytes,
                             MAX_WIRE_PAYLOAD_BYTES)
        self.assertFalse(self.server.errors, self.server.errors)
        self.assertFalse(self.relay.errors, self.relay.errors)


if __name__ == "__main__":
    unittest.main(verbosity=2)

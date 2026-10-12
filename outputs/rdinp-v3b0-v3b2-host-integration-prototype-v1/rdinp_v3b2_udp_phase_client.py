#!/usr/bin/env python3
"""Unfrozen socket adapter for one-shot v3b2 UDP logical-operation phases.

The caller owns socket creation, receive/send buffers, probe traffic, phase
deadlines, and failure/abort policy. This helper owns only triplicate sends,
response routing, and the one-of-three collector lifecycle. It never retries a
logical v3b2 operation and never reads or resets a deadline.
"""
from __future__ import print_function

import json
import hashlib
import socket
import time

from rdinp_v3b2_datagram_endpoint import load_wire_validator
from rdinp_v3b2_response_collector import LogicalResponseCollector
from rdinp_v3b2_finalize_transfer_reference import (
    CHUNK_BYTES,
    MAX_CERTIFICATE_BYTES,
    MAX_CERTIFICATE_CHUNKS,
    canonical_json_bytes,
)


RESPONSE_TO_REQUEST = {
    "B0_FINALIZE_BEGIN_ACK": "B0_FINALIZE_BEGIN",
    "B0_FINALIZE_SAMPLE_ACK": "B0_FINALIZE_SAMPLE",
    "B0_FINALIZE_COMMIT_ACK": "B0_FINALIZE_COMMIT",
    "B0_CERTIFICATE_CHUNK": "B0_CERTIFICATE_GET",
    "B0_FINALIZE_ABORT_ACK": "B0_FINALIZE_ABORT",
}

# The frozen v8 profile used 384-byte chunks and 2,382 logical operations. This
# unfrozen prototype uses 351-byte chunks so the largest legal identity plus a
# full Base64 chunk fits the 1,000-byte wire cap. Its revised candidate inventory
# is 12 * (27 + 187) + 3 * 2 = 2,574 operations. Keep the v8 value visible as
# historical context; it is not the capacity for this candidate. Reserve one
# additional collector for a fail-closed ABORT after reassembly validation.
FROZEN_V8_LOGICAL_OPERATION_INVENTORY = 2382
CANDIDATE_SUCCESSFUL_TRANSFERS = 12
CANDIDATE_ABORT_ONLY_TRANSFERS = 3
MAX_TRANSFER_BASE_OPERATIONS = 27  # BEGIN + 25 SAMPLE + COMMIT
CANDIDATE_LOGICAL_OPERATION_INVENTORY = (
    CANDIDATE_SUCCESSFUL_TRANSFERS *
    (MAX_TRANSFER_BASE_OPERATIONS + MAX_CERTIFICATE_CHUNKS) +
    CANDIDATE_ABORT_ONLY_TRANSFERS * 2)
POST_REASSEMBLY_ABORT_RESERVE = 1
REQUIRED_MAX_REGISTERED_OPERATIONS = (
    CANDIDATE_LOGICAL_OPERATION_INVENTORY + POST_REASSEMBLY_ABORT_RESERVE)


class PhaseDeadlineError(RuntimeError):
    pass


class PhaseResponseError(RuntimeError):
    pass


def _request_key(request):
    return (
        request["protocol"], request["version"], request["studyRunId"],
        request["trialId"], request["probeId"], request["transferId"],
        request["type"], request.get("sampleIndex"), request.get("chunkIndex"),
    )


def _response_key(response):
    request_type = RESPONSE_TO_REQUEST.get(response.get("type"))
    if request_type is None:
        return None
    return (
        response.get("protocol"), response.get("version"), response.get("studyRunId"),
        response.get("trialId"), response.get("probeId"), response.get("transferId"),
        request_type,
        response.get("sampleIndex") if request_type == "B0_FINALIZE_SAMPLE" else None,
        response.get("chunkIndex") if request_type == "B0_CERTIFICATE_GET" else None,
    )


class BoundedUdpPhaseClient(object):
    """Run phases on a caller-owned UDP socket under immutable deadlines."""

    def __init__(self, sock, peer, validator=None, max_wire_payload_bytes=1000,
                 drain_interval=8,
                 max_registered_operations=REQUIRED_MAX_REGISTERED_OPERATIONS,
                 event_callback=None):
        if not hasattr(sock, "sendto") or not hasattr(sock, "recvfrom"):
            raise TypeError("sock must be a UDP-like socket")
        if (isinstance(max_wire_payload_bytes, bool) or
                not isinstance(max_wire_payload_bytes, int) or
                max_wire_payload_bytes <= 0):
            raise ValueError("max_wire_payload_bytes must be positive")
        if isinstance(drain_interval, bool) or not isinstance(drain_interval, int) or drain_interval <= 0:
            raise ValueError("drain_interval must be a positive integer")
        if (isinstance(max_registered_operations, bool) or
                not isinstance(max_registered_operations, int) or
                max_registered_operations <= 0):
            raise ValueError("max_registered_operations must be a positive integer")
        self.sock = sock
        self.peer = peer
        # Schema resolution/check is startup work, never repeated per packet.
        self.validator = validator or load_wire_validator()
        self.max_wire_payload_bytes = max_wire_payload_bytes
        self.drain_interval = drain_interval
        self.max_registered_operations = max_registered_operations
        if event_callback is not None and not callable(event_callback):
            raise TypeError("event_callback must be callable")
        self.event_callback = event_callback
        self._collectors = {}
        self.sent_datagrams = 0
        self.received_datagrams = 0
        self.duplicate_response_copies = 0
        self.unmatched_responses = 0

    def _emit(self, event, phase, payload=None, peer=None, **fields):
        if self.event_callback is None:
            return
        item = {
            "event": event,
            "phase": phase,
            "monotonicNs": str(time.monotonic_ns()),
        }
        if payload is not None:
            payload = bytes(payload)
            item["payloadBytes"] = len(payload)
            item["payloadSha256"] = hashlib.sha256(payload).hexdigest()
        if peer is not None:
            item["peer"] = "%s:%s" % (peer[0], peer[1])
        item.update(fields)
        self.event_callback(item)

    def _check_peer(self, peer, phase):
        if peer is None:
            return
        if (not isinstance(peer, tuple) or len(peer) < 2 or
                not isinstance(self.peer, tuple) or len(self.peer) < 2 or
                peer[0] != self.peer[0] or peer[1] != self.peer[1]):
            raise PhaseResponseError("%s response came from an unexpected UDP peer" % phase)

    def _receive_one(self, payload, phase, peer=None):
        try:
            self._check_peer(peer, phase)
        except PhaseResponseError:
            self._emit("CLIENT_V3B2_RESPONSE_REJECTED", phase, payload, peer,
                       reason="UNEXPECTED_UDP_PEER")
            raise
        try:
            response = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, TypeError) as exc:
            raise PhaseResponseError("%s received invalid JSON: %s" % (phase, exc))
        if not isinstance(response, dict):
            raise PhaseResponseError("%s received a non-object response" % phase)
        key = _response_key(response)
        collector = self._collectors.get(key)
        if collector is None:
            self.unmatched_responses += 1
            self._emit("CLIENT_V3B2_RESPONSE_UNMATCHED", phase, payload, peer,
                       responseType=response.get("type"))
            raise PhaseResponseError("%s received an unregistered response identity/type" % phase)
        result = collector.process_datagram(payload)
        self._emit(
            "CLIENT_V3B2_RESPONSE_RECEIVED", phase, payload, peer,
            studyRunId=response.get("studyRunId"),
            trialId=response.get("trialId"),
            probeId=response.get("probeId"),
            transferId=response.get("transferId"),
            messageType=response.get("type"),
            responseCopyOrdinal=response.get("copyOrdinal"),
            causedByRequestCopyOrdinal=response.get("causedByRequestCopyOrdinal"),
            sampleIndex=response.get("sampleIndex"),
            chunkIndex=response.get("chunkIndex"),
            collectorStatus=result.get("status"),
            collectorReason=result.get("reason"),
        )
        if result["status"] not in (
                "LOGICAL_RESPONSE_OBSERVED", "DUPLICATE_RESPONSE_COPY"):
            raise PhaseResponseError("%s response rejected: %r" % (phase, result))
        if result["status"] == "DUPLICATE_RESPONSE_COPY":
            self.duplicate_response_copies += 1
        self.received_datagrams += 1
        return key, result

    def _drain_ready(self, deadline, phase):
        received = 0
        self.sock.setblocking(False)
        try:
            while time.monotonic() < deadline:
                try:
                    payload, peer = self.sock.recvfrom(65535)
                except BlockingIOError:
                    break
                self._receive_one(payload, phase, peer)
                received += 1
        finally:
            self.sock.setblocking(True)
        return received

    def drain_ready(self, deadline_monotonic, phase="DRAIN"):
        """Process only datagrams already readable; never waits past the deadline."""
        if deadline_monotonic <= time.monotonic():
            return 0
        return self._drain_ready(deadline_monotonic, phase)

    def route_background_datagram(self, payload, peer=None, phase="BACKGROUND"):
        """Consume a late response copy for a previously registered operation.

        Host clients may call this from their legacy receive loop before
        classifying a datagram as stale. Unknown datagrams remain the caller's
        responsibility, including legacy control responses larger than the
        v3b2 payload ceiling. A response matching a registered v3b2 operation
        is validated and deduplicated here; its collector enforces the v3b2
        size/schema limits. The configured UDP peer is checked before any
        matching v3b2 response can complete or mutate a collector.
        """
        if not isinstance(payload, (bytes, bytearray)):
            return False
        try:
            response = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, TypeError):
            return False
        if not isinstance(response, dict):
            return False
        key = _response_key(response)
        if key not in self._collectors:
            return False
        self._receive_one(payload, phase, peer)
        return True

    def run_phase(self, requests, deadline_monotonic, phase):
        """Send one contiguous 1/2/3 group for each request; never resend.

        ``deadline_monotonic`` is an absolute local ``time.monotonic()`` value
        chosen by the owner. The first identity-matching ACK copy completes a
        logical operation; later equivalent copies are accepted as duplicates
        when drained during this or a subsequent phase.
        """
        if not requests:
            raise ValueError("a v3b2 phase must contain at least one request")
        if deadline_monotonic <= time.monotonic():
            raise PhaseDeadlineError(phase + " deadline expired before send")
        if len(self._collectors) + len(requests) > self.max_registered_operations:
            raise PhaseResponseError("bounded logical-response registry capacity exceeded")
        phase_keys = []
        phase_started_ns = time.monotonic_ns()
        self._emit(
            "CLIENT_V3B2_PHASE_START", phase,
            phaseDeadlineMonotonicNs=str(int(deadline_monotonic * 1000000000)),
            logicalOperations=len(requests),
        )
        for request in requests:
            key = _request_key(request)
            if key in self._collectors:
                raise PhaseResponseError("logical operation key was already registered")
            collector_request = dict(request)
            # The caller supplies a logical operation; physical copy ordinals
            # are owned here. Register the canonical first-copy shape before
            # emitting copies 1, 2 and 3 below.
            collector_request["copyOrdinal"] = 1
            collector = LogicalResponseCollector(
                collector_request, validator=self.validator,
                max_wire_payload_bytes=self.max_wire_payload_bytes)
            self._collectors[key] = collector
            phase_keys.append(key)

        for operation_index, request in enumerate(requests, 1):
            for copy_ordinal in (1, 2, 3):
                if time.monotonic() >= deadline_monotonic:
                    raise PhaseDeadlineError(phase + " deadline expired while sending")
                message = dict(request)
                message["copyOrdinal"] = copy_ordinal
                payload = canonical_json_bytes(message)
                if len(payload) > self.max_wire_payload_bytes:
                    raise PhaseResponseError(phase + " request exceeds wire payload ceiling")
                self.sock.sendto(payload, self.peer)
                self.sent_datagrams += 1
                self._emit(
                    "CLIENT_V3B2_REQUEST_COPY_SENT", phase, payload, self.peer,
                    studyRunId=message.get("studyRunId"),
                    trialId=message.get("trialId"),
                    probeId=message.get("probeId"),
                    transferId=message.get("transferId"),
                    messageType=message.get("type"),
                    requestCopyOrdinal=copy_ordinal,
                    sampleIndex=message.get("sampleIndex"),
                    chunkIndex=message.get("chunkIndex"),
                )
            if operation_index % self.drain_interval == 0:
                self._drain_ready(deadline_monotonic, phase)

        while not all(self._collectors[key].complete for key in phase_keys):
            remaining = deadline_monotonic - time.monotonic()
            if remaining <= 0:
                missing = sum(1 for key in phase_keys if not self._collectors[key].complete)
                raise PhaseDeadlineError("%s deadline expired; incomplete=%d/%d" %
                                         (phase, missing, len(phase_keys)))
            self.sock.settimeout(remaining)
            try:
                payload, peer = self.sock.recvfrom(65535)
            except socket.timeout:
                raise PhaseDeadlineError(phase + " deadline expired waiting for response")
            self._receive_one(payload, phase, peer)

        self._emit(
            "CLIENT_V3B2_PHASE_COMPLETE", phase,
            logicalOperations=len(requests),
            completedOperations=sum(
                1 for key in phase_keys if self._collectors[key].complete),
            elapsedNs=time.monotonic_ns() - phase_started_ns,
        )
        return {
            key: self._collectors[key].accepted_response
            for key in phase_keys
        }

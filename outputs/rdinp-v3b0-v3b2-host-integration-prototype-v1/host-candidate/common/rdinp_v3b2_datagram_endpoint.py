#!/usr/bin/env python3
"""Offline datagram-to-ledger adapter for the unfrozen v3b2 transfer candidate.

This module owns no socket and makes no host-timing claim. A single-threaded
transport loop may pass received UDP payloads here, then send the returned
three-datagram ACK group contiguously. The endpoint enforces the wire-size,
canonical-JSON, closed-schema, request-type, response-size and duplicate-copy
boundaries around the pure reference TransferLedger.
"""
from __future__ import print_function

import json
import math
import re
from pathlib import Path

from jsonschema import Draft202012Validator

from rdinp_v3b2_finalize_transfer_reference import (
    MAX_COPY_ORDINAL,
    MAX_CERTIFICATE_CHUNKS,
    TransferLedger,
    canonical_json_bytes,
    encode_wire_response,
    sha256_hex,
)


MAX_WIRE_PAYLOAD_BYTES = 1000
MAX_CACHED_REQUEST_DIGESTS = 4000
REQUEST_RESPONSE_TYPES = {
    "B0_FINALIZE_BEGIN": "B0_FINALIZE_BEGIN_ACK",
    "B0_FINALIZE_SAMPLE": "B0_FINALIZE_SAMPLE_ACK",
    "B0_FINALIZE_COMMIT": "B0_FINALIZE_COMMIT_ACK",
    "B0_CERTIFICATE_GET": "B0_CERTIFICATE_CHUNK",
    "B0_FINALIZE_ABORT": "B0_FINALIZE_ABORT_ACK",
}
COMMON_REQUEST_FIELDS = frozenset((
    "protocol", "version", "type", "studyRunId", "trialId", "probeId",
    "transferId", "copyOrdinal",
))
REQUEST_FIELDS = {
    "B0_FINALIZE_BEGIN": frozenset((
        "challengeNonce", "clientBootId", "expectedSampleCount",
        "sampleTranscriptSha256", "issuedClientWallNs", "issuedClientMonotonicNs",
    )),
    "B0_FINALIZE_SAMPLE": frozenset(("sampleIndex", "sample")),
    "B0_FINALIZE_COMMIT": frozenset(("expectedSampleCount", "sampleTranscriptSha256")),
    "B0_CERTIFICATE_GET": frozenset(("certificateSha256", "chunkIndex")),
    "B0_FINALIZE_ABORT": frozenset(("failedPhase", "reasonCode", "failureDigest")),
}
SAMPLE_FIELDS = frozenset((
    "sequence", "attempt", "clientSendWallNs", "clientSendMonotonicNs",
    "serverReceiveWallNs", "serverReceiveMonotonicNs", "serverSendWallNs",
    "serverSendMonotonicNs", "clientReceiveWallNs", "clientReceiveMonotonicNs",
    "requestPayloadSha256", "responsePayloadSha256",
))
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
TRANSFER_ID_RE = re.compile(r"^[0-9a-f]{32}$")
ASCII_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9._:-]+$")
UINT_NS_RE = re.compile(r"^[0-9]{1,20}$")
ABORT_PHASES = frozenset((
    "BEGIN", "SAMPLE_BATCH", "COMMIT", "CERTIFICATE_GET",
    "LOCAL_VALIDATION", "LOCAL_DEADLINE",
))
ABORT_REASONS = frozenset((
    "PHASE_DEADLINE", "INVALID_RESPONSE", "IDENTITY_MISMATCH",
    "DIGEST_MISMATCH", "SIZE_LIMIT", "SEMANTIC_REJECTED",
    "LOCAL_RESOURCE_ADMISSION_FAILED",
))


def _bounded_identifier(value, maximum):
    return (isinstance(value, str) and 1 <= len(value) <= maximum and
            ASCII_IDENTIFIER_RE.match(value) is not None)


def _uint_ns(value):
    return isinstance(value, str) and UINT_NS_RE.match(value) is not None


def _is_integer(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return isinstance(value, float) and math.isfinite(value) and value.is_integer()


def request_validation_error(message):
    """Fast exact-shape validator equivalent to the five request schema branches.

    The complete Draft 2020-12 Schema remains authoritative in build-time and
    unit-test checks. This narrow runtime validator avoids evaluating the
    schema's root ten-way ``oneOf`` for every sample datagram in the hot path.
    Differential tests compare its decisions against the full Schema.
    """
    if not isinstance(message, dict):
        return "ROOT_NOT_OBJECT"
    message_type = message.get("type")
    if not isinstance(message_type, str) or message_type not in REQUEST_FIELDS:
        return "TYPE_NOT_REQUEST"
    if set(message) != COMMON_REQUEST_FIELDS | REQUEST_FIELDS[message_type]:
        return "FIELD_SET_MISMATCH"
    if message.get("protocol") != "6G-RDINP":
        return "PROTOCOL_MISMATCH"
    if message.get("version") != "clock-implementation-qualification-v3b2":
        return "VERSION_MISMATCH"
    if not _bounded_identifier(message.get("studyRunId"), 40):
        return "STUDY_RUN_ID_INVALID"
    if not _bounded_identifier(message.get("trialId"), 32):
        return "TRIAL_ID_INVALID"
    if not _bounded_identifier(message.get("probeId"), 73):
        return "PROBE_ID_INVALID"
    transfer_id = message.get("transferId")
    if not isinstance(transfer_id, str) or TRANSFER_ID_RE.match(transfer_id) is None:
        return "TRANSFER_ID_INVALID"
    copy_ordinal = message.get("copyOrdinal")
    if not _is_integer(copy_ordinal) or not 1 <= copy_ordinal <= MAX_COPY_ORDINAL:
        return "COPY_ORDINAL_INVALID"

    if message_type == "B0_FINALIZE_BEGIN":
        if not isinstance(message.get("challengeNonce"), str) or SHA256_RE.match(message["challengeNonce"]) is None:
            return "CHALLENGE_NONCE_INVALID"
        if not _bounded_identifier(message.get("clientBootId"), 64):
            return "CLIENT_BOOT_ID_INVALID"
        if not _is_integer(message.get("expectedSampleCount")) or message["expectedSampleCount"] != 25:
            return "EXPECTED_SAMPLE_COUNT_INVALID"
        if not isinstance(message.get("sampleTranscriptSha256"), str) or SHA256_RE.match(message["sampleTranscriptSha256"]) is None:
            return "TRANSCRIPT_SHA256_INVALID"
        if not _uint_ns(message.get("issuedClientWallNs")) or not _uint_ns(message.get("issuedClientMonotonicNs")):
            return "ISSUANCE_TIME_INVALID"
    elif message_type == "B0_FINALIZE_SAMPLE":
        sample_index = message.get("sampleIndex")
        if not _is_integer(sample_index) or not 1 <= sample_index <= 25:
            return "SAMPLE_INDEX_INVALID"
        sample = message.get("sample")
        if not isinstance(sample, dict) or set(sample) != SAMPLE_FIELDS:
            return "SAMPLE_FIELD_SET_INVALID"
        sequence = sample.get("sequence")
        attempt = sample.get("attempt")
        if not _is_integer(sequence) or not 1 <= sequence <= 25:
            return "SAMPLE_SEQUENCE_INVALID"
        if not _is_integer(attempt) or not 1 <= attempt <= 9:
            return "SAMPLE_ATTEMPT_INVALID"
        for field in (
            "clientSendWallNs", "clientSendMonotonicNs", "serverReceiveWallNs",
            "serverReceiveMonotonicNs", "serverSendWallNs", "serverSendMonotonicNs",
            "clientReceiveWallNs", "clientReceiveMonotonicNs",
        ):
            if not _uint_ns(sample.get(field)):
                return "SAMPLE_TIME_INVALID:" + field
        for field in ("requestPayloadSha256", "responsePayloadSha256"):
            value = sample.get(field)
            if not isinstance(value, str) or SHA256_RE.match(value) is None:
                return "SAMPLE_DIGEST_INVALID:" + field
    elif message_type == "B0_FINALIZE_COMMIT":
        if not _is_integer(message.get("expectedSampleCount")) or message["expectedSampleCount"] != 25:
            return "EXPECTED_SAMPLE_COUNT_INVALID"
        value = message.get("sampleTranscriptSha256")
        if not isinstance(value, str) or SHA256_RE.match(value) is None:
            return "TRANSCRIPT_SHA256_INVALID"
    elif message_type == "B0_CERTIFICATE_GET":
        value = message.get("certificateSha256")
        if not isinstance(value, str) or SHA256_RE.match(value) is None:
            return "CERTIFICATE_SHA256_INVALID"
        chunk_index = message.get("chunkIndex")
        if not _is_integer(chunk_index) or not 0 <= chunk_index < MAX_CERTIFICATE_CHUNKS:
            return "CHUNK_INDEX_INVALID"
    elif message_type == "B0_FINALIZE_ABORT":
        failed_phase = message.get("failedPhase")
        if not isinstance(failed_phase, str) or failed_phase not in ABORT_PHASES:
            return "FAILED_PHASE_INVALID"
        abort_reason = message.get("reasonCode")
        if not isinstance(abort_reason, str) or abort_reason not in ABORT_REASONS:
            return "ABORT_REASON_INVALID"
        value = message.get("failureDigest")
        if not isinstance(value, str) or SHA256_RE.match(value) is None:
            return "FAILURE_DIGEST_INVALID"
    return None


def load_wire_validator(schema_path=None):
    if schema_path is None:
        schema_path = Path(__file__).resolve().with_name(
            "rdinp-v3b0-finalize-transfer-v3b2.schema.json")
    with open(str(schema_path), "r", encoding="utf-8") as source:
        schema = json.load(source)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


class DatagramEndpoint(object):
    """Validate and dispatch one received datagram; never opens a socket.

    The preregistered profile emits exactly one logical copy group per message:
    copyOrdinal 1, 2 and 3 are contiguous transmissions. The first received
    copy causes one contiguous three-copy ACK group. The other copies are
    deduplicated and do not cause additional ACK groups. Under the registered
    B=2 consecutive-loss model, at least one copy in each three-copy request
    and response group is delivered; all three response copies are not
    required. The client completes a logical operation on its first valid,
    identity-matching ACK copy and deduplicates any additional copies. It must
    not wait for all three physical ACK copies. A second application-level
    resend group for the same finalize-transfer operation is outside this
    profile; the separately preregistered clock-probe attempt sequence is
    unchanged. If no valid ACK copy is obtained before the absolute phase
    deadline, the caller follows the bounded abort/fail-closed path rather
    than resending that logical request.
    """

    def __init__(self, ledger, validator=None, max_wire_payload_bytes=MAX_WIRE_PAYLOAD_BYTES,
                 max_cached_request_digests=MAX_CACHED_REQUEST_DIGESTS):
        if not isinstance(ledger, TransferLedger):
            raise TypeError("ledger must be a TransferLedger")
        if (isinstance(max_wire_payload_bytes, bool) or
                not isinstance(max_wire_payload_bytes, int) or
                max_wire_payload_bytes <= 0):
            raise ValueError("max_wire_payload_bytes must be a positive integer")
        if (isinstance(max_cached_request_digests, bool) or
                not isinstance(max_cached_request_digests, int) or
                max_cached_request_digests <= 0):
            raise ValueError("max_cached_request_digests must be a positive integer")
        self.ledger = ledger
        self.full_validator = validator or load_wire_validator()
        self.max_wire_payload_bytes = max_wire_payload_bytes
        self.max_cached_request_digests = max_cached_request_digests
        self._handled_digests = set()

    def _result(self, status, reason, request_type=None, responses=()):
        return {
            "status": status,
            "reason": reason,
            "requestType": request_type,
            "responsePayloads": tuple(responses),
        }

    def _decode_request(self, datagram):
        if not isinstance(datagram, (bytes, bytearray)):
            return None, "DATAGRAM_NOT_BYTES"
        payload = bytes(datagram)
        if len(payload) > self.max_wire_payload_bytes:
            return None, "DATAGRAM_TOO_LARGE"
        try:
            message = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, TypeError):
            return None, "INVALID_JSON"
        if not isinstance(message, dict):
            return None, "JSON_ROOT_NOT_OBJECT"
        try:
            canonical = canonical_json_bytes(message)
        except (TypeError, ValueError, UnicodeError):
            return None, "JSON_NOT_CANONICALIZABLE"
        if canonical != payload:
            return None, "NONCANONICAL_JSON"
        message_type = message.get("type")
        if not isinstance(message_type, str) or message_type not in REQUEST_RESPONSE_TYPES:
            return None, "NOT_A_REQUEST_MESSAGE"
        copy_ordinal = message.get("copyOrdinal")
        if not _is_integer(copy_ordinal) or not 1 <= copy_ordinal <= MAX_COPY_ORDINAL:
            return None, "SCHEMA_INVALID"
        return message, None

    @staticmethod
    def _semantic_request_digest(message):
        semantic = {key: value for key, value in message.items()
                    if key != "copyOrdinal"}
        return sha256_hex(canonical_json_bytes(semantic))

    def _dispatch(self, message, now_ns):
        message_type = message["type"]
        if message_type == "B0_FINALIZE_BEGIN":
            outcome = self.ledger.begin(message, now_ns)
        elif message_type == "B0_FINALIZE_SAMPLE":
            outcome = self.ledger.add_sample(message, now_ns)
        elif message_type == "B0_FINALIZE_COMMIT":
            outcome = self.ledger.commit(message, now_ns)
        elif message_type == "B0_CERTIFICATE_GET":
            outcome = self.ledger.get_chunk(message, now_ns)
        elif message_type == "B0_FINALIZE_ABORT":
            outcome = self.ledger.abort(message, now_ns)
        else:  # Guarded by REQUEST_RESPONSE_TYPES; retain fail-closed behavior.
            raise ValueError("unregistered v3b2 request type")
        return outcome

    def process_datagram(self, datagram, now_ns):
        """Return a status and zero or three canonical response payloads.

        ``now_ns`` is the receiving host's local monotonic integer supplied by
        the transport loop. This adapter never compares clocks across hosts.
        Malformed, oversized, noncanonical, schema-invalid, or response-type
        datagrams are dropped without changing ledger state.
        """
        message, reason = self._decode_request(datagram)
        if reason is not None:
            return self._result("DROPPED", reason)

        message_type = message["type"]
        try:
            digest = self._semantic_request_digest(message)
        except (TypeError, ValueError, UnicodeError):
            return self._result("DROPPED", "REQUEST_DIGEST_INVALID", message_type)

        if digest in self._handled_digests:
            return self._result("DUPLICATE_SUPPRESSED", "IDENTICAL_COPY", message_type)
        if len(self._handled_digests) >= self.max_cached_request_digests:
            return self._result("DROPPED", "REQUEST_DEDUP_CAPACITY_EXHAUSTED", message_type)

        validation_error = request_validation_error(message)
        if validation_error is not None:
            return self._result("DROPPED", "SCHEMA_INVALID:" + validation_error, message_type)

        outcome = self._dispatch(message, now_ns)
        response_type = REQUEST_RESPONSE_TYPES[message_type]
        responses = []
        for ack_ordinal in range(1, MAX_COPY_ORDINAL + 1):
            response = encode_wire_response(
                message,
                response_type,
                outcome,
                ack_copy_ordinal=ack_ordinal,
                caused_by_request_copy_ordinal=message["copyOrdinal"],
            )
            wire = canonical_json_bytes(response)
            if len(wire) > self.max_wire_payload_bytes:
                # This is an implementation defect after a state transition;
                # the caller must fail the host run closed rather than retry.
                raise ValueError("encoded response exceeds registered UDP payload bound")
            responses.append(wire)

        # Retain digests only, not response payloads. The 4,000-entry hard cap
        # is above the candidate's 15-transfer worst-case inventory of 3,225
        # logical operations (27 setup/sample/commit + 187 GET + one ABORT).
        self._handled_digests.add(digest)
        return self._result("RESPONDED", "ACK_GROUP_EMITTED", message_type, responses)


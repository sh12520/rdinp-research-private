#!/usr/bin/env python3
"""Socketless one-of-three response collector for v3b2 logical operations.

The transport loop owns sockets, routing, and absolute deadlines. This module
validates a response datagram, binds it to one outstanding request, and marks
the logical operation complete after the first valid matching response copy.
It deliberately does not wait for all three physical response copies.
"""
from __future__ import print_function

import json
import math
import re
from pathlib import Path

from rdinp_v3b2_datagram_endpoint import (
    REQUEST_RESPONSE_TYPES,
    load_wire_validator,
    request_validation_error,
)
from rdinp_v3b2_finalize_transfer_reference import (
    CHUNK_BYTES,
    MAX_CERTIFICATE_CHUNKS,
    canonical_json_bytes,
)


MAX_WIRE_PAYLOAD_BYTES = 1000
MAX_CHUNK_BASE64_BYTES = 4 * ((CHUNK_BYTES + 2) // 3)
COMMON_IDENTITY_FIELDS = (
    "protocol", "version", "studyRunId", "trialId", "probeId", "transferId",
)
OPERATION_IDENTITY_FIELDS = {
    "B0_FINALIZE_BEGIN": ("expectedSampleCount",),
    "B0_FINALIZE_SAMPLE": ("sampleIndex",),
    # COMMIT_ACK does not echo the request's count or transcript digest. The
    # protocol permits exactly one COMMIT operation per transfer identity.
    "B0_FINALIZE_COMMIT": (),
    "B0_CERTIFICATE_GET": ("certificateSha256", "chunkIndex"),
    "B0_FINALIZE_ABORT": (),
}
RESPONSE_BASE_FIELDS = frozenset((
    "protocol", "version", "type", "studyRunId", "trialId", "probeId",
    "transferId", "copyOrdinal", "causedByRequestCopyOrdinal",
))
ASCII_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9._:-]+$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
TRANSFER_ID_RE = re.compile(r"^[0-9a-f]{32}$")
BASE64_RE = re.compile(r"^[A-Za-z0-9+/]*={0,2}$")
BEGIN_ACK_REASONS = frozenset((
    "ACCEPTED", "IDENTICAL_REPLAY", "TRANSFER_COLLISION",
    "NONCE_REPLAY_OR_COLLISION", "IDENTITY_MISMATCH", "RESOURCE_LIMIT",
))
SAMPLE_ACK_REASONS = frozenset((
    "ACCEPTED", "IDENTICAL_REPLAY", "TRANSFER_NOT_OPEN", "SAMPLE_COLLISION",
    "SAMPLE_SEMANTIC_REJECTED", "IDENTITY_MISMATCH",
))
COMMIT_ACK_REASONS = frozenset((
    "CANDIDATE_READY", "MISSING_SAMPLES", "TRANSCRIPT_MISMATCH",
    "SAMPLE_SEMANTIC_REJECTED", "IDENTITY_MISMATCH", "TRANSFER_NOT_OPEN",
    "COMMIT_COLLISION", "CERTIFICATE_SIZE_INVALID",
))
ABORT_ACK_REASONS = frozenset((
    "ABORTED", "IDENTICAL_REPLAY", "COMMITTED_TOO_LATE", "ALREADY_ABORTED",
    "ALREADY_REJECTED", "TRANSFER_EXPIRED", "UNKNOWN_TRANSFER",
))
ABORT_TERMINAL_STATES = frozenset(("ABORTED", "COMMITTED", "REJECTED", "EXPIRED", "UNKNOWN"))
COMMIT_FAILURE_REASONS = frozenset((
    "MISSING_SAMPLES", "TRANSCRIPT_MISMATCH", "SAMPLE_SEMANTIC_REJECTED",
    "IDENTITY_MISMATCH", "TRANSFER_NOT_OPEN", "COMMIT_COLLISION",
    "CERTIFICATE_SIZE_INVALID",
))
CHUNK_ERROR_CODES = frozenset(("TRANSFER_NOT_OPEN", "IDENTITY_MISMATCH", "CHUNK_INDEX_INVALID"))


def _in_integer_range(value, minimum, maximum):
    return _is_json_integer(value) and minimum <= value <= maximum


def _ascii_identifier(value, maximum):
    return (isinstance(value, str) and 1 <= len(value) <= maximum and
            ASCII_IDENTIFIER_RE.match(value) is not None)


def _sha256(value):
    return isinstance(value, str) and SHA256_RE.match(value) is not None


def _unique_sample_indexes(value):
    if not isinstance(value, list) or len(value) > 25:
        return False
    normalized = []
    for item in value:
        if not _in_integer_range(item, 1, 25):
            return False
        normalized.append(int(item))
    return len(normalized) == len(set(normalized))


def response_validation_error(response):
    """Fast exact response-schema validator used on the per-datagram path.

    The full Draft 2020-12 schema remains loaded/checked by the package and is
    the differential-test oracle. This function mirrors its closed response
    branches to avoid evaluating the schema's ten-way root ``oneOf`` for each
    packet in a large certificate batch.
    """
    if not isinstance(response, dict):
        return "ROOT_NOT_OBJECT"
    response_type = response.get("type")
    if not isinstance(response_type, str) or response_type not in set(REQUEST_RESPONSE_TYPES.values()):
        return "TYPE_NOT_RESPONSE"
    if response.get("protocol") != "6G-RDINP":
        return "PROTOCOL_MISMATCH"
    if response.get("version") != "clock-implementation-qualification-v3b2":
        return "VERSION_MISMATCH"
    if not _ascii_identifier(response.get("studyRunId"), 40):
        return "STUDY_RUN_ID_INVALID"
    if not _ascii_identifier(response.get("trialId"), 32):
        return "TRIAL_ID_INVALID"
    if not _ascii_identifier(response.get("probeId"), 73):
        return "PROBE_ID_INVALID"
    transfer_id = response.get("transferId")
    if not isinstance(transfer_id, str) or TRANSFER_ID_RE.match(transfer_id) is None:
        return "TRANSFER_ID_INVALID"
    if not _in_integer_range(response.get("copyOrdinal"), 1, 3):
        return "COPY_ORDINAL_INVALID"
    if not _in_integer_range(response.get("causedByRequestCopyOrdinal"), 1, 3):
        return "CAUSED_BY_COPY_ORDINAL_INVALID"

    fields = set(response)
    if response_type == "B0_FINALIZE_BEGIN_ACK":
        expected = RESPONSE_BASE_FIELDS | frozenset(("accepted", "reasonCode", "expectedSampleCount"))
        if fields != expected:
            return "FIELD_SET_MISMATCH"
        if (not isinstance(response["accepted"], bool) or
                not isinstance(response["reasonCode"], str) or
                response["reasonCode"] not in BEGIN_ACK_REASONS):
            return "BEGIN_ACK_STATUS_INVALID"
        if response["expectedSampleCount"] != 25 or isinstance(response["expectedSampleCount"], bool):
            return "EXPECTED_SAMPLE_COUNT_INVALID"
        if response["accepted"] and response["reasonCode"] not in ("ACCEPTED", "IDENTICAL_REPLAY"):
            return "BEGIN_ACK_ACCEPTED_REASON_MISMATCH"
        if not response["accepted"] and response["reasonCode"] not in BEGIN_ACK_REASONS - frozenset(("ACCEPTED", "IDENTICAL_REPLAY")):
            return "BEGIN_ACK_REJECTED_REASON_MISMATCH"
        return None

    if response_type == "B0_FINALIZE_SAMPLE_ACK":
        expected = RESPONSE_BASE_FIELDS | frozenset(("accepted", "reasonCode", "sampleIndex"))
        if fields != expected:
            return "FIELD_SET_MISMATCH"
        if (not isinstance(response["accepted"], bool) or
                not isinstance(response["reasonCode"], str) or
                response["reasonCode"] not in SAMPLE_ACK_REASONS):
            return "SAMPLE_ACK_STATUS_INVALID"
        if not _in_integer_range(response["sampleIndex"], 1, 25):
            return "SAMPLE_INDEX_INVALID"
        if response["accepted"] and response["reasonCode"] not in ("ACCEPTED", "IDENTICAL_REPLAY"):
            return "SAMPLE_ACK_ACCEPTED_REASON_MISMATCH"
        if not response["accepted"] and response["reasonCode"] not in SAMPLE_ACK_REASONS - frozenset(("ACCEPTED", "IDENTICAL_REPLAY")):
            return "SAMPLE_ACK_REJECTED_REASON_MISMATCH"
        return None

    if response_type == "B0_FINALIZE_COMMIT_ACK":
        required = RESPONSE_BASE_FIELDS | frozenset(("accepted", "reasonCode", "missingSampleIndexes"))
        success_fields = frozenset(("certificateId", "certificateSha256", "certificatePayloadBytes",
                                    "certificateChunkBytes", "certificateChunkCount"))
        if not required.issubset(fields):
            return "REQUIRED_FIELD_MISSING"
        if (not isinstance(response["accepted"], bool) or
                not isinstance(response["reasonCode"], str) or
                response["reasonCode"] not in COMMIT_ACK_REASONS):
            return "COMMIT_ACK_STATUS_INVALID"
        if not _unique_sample_indexes(response["missingSampleIndexes"]):
            return "MISSING_SAMPLE_INDEXES_INVALID"
        if response["accepted"]:
            if fields != required | success_fields:
                return "COMMIT_SUCCESS_FIELD_SET_MISMATCH"
            if response["reasonCode"] != "CANDIDATE_READY" or response["missingSampleIndexes"] != []:
                return "COMMIT_SUCCESS_STATUS_MISMATCH"
            certificate_id = response["certificateId"]
            if not _ascii_identifier(certificate_id, 128):
                return "CERTIFICATE_ID_INVALID"
            if not _sha256(response["certificateSha256"]):
                return "CERTIFICATE_SHA256_INVALID"
            if not _in_integer_range(response["certificatePayloadBytes"], 1, 65536):
                return "CERTIFICATE_PAYLOAD_BYTES_INVALID"
            if response["certificateChunkBytes"] != CHUNK_BYTES or isinstance(response["certificateChunkBytes"], bool):
                return "CERTIFICATE_CHUNK_BYTES_INVALID"
            if not _in_integer_range(response["certificateChunkCount"], 1, MAX_CERTIFICATE_CHUNKS):
                return "CERTIFICATE_CHUNK_COUNT_INVALID"
        else:
            if fields != required or response["reasonCode"] not in COMMIT_FAILURE_REASONS:
                return "COMMIT_FAILURE_FIELD_SET_OR_REASON_INVALID"
        return None

    if response_type == "B0_CERTIFICATE_CHUNK":
        base = RESPONSE_BASE_FIELDS | frozenset(("certificateSha256", "chunkIndex"))
        if not base.issubset(fields):
            return "REQUIRED_FIELD_MISSING"
        if not _sha256(response["certificateSha256"]):
            return "CERTIFICATE_SHA256_INVALID"
        if not _in_integer_range(response["chunkIndex"], 0, MAX_CERTIFICATE_CHUNKS - 1):
            return "CHUNK_INDEX_INVALID"
        success_fields = frozenset(("chunkCount", "chunkDataBase64"))
        if fields == base | success_fields:
            if not _in_integer_range(response["chunkCount"], 1, MAX_CERTIFICATE_CHUNKS):
                return "CHUNK_COUNT_INVALID"
            data = response["chunkDataBase64"]
            if (not isinstance(data, str) or not 4 <= len(data) <= MAX_CHUNK_BASE64_BYTES or
                    BASE64_RE.match(data) is None):
                return "CHUNK_DATA_INVALID"
            return None
        if fields == base | frozenset(("errorCode",)):
            if (not isinstance(response["errorCode"], str) or
                    response["errorCode"] not in CHUNK_ERROR_CODES):
                return "CHUNK_ERROR_CODE_INVALID"
            return None
        return "CHUNK_FIELD_SET_MISMATCH"

    # B0_FINALIZE_ABORT_ACK
    expected = RESPONSE_BASE_FIELDS | frozenset(("accepted", "reasonCode", "terminalState", "stateDigest"))
    if fields != expected:
        return "FIELD_SET_MISMATCH"
    if (not isinstance(response["accepted"], bool) or
            not isinstance(response["reasonCode"], str) or
            response["reasonCode"] not in ABORT_ACK_REASONS or
            not isinstance(response["terminalState"], str) or
            response["terminalState"] not in ABORT_TERMINAL_STATES or
            not _sha256(response["stateDigest"])):
        return "ABORT_ACK_STATUS_INVALID"
    if response["accepted"]:
        if response["reasonCode"] not in ("ABORTED", "IDENTICAL_REPLAY") or response["terminalState"] != "ABORTED":
            return "ABORT_ACK_ACCEPTED_STATE_MISMATCH"
    else:
        if response["reasonCode"] in ("ABORTED", "IDENTICAL_REPLAY"):
            return "ABORT_ACK_REJECTED_REASON_MISMATCH"
        expected_terminal = {
            "COMMITTED_TOO_LATE": "COMMITTED",
            "ALREADY_ABORTED": "ABORTED",
            "ALREADY_REJECTED": "REJECTED",
            "TRANSFER_EXPIRED": "EXPIRED",
            "UNKNOWN_TRANSFER": "UNKNOWN",
        }.get(response["reasonCode"])
        if expected_terminal is not None and response["terminalState"] != expected_terminal:
            return "ABORT_ACK_TERMINAL_STATE_MISMATCH"
    return None


def _is_json_integer(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return isinstance(value, float) and math.isfinite(value) and value.is_integer()


def _semantic_response_bytes(response):
    semantic = {key: value for key, value in response.items() if key != "copyOrdinal"}
    return canonical_json_bytes(semantic)


class LogicalResponseCollector(object):
    """Collect one logical response across its one registered triplicate send.

    Create one collector per logical request before sending copy ordinals 1..3.
    A schema-valid, identity-matching response with any response copy ordinal
    1..3 completes the operation. Further semantically equal copies are
    deduplicated; any conflicting semantic response copy makes the operation
    conflicted and ``complete`` false. The caller applies an absolute local
    monotonic deadline; this class never reads a clock or opens a socket.
    """

    def __init__(self, request, validator=None, max_wire_payload_bytes=MAX_WIRE_PAYLOAD_BYTES):
        if not isinstance(request, dict):
            raise TypeError("request must be a dict")
        if (isinstance(max_wire_payload_bytes, bool) or
                not isinstance(max_wire_payload_bytes, int) or
                max_wire_payload_bytes <= 0):
            raise ValueError("max_wire_payload_bytes must be a positive integer")
        self.validator = validator or load_wire_validator()
        request_error = request_validation_error(request)
        if request_error is not None:
            raise ValueError("request does not match the registered v3b2 shape: " + request_error)
        request_type = request.get("type")
        if request_type not in REQUEST_RESPONSE_TYPES:
            raise ValueError("request type is not registered")
        self.request = json.loads(canonical_json_bytes(request).decode("utf-8"))
        self.response_type = REQUEST_RESPONSE_TYPES[request_type]
        self.max_wire_payload_bytes = max_wire_payload_bytes
        self._accepted_response = None
        self._accepted_semantic = None
        self._seen_copy_ordinals = set()
        self._conflicted = False

    @property
    def complete(self):
        """Whether a valid logical response copy is available without conflict."""
        return self._accepted_response is not None and not self._conflicted

    @property
    def conflicted(self):
        return self._conflicted

    @property
    def seen_copy_ordinals(self):
        return tuple(sorted(self._seen_copy_ordinals))

    @property
    def accepted_response(self):
        if self._accepted_response is None:
            return None
        return json.loads(canonical_json_bytes(self._accepted_response).decode("utf-8"))

    def _matches_operation(self, response):
        request_type = self.request["type"]
        if response.get("type") != self.response_type:
            return False
        for field in COMMON_IDENTITY_FIELDS:
            if response.get(field) != self.request.get(field):
                return False
        for field in OPERATION_IDENTITY_FIELDS[request_type]:
            if response.get(field) != self.request.get(field):
                return False
        # Any request copy can be the first one observed by the server.
        caused_by = response.get("causedByRequestCopyOrdinal")
        return _is_json_integer(caused_by) and 1 <= caused_by <= 3

    def process_datagram(self, datagram):
        """Validate and classify one response payload without waiting for peers."""
        if not isinstance(datagram, (bytes, bytearray)):
            return {"status": "DROPPED", "reason": "DATAGRAM_NOT_BYTES"}
        payload = bytes(datagram)
        if len(payload) > self.max_wire_payload_bytes:
            return {"status": "DROPPED", "reason": "DATAGRAM_TOO_LARGE"}
        try:
            response = json.loads(payload.decode("utf-8"))
            if not isinstance(response, dict):
                return {"status": "DROPPED", "reason": "JSON_ROOT_NOT_OBJECT"}
            if canonical_json_bytes(response) != payload:
                return {"status": "DROPPED", "reason": "NONCANONICAL_JSON"}
        except (UnicodeDecodeError, ValueError, TypeError):
            return {"status": "DROPPED", "reason": "INVALID_OR_NONCANONICAL_JSON"}
        validation_error = response_validation_error(response)
        if validation_error is not None:
            return {"status": "DROPPED", "reason": "SCHEMA_INVALID:" + validation_error}

        if not self._matches_operation(response):
            return {"status": "NOT_FOR_OPERATION", "reason": "IDENTITY_OR_OPERATION_MISMATCH"}
        copy_ordinal = response.get("copyOrdinal")
        if not _is_json_integer(copy_ordinal) or not 1 <= copy_ordinal <= 3:
            return {"status": "DROPPED", "reason": "RESPONSE_COPY_ORDINAL_INVALID"}
        copy_ordinal = int(copy_ordinal)

        if self._conflicted:
            return {"status": "CONFLICTING_COPY", "reason": "COLLECTOR_ALREADY_CONFLICTED"}
        try:
            semantic = _semantic_response_bytes(response)
        except (TypeError, ValueError, UnicodeError):
            return {"status": "DROPPED", "reason": "RESPONSE_NOT_CANONICALIZABLE"}

        if self._accepted_response is None:
            self._accepted_response = response
            self._accepted_semantic = semantic
            self._seen_copy_ordinals.add(copy_ordinal)
            return {
                "status": "LOGICAL_RESPONSE_OBSERVED",
                "reason": "ONE_VALID_IDENTITY_MATCHED_COPY_SUFFICES",
                "responseCopyOrdinal": copy_ordinal,
            }

        if semantic != self._accepted_semantic:
            self._conflicted = True
            return {
                "status": "CONFLICTING_COPY",
                "reason": "SEMANTIC_RESPONSE_DIFFERS",
                "responseCopyOrdinal": copy_ordinal,
            }

        self._seen_copy_ordinals.add(copy_ordinal)
        return {
            "status": "DUPLICATE_RESPONSE_COPY",
            "reason": "SAME_LOGICAL_RESPONSE",
            "responseCopyOrdinal": copy_ordinal,
        }

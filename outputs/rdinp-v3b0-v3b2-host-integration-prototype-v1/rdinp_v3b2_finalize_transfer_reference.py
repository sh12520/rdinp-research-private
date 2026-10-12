#!/usr/bin/env python3
"""Pure local reference state machine for the unfrozen RDINP V3-B0 v3b2 transfer.

This module does not open sockets, claim host timing, sign certificates, or
implement the triplicate UDP scheduler. It specifies idempotent application
state transitions after a datagram has passed envelope/schema validation.
"""
import base64
import hashlib
import json
import math
import re


PROTOCOL = "6G-RDINP"
VERSION = "clock-implementation-qualification-v3b2"
EXPECTED_SAMPLES = 25
CHUNK_BYTES = 351
MAX_CERTIFICATE_BYTES = 65536
MAX_CERTIFICATE_CHUNKS = (MAX_CERTIFICATE_BYTES + CHUNK_BYTES - 1) // CHUNK_BYTES
MAX_COPY_ORDINAL = 3
TERMINAL_STATES = frozenset(("COMMITTED", "ABORTED", "REJECTED", "EXPIRED"))
WIRE_RESPONSE_BODY_FIELDS = {
    "B0_FINALIZE_BEGIN_ACK": ("accepted", "reasonCode", "expectedSampleCount"),
    "B0_FINALIZE_SAMPLE_ACK": ("accepted", "reasonCode", "sampleIndex"),
    "B0_FINALIZE_COMMIT_ACK": (
        "accepted", "reasonCode", "missingSampleIndexes", "certificateId",
        "certificateSha256", "certificatePayloadBytes", "certificateChunkBytes",
        "certificateChunkCount",
    ),
    "B0_FINALIZE_ABORT_ACK": (
        "accepted", "reasonCode", "terminalState", "stateDigest",
    ),
}
WIRE_RESPONSE_REQUEST_TYPES = {
    "B0_FINALIZE_BEGIN_ACK": "B0_FINALIZE_BEGIN",
    "B0_FINALIZE_SAMPLE_ACK": "B0_FINALIZE_SAMPLE",
    "B0_FINALIZE_COMMIT_ACK": "B0_FINALIZE_COMMIT",
    "B0_CERTIFICATE_CHUNK": "B0_CERTIFICATE_GET",
    "B0_FINALIZE_ABORT_ACK": "B0_FINALIZE_ABORT",
}


def _is_json_integer(value):
    """Match JSON Schema's mathematical integer semantics, excluding booleans."""
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return isinstance(value, float) and math.isfinite(value) and value.is_integer()


def encode_wire_response(request, response_type, outcome, ack_copy_ordinal,
                         caused_by_request_copy_ordinal):
    """Wrap an internal outcome in a closed protocol response envelope.

    The reference ledger returns internal state fields such as ``state`` for
    orchestration and tests. They are deliberately not copied to the wire.
    """
    expected_request_type = WIRE_RESPONSE_REQUEST_TYPES.get(response_type)
    if expected_request_type is None:
        raise ValueError("unknown v3b2 wire response type")
    _common(request, expected_request_type)
    for value, name in ((ack_copy_ordinal, "ack_copy_ordinal"),
                        (caused_by_request_copy_ordinal, "caused_by_request_copy_ordinal")):
        if not _is_json_integer(value) or not 1 <= value <= MAX_COPY_ORDINAL:
            raise ValueError(name + " must be 1..3")
    envelope = {
        "protocol": request["protocol"],
        "version": request["version"],
        "type": response_type,
        "studyRunId": request["studyRunId"],
        "trialId": request["trialId"],
        "probeId": request["probeId"],
        "transferId": request["transferId"],
        "copyOrdinal": ack_copy_ordinal,
        "causedByRequestCopyOrdinal": int(caused_by_request_copy_ordinal),
    }
    if response_type == "B0_CERTIFICATE_CHUNK":
        envelope["certificateSha256"] = outcome.get("certificateSha256", request.get("certificateSha256"))
        envelope["chunkIndex"] = outcome.get("chunkIndex", request.get("chunkIndex"))
        if outcome.get("accepted") is True:
            for field in ("chunkCount", "chunkDataBase64"):
                if field not in outcome:
                    raise ValueError("successful certificate chunk lacks " + field)
                envelope[field] = outcome[field]
        else:
            code = outcome.get("reasonCode")
            if code not in ("TRANSFER_NOT_OPEN", "IDENTITY_MISMATCH", "CHUNK_INDEX_INVALID"):
                raise ValueError("certificate chunk rejection has an invalid error code")
            envelope["errorCode"] = code
        return envelope

    for field in WIRE_RESPONSE_BODY_FIELDS[response_type]:
        if field in outcome:
            envelope[field] = outcome[field]
    if response_type == "B0_FINALIZE_COMMIT_ACK" and outcome.get("accepted") is True:
        certificate_sha = outcome.get("certificateSha256")
        if not isinstance(certificate_sha, str) or not re.match(r"^[0-9a-f]{64}$", certificate_sha):
            raise ValueError("successful commit outcome lacks certificate SHA-256")
        envelope["certificateId"] = "sha256:" + certificate_sha
    return envelope


def canonical_json_bytes(value):
    def reject_floats(item):
        if isinstance(item, float):
            raise TypeError("floating-point values are forbidden in v3b2 canonical data")
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise TypeError("canonical JSON object keys must be strings")
                reject_floats(child)
        elif isinstance(item, (list, tuple)):
            for child in item:
                reject_floats(child)

    reject_floats(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def sample_transcript_digest(samples):
    return sha256_hex(canonical_json_bytes(samples))


def _identity(envelope):
    fields = ("studyRunId", "trialId", "probeId", "transferId")
    if any(not isinstance(envelope.get(field), str) or not envelope[field]
           for field in fields):
        raise ValueError("missing or invalid transfer identity")
    if any(len(envelope[field]) > limit for field, limit in
           (("studyRunId", 40), ("trialId", 32), ("probeId", 73))):
        raise ValueError("transfer identity field exceeds its schema bound")
    identifier_pattern = re.compile(r"^[A-Za-z0-9._:-]+$")
    if any(not identifier_pattern.match(envelope[field]) for field in fields[:3]):
        raise ValueError("transfer identity fields must use the bounded ASCII identifier alphabet")
    if not re.match(r"^[0-9a-f]{32}$", envelope["transferId"]):
        raise ValueError("transferId must be 128-bit lowercase hexadecimal")
    return tuple(envelope[field] for field in fields)


def _copy_ordinal(envelope):
    value = envelope.get("copyOrdinal")
    if not _is_json_integer(value) or not 1 <= value <= MAX_COPY_ORDINAL:
        raise ValueError("copyOrdinal must be 1..3")
    return int(value)


def _common(envelope, expected_type):
    if envelope.get("protocol") != PROTOCOL or envelope.get("version") != VERSION:
        raise ValueError("protocol/version mismatch")
    if envelope.get("type") != expected_type:
        raise ValueError("unexpected message type")
    _copy_ordinal(envelope)
    return _identity(envelope)


class TransferLedger(object):
    """Single-process deterministic application ledger; caller serializes transitions."""

    def __init__(self, lease_duration_ns, certificate_builder=None,
                 semantic_validator=None, max_transfers=15,
                 max_active_transfers=1):
        if isinstance(lease_duration_ns, bool) or not isinstance(lease_duration_ns, int) or lease_duration_ns <= 0:
            raise ValueError("lease_duration_ns must be a positive integer")
        self.lease_duration_ns = lease_duration_ns
        if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers <= 0:
            raise ValueError("max_transfers must be a positive integer")
        self.max_transfers = max_transfers
        if isinstance(max_active_transfers, bool) or not isinstance(max_active_transfers, int) or max_active_transfers <= 0:
            raise ValueError("max_active_transfers must be a positive integer")
        self.max_active_transfers = max_active_transfers
        self.certificate_builder = certificate_builder or self._default_certificate
        self.semantic_validator = semantic_validator or (lambda samples: True)
        self.transfers = {}
        self.nonce_bindings = {}

    @staticmethod
    def _default_certificate(transfer, samples, transcript_digest):
        return canonical_json_bytes({
            "candidate": True,
            "sampleCount": len(samples),
            "studyRunId": transfer["identity"][0],
            "trialId": transfer["identity"][1],
            "probeId": transfer["identity"][2],
            "transferId": transfer["identity"][3],
            "transcriptSha256": transcript_digest,
        })

    @staticmethod
    def _state_digest(transfer):
        body = {
            "identity": list(transfer["identity"]),
            "state": transfer["state"],
            "sampleCount": len(transfer["samples"]),
            "transcriptSha256": transfer["transcriptSha256"],
            "certificateSha256": transfer.get("certificateSha256"),
        }
        return sha256_hex(canonical_json_bytes(body))

    def _expire_open(self, transfer, now_ns):
        if transfer["state"] == "OPEN" and now_ns >= transfer["leaseDeadlineNs"]:
            transfer["state"] = "EXPIRED"
            transfer["stateDigest"] = self._state_digest(transfer)
        if transfer["state"] == "COMMITTED" and now_ns >= transfer["leaseDeadlineNs"]:
            # Keep the immutable terminal fact and certificate digest, but bound
            # retained certificate payload bytes by the original fixed lease.
            transfer["certificateBytes"] = None

    def begin(self, envelope, now_ns):
        identity = _common(envelope, "B0_FINALIZE_BEGIN")
        if isinstance(now_ns, bool) or not isinstance(now_ns, int) or now_ns < 0:
            raise ValueError("now_ns must be a nonnegative local monotonic time")
        nonce = envelope.get("challengeNonce")
        client_boot = envelope.get("clientBootId")
        sample_count = envelope.get("expectedSampleCount")
        transcript = envelope.get("sampleTranscriptSha256")
        if not isinstance(nonce, str) or not re.match(r"^[0-9a-f]{64}$", nonce):
            raise ValueError("challengeNonce must be a SHA-256 hex string")
        if not isinstance(client_boot, str) or not re.match(r"^[A-Za-z0-9._:-]{1,64}$", client_boot):
            raise ValueError("clientBootId must be a bounded ASCII identifier")
        if sample_count != EXPECTED_SAMPLES or isinstance(sample_count, bool):
            raise ValueError("expectedSampleCount must equal 25")
        if not isinstance(transcript, str) or not re.match(r"^[0-9a-f]{64}$", transcript):
            raise ValueError("sampleTranscriptSha256 must be SHA-256 hex")

        # copyOrdinal is intentionally excluded from semantic identity.
        semantic = {key: value for key, value in envelope.items() if key != "copyOrdinal"}
        begin_digest = sha256_hex(canonical_json_bytes(semantic))
        nonce_key = (identity[:3], nonce)
        binding = self.nonce_bindings.get(nonce_key)
        if binding is not None and binding != (identity[3], begin_digest):
            # Reject the new begin without mutating the transfer already bound to this nonce.
            return {"accepted": False, "reasonCode": "NONCE_REPLAY_OR_COLLISION",
                    "expectedSampleCount": EXPECTED_SAMPLES}

        existing = self.transfers.get(identity[3])
        if existing is not None:
            if existing["identity"] == identity and existing["beginDigest"] == begin_digest:
                self._expire_open(existing, now_ns)
                return {"accepted": True, "reasonCode": "IDENTICAL_REPLAY",
                        "expectedSampleCount": EXPECTED_SAMPLES,
                        "state": existing["state"]}
            # Conflicting identity never overwrites or poisons the existing transfer.
            return {"accepted": False, "reasonCode": "TRANSFER_COLLISION",
                    "expectedSampleCount": EXPECTED_SAMPLES}

        if len(self.transfers) >= self.max_transfers:
            return {"accepted": False, "reasonCode": "RESOURCE_LIMIT",
                    "expectedSampleCount": EXPECTED_SAMPLES}
        active_count = sum(1 for current in self.transfers.values()
                           if current["state"] == "OPEN")
        if active_count >= self.max_active_transfers:
            return {"accepted": False, "reasonCode": "RESOURCE_LIMIT",
                    "expectedSampleCount": EXPECTED_SAMPLES}

        self.nonce_bindings[nonce_key] = (identity[3], begin_digest)
        transfer = {
            "identity": identity,
            "beginDigest": begin_digest,
            "clientBootId": client_boot,
            "challengeNonce": nonce,
            "transcriptSha256": transcript,
            "leaseDeadlineNs": now_ns + self.lease_duration_ns,
            "state": "OPEN",
            "samples": {},
            "certificateBytes": None,
            "certificateSha256": None,
            "terminalReason": None,
        }
        self.transfers[identity[3]] = transfer
        return {"accepted": True, "reasonCode": "ACCEPTED",
                "expectedSampleCount": EXPECTED_SAMPLES, "state": "OPEN"}

    def _find(self, envelope, message_type, now_ns):
        identity = _common(envelope, message_type)
        if isinstance(now_ns, bool) or not isinstance(now_ns, int) or now_ns < 0:
            raise ValueError("now_ns must be a nonnegative local monotonic time")
        transfer = self.transfers.get(identity[3])
        if transfer is None or transfer["identity"] != identity:
            return identity, None
        self._expire_open(transfer, now_ns)
        return identity, transfer

    def add_sample(self, envelope, now_ns):
        identity, transfer = self._find(envelope, "B0_FINALIZE_SAMPLE", now_ns)
        if transfer is None:
            return {"accepted": False, "reasonCode": "TRANSFER_NOT_OPEN",
                    "sampleIndex": envelope.get("sampleIndex")}
        sample_index = envelope.get("sampleIndex")
        sample = envelope.get("sample")
        if not _is_json_integer(sample_index) or not 1 <= sample_index <= EXPECTED_SAMPLES:
            raise ValueError("sampleIndex must be in 1..25")
        sample_index = int(sample_index)
        if transfer["state"] != "OPEN":
            return {"accepted": False, "reasonCode": "TRANSFER_NOT_OPEN",
                    "sampleIndex": sample_index, "state": transfer["state"]}
        if (not isinstance(sample, dict) or
                not _is_json_integer(sample.get("sequence")) or
                sample.get("sequence") != sample_index):
            transfer["state"] = "REJECTED"
            transfer["terminalReason"] = "SAMPLE_SEMANTIC_REJECTED"
            transfer["stateDigest"] = self._state_digest(transfer)
            return {"accepted": False, "reasonCode": "SAMPLE_SEMANTIC_REJECTED",
                    "sampleIndex": sample_index, "state": "REJECTED"}
        prior = transfer["samples"].get(sample_index)
        if prior is not None:
            if prior == sample:
                return {"accepted": True, "reasonCode": "IDENTICAL_REPLAY",
                        "sampleIndex": sample_index, "state": "OPEN"}
            transfer["state"] = "REJECTED"
            transfer["terminalReason"] = "SAMPLE_COLLISION"
            transfer["stateDigest"] = self._state_digest(transfer)
            return {"accepted": False, "reasonCode": "SAMPLE_COLLISION",
                    "sampleIndex": sample_index, "state": "REJECTED"}

        transfer["samples"][sample_index] = sample
        return {"accepted": True, "reasonCode": "ACCEPTED",
                "sampleIndex": sample_index, "state": "OPEN"}

    def commit(self, envelope, now_ns):
        identity, transfer = self._find(envelope, "B0_FINALIZE_COMMIT", now_ns)
        if transfer is None:
            return {"accepted": False, "reasonCode": "TRANSFER_NOT_OPEN",
                    "missingSampleIndexes": list(range(1, EXPECTED_SAMPLES + 1))}
        semantic = {key: value for key, value in envelope.items() if key != "copyOrdinal"}
        commit_digest = sha256_hex(canonical_json_bytes(semantic))
        if transfer["state"] == "COMMITTED":
            if transfer.get("commitRequestDigest") == commit_digest:
                return self._commit_ack(transfer, "CANDIDATE_READY")
            return {"accepted": False, "reasonCode": "COMMIT_COLLISION",
                    "missingSampleIndexes": [], "state": "COMMITTED"}
        if transfer["state"] != "OPEN":
            return {"accepted": False, "reasonCode": "TRANSFER_NOT_OPEN",
                    "missingSampleIndexes": [], "state": transfer["state"]}
        if envelope.get("expectedSampleCount") != EXPECTED_SAMPLES:
            self._reject(transfer, "IDENTITY_MISMATCH")
            return {"accepted": False, "reasonCode": "IDENTITY_MISMATCH",
                    "missingSampleIndexes": [], "state": transfer["state"]}

        missing = [index for index in range(1, EXPECTED_SAMPLES + 1)
                   if index not in transfer["samples"]]
        if missing:
            return {"accepted": False, "reasonCode": "MISSING_SAMPLES",
                    "missingSampleIndexes": missing, "state": "OPEN"}
        samples = [transfer["samples"][index]
                   for index in range(1, EXPECTED_SAMPLES + 1)]
        digest = sample_transcript_digest(samples)
        supplied_digest = envelope.get("sampleTranscriptSha256")
        if digest != transfer["transcriptSha256"] or digest != supplied_digest:
            self._reject(transfer, "TRANSCRIPT_MISMATCH")
            return {"accepted": False, "reasonCode": "TRANSCRIPT_MISMATCH",
                    "missingSampleIndexes": [], "state": transfer["state"]}
        if not self.semantic_validator(samples):
            self._reject(transfer, "SAMPLE_SEMANTIC_REJECTED")
            return {"accepted": False, "reasonCode": "SAMPLE_SEMANTIC_REJECTED",
                    "missingSampleIndexes": [], "state": transfer["state"]}

        certificate = self.certificate_builder(transfer, samples, digest)
        if not isinstance(certificate, bytes) or not certificate or len(certificate) > MAX_CERTIFICATE_BYTES:
            self._reject(transfer, "CERTIFICATE_SIZE_INVALID")
            return {"accepted": False, "reasonCode": "CERTIFICATE_SIZE_INVALID",
                    "missingSampleIndexes": [], "state": transfer["state"]}
        transfer["certificateBytes"] = certificate
        transfer["certificatePayloadBytes"] = len(certificate)
        transfer["certificateSha256"] = sha256_hex(certificate)
        transfer["certificateChunkCount"] = (len(certificate) + CHUNK_BYTES - 1) // CHUNK_BYTES
        transfer["commitRequestDigest"] = commit_digest
        transfer["state"] = "COMMITTED"
        transfer["terminalReason"] = "CANDIDATE_READY"
        transfer["stateDigest"] = self._state_digest(transfer)
        return self._commit_ack(transfer, "CANDIDATE_READY")

    @staticmethod
    def _commit_ack(transfer, reason):
        return {"accepted": True, "reasonCode": reason, "missingSampleIndexes": [],
                "certificateId": "sha256:" + transfer["certificateSha256"],
                "certificateSha256": transfer["certificateSha256"],
                "certificatePayloadBytes": transfer["certificatePayloadBytes"],
                "certificateChunkBytes": CHUNK_BYTES,
                "certificateChunkCount": transfer["certificateChunkCount"],
                "state": transfer["state"]}

    @staticmethod
    def _reject(transfer, reason):
        transfer["state"] = "REJECTED"
        transfer["terminalReason"] = reason
        transfer["certificateBytes"] = None
        transfer["certificateSha256"] = None
        transfer["stateDigest"] = TransferLedger._state_digest(transfer)

    def get_chunk(self, envelope, now_ns):
        identity, transfer = self._find(envelope, "B0_CERTIFICATE_GET", now_ns)
        if (transfer is None or transfer["state"] != "COMMITTED" or
                transfer["certificateBytes"] is None):
            return {"accepted": False, "reasonCode": "TRANSFER_NOT_OPEN"}
        if envelope.get("certificateSha256") != transfer["certificateSha256"]:
            return {"accepted": False, "reasonCode": "IDENTITY_MISMATCH"}
        index = envelope.get("chunkIndex")
        if not _is_json_integer(index) or not 0 <= index < transfer["certificateChunkCount"]:
            return {"accepted": False, "reasonCode": "CHUNK_INDEX_INVALID"}
        index = int(index)
        start = index * CHUNK_BYTES
        chunk = transfer["certificateBytes"][start:start + CHUNK_BYTES]
        return {"accepted": True, "reasonCode": "CHUNK_READY",
                "certificateSha256": transfer["certificateSha256"],
                "chunkIndex": index, "chunkCount": transfer["certificateChunkCount"],
                "chunkDataBase64": base64.b64encode(chunk).decode("ascii")}

    def abort(self, envelope, now_ns):
        identity = _common(envelope, "B0_FINALIZE_ABORT")
        failed_phase = envelope.get("failedPhase")
        allowed_phases = ("BEGIN", "SAMPLE_BATCH", "COMMIT", "CERTIFICATE_GET",
                          "LOCAL_VALIDATION", "LOCAL_DEADLINE")
        allowed_reasons = ("PHASE_DEADLINE", "INVALID_RESPONSE", "IDENTITY_MISMATCH",
                           "DIGEST_MISMATCH", "SIZE_LIMIT", "SEMANTIC_REJECTED",
                           "LOCAL_RESOURCE_ADMISSION_FAILED")
        if failed_phase not in allowed_phases or envelope.get("reasonCode") not in allowed_reasons:
            raise ValueError("abort phase or reason code is invalid")
        transfer = self.transfers.get(identity[3])
        if transfer is None or transfer["identity"] != identity:
            return {"accepted": False, "reasonCode": "UNKNOWN_TRANSFER",
                    "terminalState": "UNKNOWN", "stateDigest": sha256_hex(canonical_json_bytes(list(identity)))}
        self._expire_open(transfer, now_ns)
        failure_digest = envelope.get("failureDigest")
        reason_code = envelope.get("reasonCode")
        if not isinstance(failure_digest, str) or not re.match(r"^[0-9a-f]{64}$", failure_digest):
            raise ValueError("abort requires a failure digest and reason code")
        if transfer["state"] == "OPEN":
            transfer["state"] = "ABORTED"
            transfer["terminalReason"] = reason_code
            transfer["failureDigest"] = failure_digest
            transfer["stateDigest"] = self._state_digest(transfer)
            return {"accepted": True, "reasonCode": "ABORTED",
                    "terminalState": "ABORTED", "stateDigest": transfer["stateDigest"]}
        if transfer["state"] == "ABORTED":
            same = (transfer.get("terminalReason") == reason_code and
                    transfer.get("failureDigest") == failure_digest)
            return {"accepted": same, "reasonCode": "IDENTICAL_REPLAY" if same else "ALREADY_ABORTED",
                    "terminalState": "ABORTED", "stateDigest": transfer["stateDigest"]}
        if transfer["state"] == "COMMITTED":
            return {"accepted": False, "reasonCode": "COMMITTED_TOO_LATE",
                    "terminalState": "COMMITTED", "stateDigest": transfer["stateDigest"]}
        if transfer["state"] == "REJECTED":
            return {"accepted": False, "reasonCode": "ALREADY_REJECTED",
                    "terminalState": "REJECTED", "stateDigest": transfer["stateDigest"]}
        return {"accepted": False, "reasonCode": "TRANSFER_EXPIRED",
                "terminalState": "EXPIRED", "stateDigest": transfer["stateDigest"]}

    def snapshot(self, transfer_id, now_ns):
        transfer = self.transfers.get(transfer_id)
        if transfer is None:
            return None
        self._expire_open(transfer, now_ns)
        return {"identity": transfer["identity"], "state": transfer["state"],
                "sampleCount": len(transfer["samples"]),
                "leaseDeadlineNs": transfer["leaseDeadlineNs"],
                "stateDigest": transfer.get("stateDigest")}

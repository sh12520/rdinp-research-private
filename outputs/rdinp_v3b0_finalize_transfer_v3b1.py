#!/usr/bin/env python3
"""Offline reference model for the RDINP V3-B0 finalize-transfer v3b1 draft.

This module performs no networking and does not modify the preserved v2 trial.
"""
from __future__ import print_function

import base64
import binascii
import hashlib
import json


VERSION = "clock-implementation-qualification-v3b1"
MAX_UDP_APPLICATION_BYTES = 1000
CERTIFICATE_CHUNK_BYTES = 384
MAX_CERTIFICATE_BYTES = 65536
MAX_CERTIFICATE_CHUNKS = (MAX_CERTIFICATE_BYTES + CERTIFICATE_CHUNK_BYTES - 1) // CERTIFICATE_CHUNK_BYTES


class WireSizeExceeded(ValueError):
    pass


class TransferRejected(ValueError):
    pass


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(raw):
    return hashlib.sha256(raw).hexdigest()


def sample_transcript_sha256(samples):
    return sha256_hex(canonical_bytes(samples))


def parse_datagram(raw):
    """Apply the byte cap before decoding; accept canonical JSON objects only."""
    if not isinstance(raw, bytes):
        raise TransferRejected("datagram-not-bytes")
    if len(raw) > MAX_UDP_APPLICATION_BYTES:
        raise WireSizeExceeded("received payload {} exceeds {} bytes".format(
            len(raw), MAX_UDP_APPLICATION_BYTES))
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise TransferRejected("datagram-json-invalid")
    if not isinstance(document, dict):
        raise TransferRejected("datagram-not-object")
    if canonical_bytes(document) != raw:
        raise TransferRejected("datagram-not-canonical")
    return document


def build_message(message_type, identity, transfer_id, control_attempt, **body):
    if not isinstance(transfer_id, str) or len(transfer_id) != 32 or any(
            char not in "0123456789abcdef" for char in transfer_id):
        raise TransferRejected("invalid-transfer-id")
    if not isinstance(control_attempt, int) or control_attempt < 1 or control_attempt > 9:
        raise TransferRejected("control-attempt-out-of-range")
    if set(body).intersection({"protocol", "version", "type", "studyRunId", "trialId",
                               "probeId", "transferId", "controlAttempt"}):
        raise TransferRejected("body-overrides-envelope-field")
    message = {
        "protocol": "6G-RDINP",
        "version": VERSION,
        "type": message_type,
        "studyRunId": identity["studyRunId"],
        "trialId": identity["trialId"],
        "probeId": identity["probeId"],
        "transferId": transfer_id,
        "controlAttempt": control_attempt,
    }
    message.update(body)
    wire = canonical_bytes(message)
    if len(wire) > MAX_UDP_APPLICATION_BYTES:
        raise WireSizeExceeded("canonical payload {} exceeds {} bytes".format(
            len(wire), MAX_UDP_APPLICATION_BYTES))
    return message


class SampleTransfer(object):
    """Single-process state model; caller must persist OPEN/COMMITTED state."""

    def __init__(self, expected_count, expected_digest):
        if expected_count != 25:
            raise TransferRejected("sample-count-out-of-profile")
        if (not isinstance(expected_digest, str) or len(expected_digest) != 64 or
                any(char not in "0123456789abcdef" for char in expected_digest)):
            raise TransferRejected("invalid-transcript-digest")
        self.expected_count = expected_count
        self.expected_digest = expected_digest
        self._samples = {}
        self._committed = None

    def put(self, index, sample):
        if self._committed is not None:
            raise TransferRejected("transfer-already-committed")
        if not isinstance(index, int) or index < 1 or index > self.expected_count:
            raise TransferRejected("sample-index-out-of-range")
        if not isinstance(sample, dict) or sample.get("sequence") != index:
            raise TransferRejected("sample-sequence-index-mismatch")
        digest = sha256_hex(canonical_bytes(sample))
        old = self._samples.get(index)
        if old is not None:
            if old[0] != digest:
                raise TransferRejected("sample-collision")
            return "IDENTICAL_REPLAY"
        self._samples[index] = (digest, sample)
        return "ACCEPTED"

    def commit(self):
        if self._committed is not None:
            return list(self._committed)
        missing = [index for index in range(1, self.expected_count + 1)
                   if index not in self._samples]
        if missing:
            return missing
        ordered = [self._samples[index][1]
                   for index in range(1, self.expected_count + 1)]
        if sample_transcript_sha256(ordered) != self.expected_digest:
            raise TransferRejected("transcript-digest-mismatch")
        self._committed = ordered
        return list(self._committed)


def make_certificate_chunks(certificate, identity, transfer_id, control_attempt=1):
    raw = canonical_bytes(certificate)
    if not raw or len(raw) > MAX_CERTIFICATE_BYTES:
        raise TransferRejected("certificate-size-out-of-range")
    digest = sha256_hex(raw)
    raw_chunks = [raw[start:start + CERTIFICATE_CHUNK_BYTES]
                  for start in range(0, len(raw), CERTIFICATE_CHUNK_BYTES)]
    if len(raw_chunks) > MAX_CERTIFICATE_CHUNKS:
        raise TransferRejected("certificate-chunk-count-out-of-range")
    result = []
    for index, raw_chunk in enumerate(raw_chunks):
        result.append(build_message(
            "B0_CERTIFICATE_CHUNK", identity, transfer_id, control_attempt,
            certificateSha256=digest,
            chunkIndex=index,
            chunkCount=len(raw_chunks),
            chunkDataBase64=base64.b64encode(raw_chunk).decode("ascii")))
    metadata = {
        "certificateSha256": digest,
        "certificatePayloadBytes": len(raw),
        "certificateChunkBytes": CERTIFICATE_CHUNK_BYTES,
        "certificateChunkCount": len(raw_chunks),
    }
    return metadata, result


def assemble_certificate_chunks(chunks, expected_digest, expected_bytes):
    if not isinstance(chunks, list) or not chunks:
        raise TransferRejected("certificate-chunks-empty")
    if not isinstance(expected_bytes, int) or expected_bytes < 1 or expected_bytes > MAX_CERTIFICATE_BYTES:
        raise TransferRejected("certificate-size-out-of-range")
    count = chunks[0].get("chunkCount")
    if not isinstance(count, int) or count < 1 or count > MAX_CERTIFICATE_CHUNKS or len(chunks) != count:
        raise TransferRejected("certificate-chunk-count-mismatch")
    indexed = {}
    for chunk in chunks:
        if (chunk.get("certificateSha256") != expected_digest or
                chunk.get("chunkCount") != count):
            raise TransferRejected("certificate-chunk-binding-mismatch")
        index = chunk.get("chunkIndex")
        if not isinstance(index, int) or index < 0 or index >= count or index in indexed:
            raise TransferRejected("certificate-chunk-index-duplicate-or-invalid")
        try:
            encoded = chunk["chunkDataBase64"]
            decoded = base64.b64decode(encoded.encode("ascii"), validate=True)
        except (KeyError, UnicodeEncodeError, binascii.Error, ValueError):
            raise TransferRejected("certificate-chunk-base64-invalid")
        if base64.b64encode(decoded).decode("ascii") != encoded:
            raise TransferRejected("certificate-chunk-base64-noncanonical")
        indexed[index] = decoded
    if sorted(indexed) != list(range(count)):
        raise TransferRejected("certificate-chunk-index-missing")
    raw = b"".join(indexed[index] for index in range(count))
    if len(raw) != expected_bytes:
        raise TransferRejected("certificate-byte-length-mismatch")
    if sha256_hex(raw) != expected_digest:
        raise TransferRejected("certificate-digest-mismatch")
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise TransferRejected("certificate-json-invalid")
    if canonical_bytes(document) != raw:
        raise TransferRejected("certificate-not-canonical")
    return document


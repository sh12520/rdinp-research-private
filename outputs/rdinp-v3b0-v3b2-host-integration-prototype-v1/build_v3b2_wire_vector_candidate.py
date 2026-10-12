#!/usr/bin/env python3
"""Print maximum legal canonical wire vectors for the unfrozen local v3b2 schema."""
import hashlib
import json
from pathlib import Path

from rdinp_v3b2_datagram_endpoint import (
    MAX_WIRE_PAYLOAD_BYTES,
    load_wire_validator,
    request_validation_error,
)
from rdinp_v3b2_finalize_transfer_reference import (
    CHUNK_BYTES,
    MAX_CERTIFICATE_BYTES,
    MAX_CERTIFICATE_CHUNKS,
    PROTOCOL,
    VERSION,
    canonical_json_bytes,
)
from rdinp_v3b2_response_collector import response_validation_error


HERE = Path(__file__).resolve().parent
SCHEMA_PATH = HERE / "rdinp-v3b0-finalize-transfer-v3b2.schema.json"


def base(message_type, response=False):
    item = {
        "protocol": PROTOCOL,
        "version": VERSION,
        "type": message_type,
        "studyRunId": "R" * 40,
        "trialId": "T" * 32,
        "probeId": "P" * 73,
        "transferId": "f" * 32,
        "copyOrdinal": 3,
    }
    if response:
        item["causedByRequestCopyOrdinal"] = 3
    return item


def candidates():
    digest = "c" * 64
    sample = {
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

    begin = base("B0_FINALIZE_BEGIN")
    begin.update({
        "challengeNonce": "a" * 64,
        "clientBootId": "B" * 64,
        "expectedSampleCount": 25,
        "sampleTranscriptSha256": "b" * 64,
        "issuedClientWallNs": "9" * 20,
        "issuedClientMonotonicNs": "9" * 20,
    })

    sample_request = base("B0_FINALIZE_SAMPLE")
    sample_request.update({"sampleIndex": 25, "sample": sample})

    commit = base("B0_FINALIZE_COMMIT")
    commit.update({"expectedSampleCount": 25, "sampleTranscriptSha256": "b" * 64})

    get_chunk = base("B0_CERTIFICATE_GET")
    get_chunk.update({"certificateSha256": digest, "chunkIndex": MAX_CERTIFICATE_CHUNKS - 1})

    abort = base("B0_FINALIZE_ABORT")
    abort.update({
        "failedPhase": "LOCAL_VALIDATION",
        "reasonCode": "LOCAL_RESOURCE_ADMISSION_FAILED",
        "failureDigest": digest,
    })

    begin_acks = []
    for accepted, reason in (
        (True, "ACCEPTED"),
        (True, "IDENTICAL_REPLAY"),
        (False, "TRANSFER_COLLISION"),
        (False, "NONCE_REPLAY_OR_COLLISION"),
        (False, "IDENTITY_MISMATCH"),
        (False, "RESOURCE_LIMIT"),
    ):
        ack = base("B0_FINALIZE_BEGIN_ACK", response=True)
        ack.update({"accepted": accepted, "reasonCode": reason, "expectedSampleCount": 25})
        begin_acks.append(ack)

    sample_acks = []
    for accepted, reason in (
        (True, "ACCEPTED"),
        (True, "IDENTICAL_REPLAY"),
        (False, "TRANSFER_NOT_OPEN"),
        (False, "SAMPLE_COLLISION"),
        (False, "SAMPLE_SEMANTIC_REJECTED"),
        (False, "IDENTITY_MISMATCH"),
    ):
        ack = base("B0_FINALIZE_SAMPLE_ACK", response=True)
        ack.update({"accepted": accepted, "reasonCode": reason, "sampleIndex": 25})
        sample_acks.append(ack)

    commit_acks = []
    success = base("B0_FINALIZE_COMMIT_ACK", response=True)
    success.update({
        "accepted": True,
        "reasonCode": "CANDIDATE_READY",
        "missingSampleIndexes": [],
        "certificateId": "sha256:" + digest,
        "certificateSha256": digest,
        "certificatePayloadBytes": MAX_CERTIFICATE_BYTES,
        "certificateChunkBytes": CHUNK_BYTES,
        "certificateChunkCount": MAX_CERTIFICATE_CHUNKS,
    })
    commit_acks.append(success)
    failure_reasons = (
        "MISSING_SAMPLES", "TRANSCRIPT_MISMATCH", "SAMPLE_SEMANTIC_REJECTED",
        "IDENTITY_MISMATCH", "TRANSFER_NOT_OPEN", "COMMIT_COLLISION",
        "CERTIFICATE_SIZE_INVALID",
    )
    for reason in failure_reasons:
        ack = base("B0_FINALIZE_COMMIT_ACK", response=True)
        ack.update({
            "accepted": False,
            "reasonCode": reason,
            "missingSampleIndexes": list(range(1, 26)) if reason == "MISSING_SAMPLES" else [],
        })
        commit_acks.append(ack)

    chunks = []
    full_chunk = base("B0_CERTIFICATE_CHUNK", response=True)
    full_chunk.update({
        "certificateSha256": digest,
        # The final chunk is only 250 bytes at the 65,536-byte certificate
        # maximum. Use the penultimate index to retain a legal full 351-byte
        # chunk while still exercising the three-digit index width.
        "chunkIndex": MAX_CERTIFICATE_CHUNKS - 2,
        "chunkCount": MAX_CERTIFICATE_CHUNKS,
        "chunkDataBase64": "A" * (4 * ((CHUNK_BYTES + 2) // 3)),
    })
    chunks.append(full_chunk)
    for error_code in ("TRANSFER_NOT_OPEN", "IDENTITY_MISMATCH", "CHUNK_INDEX_INVALID"):
        error = base("B0_CERTIFICATE_CHUNK", response=True)
        error.update({
            "certificateSha256": digest,
            "chunkIndex": MAX_CERTIFICATE_CHUNKS - 1,
            "errorCode": error_code,
        })
        chunks.append(error)

    abort_acks = []
    for accepted, reason, terminal in (
        (True, "ABORTED", "ABORTED"),
        (True, "IDENTICAL_REPLAY", "ABORTED"),
        (False, "COMMITTED_TOO_LATE", "COMMITTED"),
        (False, "ALREADY_ABORTED", "ABORTED"),
        (False, "ALREADY_REJECTED", "REJECTED"),
        (False, "TRANSFER_EXPIRED", "EXPIRED"),
        (False, "UNKNOWN_TRANSFER", "UNKNOWN"),
    ):
        ack = base("B0_FINALIZE_ABORT_ACK", response=True)
        ack.update({
            "accepted": accepted,
            "reasonCode": reason,
            "terminalState": terminal,
            "stateDigest": digest,
        })
        abort_acks.append(ack)

    return {
        "B0_FINALIZE_BEGIN": [begin],
        "B0_FINALIZE_BEGIN_ACK": begin_acks,
        "B0_FINALIZE_SAMPLE": [sample_request],
        "B0_FINALIZE_SAMPLE_ACK": sample_acks,
        "B0_FINALIZE_COMMIT": [commit],
        "B0_FINALIZE_COMMIT_ACK": commit_acks,
        "B0_CERTIFICATE_GET": [get_chunk],
        "B0_CERTIFICATE_CHUNK": chunks,
        "B0_FINALIZE_ABORT": [abort],
        "B0_FINALIZE_ABORT_ACK": abort_acks,
    }


def build_ledger():
    validator = load_wire_validator(SCHEMA_PATH)
    message_sets = candidates()
    entries = {}
    for message_type, variants in message_sets.items():
        best = None
        for variant in variants:
            payload = canonical_json_bytes(variant)
            error = (request_validation_error(variant)
                     if message_type in {
                         "B0_FINALIZE_BEGIN", "B0_FINALIZE_SAMPLE",
                         "B0_FINALIZE_COMMIT", "B0_CERTIFICATE_GET",
                         "B0_FINALIZE_ABORT",
                     } else response_validation_error(variant))
            if error is not None or not validator.is_valid(variant):
                raise AssertionError("%s vector is invalid: %s" % (message_type, error))
            if best is None or len(payload) > best["maximumCanonicalUtf8Bytes"]:
                best = {
                    "maximumCanonicalUtf8Bytes": len(payload),
                    "variantCountChecked": len(variants),
                    "payloadSha256": hashlib.sha256(payload).hexdigest(),
                    "withinPayloadCap": len(payload) <= MAX_WIRE_PAYLOAD_BYTES,
                }
        entries[message_type] = best
    maximum = max(item["maximumCanonicalUtf8Bytes"] for item in entries.values())
    return {
        "status": "UNFROZEN_LOCAL_SCHEMA_VECTOR_CANDIDATE",
        "maximumUdpPayloadBytes": MAX_WIRE_PAYLOAD_BYTES,
        "allAtOrBelowLimit": maximum <= MAX_WIRE_PAYLOAD_BYTES,
        "maximumObservedPayloadBytes": maximum,
        "schemaSha256": hashlib.sha256(SCHEMA_PATH.read_bytes()).hexdigest(),
        "messages": entries,
    }


if __name__ == "__main__":
    print(json.dumps(build_ledger(), sort_keys=True, indent=2))

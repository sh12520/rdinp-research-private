#!/usr/bin/env python3
"""Build exact canonical UTF-8 size vectors for the v3b2 JSON message schema."""
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
SCHEMA_PATH = HERE / "rdinp-v3b0-finalize-transfer-v3b2.schema.json"
OUTPUT_PATH = HERE / "rdinp-v3b0-finalize-transfer-v3b2-wire-vectors-v1-20260924.json"
MAX_WIRE_BYTES = 1000
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)


def canonical_json_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def message(message_type, response=False, **fields):
    result = {
        "protocol": "6G-RDINP",
        "version": "clock-implementation-qualification-v3b2",
        "type": message_type,
        "studyRunId": "R" * 40,
        "trialId": "T" * 32,
        "probeId": "P" * 32,
        "transferId": "a" * 32,
        "copyOrdinal": 3,
    }
    if response:
        result["causedByRequestCopyOrdinal"] = 3
    result.update(fields)
    return result


def sample_vector():
    return {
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


def candidate_vectors():
    largest_missing_list = list(range(1, 26))
    base = [
        message("B0_FINALIZE_BEGIN", challengeNonce="c" * 64,
                clientBootId="B" * 64, expectedSampleCount=25,
                sampleTranscriptSha256="d" * 64,
                issuedClientWallNs="9" * 20,
                issuedClientMonotonicNs="9" * 20),
        message("B0_FINALIZE_BEGIN_ACK", True, accepted=False,
                reasonCode="NONCE_REPLAY_OR_COLLISION", expectedSampleCount=25),
        message("B0_FINALIZE_SAMPLE", sampleIndex=25, sample=sample_vector()),
        message("B0_FINALIZE_SAMPLE_ACK", True, accepted=False,
                reasonCode="SAMPLE_SEMANTIC_REJECTED", sampleIndex=25),
        message("B0_FINALIZE_COMMIT", expectedSampleCount=25,
                sampleTranscriptSha256="d" * 64),
        message("B0_CERTIFICATE_GET", certificateSha256="e" * 64,
                chunkIndex=170),
        message("B0_CERTIFICATE_CHUNK", True,
                certificateSha256="e" * 64, chunkIndex=170, chunkCount=171,
                chunkDataBase64="A" * 512),
        message("B0_FINALIZE_ABORT", failedPhase="LOCAL_VALIDATION",
                reasonCode="LOCAL_RESOURCE_ADMISSION_FAILED",
                failureDigest="f" * 64),
    ]

    # Both mutually exclusive COMMIT_ACK branches are measured so the vector
    # set exercises the long success certificate metadata and long reject list.
    base.extend([
        message("B0_FINALIZE_COMMIT_ACK", True, accepted=True,
                reasonCode="CANDIDATE_READY", missingSampleIndexes=[],
                certificateId="C" * 128, certificateSha256="e" * 64,
                certificatePayloadBytes=65536, certificateChunkBytes=384,
                certificateChunkCount=171),
        message("B0_FINALIZE_COMMIT_ACK", True, accepted=False,
                reasonCode="SAMPLE_SEMANTIC_REJECTED",
                missingSampleIndexes=largest_missing_list),
    ])

    # Include the longest legal status/reason combinations in both success and
    # rejection forms for the terminal acknowledgement.
    base.extend([
        message("B0_FINALIZE_ABORT_ACK", True, accepted=True,
                reasonCode="IDENTICAL_REPLAY", terminalState="ABORTED",
                stateDigest="0" * 64),
        message("B0_FINALIZE_ABORT_ACK", True, accepted=False,
                reasonCode="COMMITTED_TOO_LATE", terminalState="COMMITTED",
                stateDigest="0" * 64),
    ])
    return base


def build():
    schema_bytes = SCHEMA_PATH.read_bytes()
    groups = {}
    for vector in candidate_vectors():
        errors = list(VALIDATOR.iter_errors(vector))
        if errors:
            raise ValueError("schema-invalid vector {}: {}".format(
                vector["type"], [error.message for error in errors]))
        body = canonical_json_bytes(vector)
        record = {
            "canonicalJson": body.decode("utf-8"),
            "canonicalUtf8Bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
        }
        groups.setdefault(vector["type"], []).append(record)

    expected_types = {
        "B0_FINALIZE_BEGIN", "B0_FINALIZE_BEGIN_ACK",
        "B0_FINALIZE_SAMPLE", "B0_FINALIZE_SAMPLE_ACK",
        "B0_FINALIZE_COMMIT", "B0_FINALIZE_COMMIT_ACK",
        "B0_CERTIFICATE_GET", "B0_CERTIFICATE_CHUNK",
        "B0_FINALIZE_ABORT", "B0_FINALIZE_ABORT_ACK",
    }
    if set(groups) != expected_types:
        raise ValueError("message type set mismatch")

    maxima = {}
    for message_type, records in groups.items():
        selected = max(records, key=lambda record: record["canonicalUtf8Bytes"])
        if selected["canonicalUtf8Bytes"] > MAX_WIRE_BYTES:
            raise ValueError("{} exceeds {} bytes: {}".format(
                message_type, MAX_WIRE_BYTES, selected["canonicalUtf8Bytes"]))
        maxima[message_type] = {
            "candidateCount": len(records),
            "maximumCanonicalUtf8Bytes": selected["canonicalUtf8Bytes"],
            "maximumVectorSha256": selected["sha256"],
            "maxVector": json.loads(selected["canonicalJson"]),
        }

    maximum = max(item["maximumCanonicalUtf8Bytes"] for item in maxima.values())
    return {
        "study": "RDINP V3-B0 finalize-transfer v3b2 candidate wire vectors",
        "status": "LOCAL_SCHEMA_VECTORS_ONLY_NOT_FROZEN_NOT_CROSS_RUNTIME_TESTED",
        "schemaSha256": hashlib.sha256(schema_bytes).hexdigest(),
        "canonicalization": "UTF-8 JSON, sorted keys, compact separators, ensure_ascii=false, no NaN",
        "maximumUdpPayloadBytes": MAX_WIRE_BYTES,
        "messageTypeCount": len(maxima),
        "candidateVectorCount": sum(item["candidateCount"] for item in maxima.values()),
        "maximumCanonicalUtf8Bytes": maximum,
        "allAtOrBelowLimit": maximum <= MAX_WIRE_BYTES,
        "messages": maxima,
    }


if __name__ == "__main__":
    result = build()
    OUTPUT_PATH.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    print(json.dumps({
        "output": str(OUTPUT_PATH),
        "messageTypeCount": result["messageTypeCount"],
        "candidateVectorCount": result["candidateVectorCount"],
        "maximumCanonicalUtf8Bytes": result["maximumCanonicalUtf8Bytes"],
        "allAtOrBelowLimit": result["allAtOrBelowLimit"],
        "perTypeBytes": {
            key: value["maximumCanonicalUtf8Bytes"]
            for key, value in sorted(result["messages"].items())
        },
    }, sort_keys=True))

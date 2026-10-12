#!/usr/bin/env python3
"""Audit V3-B0 request/response families and exact zero-failure sample sizes.

This is an inventory/design checker only. It does not inspect host measurements
or qualify a runtime timing profile.
"""
from __future__ import print_function

import argparse
import hashlib
import json
import sys
from pathlib import Path

import rdinp_v3b0_statistical_math as timing_stats


ROOT = Path(__file__).resolve().parent
WIRE_LEDGER = ROOT / "rdinp-v3b0-clock-qualification-v3-wire-size-estimates.json"
STATISTICAL_MATH = ROOT / "rdinp_v3b0_statistical_math.py"
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json"

# One claim unit is a logical stop-and-wait request/response family. A CHUNK
# is server-initiated; its CHUNK_ACK is the response-side confirmation.
PAIRS = [
    ("certificate_start", "B0_CERT_START", "B0_CERT_START_ACK", "client_to_server"),
    ("probe", "B0_PROBE_REQUEST", "B0_PROBE_RESPONSE", "client_to_server"),
    ("lifecycle_observe", "B0_LIFECYCLE_OBSERVE", "B0_LIFECYCLE_ACK", "client_to_server"),
    ("trial_finish", "B0_TRIAL_FINISH", "B0_TRIAL_FINISH_ACK", "client_to_server"),
    ("matrix_finish", "B0_MATRIX_FINISH", "B0_MATRIX_FINISH_ACK", "client_to_server"),
    ("finalize_begin", "B0_FINALIZE_BEGIN", "B0_FINALIZE_BEGIN_ACK", "client_to_server"),
    ("finalize_sample", "B0_FINALIZE_SAMPLE", "B0_FINALIZE_SAMPLE_ACK", "client_to_server"),
    ("finalize_commit", "B0_FINALIZE_COMMIT", "B0_FINALIZE_RESULT", "client_to_server"),
    ("candidate_get", "B0_CANDIDATE_GET", "B0_CANDIDATE_GET_ACK", "client_to_server"),
    ("transfer_chunk", "B0_TRANSFER_CHUNK", "B0_TRANSFER_CHUNK_ACK", "server_to_client"),
    ("candidate_received", "B0_CANDIDATE_RECEIVED", "B0_CANDIDATE_RECEIVED_ACK", "client_to_server"),
    ("candidate_activate", "B0_CANDIDATE_ACTIVATE", "B0_CANDIDATE_ACTIVATE_ACK", "client_to_server"),
]


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_result():
    ledger = json.loads(WIRE_LEDGER.read_text(encoding="utf-8"))
    message_map = {}
    for item in ledger["messages"]:
        msg_type = item.get("type")
        if msg_type in message_map:
            raise ValueError("duplicate message type in wire ledger: %s" % msg_type)
        message_map[msg_type] = item.get("direction")

    for operation_id, request, response, request_direction in PAIRS:
        if request not in message_map or response not in message_map:
            raise ValueError("missing pair member: %s / %s" % (request, response))
        if message_map[request] != request_direction:
            raise ValueError("unexpected request direction: %s" % request)
        expected_response_direction = (
            "server_to_client" if request_direction == "client_to_server" else "client_to_server"
        )
        if message_map[response] != expected_response_direction:
            raise ValueError("unexpected response direction: %s" % response)
    if len(message_map) != 24:
        raise ValueError("expected 24 wire message types, found %d" % len(message_map))
    if len(PAIRS) != 12:
        raise ValueError("expected exactly 12 logical operation families")
    pair_types = []
    for _, request, response, _ in PAIRS:
        pair_types.extend((request, response))
    if len(pair_types) != len(set(pair_types)):
        raise ValueError("message type appears in more than one logical pair")
    if set(pair_types) != set(message_map):
        missing = sorted(set(message_map) - set(pair_types))
        extra = sorted(set(pair_types) - set(message_map))
        raise ValueError("pair coverage mismatch; unpaired=%r unknown=%r" % (missing, extra))

    client_count = sum(1 for row in PAIRS if row[3] == "client_to_server")
    server_count = sum(1 for row in PAIRS if row[3] == "server_to_client")
    if client_count != 11 or server_count != 1:
        raise ValueError("expected 11 client-initiated and 1 server-initiated family")

    sample_sizes = []
    for multiplicity in (12, 24):
        sample_sizes.append({
            "simultaneousClaims": multiplicity,
            "meaning": "joint_D_Rmax" if multiplicity == 12 else "separate_D_and_Rmax",
            "perClaimMinimumIndependentUnitsAt95PercentFamilyWiseConfidence": {
                "targetPassProbability99Percent": timing_stats.minimum_n_zero_fail(990000, 950000, multiplicity),
                "targetPassProbability99_9Percent": timing_stats.minimum_n_zero_fail(999000, 950000, multiplicity),
            },
        })

    return {
        "study": "RDINP V3-B0 timing-claim inventory",
        "version": "timing-claim-inventory-v2",
        "status": "INVENTORY_ONLY_NOT_QUALIFICATION",
        "valid": True,
        "claimBoundary": "Counts logical request/response families from the current wire-size ledger; no host timing samples or qualification claims.",
        "inputs": {
            "wireSizeLedger": WIRE_LEDGER.name,
            "wireSizeLedgerSha256": sha256_file(WIRE_LEDGER),
            "statisticalMath": STATISTICAL_MATH.name,
            "statisticalMathSha256": sha256_file(STATISTICAL_MATH),
            "checkerSha256": sha256_file(Path(__file__).resolve()),
        },
        "wireMessageTypeCount": len(message_map),
        "operationFamilyCount": len(PAIRS),
        "clientInitiatedOperationFamilyCount": client_count,
        "serverInitiatedOperationFamilyCount": server_count,
        "operationFamilies": [
            {
                "operationClassId": op_id,
                "requestType": request,
                "responseType": response,
                "initiator": initiator,
            }
            for op_id, request, response, initiator in PAIRS
        ],
        "zeroViolationSampleSizeExamples": {
            "assumptions": {
                "familyWiseConfidence": "0.95",
                "alpha": "0.05",
                "method": "Bonferroni across M claim units; exact integer inequality; fixed n; zero violations",
                "independentSamplingUnit": "Not selected; examples are planning arithmetic only",
            },
            "cases": sample_sizes,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite %s" % output)
    result = build_result()
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "valid": result["valid"],
        "wireMessageTypeCount": result["wireMessageTypeCount"],
        "operationFamilyCount": result["operationFamilyCount"],
        "clientInitiatedOperationFamilyCount": result["clientInitiatedOperationFamilyCount"],
        "serverInitiatedOperationFamilyCount": result["serverInitiatedOperationFamilyCount"],
        "sampleSizeCases": result["zeroViolationSampleSizeExamples"]["cases"],
        "result": str(output),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())

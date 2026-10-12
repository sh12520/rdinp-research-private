#!/usr/bin/env python3
"""Compute exact integer-nanosecond A=9 deadline feasibility envelopes.

The result is conditional arithmetic only. The selected completion endpoint,
D/R bounds, and host qualification remain outside this calculator.
"""
from __future__ import print_function

import argparse
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
REGISTRY = HERE / "rdinp-v3b0-operation-timing-profile-registry-v2-20260924.json"
DEFAULT_OUTPUT = HERE / "rdinp-v3b0-clock-qualification-v3-timing-feasibility-envelope-v1-20260924.json"
DISPATCH_SENSITIVITY_NS = [0, 100_000, 1_000_000, 5_000_000, 10_000_000, 25_000_000]
COMPLETION_SENSITIVITY_NS = [25_000_000, 50_000_000, 70_000_000, 79_000_000, 100_000_000, 200_000_000]


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def strict_a9_envelope(rto_ns, dispatch_ns, completion_ns, attempts=9):
    values = (rto_ns, dispatch_ns, completion_ns, attempts)
    if any(not isinstance(value, int) or isinstance(value, bool) for value in values):
        raise ValueError("RTO, D, completion bound, and attempts must be integers")
    if rto_ns <= 0 or dispatch_ns < 0 or completion_ns < 0 or attempts < 1:
        raise ValueError("RTO must be positive; D, completion bound, and attempts must be nonnegative/positive")
    transitions = attempts - 1
    deadline = attempts * rto_ns
    completion = transitions * (rto_ns + dispatch_ns) + completion_ns
    margin = deadline - completion
    max_dispatch = ((rto_ns - completion_ns - 1) // transitions
                    if transitions > 0 and rto_ns - completion_ns - 1 >= 0 else None)
    max_completion = rto_ns - transitions * dispatch_ns - 1
    if max_completion < 0:
        max_completion = None
    arithmetic_pass = margin > 0 and completion_ns < rto_ns
    return {
        "attempts": attempts,
        "retryTransitions": transitions,
        "rtoNs": rto_ns,
        "dispatchLagBoundNs": dispatch_ns,
        "selectedCompletionEndpointBoundNs": completion_ns,
        "immutableDeadlineNs": deadline,
        "worstA9CompletionBoundNs": completion,
        "strictMarginNs": margin,
        "perAttemptCutoffStrictlySatisfiable": completion_ns < rto_ns,
        "strictA9ArithmeticPass": arithmetic_pass,
        "maximumIntegerDispatchLagNsForCompletionBound": max_dispatch,
        "maximumIntegerCompletionBoundNsForDispatchLag": max_completion,
        "strictInequality": "(A-1)*D + R_completion < RTO",
        "integerBoundaryRule": "All times are integer nanoseconds; equality gives zero margin and fails.",
    }


def build_envelope(registry):
    if registry.get("registryVersion") != "rdinp-v3b0-operation-timing-profile-registry-v2":
        raise ValueError("unsupported operation timing profile registry")
    families = registry.get("operationFamilies")
    if not isinstance(families, list) or len(families) != 12:
        raise ValueError("expected the exact 12-family candidate operation registry")
    classes = {}
    for family in families:
        profile_id = family["rtoProfileId"]
        if family["maxRetryDispatchLagNs"] is not None or family["maxSemanticResponseLatencyNs"] is not None:
            raise ValueError("this envelope must not silently replace registered per-family D/R values")
        row = classes.setdefault(profile_id, {
            "candidateRtoNs": int(family["rtoNsCandidate"]),
            "operationClassIds": [],
        })
        if row["candidateRtoNs"] != int(family["rtoNsCandidate"]):
            raise ValueError("one RTO profile ID maps to inconsistent candidate RTOs")
        row["operationClassIds"].append(family["operationClassId"])
    results = []
    for profile_id in sorted(classes):
        row = classes[profile_id]
        grid = []
        for dispatch_ns in DISPATCH_SENSITIVITY_NS:
            for completion_ns in COMPLETION_SENSITIVITY_NS:
                point = strict_a9_envelope(row["candidateRtoNs"], dispatch_ns,
                                           completion_ns, attempts=9)
                grid.append(point)
        profile_row = {
            "rtoProfileId": profile_id,
            "rtoStatus": "CANDIDATE_NOT_FROZEN",
            "candidateRtoNs": row["candidateRtoNs"],
            "operationClassIds": sorted(row["operationClassIds"]),
            "operationFamilyCount": len(row["operationClassIds"]),
            "candidateEndpointStatus": "UNRESOLVED_D11",
            "registeredDispatchBoundNs": None,
            "registeredCompletionBoundNs": None,
            "allFamilyProtocolDeadlineGates": "BLOCKED_D11_AND_UNPROVEN_D_R",
            "sensitivityGrid": grid,
        }
        sem_rmax_ns = 70_000_000
        profile_row["synthetic70msCompletionExamples"] = {
            "semanticOnlyExample": strict_a9_envelope(row["candidateRtoNs"], 100_000,
                                                      sem_rmax_ns, attempts=9),
            "l2ExampleWithUnallocatedLatchDelay": {
                "semanticBoundNs": sem_rmax_ns,
                "maxLatchDelayToRemainStrictlyFeasibleNs": strict_a9_envelope(
                    row["candidateRtoNs"], 100_000, sem_rmax_ns, attempts=9
                )["strictMarginNs"] - 1,
                "warning": "This is a sensitivity calculation, not a registered or measured latch bound.",
            },
        }
        results.append(profile_row)
    return {
        "study": "RDINP V3-B0 A=9 per-operation timing feasibility envelope",
        "version": "timing-feasibility-envelope-v1",
        "status": "SYNTHETIC_CONDITIONAL_ARITHMETIC_ONLY",
        "model": {
            "burstBoundPerDirection": 2,
            "maxAttempts": 9,
            "fixedOperationDeadline": "operationStartMonoNs + A*RTO; immutable",
            "worstPath": "(A-1)*(RTO+D) + R_completion",
            "strictCondition": "(A-1)*D + R_completion < RTO",
            "completionEndpoint": "PARAMETERIZED; must be the selected protocol completion endpoint; current D11 is unresolved",
            "dispatchLagMeaning": "D is the maximum local monotonic interval from a prior attempt RTO expiry to the next sendto successful return",
            "completionBoundMeaning": "R_completion is a bound from the matched attempt sendto successful return to the selected local completion endpoint",
            "clockDomain": "Each logical operation uses only its initiator host monotonic clock; no cross-host monotonic subtraction is permitted.",
        },
        "sensitivityInputs": {
            "dispatchLagNs": DISPATCH_SENSITIVITY_NS,
            "completionBoundNs": COMPLETION_SENSITIVITY_NS,
            "interpretation": "Grid values are hypothetical integer-nanosecond sensitivity points, not observations or selected operating bounds.",
        },
        "rtoProfileResults": results,
        "sourceRegistrySha256": sha256_file(REGISTRY),
        "sourceRegistryVersion": registry["registryVersion"],
        "allHostBoundsUnproven": True,
        "protocolDecisionFrozen": False,
        "qualificationEligible": False,
        "formalHostRunAllowed": False,
        "notEstablished": [
            "No Linux, Windows, OS scheduler, runtime, relay, endpoint, or network timing bound was measured.",
            "No value of D, semantic completion latency, or semantic-to-terminal-latch latency is adopted for any operation family.",
            "The arithmetic pass in a sensitivity row cannot be used as a protocol gate while D11 is unresolved.",
        ],
    }


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT),
                        help="new envelope JSON path; existing paths are refused")
    args = parser.parse_args(argv)
    output = Path(args.output).resolve()
    if output.exists():
        raise SystemExit("refusing to overwrite timing feasibility envelope: " + str(output))
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    result = build_envelope(registry)
    with open(str(output), "x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(json.dumps({
        "status": result["status"],
        "rtoProfiles": len(result["rtoProfileResults"]),
        "families": sum(row["operationFamilyCount"] for row in result["rtoProfileResults"]),
        "hostBoundsProven": not result["allHostBoundsUnproven"],
        "output": str(output),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Validate endpoint-typed V3-B0 retry timing profiles; candidate-only."""
from __future__ import print_function

import argparse
import hashlib
import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
PROFILE = HERE / "rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-candidate-v2-20260924.json"
SCHEMA = HERE / "rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-v2.schema.json"
DEFAULT_OUTPUT = HERE / "rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-check-v1-20260924.json"
DECIMAL_NS = re.compile(r"^(0|[1-9][0-9]{0,19})$")


def _load_json(path):
    with open(str(path), "r", encoding="utf-8") as stream:
        return json.load(stream)


def _sha256(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _ns(value, field):
    if not isinstance(value, str) or not DECIMAL_NS.match(value):
        raise ValueError("{} must be canonical unsigned decimal nanoseconds".format(field))
    return int(value)


def analyze(profile, schema):
    schema_errors = sorted(Draft202012Validator(schema).iter_errors(profile),
                           key=lambda error: list(error.absolute_path))
    if schema_errors:
        return {
            "schemaValid": False,
            "schemaErrors": [error.message for error in schema_errors],
            "errors": ["profile does not satisfy the closed Draft 2020-12 schema"],
        }

    rto = _ns(profile["rtoNs"], "rtoNs")
    dispatch = _ns(profile["maxRetryDispatchLagNs"], "maxRetryDispatchLagNs")
    semantic_rmax = _ns(profile["maxSemanticResponseLatencyNs"], "maxSemanticResponseLatencyNs")
    attempts = profile["maxAttempts"]
    if isinstance(attempts, bool) or not isinstance(attempts, int) or attempts < 1:
        raise ValueError("maxAttempts must be a positive integer")
    if rto <= 0:
        raise ValueError("rtoNs must be positive")

    semantic_margin = rto - ((attempts - 1) * dispatch + semantic_rmax)
    semantic_gate = "PASS" if semantic_margin > 0 and semantic_rmax < rto else "FAIL_STRICT_BOUND"
    protocol_endpoint = profile["protocolCompletionEndpoint"]
    latch_text = profile["maxSemanticToTerminalLatchLatencyNs"]
    protocol_latency = None
    protocol_gate = None
    if protocol_endpoint == "UNRESOLVED_D11":
        protocol_gate = "BLOCKED_D11_ENDPOINT_UNRESOLVED"
    elif protocol_endpoint == "SEMANTIC_DECISION":
        protocol_latency = semantic_rmax
    else:
        if latch_text is None:
            protocol_gate = "BLOCKED_NO_SEMANTIC_TO_LATCH_BOUND"
        else:
            protocol_latency = semantic_rmax + _ns(
                latch_text, "maxSemanticToTerminalLatchLatencyNs")
    protocol_margin = None
    if protocol_latency is not None:
        protocol_margin = rto - ((attempts - 1) * dispatch + protocol_latency)
        protocol_gate = ("PASS" if protocol_margin > 0 and protocol_latency < rto
                         else "FAIL_STRICT_BOUND")

    claim_endpoint = profile["timingClaimEndpoint"]
    if claim_endpoint == "SEMANTIC_DECISION":
        claim_latency = semantic_rmax
    elif latch_text is None:
        claim_latency = None
    else:
        claim_latency = semantic_rmax + _ns(
            latch_text, "maxSemanticToTerminalLatchLatencyNs")
    claim_margin = (None if claim_latency is None else
                    rto - ((attempts - 1) * dispatch + claim_latency))
    claim_gate = ("BLOCKED_NO_CLAIM_ENDPOINT_BOUND" if claim_latency is None else
                  "PASS" if claim_margin > 0 and claim_latency < rto else "FAIL_STRICT_BOUND")

    aligned = protocol_endpoint == claim_endpoint
    if protocol_endpoint == "UNRESOLVED_D11":
        aligned = False
    return {
        "schemaValid": True,
        "schemaErrors": [],
        "errors": [],
        "profileClass": profile["profileClass"],
        "candidateDecisionApproved": profile["candidateDecisionApproved"],
        "qualificationEligible": profile["qualificationEligible"],
        "formalHostRunAllowed": profile["formalHostRunAllowed"],
        "timing": {
            "maxAttempts": attempts,
            "rtoNs": rto,
            "maxRetryDispatchLagNs": dispatch,
            "protocolCompletionEndpoint": protocol_endpoint,
            "timingClaimEndpoint": claim_endpoint,
            "maxSemanticResponseLatencyNs": semantic_rmax,
            "maxSemanticToTerminalLatchLatencyNs": (None if latch_text is None else int(latch_text)),
            "protocolCompletionLatencyBoundNs": protocol_latency,
            "semanticTimingClaimA9MarginNs": semantic_margin,
            "semanticTimingClaimA9Gate": semantic_gate,
            "protocolCompletionA9MarginNs": protocol_margin,
            "protocolCompletionA9Gate": protocol_gate,
            "timingClaimLatencyBoundNs": claim_latency,
            "timingClaimA9MarginNs": claim_margin,
            "timingClaimA9Gate": claim_gate,
            "completionAndTimingClaimEndpointsAligned": aligned,
            "qualificationInterpretation": "endpoint arithmetic only; no measurement or hard-bound provenance",
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default=str(PROFILE))
    parser.add_argument("--schema", default=str(SCHEMA))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT),
                        help="new result JSON path; existing paths are refused")
    args = parser.parse_args(argv)
    output = Path(args.output).resolve()
    if output.exists():
        raise SystemExit("refusing to overwrite profile check: " + str(output))
    profile_path = Path(args.profile).resolve()
    schema_path = Path(args.schema).resolve()
    profile = _load_json(profile_path)
    schema = _load_json(schema_path)
    report = analyze(profile, schema)
    report.update({
        "study": "RDINP V3-B0 endpoint-typed retry timing profile semantic validation",
        "status": "SYNTHETIC_PROFILE_VALID_D11_BLOCKED",
        "profileSha256": _sha256(profile_path),
        "schemaSha256": _sha256(schema_path),
        "validatorSha256": _sha256(Path(__file__).resolve()),
    })
    if not report["schemaValid"] or report["errors"]:
        raise SystemExit(json.dumps(report, sort_keys=True))
    with open(str(output), "x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(json.dumps({
        "status": report["status"],
        "schemaValid": report["schemaValid"],
        "semanticTimingClaimA9Gate": report["timing"]["semanticTimingClaimA9Gate"],
        "protocolCompletionA9Gate": report["timing"]["protocolCompletionA9Gate"],
        "endpointsAligned": report["timing"]["completionAndTimingClaimEndpointsAligned"],
        "output": str(output),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

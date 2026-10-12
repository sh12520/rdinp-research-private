#!/usr/bin/env python3
"""Compare local CJSON-size and candidate retry-budget consequences of collision paths.

This is a non-binding design analysis. It deliberately does not edit or validate
the frozen-draft schemas and cannot establish endpoint or network behavior.
"""
from __future__ import print_function

import argparse
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CONTROL_SCHEMA = ROOT / "rdinp-v3b0-clock-qualification-v3-control-messages.schema.json"
PROBE_SCHEMA = ROOT / "rdinp-v3b0-clock-qualification-v3-start-probe-messages.schema.json"
COMPLETION_SCHEMA = ROOT / "rdinp-v3b0-clock-qualification-v3-completion-messages.schema.json"
WIRE_LEDGER = ROOT / "rdinp-v3b0-clock-qualification-v3-wire-size-estimates.json"


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_cjson(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check(checks, name, passed, details):
    checks.append({"check": name, "passed": bool(passed), "details": details})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default=str(ROOT / "rdinp-v3b0-clock-qualification-v3-collision-terminal-options-v1-20260923.json"),
        help="new result path; existing files are never overwritten",
    )
    args = parser.parse_args()
    output_path = Path(args.output)
    if output_path.exists():
        raise SystemExit("refusing to overwrite %s" % output_path)

    control = load(CONTROL_SCHEMA)
    probe = load(PROBE_SCHEMA)
    completion = load(COMPLETION_SCHEMA)
    ledger = load(WIRE_LEDGER)
    reason = "PROBE_ATTEMPT_CONTENT_COLLISION"

    reason_code = control["$defs"]["reasonCode"]["enum"]
    rejection_reason = control["$defs"]["rejectionReason"]["enum"]
    probe_types = []
    for ref in probe.get("oneOf", []):
        fragment = ref.get("$ref", "").split("/$defs/")[-1]
        definition = probe.get("$defs", {}).get(fragment, {})
        branches = definition.get("allOf", [])
        for branch in branches:
            probe_types.extend(
                item.get("properties", {}).get("type", {}).get("const")
                for item in branch.get("allOf", [])
            )
    # The current schema names its concrete types inside the referenced defs.
    for definition in probe.get("$defs", {}).values():
        for branch in definition.get("allOf", []):
            value = branch.get("properties", {}).get("type", {}).get("const")
            if value:
                probe_types.append(value)

    wire_cap = ledger["udpApplicationPayloadCapBytes"]
    ack_ledger = next(row for row in ledger["messages"]
                      if row["type"] == "B0_TRIAL_FINISH_ACK")

    candidate_ack = {
        "accepted": False,
        "observedLifecycleEvaluations": 3,
        "observedProbeAttempts": 225,
        "protocol": "6G-RDINP",
        "reason": reason,
        "responseToAttempt": 9,
        "trialFinishRequestId": "a" * 64,
        "type": "B0_TRIAL_FINISH_ACK",
        "version": "v3b0q-qualification-v3",
    }
    candidate_probe_reject = {
        "attemptOrdinal": 3,
        "cachedRequestPayloadSha256": "2" * 64,
        "challengeNonce": "d" * 64,
        "clientBootId": "e" * 64,
        "conflictingRequestPayloadSha256": "1" * 64,
        "probeId": "c" * 64,
        "protocol": "6G-RDINP",
        "reason": reason,
        "responseToAttempt": 9,
        "sequence": 25,
        "serverBootId": "f" * 64,
        "studyRunId": "a" * 64,
        "trialId": "b" * 64,
        "type": "B0_PROBE_REJECT",
        "version": "v3b0q-qualification-v3",
    }
    ack_bytes = canonical_cjson(candidate_ack)
    reject_bytes = canonical_cjson(candidate_probe_reject)

    ordinary_rto_ms = 250
    probe_rto_ms = 80
    max_attempts = 9
    checks = []
    check(checks, "collision_reason_absent_from_current_reasonCode",
          reason not in reason_code, {"reasonPresent": reason in reason_code})
    check(checks, "collision_reason_absent_from_current_rejectionReason",
          reason not in rejection_reason, {"reasonPresent": reason in rejection_reason})
    check(checks, "probe_reject_type_absent_from_current_probe_schema",
          "B0_PROBE_REJECT" not in probe_types, {"currentProbeTypes": sorted(set(probe_types))})
    check(checks, "candidate_finish_ack_fits_existing_ledger_bound",
          len(ack_bytes) <= ack_ledger["maxBytes"],
          {"candidateBytes": len(ack_bytes), "currentMaxBytes": ack_ledger["maxBytes"]})
    check(checks, "candidate_probe_reject_fits_payload_cap",
          len(reject_bytes) <= wire_cap,
          {"candidateBytes": len(reject_bytes), "payloadCapBytes": wire_cap})

    result = {
        "study": "RDINP V3-B0.1 PROBE collision terminal option analysis",
        "version": "collision-terminal-options-v1",
        "status": "NON_BINDING_ANALYSIS_DECISION_REQUIRED",
        "analysisValid": all(row["passed"] for row in checks),
        "selectedOption": None,
        "reviewRecommendation": "B0_TRIAL_FINISH_ACK unless immediate peer notification is an explicit requirement",
        "constraints": {
            "productionSchemasModified": False,
            "endpointBehaviorTested": False,
            "networkRun": False,
            "schemaValidationOfCandidateMessages": False,
        },
        "currentDraftGap": {
            "collisionReasonInReasonCode": reason in reason_code,
            "collisionReasonInRejectionReason": reason in rejection_reason,
            "probeRejectTypePresent": "B0_PROBE_REJECT" in probe_types,
        },
        "candidateSizes": {
            "canonicalization": ledger["canonicalization"],
            "udpPayloadCapBytes": wire_cap,
            "trialFinishAck": {
                "bytes": len(ack_bytes),
                "currentLedgerMaxBytes": ack_ledger["maxBytes"],
                "headroomAgainstCurrentMaxBytes": ack_ledger["maxBytes"] - len(ack_bytes),
                "canonicalUtf8": ack_bytes.decode("utf-8"),
            },
            "probeReject": {
                "bytes": len(reject_bytes),
                "headroomAgainstPayloadCapBytes": wire_cap - len(reject_bytes),
                "canonicalUtf8": reject_bytes.decode("utf-8"),
            },
        },
        "candidateSequentialFailureBudget": {
            "maxAttempts": max_attempts,
            "probeRtoMs": probe_rto_ms,
            "probeOperationMs": probe_rto_ms * max_attempts,
            "trialFinishRtoMs": ordinary_rto_ms,
            "trialFinishOperationMs": ordinary_rto_ms * max_attempts,
            "combinedMsBeforeLocalProcessingGuards": (probe_rto_ms + ordinary_rto_ms) * max_attempts,
            "assumption": "candidate values from the draft profile; not frozen and not a runtime guarantee",
        },
        "terminalSemanticsStillRequired": [
            "The server must prioritize a previously latched probe collision over secondary incomplete-sample errors when evaluating the unique TRIAL_FINISH request.",
            "The client must stop issuing new probes after its probe operation fails and use one immutable TRIAL_FINISH request ID to learn the server terminal reason.",
            "If the matching rejected ACK is not received by the fixed finish deadline, record PEER_OUTCOME_UNCONFIRMED rather than claiming common agreement.",
            "A late datagram after a terminal ACK must never rewrite that ACK; contradictory late evidence invalidates qualification at the host/evidence layer.",
        ],
        "checks": checks,
        "inputs": {
            path.name: sha256_file(path)
            for path in (CONTROL_SCHEMA, PROBE_SCHEMA, COMPLETION_SCHEMA, WIRE_LEDGER)
        },
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "analysisValid": result["analysisValid"],
        "decisionFrozen": False,
        "candidateTrialFinishAckBytes": len(ack_bytes),
        "candidateProbeRejectBytes": len(reject_bytes),
        "combinedCandidateFailureBudgetMs": result["candidateSequentialFailureBudget"]["combinedMsBeforeLocalProcessingGuards"],
        "result": str(output_path),
        "checks": [{"check": row["check"], "passed": row["passed"]} for row in checks],
    }, sort_keys=True))
    return 0 if result["analysisValid"] else 1


if __name__ == "__main__":
    sys.exit(main())

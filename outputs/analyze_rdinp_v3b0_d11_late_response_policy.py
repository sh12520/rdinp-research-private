from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-d11-late-response-policy-analysis-v2-20260924.json"
MS = 1_000_000


def build_cases():
    cases = [
        {
            "caseId": "late_old_attempt_after_retry_send",
            "description": "Old attempt response arrives after its RTO and after a later attempt was sent, but semantic decision is before the immutable operation deadline.",
            "operationStartMonoNs": 0, "maxAttempts": 3, "rtoNs": 10 * MS,
            "operationDeadlineMonoNs": 30 * MS, "maxSuccessfulResponseLatencyNs": 20 * MS,
            "validationReserveNs": 1 * MS,
            "sentAttempts": [
                {"attempt": 1, "sendtoReturnMonoNs": 0},
                {"attempt": 2, "sendtoReturnMonoNs": 11 * MS},
            ],
            "responseToAttempt": 1, "receiveMonoNs": 11_500_000,
            "semanticDecisionMonoNs": 12 * MS,
        },
        {
            "caseId": "receive_before_deadline_semantic_after_deadline",
            "description": "Packet is received before the deadline, but semantic validation finishes after it; validation reserve is insufficient.",
            "operationStartMonoNs": 0, "maxAttempts": 3, "rtoNs": 10 * MS,
            "operationDeadlineMonoNs": 30 * MS, "maxSuccessfulResponseLatencyNs": 20 * MS,
            "validationReserveNs": 2 * MS,
            "sentAttempts": [
                {"attempt": 1, "sendtoReturnMonoNs": 0},
                {"attempt": 2, "sendtoReturnMonoNs": 20 * MS},
            ],
            "responseToAttempt": 2, "receiveMonoNs": 29 * MS,
            "semanticDecisionMonoNs": 31 * MS,
        },
        {
            "caseId": "semantic_decision_at_attempt_cutoff",
            "description": "Semantic validation finishes exactly at the matched attempt RTO cutoff, while the operation deadline is later.",
            "operationStartMonoNs": 0, "maxAttempts": 3, "rtoNs": 10 * MS,
            "operationDeadlineMonoNs": 30 * MS, "maxSuccessfulResponseLatencyNs": 20 * MS,
            "validationReserveNs": 1 * MS,
            "sentAttempts": [{"attempt": 1, "sendtoReturnMonoNs": 0}],
            "responseToAttempt": 1, "receiveMonoNs": 9 * MS,
            "semanticDecisionMonoNs": 10 * MS,
        },
        {
            "caseId": "semantic_decision_at_operation_deadline",
            "description": "Semantic validation completes exactly at the immutable operation deadline.",
            "operationStartMonoNs": 0, "maxAttempts": 3, "rtoNs": 10 * MS,
            "operationDeadlineMonoNs": 30 * MS, "maxSuccessfulResponseLatencyNs": 40 * MS,
            "validationReserveNs": 2 * MS,
            "sentAttempts": [
                {"attempt": 1, "sendtoReturnMonoNs": 0},
                {"attempt": 2, "sendtoReturnMonoNs": 20 * MS},
            ],
            "responseToAttempt": 2, "receiveMonoNs": 29 * MS,
            "semanticDecisionMonoNs": 30 * MS,
        },
        {
            "caseId": "on_time_response_all_gates_pass",
            "description": "Matched response completes comfortably before attempt and operation cutoffs.",
            "operationStartMonoNs": 0, "maxAttempts": 3, "rtoNs": 10 * MS,
            "operationDeadlineMonoNs": 30 * MS, "maxSuccessfulResponseLatencyNs": 20 * MS,
            "validationReserveNs": 1 * MS,
            "sentAttempts": [{"attempt": 1, "sendtoReturnMonoNs": 0}],
            "responseToAttempt": 1, "receiveMonoNs": 4 * MS,
            "semanticDecisionMonoNs": 5 * MS,
        },
    ]
    for trace in cases:
        trace["responseIdentityMatched"] = True
        trace["requestDigestMatched"] = True
    return cases


def evaluate(trace, retire_attempt_at_rto=False, require_receive_reserve=False):
    expected_deadline = (trace["operationStartMonoNs"] +
                         trace["maxAttempts"] * trace["rtoNs"])
    if trace["operationDeadlineMonoNs"] != expected_deadline:
        raise ValueError("operation deadline must equal immutable start + A*RTO")
    sent = {item["attempt"]: item["sendtoReturnMonoNs"]
            for item in trace["sentAttempts"]}
    attempt = trace["responseToAttempt"]
    if attempt not in sent:
        return {"protocolOutcome": "REJECTED", "reason": "RESPONSE_TO_UNSENT_ATTEMPT",
                "timingClaim": "NOT_EVALUABLE", "violations": []}
    if not trace.get("responseIdentityMatched") or not trace.get("requestDigestMatched"):
        return {"protocolOutcome": "REJECTED", "reason": "RESPONSE_BINDING_MISMATCH",
                "timingClaim": "NOT_EVALUABLE", "violations": []}
    receive = trace["receiveMonoNs"]
    decision = trace["semanticDecisionMonoNs"]
    send = sent[attempt]
    if receive < send:
        raise ValueError("response receive cannot precede matched send-return")
    if decision < receive:
        raise ValueError("semantic decision cannot precede receive return")
    violations = []
    attempt_cutoff = min(send + trace["rtoNs"], trace["operationDeadlineMonoNs"])
    latency = decision - send
    if decision >= attempt_cutoff:
        violations.append("ATTEMPT_OR_OPERATION_CUTOFF")
    if latency > trace["maxSuccessfulResponseLatencyNs"]:
        violations.append("RMAX_EXCEEDED")
    protocol_reason = None
    if retire_attempt_at_rto and decision >= send + trace["rtoNs"]:
        protocol_reason = "ATTEMPT_RETIRED_AT_RTO"
    elif require_receive_reserve and (
            receive + trace["validationReserveNs"] >=
            trace["operationDeadlineMonoNs"]):
        protocol_reason = "INSUFFICIENT_VALIDATION_RESERVE"
    elif decision >= trace["operationDeadlineMonoNs"]:
        protocol_reason = "OPERATION_DEADLINE_EXCEEDED"
    return {
        "protocolOutcome": "ACCEPTED" if protocol_reason is None else "REJECTED",
        "reason": protocol_reason,
        "timingClaim": "PASS" if not violations else "VIOLATION",
        "violations": violations,
        "responseLatencyNs": latency,
        "matchedAttemptCutoffMonoNs": attempt_cutoff,
    }


def analyze():
    cases = []
    for trace in build_cases():
        cases.append({
            "caseId": trace["caseId"],
            "description": trace["description"],
            "inputs": trace,
            "policyA_nonRetiring": evaluate(trace),
            "policyB_retireAtRto": evaluate(trace, retire_attempt_at_rto=True),
            "policyA_withReceiveReserve": evaluate(trace, require_receive_reserve=True),
        })
    return {
        "study": "RDINP V3-B0 D11 late-response policy comparison",
        "version": "d11-late-response-policy-analysis-v2",
        "scopeBoundary": "Synthetic single-response traces only. Response identity and request-digest matching are explicit inputs; no concurrent-response race, durable replay, host scheduler bound, packet capture, or real network is modeled. This comparison does not select or freeze a protocol rule.",
        "status": "SYNTHETIC_CANDIDATE_ONLY_NOT_FROZEN",
        "protocolOrHostQualification": False,
        "policies": {
            "policyA_nonRetiring": "RTO enables retry but does not retire an already-sent attempt; semantic decision must precede operation deadline.",
            "policyB_retireAtRto": "RTO expiry retires that attempt; a response semantically decided at or after send-return+RTO cannot complete the operation.",
            "policyA_withReceiveReserve": "Policy A plus conservative admission only when receive+registered validation reserve is strictly before operation deadline.",
            "claimRule": "Independent timing claim requires semantic decision strictly before min(matched send-return+RTO, operation deadline) and response latency <= Rmax.",
        },
        "cases": cases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite %s" % output)
    result = analyze()
    result["analysisCodeSha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "cases": len(result["cases"]),
                      "result": str(output)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Audit whether the V3-B0 A=9 timing bound covers its candidate terminal point.

This is a local consistency audit only. It does not choose D11, edit existing
profiles, establish a host bound, or qualify a protocol implementation.
"""
from __future__ import print_function

import argparse
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
PROFILE = HERE / "rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json"
TIMED_MODEL = HERE / "rdinp-v3b0-clock-qualification-v3-timed-loss-composition-v1-20260923.json"
D11_MODEL = HERE / "rdinp-v3b0-d11-linearization-race-analysis-v1-20260924.json"
TIMING_CONTRACT = HERE / "rdinp-v3b0-operation-timing-block-contract-draft-v1-20260924.md"
DECISION_REGISTER = HERE / "rdinp-v3b0-freeze-decision-register-v1-20260924.md"
DEFAULT_OUTPUT = HERE / "rdinp-v3b0-terminal-latch-timing-endpoint-audit-v1-20260924.json"


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def strict_a9_margin_ns(rto_ns, dispatch_lag_ns, response_endpoint_ns, attempts):
    """Return RTO - ((A-1)D + R_endpoint); success requires margin > 0."""
    if any(not isinstance(value, int) or isinstance(value, bool)
           for value in (rto_ns, dispatch_lag_ns, response_endpoint_ns, attempts)):
        raise ValueError("timing values must be integers")
    if rto_ns <= 0 or dispatch_lag_ns < 0 or response_endpoint_ns < 0 or attempts < 1:
        raise ValueError("timing values are outside their legal domain")
    return rto_ns - ((attempts - 1) * dispatch_lag_ns + response_endpoint_ns)


def _read_json(path):
    with open(str(path), "r", encoding="utf-8") as stream:
        return json.load(stream)


def audit():
    profile = _read_json(PROFILE)
    timed = _read_json(TIMED_MODEL)
    d11 = _read_json(D11_MODEL)
    timing_contract = TIMING_CONTRACT.read_text(encoding="utf-8")
    decision_register = DECISION_REGISTER.read_text(encoding="utf-8")

    rto_ns = int(profile["rtoNs"])
    dispatch_ns = int(profile["maxRetryDispatchLagNs"])
    semantic_rmax_ns = int(profile["maxSuccessfulResponseLatencyNs"])
    attempts = profile["maxAttempts"]
    semantic_margin_ns = strict_a9_margin_ns(
        rto_ns, dispatch_ns, semantic_rmax_ns, attempts)

    target_case = next(
        row for row in d11["responseRaceCases"]
        if row["caseId"] == "semantic_decision_before_deadline_latch_at_deadline")
    case_semantic = target_case["policyB_semanticDecision"]
    case_latch = target_case["policyB_terminalLatch"]

    # The candidate profile registers a semantic-decision response endpoint.
    # It has no separate latch-delay bound or end-to-latch Rmax field.
    latch_budget_ns = profile.get("maxTerminalLatchAfterSemanticDecisionNs")
    latch_end_to_end_bound_ns = profile.get("maxTerminalLatchResponseLatencyNs")
    if latch_end_to_end_bound_ns is not None:
        latch_margin_ns = strict_a9_margin_ns(
            rto_ns, dispatch_ns, int(latch_end_to_end_bound_ns), attempts)
        latch_gate = "PASS" if latch_margin_ns > 0 else "FAIL_STRICT_MARGIN_NONPOSITIVE"
    elif latch_budget_ns is not None:
        latch_margin_ns = strict_a9_margin_ns(
            rto_ns, dispatch_ns, semantic_rmax_ns + int(latch_budget_ns), attempts)
        latch_gate = "PASS" if latch_margin_ns > 0 else "FAIL_STRICT_MARGIN_NONPOSITIVE"
    else:
        latch_margin_ns = None
        latch_gate = "NOT_EVALUABLE_NO_REGISTERED_LATCH_BOUND"

    inputs = (PROFILE, TIMED_MODEL, D11_MODEL, TIMING_CONTRACT, DECISION_REGISTER)
    return {
        "study": "RDINP V3-B0 semantic-response versus terminal-latch timing endpoint audit",
        "status": "OPEN_D11_ENDPOINT_NOT_CLOSED",
        "scope": "local source/result consistency only; no host measurement, protocol freeze, or qualification",
        "candidateTiming": {
            "attempts": attempts,
            "rtoNs": rto_ns,
            "dispatchLagBoundNs": dispatch_ns,
            "registeredResponseLatencyEndpoint": "semanticDecisionMonoNs",
            "semanticResponseBoundNs": semantic_rmax_ns,
            "semanticEndpointA9MarginNs": semantic_margin_ns,
            "semanticEndpointStrictA9Gate": semantic_margin_ns > 0,
            "operationDeadlineNs": attempts * rto_ns,
            "worstAttempt9SemanticCompletionBoundNs": (attempts - 1) * (rto_ns + dispatch_ns) + semantic_rmax_ns,
            "terminalLatchBoundNs": latch_end_to_end_bound_ns,
            "latchAfterSemanticBudgetNs": latch_budget_ns,
            "terminalLatchEndpointA9MarginNs": latch_margin_ns,
            "terminalLatchEndpointStrictA9Gate": latch_gate,
            "unallocatedSemanticToLatchBudgetNs": semantic_margin_ns,
            "strictRequirementIfL2Selected": "(A-1)*D + R_terminal_latch < RTO",
            "strictRequirementIfOnlySemanticRmaxIsBounded": "(A-1)*D + R_semantic + Q_latch < RTO; Q_latch must itself be bounded",
        },
        "d11Counterexample": {
            "caseId": target_case["caseId"],
            "policyB_semanticDecisionOutcome": case_semantic["protocolOutcome"],
            "policyB_semanticClaim": case_semantic["responses"][0]["semanticTimingClaim"],
            "policyB_terminalLatchOutcome": case_latch["protocolOutcome"],
            "policyB_terminalLatchStatus": case_latch["responses"][0]["status"],
            "meaning": "A semantic-decision pass does not imply a successful B+L2 terminal latch when the latch reaches the strict RTO/deadline boundary.",
        },
        "contractCrossChecks": {
            "profileResponseRuleNamesSemanticDecision": "semanticDecisionMonoNs" in profile["responseAcceptanceRule"],
            "timedCompositionDoesNotNameTerminalLatch": "terminalLatch" not in timed["modelBoundary"]["validatedResponseBoundMeaning"],
            "timingContractSeparatesSemanticAndLatch": "semanticDecisionMonoNs" in timing_contract and "terminalLatchMonoNs" in timing_contract,
            "decisionRegisterKeepsD11Open": "D11" in decision_register and "OPEN" in decision_register,
        },
        "inputs": {path.name: sha256_file(path) for path in inputs},
        "decision": "Do not claim the A=9 deadline proof covers L2 terminal completion until D11 selects the endpoint and a matching end-to-end latency bound is registered. If L1 is selected, freeze that choice and keep protocol completion and timing-claim endpoints explicitly identical.",
        "checks": {
            "semanticProfileStrictMarginIs9200000Ns": semantic_margin_ns == 9_200_000,
            "missingLatchBoundIsNotEvaluated": latch_gate == "NOT_EVALUABLE_NO_REGISTERED_LATCH_BOUND",
            "d11BoundaryShowsSemanticPassButL2Reject": case_semantic["protocolOutcome"] == "ACCEPTED" and case_latch["protocolOutcome"] == "NO_RESPONSE_ACCEPTED",
            "contractSeparatesSemanticAndLatch": "semanticDecisionMonoNs" in timing_contract and "terminalLatchMonoNs" in timing_contract,
            "d11RemainsOpen": "D11" in decision_register and "OPEN" in decision_register,
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT),
                        help="new audit result path; existing paths are refused")
    args = parser.parse_args(argv)
    output = Path(args.output).resolve()
    if output.exists():
        raise SystemExit("refusing to overwrite audit result: " + str(output))
    result = audit()
    if not all(result["checks"].values()):
        raise AssertionError("audit invariant failed: {}".format(result["checks"]))
    with open(str(output), "x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(json.dumps({
        "status": result["status"],
        "semanticMarginNs": result["candidateTiming"]["semanticEndpointA9MarginNs"],
        "terminalLatchGate": result["candidateTiming"]["terminalLatchEndpointStrictA9Gate"],
        "checksPassed": sum(result["checks"].values()),
        "checksTotal": len(result["checks"]),
        "output": str(output),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

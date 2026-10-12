#!/usr/bin/env python3
"""Compute retry-wait-only failure-finalization envelopes; never qualifies a host."""
from __future__ import print_function

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PROFILE = ROOT / "rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json"
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-failure-terminalization-budget-candidate-v1-20260924.json"


def calculate(profile):
    if profile.get("profileClass") != "SYNTHETIC_ONLY":
        raise ValueError("this worksheet accepts only an explicitly synthetic profile")
    burst = profile["burstBoundPerDirection"]
    attempts = profile["maxAttempts"]
    if not all(isinstance(value, int) and not isinstance(value, bool) and value >= 0
               for value in (burst, attempts)) or attempts < 1:
        raise ValueError("burst/attempt values must be nonnegative integers")
    timing_values = (profile["rtoNs"], profile["maxRetryDispatchLagNs"])
    if any(not isinstance(value, str) or not value.isdigit() or
           (len(value) > 1 and value[0] == "0") for value in timing_values):
        raise ValueError("RTO/dispatch values must be canonical decimal nanosecond strings")
    rto = int(profile["rtoNs"])
    dispatch = int(profile["maxRetryDispatchLagNs"])
    if rto <= 0 or dispatch < 0:
        raise ValueError("RTO must be positive and dispatch lag nonnegative")

    operation_budget = attempts * rto
    retry_wait_per_delivery = burst * (rto + dispatch)
    cases = {}
    for name, legs in (("R_AUTHORITATIVE_REJECT", ["TERMINATE", "TERMINATE_ACK"]),
                       ("I_ABORT_THEN_R_TERMINATE", ["ABORT_REQUEST", "TERMINATE", "TERMINATE_ACK"])):
        retry_wait = len(legs) * retry_wait_per_delivery
        cases[name] = {
            "logicalDeliveryLegs": legs,
            "retryWaitAndDispatchComponentNs": str(retry_wait),
            "operationBudgetNs": str(operation_budget),
            "residualForAllUnmodeledTermsNs": str(operation_budget - retry_wait),
            "conditionalFeasible": retry_wait < operation_budget,
            "missingTerms": [
                "elapsed operation time before finalization starts",
                "successful one-way delivery bound for every leg",
                "initial send dispatch and local worker scheduling reserves",
                "decision computation, signature, validation, and durable persistence bounds",
                "endpoint deadline/clock-calibration uncertainty allowance",
            ],
            "assumption": "each logical delivery can incur up to B consecutive drops before a delivered retry; each retry interval is bounded by RTO + D",
        }

    return {
        "study": "RDINP V3-B0 failure-terminalization retry-wait envelope candidate",
        "version": "failure-terminalization-budget-candidate-v1",
        "sourceProfile": profile["profileId"],
        "profileClass": profile["profileClass"],
        "inputs": {
            "burstBoundPerDirection": burst,
            "maxAttempts": attempts,
            "rtoNs": str(rto),
            "maxRetryDispatchLagNs": str(dispatch),
            "operationDeadlineBudgetNs": str(operation_budget),
        },
        "retryWaitOnly": {
            "perLogicalDeliveryNs": str(retry_wait_per_delivery),
            "excludesFinalSuccessfulOneWayDeliveryAndAllLocalExecution": True,
        },
        "cases": cases,
        "claimBoundary": {
            "computed": "conditional lower-bound budget consumed only by B retry waits and retry-dispatch allowance",
            "notComputed": ["network one-way latency", "failure detection", "sign/verify", "persistence", "scheduler reserve", "cross-host deadline uncertainty"],
            "notEvidenceOfDeterministicTermination": True,
            "protocolDecisionFrozen": False,
            "hostQualified": False,
            "formalHostRunAllowed": False,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default=str(PROFILE))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite budget candidate: " + str(output))
    profile = json.loads(Path(args.profile).read_text(encoding="utf-8"))
    result = calculate(profile)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "result": str(output),
        "profileClass": result["profileClass"],
        "operationBudgetNs": result["inputs"]["operationDeadlineBudgetNs"],
        "rejectRetryWaitOnlyNs": result["cases"]["R_AUTHORITATIVE_REJECT"]["retryWaitAndDispatchComponentNs"],
        "abortRetryWaitOnlyNs": result["cases"]["I_ABORT_THEN_R_TERMINATE"]["retryWaitAndDispatchComponentNs"],
        "hostQualified": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

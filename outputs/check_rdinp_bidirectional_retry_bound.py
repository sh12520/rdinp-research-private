#!/usr/bin/env python3
"""Finite-state audit of one retrying request/response operation.

This is not an endpoint, network simulator, or proof of an entire negotiation.
Each transmitted request may be lost subject to its directional consecutive
loss bound. In the default theorem model, a delivered request causes one
response, which may independently be lost subject to the response-direction
bound. The optional response-suppression branch is a negative diagnostic only:
timely processing and response generation remain external assumptions.
"""

from __future__ import print_function

import argparse
import json


def failure_traces_after_attempts(request_bound, response_bound, attempts,
                                  initial_request_run=0,
                                  initial_response_run=0,
                                  allow_response_suppression=False):
    values = (request_bound, response_bound, attempts,
              initial_request_run, initial_response_run)
    if any(type(value) is not int or value < 0 for value in values):
        raise ValueError("bounds and attempts must be nonnegative integers")
    if type(allow_response_suppression) is not bool:
        raise ValueError("response suppression flag must be boolean")
    if initial_request_run > request_bound or initial_response_run > response_bound:
        raise ValueError("initial loss runs must not exceed their directional bounds")
    # State: consecutive lost requests, consecutive lost responses. Keep one
    # reproducible failing trace per state; successful branches are discarded.
    # Non-zero initial runs model an operation beginning mid-stream rather than
    # assuming directional burst counters reset at operation boundaries.
    states = {(initial_request_run, initial_response_run): []}
    for _ in range(attempts):
        following = {}
        for (request_run, response_run), trace in sorted(states.items()):
            if request_run < request_bound:
                key = (request_run + 1, response_run)
                following.setdefault(key, trace + ["REQUEST_LOST"])
            # A delivered request resets only the request-direction run.
            if response_run < response_bound:
                key = (0, response_run + 1)
                following.setdefault(key, trace + ["REQUEST_DELIVERED_RESPONSE_LOST"])
            if allow_response_suppression:
                # This is an implementation failure, not a lost response:
                # no response enters the response-direction loss sequence.
                key = (0, response_run)
                following.setdefault(key, trace + ["REQUEST_DELIVERED_NO_RESPONSE"])
            # A delivered response succeeds, so it cannot extend a failing
            # trace. It also resets the response run, but the operation ends.
        states = following
    return states


def audit_pair(request_bound, response_bound):
    required = (request_bound + 1) * (response_bound + 1)
    old_budget = max(request_bound, response_bound) + 1
    failure_before = failure_traces_after_attempts(
        request_bound, response_bound, required - 1)
    failure_at = failure_traces_after_attempts(
        request_bound, response_bound, required)
    old_failures = failure_traces_after_attempts(
        request_bound, response_bound, old_budget)
    if required > 1 and not failure_before:
        raise AssertionError("expected a legal failing trace before the bound")
    if failure_at:
        raise AssertionError("a legal failing trace exists at the claimed bound")
    witness = min(failure_before.values()) if failure_before else []
    return {
        "requestLossBurstBound": request_bound,
        "responseLossBurstBound": response_bound,
        "minimumGuaranteedAttempts": required,
        "legacyBPlusOneAttempts": old_budget,
        "legacyBudgetGuaranteed": not bool(old_failures),
        "failureWitnessBeforeMinimum": witness,
        "failureStateCountAtMinimum": len(failure_at),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-b", type=int, default=3)
    args = parser.parse_args()
    if args.max_b < 0 or args.max_b > 16:
        parser.error("--max-b must be in 0..16")
    rows = [audit_pair(request_bound, response_bound)
            for request_bound in range(args.max_b + 1)
            for response_bound in range(args.max_b + 1)]
    result = {
        "study": "RDINP bidirectional request-response retry budget audit",
        "scope": "Finite-state, one operation, independent directional consecutive-loss bounds; no timing, resource, clock, security or full-protocol claim.",
        "formula": "(requestLossBurstBound+1)*(responseLossBurstBound+1)",
        "rows": rows,
        "valid": True,
    }
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()

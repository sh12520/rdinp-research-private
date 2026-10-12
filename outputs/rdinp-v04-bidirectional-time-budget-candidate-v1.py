#!/usr/bin/env python3
"""Parameterised arithmetic candidate for one bidirectional retrying exchange.

No profile values in this module are production defaults or host-qualified.
The candidate assumes stop-and-wait sends, a known consecutive-loss model, and
responses completed within each attempt's RTO. It is not a full protocol
deadline proof.
"""

from __future__ import print_function

import argparse
import hashlib
import json
from pathlib import Path


def _nonnegative_int(name, value, positive=False):
    if type(value) is not int or value < 0 or (positive and value == 0):
        relation = "positive" if positive else "nonnegative"
        raise ValueError("{} must be a {} integer".format(name, relation))
    return value


def minimum_attempts(request_bound, response_bound,
                     initial_request_run=None, initial_response_run=None):
    bq = _nonnegative_int("request_bound", request_bound)
    br = _nonnegative_int("response_bound", response_bound)
    if initial_request_run is None and initial_response_run is None:
        q0 = r0 = 0
        return (bq + 1) * (br + 1)
    if initial_request_run is None or initial_response_run is None:
        raise ValueError("both initial loss-run counters must be supplied together")
    q0 = _nonnegative_int("initial_request_run", initial_request_run)
    r0 = _nonnegative_int("initial_response_run", initial_response_run)
    if q0 > bq or r0 > br:
        raise ValueError("initial loss-run counters exceed directional bounds")
    return (bq - q0 + 1) + (br - r0) * (bq + 1)


def evaluate_profile(request_bound, response_bound, max_attempts,
                     rto_ns, dispatch_lag_bound_ns,
                     response_completion_bound_ns, operation_deadline_ns,
                     completion_reserve_ns=0,
                     initial_request_run=None, initial_response_run=None):
    needed = minimum_attempts(
        request_bound, response_bound,
        initial_request_run, initial_response_run,
    )
    configured = _nonnegative_int("max_attempts", max_attempts, positive=True)
    rto = _nonnegative_int("rto_ns", rto_ns, positive=True)
    dispatch = _nonnegative_int("dispatch_lag_bound_ns", dispatch_lag_bound_ns)
    response = _nonnegative_int(
        "response_completion_bound_ns", response_completion_bound_ns,
    )
    reserve = _nonnegative_int("completion_reserve_ns", completion_reserve_ns)
    deadline = _nonnegative_int(
        "operation_deadline_ns", operation_deadline_ns, positive=True,
    )

    guard = (needed - 1) * (rto + dispatch) + response + reserve
    attempt_gate = configured >= needed
    # For retrying stop-and-wait, ensure a successful attempt completes before
    # its RTO; otherwise delayed prior-attempt replies and overlap need a richer
    # state/reordering model than this arithmetic candidate provides.
    response_before_rto = needed == 1 or response + reserve < rto
    deadline_gate = guard < deadline
    return {
        "minimumAttempts": needed,
        "configuredMaxAttempts": configured,
        "worstCaseCompletionGuardNs": guard,
        "deadlineSlackNs": deadline - guard,
        "attemptBudgetGate": attempt_gate,
        "perAttemptResponseBeforeRtoGate": response_before_rto,
        "strictOperationDeadlineGate": deadline_gate,
        "arithmeticCandidateFeasible": (
            attempt_gate and response_before_rto and deadline_gate
        ),
    }


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request-bound", type=int, default=2)
    parser.add_argument("--response-bound", type=int, default=2)
    parser.add_argument("--max-attempts", type=int, default=9)
    parser.add_argument("--rto-ns", type=int, default=80000000)
    parser.add_argument("--dispatch-lag-bound-ns", type=int, default=100000)
    parser.add_argument("--response-completion-bound-ns", type=int, default=70000000)
    parser.add_argument("--completion-reserve-ns", type=int, default=0)
    parser.add_argument("--operation-deadline-ns", type=int, default=720000000)
    args = parser.parse_args()
    result = evaluate_profile(
        args.request_bound, args.response_bound, args.max_attempts,
        args.rto_ns, args.dispatch_lag_bound_ns,
        args.response_completion_bound_ns, args.operation_deadline_ns,
        args.completion_reserve_ns,
    )
    print(json.dumps({
        "study": "RDINP one-exchange bidirectional timing arithmetic candidate",
        "version": "bidirectional-time-budget-candidate-v1",
        "status": "SYNTHETIC_ARITHMETIC_ONLY_NOT_HOST_QUALIFIED",
        "assumption": "successful response and any completion reserve are strictly inside RTO for retries",
        "input": {
            "requestLossBurstBound": args.request_bound,
            "responseLossBurstBound": args.response_bound,
            "maxAttempts": args.max_attempts,
            "rtoNs": args.rto_ns,
            "dispatchLagBoundNs": args.dispatch_lag_bound_ns,
            "responseCompletionBoundNs": args.response_completion_bound_ns,
            "completionReserveNs": args.completion_reserve_ns,
            "operationDeadlineNs": args.operation_deadline_ns,
        },
        "result": result,
        "sourceSha256": sha256_file(Path(__file__).resolve()),
    }, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()

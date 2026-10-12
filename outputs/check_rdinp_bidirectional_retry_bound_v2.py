#!/usr/bin/env python3
"""Tight-state audit for the bidirectional request/response retry bound.

Imports the retained v1 finite-state transition system unchanged and checks a
closed-form minimum for every legal pre-existing directional loss-run state.
This is a discrete synthetic model, not a timing or full-protocol proof.
"""

from __future__ import print_function

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
V1_CHECKER = ROOT / "check_rdinp_bidirectional_retry_bound.py"


def load_v1():
    spec = importlib.util.spec_from_file_location(
        "rdinp_bidirectional_retry_bound_v1", str(V1_CHECKER)
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def minimum_attempts_from_state(request_bound, response_bound,
                                initial_request_run=0,
                                initial_response_run=0):
    values = (request_bound, response_bound,
              initial_request_run, initial_response_run)
    if any(type(value) is not int or value < 0 for value in values):
        raise ValueError("bounds and initial runs must be nonnegative integers")
    if initial_request_run > request_bound or initial_response_run > response_bound:
        raise ValueError("initial loss runs must not exceed their directional bounds")

    # First delivered request takes at most Bq - q0 request sends. Each of the
    # remaining Br - r0 failed response opportunities needs at most Bq+1 sends.
    return (request_bound - initial_request_run + 1 +
            (response_bound - initial_response_run) * (request_bound + 1))


def audit_all_initial_states(model, max_bound=5):
    rows = []
    states_checked = 0
    minimum_failures_checked = 0
    exact_success_checked = 0
    for request_bound in range(max_bound + 1):
        for response_bound in range(max_bound + 1):
            for initial_request_run in range(request_bound + 1):
                for initial_response_run in range(response_bound + 1):
                    exact = minimum_attempts_from_state(
                        request_bound, response_bound,
                        initial_request_run, initial_response_run,
                    )
                    if exact < 1:
                        raise AssertionError("minimum attempts must be positive")
                    before = model.failure_traces_after_attempts(
                        request_bound, response_bound, exact - 1,
                        initial_request_run, initial_response_run,
                    )
                    at = model.failure_traces_after_attempts(
                        request_bound, response_bound, exact,
                        initial_request_run, initial_response_run,
                    )
                    if not before:
                        raise AssertionError("closed form is not minimal: {}".format(
                            (request_bound, response_bound,
                             initial_request_run, initial_response_run, exact)
                        ))
                    if at:
                        raise AssertionError("closed form is not sufficient: {}".format(
                            (request_bound, response_bound,
                             initial_request_run, initial_response_run, exact)
                        ))
                    states_checked += 1
                    minimum_failures_checked += 1
                    exact_success_checked += 1

            worst = minimum_attempts_from_state(request_bound, response_bound)
            product = (request_bound + 1) * (response_bound + 1)
            if worst != product:
                raise AssertionError("zero-run worst case differs from product")
            rows.append({
                "requestLossBurstBound": request_bound,
                "responseLossBurstBound": response_bound,
                "worstInitialStateAttempts": worst,
                "productBoundAttempts": product,
            })

    return {
        "maximumBoundEnumerated": max_bound,
        "boundPairsChecked": len(rows),
        "legalInitialCounterStatesChecked": states_checked,
        "failureAtOneBelowMinimumWitnessesChecked": minimum_failures_checked,
        "noFailureAtStateSpecificMinimumChecks": exact_success_checked,
        "rows": rows,
    }


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-b", type=int, default=5)
    args = parser.parse_args()
    if args.max_b < 0 or args.max_b > 12:
        parser.error("--max-b must be in 0..12")
    model = load_v1()
    result = {
        "study": "RDINP bidirectional retry bound — tight initial-state audit",
        "version": "bidirectional-retry-bound-v2-candidate-v1",
        "status": "SYNTHETIC_DISCRETE_MODEL_ONLY_NOT_NETWORK_QUALIFICATION",
        "formulaForKnownInitialRuns": "(Bq-q0+1)+(Br-r0)*(Bq+1)",
        "worstCaseFormula": "(Bq+1)*(Br+1)",
        "assumptions": [
            "Each delivered request produces exactly one corresponding response.",
            "Request and response losses obey independent consecutive-loss bounds.",
            "No reordering, duplication, response corruption, timing, or resource side effect is modeled.",
            "Initial loss-run counters q0 and r0 are known and within their registered bounds.",
        ],
        "sourceSha256": {
            "checker": sha256_file(Path(__file__).resolve()),
            "retainedV1Checker": sha256_file(V1_CHECKER),
        },
        "result": audit_all_initial_states(model, args.max_b),
        "valid": True,
    }
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()

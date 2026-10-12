#!/usr/bin/env python3
"""Check synthetic V3-B0 observation-age gate vectors; not an endpoint test."""

from __future__ import print_function

import argparse
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
VECTORS = ROOT / "rdinp-v3b0-clock-qualification-v3-observation-age-gate-vectors-20260923.json"


def sha256_path(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def ns(value, field):
    if not isinstance(value, str) or not value.isdigit():
        raise ValueError("{} must be a non-negative decimal string".format(field))
    return int(value)


def ceil_drift(age_ns, rho_ppb):
    return (age_ns * rho_ppb + 999999999) // 1000000000


def decide(case, profile):
    if case.get("firstSendtoSucceeded") is not True:
        return "LOCAL_SEND_FAILED"

    target = ns(case["targetAgeNs"], "targetAgeNs")
    client = case["client"]
    server = case["server"]
    issue_c = ns(client["issueMonoNs"], "client.issueMonoNs")
    intent_c = ns(client["sendIntentMonoNs"], "client.sendIntentMonoNs")
    start_c = ns(client["operationStartMonoNs"], "client.operationStartMonoNs")
    complete_c = ns(client["completionMonoNs"], "client.completionMonoNs")
    issue_s = ns(server["issueMonoNs"], "server.issueMonoNs")
    decision_s = ns(server["decisionMonoNs"], "server.decisionMonoNs")

    if not (issue_c <= intent_c <= start_c <= complete_c):
        return "CLOCK_MONOTONIC_ORDER_INVALID"
    if decision_s < issue_s:
        return "CLOCK_MONOTONIC_ORDER_INVALID"

    delay = ns(profile["maxOperationStartDelayNs"], "maxOperationStartDelayNs")
    intent_age = intent_c - issue_c
    start_age = start_c - issue_c
    if not (target <= intent_age <= target + delay):
        return "OBSERVATION_WINDOW_MISSED"
    if not (target <= start_age <= target + delay):
        return "OBSERVATION_WINDOW_MISSED"
    if start_c - intent_c > delay:
        return "OBSERVATION_WINDOW_MISSED"

    attempts = profile["maxAttempts"]
    rto = ns(profile["rtoNs"], "rtoNs")
    deadline = start_c + attempts * rto
    if complete_c >= deadline:
        return "DEADLINE_EXCEEDED"

    activation_lag = ns(profile["maximumActivationAnchorLagNs"], "maximumActivationAnchorLagNs")
    rho = profile["relativeDriftPpb"]
    earliest_server_age = max(
        0,
        target - activation_lag - ceil_drift(target, rho),
    )
    latest_client_completion_age = target + delay + attempts * rto
    latest_server_age = latest_client_completion_age + ceil_drift(
        latest_client_completion_age, rho
    )
    server_age = decision_s - issue_s
    if not (earliest_server_age <= server_age <= latest_server_age):
        return "SERVER_AGE_OUTSIDE_ENVELOPE"

    validity = ns(profile["certificateValidityNs"], "certificateValidityNs")
    phase = case["phase"]
    if phase == "MID":
        guard = ns(profile["freshnessGuardNs"], "freshnessGuardNs")
        minimum = ns(profile["minimumRemainingValidityNs"], "minimumRemainingValidityNs")
        if min(validity - (complete_c - issue_c) - guard,
               validity - server_age - guard) < minimum:
            return "INSUFFICIENT_REMAINING_VALIDITY"
    elif phase == "PRE_EXPIRY":
        guard = ns(profile["freshnessGuardNs"], "freshnessGuardNs")
        if min(validity - (complete_c - issue_c) - guard,
               validity - server_age - guard) <= 0:
            return "EXPIRY_OFFSET_BOUND_EXCEEDED"
    elif phase == "POST_EXPIRY":
        guard = ns(profile["expiryConfirmationGuardNs"], "expiryConfirmationGuardNs")
        threshold = validity + guard
        if min(complete_c - issue_c, server_age) < threshold:
            return "EXPIRY_OFFSET_BOUND_EXCEEDED"
    else:
        raise ValueError("unknown lifecycle phase: {}".format(phase))
    return "NONE"


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", default=str(VECTORS), help="optional vector JSON")
    parser.add_argument("--output", help="create a new result JSON; refuses overwrite")
    args = parser.parse_args(argv[1:])
    path = Path(args.path).resolve()
    with open(str(path), "r") as handle:
        data = json.load(handle)
    profile = data["profile"]
    failures = []
    for case in data["cases"]:
        actual_diagnostic = decide(case, profile)
        expected = case["expected"]
        actual_valid = actual_diagnostic == "NONE"
        if actual_valid != expected["valid"] or actual_diagnostic != expected["diagnostic"]:
            failures.append({
                "id": case["id"],
                "expected": expected,
                "actual": {"valid": actual_valid, "diagnostic": actual_diagnostic},
            })
    result = {
        "status": "PASS" if not failures else "FAIL",
        "vectorCount": len(data["cases"]),
        "passed": len(data["cases"]) - len(failures),
        "caseIds": [case["id"] for case in data["cases"]],
        "profile": profile,
        "vectorsSha256": sha256_path(path),
        "validatorSha256": sha256_path(Path(__file__).resolve()),
        "failures": failures,
        "claimBoundary": "synthetic reference-oracle vectors only; not client/server implementation or network qualification",
    }
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        with open(args.output, "x") as handle:
            handle.write(rendered)
    sys.stdout.write(rendered)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

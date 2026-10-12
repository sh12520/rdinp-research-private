#!/usr/bin/env python3
"""Semantic validator for the frozen V3-B0 plan."""

from __future__ import print_function

import json
import sys
from collections import Counter

import build_plan


def validate(plan):
    errors = []
    if plan.get("planSha256") != build_plan.plan_sha256(plan):
        errors.append("plan-sha256-mismatch")
    if plan.get("formalNetworkRunAuthorized") is not False:
        errors.append("formal-network-run-must-be-blocked")
    trials = plan.get("trials", [])
    if plan.get("expectedTrials") != 66 or len(trials) != 66:
        errors.append("expected-exactly-66-trials")
    counts = Counter(item.get("scenario") for item in trials)
    if len(counts) != 22 or set(counts.values()) != {3}:
        errors.append("expected-22-scenarios-with-three-repetitions")
    identifiers = [item.get("trialId") for item in trials]
    if len(identifiers) != len(set(identifiers)):
        errors.append("duplicate-trial-id")
    accepted = sum(1 for item in trials if item.get("expectedAcceptedForV3B") is True)
    if accepted != 9:
        errors.append("expected-nine-accepted-lifecycle-trials")
    for item in trials:
        if item.get("expectedAcceptedForV3B") and item.get("expectedPrimaryReason") != "ACCEPT":
            errors.append("accepted-trial-reason:%s" % item.get("trialId"))
        if not item.get("expectedAcceptedForV3B") and item.get("expectedPrimaryReason") == "ACCEPT":
            errors.append("rejected-trial-reason:%s" % item.get("trialId"))
    if plan.get("minimumRemainingValidityNsAtV3BStart") != 8000000000:
        errors.append("minimum-remaining-validity-not-eight-seconds")
    if plan.get("certificateValidityNs") != 10000000000:
        errors.append("certificate-validity-not-ten-seconds")
    return errors


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "v3b0-clock-plan.json"
    with open(path, "r", encoding="utf-8") as handle:
        plan = json.load(handle)
    errors = validate(plan)
    result = {"errors": errors, "expectedTrials": plan.get("expectedTrials"), "valid": not errors}
    print(json.dumps(result, sort_keys=True))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())

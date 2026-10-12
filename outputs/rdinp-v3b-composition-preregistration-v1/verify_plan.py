#!/usr/bin/env python3
"""Semantic validator for the frozen V3-B preregistration plan."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path


def canonical_sha256(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def validate(plan):
    errors = []
    rows = plan.get("trials", [])
    if plan.get("status") != "DESIGN_FROZEN_FORMAL_RUN_BLOCKED":
        errors.append("status must keep formal run blocked")
    if plan.get("formalRunAuthorized") is not False:
        errors.append("formalRunAuthorized must be false")
    if plan.get("burstBound") != 2 or plan.get("maxAttemptsPerRoundTrip") != 9:
        errors.append("B=2 and (B+1)^2=9 must be frozen")
    if plan.get("trialCount") != 36 or len(rows) != 36:
        errors.append("exactly 36 trials required")
    ids = [row.get("trialId") for row in rows]
    if len(ids) != len(set(ids)):
        errors.append("trialId values must be unique")
    if [row.get("order") for row in rows] != list(range(1, 37)):
        errors.append("trial order must be exactly 1..36")
    scenarios = Counter(row.get("scenario") for row in rows)
    if len(scenarios) != 12 or set(scenarios.values()) != {3}:
        errors.append("12 scenarios with exactly three repetitions required")
    terminals = Counter(row.get("expectedTerminal") for row in rows)
    expected_terminals = {
        "ASSUMPTION_BOUND_EXCEEDED": 9,
        "CLOCK_BOUND_REJECTED": 6,
        "RESOURCE_COMMITTED": 15,
        "RESOURCE_REJECTED": 6,
    }
    if dict(terminals) != expected_terminals:
        errors.append("terminal distribution mismatch: %r" % dict(terminals))
    release_states = Counter(row.get("expectedResourceByReleaseDeadline") for row in rows)
    expected_release = {"AVAILABLE": 9, "CONFIRMED": 15, "EXPIRED": 6, "REJECTED": 6}
    if dict(release_states) != expected_release:
        errors.append("release-state distribution mismatch: %r" % dict(release_states))
    for row in rows:
        if row.get("attemptTimeoutMs") != 250 or row.get("trialDeadlineMs") != 6000:
            errors.append("%s: timing profile mismatch" % row.get("trialId"))
        if row.get("resourceLeaseMs") != 4000 or row.get("resourceReleaseDeadlineMs") != 7000:
            errors.append("%s: resource timing mismatch" % row.get("trialId"))
        if row.get("expectedTerminal") == "ASSUMPTION_BOUND_EXCEEDED" and row.get("agreementRequired") is not False:
            errors.append("%s: out-of-bound agreement must not be claimed" % row.get("trialId"))
        if row.get("clockCase") in ("EXPIRED", "OFFSET_EXCEEDED"):
            if row.get("expectedTerminal") != "CLOCK_BOUND_REJECTED" or row.get("expectedResourceAtTerminal") != "AVAILABLE":
                errors.append("%s: invalid clock must reject before resource effect" % row.get("trialId"))
        for phase_name in ("intentPhase", "commitPhase"):
            phase = row.get(phase_name, {})
            if phase.get("attempts", 0) > 9:
                errors.append("%s: phase attempt budget exceeded" % row.get("trialId"))
            request_drops = phase.get("requestDropAttempts", [])
            response_drops = phase.get("responseDropAttempts", [])
            if len(request_drops) != len(set(request_drops)) or len(response_drops) != len(set(response_drops)):
                errors.append("%s: duplicate drop attempt" % row.get("trialId"))
        wire = row.get("expectedLogicalWire", {})
        if wire.get("requestsForwarded") + wire.get("controlledRequestDrops") != wire.get("clientRequests"):
            errors.append("%s: request accounting mismatch" % row.get("trialId"))
        if wire.get("responsesDelivered") + wire.get("controlledResponseDrops") != wire.get("serverResponses"):
            errors.append("%s: response accounting mismatch" % row.get("trialId"))
    supplied_hash = plan.get("planSha256")
    unhashed = dict(plan)
    unhashed.pop("planSha256", None)
    if supplied_hash != canonical_sha256(unhashed):
        errors.append("planSha256 mismatch")
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", nargs="?", default="v3b-plan.json")
    args = parser.parse_args()
    path = Path(args.plan)
    plan = json.loads(path.read_text(encoding="utf-8"))
    errors = validate(plan)
    result = {"checkedTrials": len(plan.get("trials", [])), "errors": errors, "valid": not errors}
    print(json.dumps(result, sort_keys=True))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())


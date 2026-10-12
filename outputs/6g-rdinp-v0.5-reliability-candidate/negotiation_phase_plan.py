#!/usr/bin/env python3
"""Fail-closed arithmetic checks for an unfrozen four-phase RDINP plan."""

import argparse
import json
from pathlib import Path

from roundtrip_reliability import unique_object, reject_constant
from jcs_integer_profile import MAX_SAFE


PHASES = (
    ("INTENT_INITIAL", "INTENT_REQUEST", "INTENT_DECISION"),
    ("INTENT_REPLAY", "INTENT_REQUEST", "INTENT_DECISION"),
    ("COMMIT_INITIAL", "COMMIT_REQUEST", "COMMIT_RECEIPT"),
    ("COMMIT_REPLAY", "COMMIT_REQUEST", "COMMIT_RECEIPT"),
)
ROOT_FIELDS = frozenset((
    "protocol", "version", "planId", "status", "timingDomain", "phases",
    "rejectTerminalDeadlineMs", "rejectMaxWireDatagrams",
    "terminalDeadlineMs", "maxWireDatagrams", "resourceLeaseMs",
    "resourceReleaseBudgetMs", "resourceReleaseDeadlineMs",
    "resourceLeaseProofStatus", "qualificationStatus",
))
PHASE_FIELDS = frozenset((
    "phaseId", "requestType", "responseType", "requestLossBurstBound",
    "responseLossBurstBound", "maxAttempts", "retryIntervalMs",
    "cleanExchangeBudgetMs", "completionGuardMs", "phaseDeadlineMs",
    "transitionBudgetMs",
))


def _integer_in(value, minimum, maximum=MAX_SAFE):
    return (type(value) is int and value >= minimum and
            (maximum is None or value <= maximum))


def validate_plan(plan):
    errors = []
    if not isinstance(plan, dict) or set(plan) != ROOT_FIELDS:
        return ["plan must use the exact closed candidate root fields"]
    constants = {
        "protocol": "6G-RDINP", "version": "0.5-candidate",
        "status": "CANDIDATE", "timingDomain": "SHARED_MONOTONIC_CANDIDATE",
        "resourceLeaseProofStatus": "OPEN", "qualificationStatus": "SYNTHETIC_ONLY",
    }
    for field, expected in constants.items():
        if plan[field] != expected:
            errors.append(field + " is not the unfrozen candidate value")
    if not isinstance(plan["planId"], str) or not 1 <= len(plan["planId"]) <= 128:
        errors.append("planId is invalid")
    phases = plan["phases"]
    if not isinstance(phases, list) or len(phases) != 4:
        return errors + ["phases must contain exactly four ordered exchanges"]
    total_phase_budget = 0
    total_attempts = 0
    reject_phase_budget = 0
    reject_attempts = 0
    for index, (phase, expected_identity) in enumerate(zip(phases, PHASES)):
        prefix = "phases[%d]" % index
        if not isinstance(phase, dict) or set(phase) != PHASE_FIELDS:
            errors.append(prefix + " must use exact closed phase fields")
            continue
        if tuple(phase[field] for field in ("phaseId", "requestType", "responseType")) != expected_identity:
            errors.append(prefix + " message family/order mismatch")
        for field in ("requestLossBurstBound", "responseLossBurstBound"):
            if not _integer_in(phase[field], 0, 16):
                errors.append(prefix + "." + field + " must be 0..16")
        for field in ("maxAttempts", "retryIntervalMs", "cleanExchangeBudgetMs",
                      "completionGuardMs", "phaseDeadlineMs"):
            if not _integer_in(phase[field], 1):
                errors.append(prefix + "." + field +
                              " must be a positive integer <= %d (cross-runtime exact bound)" % MAX_SAFE)
        if not _integer_in(phase["transitionBudgetMs"], 0):
            errors.append(prefix + ".transitionBudgetMs must be a nonnegative integer <= %d (cross-runtime exact bound)" % MAX_SAFE)
        if index == 3 and phase["transitionBudgetMs"] != 0:
            errors.append("final phase cannot declare a post-terminal transition")
        if any(message.startswith(prefix + ".") for message in errors):
            continue
        required_attempts = ((phase["requestLossBurstBound"] + 1) *
                             (phase["responseLossBurstBound"] + 1))
        if phase["maxAttempts"] != required_attempts:
            errors.append(prefix + " maxAttempts must equal the two-direction bound")
        expected_guard = ((phase["maxAttempts"] - 1) * phase["retryIntervalMs"] +
                          phase["cleanExchangeBudgetMs"])
        if expected_guard > MAX_SAFE:
            errors.append(prefix + " computed completionGuardMs exceeds the cross-runtime exact integer limit")
        elif phase["completionGuardMs"] != expected_guard:
            errors.append(prefix + " completionGuardMs arithmetic mismatch")
        if phase["phaseDeadlineMs"] <= phase["completionGuardMs"]:
            errors.append(prefix + " phaseDeadlineMs must be strictly later than completionGuardMs")
        phase_budget = phase["phaseDeadlineMs"] + phase["transitionBudgetMs"]
        if phase_budget > MAX_SAFE:
            errors.append(prefix + " computed phase budget exceeds the cross-runtime exact integer limit")
        total_phase_budget += phase_budget
        total_attempts += phase["maxAttempts"]
        if index < 2:
            reject_phase_budget += phase["phaseDeadlineMs"]
            reject_attempts += phase["maxAttempts"]
            if index == 0:
                reject_phase_budget += phase["transitionBudgetMs"]
    if total_phase_budget > MAX_SAFE:
        errors.append("computed total phase budget exceeds the cross-runtime exact integer limit")
    if reject_phase_budget > MAX_SAFE:
        errors.append("computed rejection phase budget exceeds the cross-runtime exact integer limit")
    for field in ("rejectTerminalDeadlineMs", "rejectMaxWireDatagrams",
                  "terminalDeadlineMs", "maxWireDatagrams", "resourceLeaseMs",
                  "resourceReleaseBudgetMs", "resourceReleaseDeadlineMs"):
        if not _integer_in(plan[field], 1):
            errors.append(field + " must be a positive integer <= %d (cross-runtime exact bound)" % MAX_SAFE)
    if errors:
        return errors
    if plan["terminalDeadlineMs"] <= total_phase_budget:
        errors.append("terminalDeadlineMs must strictly exceed four phase deadlines plus transitions")
    if plan["rejectTerminalDeadlineMs"] <= reject_phase_budget:
        errors.append("rejectTerminalDeadlineMs must strictly exceed two intent-phase deadlines plus transition")
    if plan["rejectTerminalDeadlineMs"] > plan["terminalDeadlineMs"]:
        errors.append("rejectTerminalDeadlineMs cannot exceed the overall terminal deadline")
    # Each delivered request can cause at most one response in this candidate.
    expected_wire_datagrams = 2 * total_attempts
    if expected_wire_datagrams > MAX_SAFE:
        errors.append("computed maxWireDatagrams exceeds the cross-runtime exact integer limit")
    elif plan["maxWireDatagrams"] != expected_wire_datagrams:
        errors.append("maxWireDatagrams must equal 2*sum(maxAttempts)")
    expected_reject_wire_datagrams = 2 * reject_attempts
    if expected_reject_wire_datagrams > MAX_SAFE:
        errors.append("computed rejectMaxWireDatagrams exceeds the cross-runtime exact integer limit")
    elif plan["rejectMaxWireDatagrams"] != expected_reject_wire_datagrams:
        errors.append("rejectMaxWireDatagrams must equal 2*sum(intent maxAttempts)")
    if plan["resourceLeaseMs"] <= plan["terminalDeadlineMs"]:
        errors.append("resourceLeaseMs must strictly exceed the client terminal deadline in this shared-clock candidate")
    expected_release_deadline = plan["resourceLeaseMs"] + plan["resourceReleaseBudgetMs"]
    if expected_release_deadline > MAX_SAFE:
        errors.append("computed resourceReleaseDeadlineMs exceeds the cross-runtime exact integer limit")
    elif plan["resourceReleaseDeadlineMs"] != expected_release_deadline:
        errors.append("resourceReleaseDeadlineMs must equal lease plus release budget")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan")
    args = parser.parse_args()
    try:
        plan = json.loads(Path(args.plan).read_text(encoding="utf-8"),
                          object_pairs_hook=unique_object,
                          parse_constant=reject_constant)
        errors = validate_plan(plan)
    except (OSError, UnicodeError, ValueError) as exc:
        errors = [str(exc)]
    print(json.dumps({"valid": not errors, "errors": errors,
                      "resourceLeaseProven": False, "hostQualified": False,
                      "fullProtocolQualified": False}, sort_keys=True))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())

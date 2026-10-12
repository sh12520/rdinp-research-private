#!/usr/bin/env python3
"""Validate candidate single-operation retry/deadline arithmetic; no host claim."""

import argparse
import json
from pathlib import Path

from jcs_integer_profile import MAX_SAFE


EXPECTED_FIELDS = frozenset((
    "protocol", "version", "profileId", "status", "faultModel",
    "requestLossBurstBound", "responseLossBurstBound", "maxAttempts",
    "retryIntervalMs", "cleanExchangeBudgetMs", "firstResponseGuardMs",
    "operationDeadlineMs", "timingAssumption", "qualificationStatus",
))


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError("non-standard JSON constant: " + value)


def load_profile(path):
    return json.loads(Path(path).read_text(encoding="utf-8"),
                      object_pairs_hook=unique_object, parse_constant=reject_constant)


def validate_profile(profile):
    errors = []
    if not isinstance(profile, dict) or set(profile) != EXPECTED_FIELDS:
        return ["profile must contain exactly the closed candidate field set"]
    constants = {
        "protocol": "6G-RDINP",
        "version": "0.5-candidate",
        "status": "CANDIDATE",
        "faultModel": "PER_DIRECTION_CONSECUTIVE_LOSS",
        "timingAssumption": "ONE_TIMELY_CORRELATED_RESPONSE_PER_DELIVERED_REQUEST",
        "qualificationStatus": "SYNTHETIC_ONLY",
    }
    for field, value in constants.items():
        if profile[field] != value:
            errors.append(field + " is not the candidate value")
    if not isinstance(profile["profileId"], str) or not 1 <= len(profile["profileId"]) <= 128:
        errors.append("profileId is invalid")
    for field in ("requestLossBurstBound", "responseLossBurstBound"):
        value = profile[field]
        if type(value) is not int or not 0 <= value <= 16:
            errors.append(field + " must be an integer in 0..16")
    for field in ("maxAttempts", "retryIntervalMs", "cleanExchangeBudgetMs",
                  "firstResponseGuardMs", "operationDeadlineMs"):
        value = profile[field]
        upper = 289 if field == "maxAttempts" else MAX_SAFE
        if type(value) is not int or not 1 <= value <= upper:
            errors.append(field + " must be a positive integer <= %d (cross-runtime exact bound)" % upper)
    if errors:
        return errors
    required_attempts = ((profile["requestLossBurstBound"] + 1) *
                         (profile["responseLossBurstBound"] + 1))
    if profile["maxAttempts"] != required_attempts:
        errors.append("maxAttempts must equal the directional round-trip bound")
    expected_guard = ((profile["maxAttempts"] - 1) * profile["retryIntervalMs"] +
                      profile["cleanExchangeBudgetMs"])
    if expected_guard > MAX_SAFE:
        errors.append("firstResponseGuardMs derivation exceeds cross-runtime exact integer bound")
    if profile["firstResponseGuardMs"] != expected_guard:
        errors.append("firstResponseGuardMs does not equal (maxAttempts-1)*R+C")
    if profile["operationDeadlineMs"] <= profile["firstResponseGuardMs"]:
        errors.append("operationDeadlineMs must be strictly later than firstResponseGuardMs")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile")
    args = parser.parse_args()
    try:
        profile = load_profile(args.profile)
        errors = validate_profile(profile)
    except (OSError, UnicodeError, ValueError) as exc:
        errors = [str(exc)]
    print(json.dumps({"valid": not errors, "errors": errors,
                      "hostQualified": False, "fullProtocolQualified": False},
                     sort_keys=True))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Independent, unapproved option-B timing digest and arithmetic audit.

This module NEVER qualifies a host, a clock, or a measured bound. It does not
change the V0.5 wire validator; adoption requires a protocol owner decision.
"""

import hashlib
import re

from jcs_integer_profile import MAX_SAFE, canonicalize
from negotiation_phase_plan import validate_plan
from roundtrip_reliability import reject_constant, unique_object


DOMAIN = b"6G-RDINP:TIMING-CONTRACT-B:0.5-CANDIDATE\x00"
FIELDS = frozenset((
    "protocol", "version", "contractKind", "phasePlanSha256",
    "compositionProfileDigest", "timingDomain",
    "rejectTerminalPublishBudgetMs", "commitTerminalPublishBudgetMs",
    "qualificationStatus",
))
HEX = re.compile(r"[0-9a-f]{64}\Z")


def parse_json(raw):
    """Parse a candidate object with duplicate keys and non-JSON constants refused."""
    import json
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


def _sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def audit(contract, plan_raw, expected_profile_digest, message=None):
    """Return parameter-binding evidence; qualified is unconditionally false."""
    errors = []
    if not isinstance(contract, dict) or set(contract) != FIELDS:
        return {"valid": False, "errors": ["closed timing contract fields required"],
                "qualified": False}
    constants = {
        "protocol": "6G-RDINP", "version": "0.5-candidate",
        "contractKind": "TIMING_CONTRACT_B_CANDIDATE",
        "timingDomain": "SHARED_MONOTONIC_CANDIDATE",
        "qualificationStatus": "SYNTHETIC_ONLY",
    }
    for key, expected in constants.items():
        if contract[key] != expected:
            errors.append(key + " mismatch")
    for key in ("phasePlanSha256", "compositionProfileDigest"):
        if not isinstance(contract[key], str) or not HEX.fullmatch(contract[key]):
            errors.append(key + " must be lowercase SHA-256 hex")
    for key in ("rejectTerminalPublishBudgetMs", "commitTerminalPublishBudgetMs"):
        if type(contract[key]) is not int or not 1 <= contract[key] <= MAX_SAFE:
            errors.append(key + " must be positive safe integer")
    if not isinstance(expected_profile_digest, str) or not HEX.fullmatch(expected_profile_digest):
        errors.append("expected profile digest invalid")
    elif contract["compositionProfileDigest"] != expected_profile_digest:
        errors.append("profile digest mismatch")
    if not isinstance(plan_raw, bytes):
        errors.append("plan must be exact raw UTF-8 bytes")
        plan = None
    else:
        if contract["phasePlanSha256"] != _sha256(plan_raw):
            errors.append("plan raw byte digest mismatch")
        try:
            plan = parse_json(plan_raw)
            errors.extend("plan: " + error for error in validate_plan(plan))
        except (UnicodeError, ValueError) as exc:
            errors.append("plan JSON invalid: " + str(exc))
            plan = None
    if plan is not None and isinstance(plan, dict) and not errors:
        if contract["timingDomain"] != plan["timingDomain"]:
            errors.append("timing domain mismatch")
        phases = plan["phases"]
        reject_response_ms = (phases[0]["completionGuardMs"] +
                              phases[0]["transitionBudgetMs"] +
                              phases[1]["completionGuardMs"])
        commit_response_ms = sum(p["completionGuardMs"] for p in phases) + sum(
            p["transitionBudgetMs"] for p in phases[:3])
        reject_required_ms = reject_response_ms + contract["rejectTerminalPublishBudgetMs"]
        commit_required_ms = commit_response_ms + contract["commitTerminalPublishBudgetMs"]
        if reject_required_ms > MAX_SAFE:
            errors.append("computed reject terminal budget exceeds the cross-runtime exact integer limit")
        elif reject_required_ms >= plan["rejectTerminalDeadlineMs"]:
            errors.append("reject terminal publication exceeds strict deadline")
        if commit_required_ms > MAX_SAFE:
            errors.append("computed commit terminal budget exceeds the cross-runtime exact integer limit")
        elif commit_required_ms >= plan["terminalDeadlineMs"]:
            errors.append("commit terminal publication exceeds strict deadline")
    try:
        digest = _sha256(DOMAIN + canonicalize(contract))
    except ValueError as exc:
        errors.append("canonicalization failed: " + str(exc))
        digest = None
    if message is not None:
        try:
            if message["messageType"] != "INTENT_REQUEST":
                errors.append("message is not INTENT_REQUEST")
            if message["phasePlanSha256"] != contract["phasePlanSha256"]:
                errors.append("message plan digest mismatch")
            if message["compositionProfileDigest"] != contract["compositionProfileDigest"]:
                errors.append("message profile digest mismatch")
            if message["body"]["timingContractDigest"] != digest:
                errors.append("message timing digest mismatch")
        except (KeyError, TypeError):
            errors.append("message lacks timing binding fields")
    return {"valid": not errors, "errors": errors,
            "timingContractDigest": digest, "qualified": False}

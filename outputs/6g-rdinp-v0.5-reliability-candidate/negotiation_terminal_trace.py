#!/usr/bin/env python3
"""Check local consistency of a synthetic four-phase terminal trace."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from negotiation_phase_plan import PHASES, validate_plan
from jcs_integer_profile import MAX_SAFE
from roundtrip_reliability import reject_constant, unique_object


ROOT_FIELDS = frozenset((
    "protocol", "version", "traceId", "traceStatus", "planId",
    "sourcePlanSha256", "terminal", "terminalAtMs", "phases",
    "resourceEffects", "signatureEvidenceValidated", "hostEvidenceQualified",
))
PHASE_FIELDS = frozenset((
    "phaseId", "startMs", "completedAtMs", "requestAttemptsSent",
    "responseToAttempt", "responseDigest", "resultKind", "boundDecisionDigest",
))
EFFECT_FIELDS = frozenset((
    "reserveCount", "rejectCount", "commitCount", "releaseCount", "disposition",
))
SHA256 = re.compile(r"^[0-9a-f]{64}$")
TERMINALS = frozenset((
    "RESOURCE_COMMITTED", "RESOURCE_REJECTED",
    "ASSUMPTION_BOUND_EXCEEDED", "RECOVERY_REQUIRED",
))


def _nonnegative_int(value):
    return type(value) is int and 0 <= value <= MAX_SAFE


def _safe_sum(*values):
    total = 0
    for value in values:
        if not _nonnegative_int(value):
            return None
        total += value
        if total > MAX_SAFE:
            return None
    return total


def _load(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


def audit_bytes(plan_raw, trace_raw):
    errors = []
    plan_sha = hashlib.sha256(plan_raw).hexdigest()
    trace_sha = hashlib.sha256(trace_raw).hexdigest()
    base = {"planSha256": plan_sha, "traceSha256": trace_sha,
            "hostEvidenceQualified": False, "signatureEvidenceValidated": False,
            "resourceEffectsIndependentlyVerified": False,
            "fullProtocolQualified": False}
    try:
        plan, trace = _load(plan_raw), _load(trace_raw)
    except (UnicodeError, ValueError) as exc:
        return dict(base, valid=False, errors=[str(exc)])
    plan_errors = validate_plan(plan)
    if plan_errors:
        return dict(base, valid=False, errors=["source plan invalid: " + item for item in plan_errors])
    if not isinstance(trace, dict) or set(trace) != ROOT_FIELDS:
        return dict(base, valid=False, errors=["trace root must use exact closed candidate fields"])
    constants = {"protocol": "6G-RDINP", "version": "0.5-candidate",
                 "traceStatus": "SYNTHETIC_REFERENCE_ONLY",
                 "signatureEvidenceValidated": False, "hostEvidenceQualified": False}
    for field, expected in constants.items():
        if (trace[field] is not expected if type(expected) is bool
                else trace[field] != expected):
            errors.append(field + " must remain a synthetic candidate value")
    if not isinstance(trace["traceId"], str) or not 1 <= len(trace["traceId"]) <= 128:
        errors.append("traceId invalid")
    if trace["planId"] != plan["planId"] or trace["sourcePlanSha256"] != plan_sha:
        errors.append("trace is not bound to exact plan bytes and identity")
    terminal = trace["terminal"]
    if not isinstance(terminal, str) or terminal not in TERMINALS:
        errors.append("terminal unsupported")
    terminal_at = trace["terminalAtMs"]
    if not _nonnegative_int(terminal_at):
        errors.append("terminalAtMs must be a nonnegative cross-runtime safe integer")
    elif terminal_at > plan["terminalDeadlineMs"]:
        errors.append("terminalAtMs is past overall deadline")
    phases = trace["phases"]
    if not isinstance(phases, list) or not 1 <= len(phases) <= 4:
        return dict(base, valid=False, errors=errors + ["phases must be a non-empty ordered prefix"])
    previous = None
    phase_deadline_ends = []
    for index, phase in enumerate(phases):
        prefix = "phases[%d]" % index
        policy = plan["phases"][index]
        if not isinstance(phase, dict) or set(phase) != PHASE_FIELDS:
            errors.append(prefix + " must use exact closed fields")
            continue
        if phase["phaseId"] != PHASES[index][0]:
            errors.append(prefix + " order mismatch")
        start = phase["startMs"]
        completed = phase["completedAtMs"]
        attempts = phase["requestAttemptsSent"]
        linked_attempt = phase["responseToAttempt"]
        digest = phase["responseDigest"]
        kind = phase["resultKind"]
        bound_decision = phase["boundDecisionDigest"]
        if not _nonnegative_int(start):
            errors.append(prefix + " startMs must be a nonnegative cross-runtime safe integer")
            continue
        phase_deadline_end = _safe_sum(start, policy["phaseDeadlineMs"])
        phase_deadline_ends.append(phase_deadline_end)
        if phase_deadline_end is None:
            errors.append(prefix + " derived phase deadline exceeds cross-runtime exact integer bound")
        if index == 0 and start != 0:
            errors.append("first phase must start at t0=0")
        if previous is not None:
            previous_complete = previous.get("completedAtMs")
            if not _nonnegative_int(previous_complete):
                errors.append("a phase cannot follow an incomplete phase")
            else:
                transition_end = _safe_sum(
                    previous_complete,
                    plan["phases"][index - 1]["transitionBudgetMs"])
                if transition_end is None:
                    errors.append(prefix + " derived transition deadline exceeds cross-runtime exact integer bound")
                elif not previous_complete <= start <= transition_end:
                    errors.append(prefix + " starts outside prior transition budget")
        if type(attempts) is not int or not 1 <= attempts <= policy["maxAttempts"]:
            errors.append(prefix + " attempts exceed the registered phase budget")
            last_request_send = None
        else:
            last_request_send = _safe_sum(
                start, (attempts - 1) * policy["retryIntervalMs"])
            if last_request_send is None:
                errors.append(prefix + " derived last request send exceeds cross-runtime exact integer bound")
        if index < 2 and bound_decision is not None:
            errors.append(prefix + " intent phase cannot claim a bound commit decision")
        if index >= 2 and (not isinstance(bound_decision, str) or
                           SHA256.fullmatch(bound_decision) is None):
            errors.append(prefix + " commit phase lacks a bound decision digest")
        if completed is None:
            if linked_attempt is not None or digest is not None or kind is not None:
                errors.append(prefix + " incomplete phase cannot claim a response")
            if index != len(phases) - 1:
                errors.append(prefix + " incomplete phase is not last")
        else:
            if not _nonnegative_int(completed):
                errors.append(prefix + " completedAtMs must be a nonnegative cross-runtime safe integer")
            if (not _nonnegative_int(completed) or phase_deadline_end is None or
                    not start <= completed < phase_deadline_end):
                errors.append(prefix + " successful completion is not strictly before phase deadline")
            if (last_request_send is not None and _nonnegative_int(completed) and
                    completed < last_request_send):
                errors.append("successful completion precedes last registered request send")
            if type(linked_attempt) is not int or type(attempts) is not int or not 1 <= linked_attempt <= attempts:
                errors.append(prefix + " responseToAttempt has no sent request")
            if not isinstance(digest, str) or SHA256.fullmatch(digest) is None:
                errors.append(prefix + " responseDigest invalid")
            permitted = ("OFFER", "REJECT") if index < 2 else ("COMMIT_RECEIPT",)
            if kind not in permitted:
                errors.append(prefix + " resultKind does not match message family")
        previous = phase
    effects = trace["resourceEffects"]
    if not isinstance(effects, dict) or set(effects) != EFFECT_FIELDS:
        return dict(base, valid=False, errors=errors + ["resourceEffects must use exact closed fields"])
    for field in ("reserveCount", "rejectCount", "commitCount", "releaseCount"):
        if not _nonnegative_int(effects[field]) or effects[field] > 1:
            errors.append(field + " must be a 0/1 effect count")
    if effects["disposition"] not in (
            "AVAILABLE", "REVOKE_PENDING", "REJECTED", "CONFIRMED", "EXPIRED", "UNKNOWN"):
        errors.append("resource disposition unsupported")
    if errors:
        return dict(base, valid=False, errors=errors)
    if effects["rejectCount"] and (effects["reserveCount"] or effects["commitCount"] or effects["releaseCount"]):
        errors.append("one intent cannot both reject and change reserved resources")
    if effects["commitCount"] and effects["releaseCount"]:
        errors.append("one reservation cannot both commit and release")
    if (effects["commitCount"] or effects["releaseCount"]) and not effects["reserveCount"]:
        errors.append("commit or release requires a prior reservation")
    if errors:
        return dict(base, valid=False, errors=errors)
    if len(phases) > 2:
        if (phases[0]["resultKind"] != "OFFER" or
                phases[1]["resultKind"] != "OFFER" or
                phases[0]["responseDigest"] != phases[1]["responseDigest"]):
            errors.append("commit path requires one replay-confirmed offer")
        for index in range(2, len(phases)):
            if phases[index]["boundDecisionDigest"] != phases[0]["responseDigest"]:
                errors.append("phases[%d] COMMIT does not bind the confirmed offer digest" % index)
    if errors:
        return dict(base, valid=False, errors=errors)
    last = phases[-1]
    last_complete = last["completedAtMs"]
    if last_complete is not None and terminal_at < last_complete:
        errors.append("terminal timestamp precedes last completed phase")
    if last_complete is None and terminal_at < last["startMs"]:
        errors.append("terminal timestamp precedes incomplete phase start")
    if last_complete is None:
        last_policy = plan["phases"][len(phases) - 1]
        last_send = _safe_sum(
            last["startMs"],
            (last["requestAttemptsSent"] - 1) * last_policy["retryIntervalMs"])
        if last_send is not None and terminal_at < last_send:
            errors.append("terminal timestamp precedes last registered request send")
    if terminal == "RESOURCE_REJECTED":
        if len(phases) != 2 or any(p["completedAtMs"] is None for p in phases):
            errors.append("rejection requires both intent exchanges completed")
        elif (phases[0]["resultKind"] != "REJECT" or
              phases[1]["resultKind"] != "REJECT" or
              phases[0]["responseDigest"] != phases[1]["responseDigest"]):
            errors.append("rejection requires two matching authoritative decisions")
        if terminal_at >= plan["rejectTerminalDeadlineMs"]:
            errors.append("rejection terminal not strictly before reject deadline")
        if effects != {"reserveCount": 0, "rejectCount": 1, "commitCount": 0,
                       "releaseCount": 0, "disposition": "REJECTED"}:
            errors.append("rejection resource effects do not match the terminal")
    elif terminal == "RESOURCE_COMMITTED":
        if len(phases) != 4 or any(p["completedAtMs"] is None for p in phases):
            errors.append("commit requires four completed exchanges")
        elif (phases[0]["resultKind"] != "OFFER" or
              phases[1]["resultKind"] != "OFFER" or
              phases[0]["responseDigest"] != phases[1]["responseDigest"] or
              phases[2]["resultKind"] != "COMMIT_RECEIPT" or
              phases[3]["resultKind"] != "COMMIT_RECEIPT" or
              phases[2]["responseDigest"] != phases[3]["responseDigest"]):
            errors.append("commit requires matching offer and receipt replays")
        if terminal_at >= plan["terminalDeadlineMs"]:
            errors.append("commit terminal not strictly before overall deadline")
        if effects != {"reserveCount": 1, "rejectCount": 0, "commitCount": 1,
                       "releaseCount": 0, "disposition": "CONFIRMED"}:
            errors.append("commit resource effects do not match the terminal")
    elif terminal == "ASSUMPTION_BOUND_EXCEEDED":
        if len(phases) > 2 or last_complete is not None:
            errors.append("assumption-bound termination requires an incomplete intent phase")
        else:
            phase_deadline = phase_deadline_ends[-1]
            if phase_deadline is None:
                pass  # The per-phase check already recorded the exact-bound failure.
            elif terminal_at < phase_deadline:
                errors.append("assumption-bound timeout cannot precede phase deadline")
        if terminal_at > plan["rejectTerminalDeadlineMs"]:
            errors.append("assumption-bound termination exceeds intent-branch deadline")
        if (effects["commitCount"] != 0 or effects["disposition"] != "UNKNOWN" or
                effects["reserveCount"] + effects["rejectCount"] > 1):
            errors.append("assumption-bound trace cannot claim a known resource decision")
    elif terminal == "RECOVERY_REQUIRED":
        intent_conflict = (len(phases) == 2 and
                           all(p["completedAtMs"] is not None for p in phases) and
                           (phases[0]["resultKind"] != phases[1]["resultKind"] or
                            phases[0]["responseDigest"] != phases[1]["responseDigest"]))
        if intent_conflict:
            if terminal_at > plan["rejectTerminalDeadlineMs"]:
                errors.append("intent-conflict recovery exceeds intent-branch deadline")
            if (effects["disposition"] != "UNKNOWN" or effects["commitCount"] != 0 or
                    effects["releaseCount"] != 0 or
                    effects["reserveCount"] + effects["rejectCount"] > 1):
                errors.append("intent-conflict recovery cannot claim a known remote effect")
        else:
            if len(phases) < 3 or phases[0]["resultKind"] != "OFFER" or phases[1]["resultKind"] != "OFFER":
                errors.append("commit-recovery trace requires an agreed offer and commit phase")
            # Under this shared-clock plan, the lease outlives the terminal deadline;
            # a reservation-expired receipt cannot be an on-time phase completion.
            if (len(phases) == 4 and all(p["completedAtMs"] is not None for p in phases) and
                    phases[2]["responseDigest"] == phases[3]["responseDigest"]):
                errors.append("matching completed commit receipts cannot be relabeled as recovery")
            if (effects["disposition"] != "UNKNOWN" or effects["rejectCount"] != 0 or
                    effects["reserveCount"] != 1):
                errors.append("commit-recovery trace must keep remote effect unknown")
    return dict(base, valid=not errors, errors=errors,
                semanticTraceConsistent=not errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan")
    parser.add_argument("trace")
    args = parser.parse_args()
    result = audit_bytes(Path(args.plan).read_bytes(), Path(args.trace).read_bytes())
    print(json.dumps(result, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
